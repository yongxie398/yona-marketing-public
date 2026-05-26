"""
Investigate why billing event wasn't created for clicked message
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

async def investigate_attribution():
    store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
    customer_id = '0c0aaf31-57ac-4e71-bca8-05820a31ec1c'
    clicked_message_id = 'd1dddea8-4df1-47ce-84b1-c351708a94c6'  # Message clicked on 2026-04-09
    
    print('='*80)
    print('ATTRIBUTION INVESTIGATION')
    print('='*80)
    print(f'Store ID: {store_id}')
    print(f'Customer ID: {customer_id}')
    print(f'Clicked Message ID: {clicked_message_id}')
    print('='*80)
    
    with Session(engine) as session:
        # 1. Get clicked message details
        print('\n--- 1. CLICKED MESSAGE DETAILS ---')
        result = session.execute(
            text('''SELECT * FROM messages 
                    WHERE id = :message_id'''),
            {'message_id': clicked_message_id}
        )
        row = result.fetchone()
        if row:
            print(f'Message ID: {row.id}')
            print(f'  Sent: {row.sent_at}')
            print(f'  Clicked: {row.clicked_at}')
            print(f'  Campaign: {row.campaign_type}')
            print(f'  Decision ID: {row.decision_id}')
            clicked_at = row.clicked_at
        else:
            print('✗ Message not found')
            return
        
        # 2. Find orders within 7 days of click
        print('\n--- 2. ORDERS WITHIN 7 DAYS OF CLICK ---')
        result = session.execute(
            text('''SELECT o.id, o.customer_id, o.total_amount, o.created_at, o.external_order_id
                    FROM orders o
                    WHERE o.customer_id = :customer_id
                    AND o.created_at BETWEEN :clicked_at AND :clicked_at + INTERVAL '7 days'
                    ORDER BY o.created_at'''),
            {'customer_id': customer_id, 'clicked_at': clicked_at}
        )
        rows = result.fetchall()
        print(f'Orders within 7 days of click: {len(rows)}')
        for row in rows:
            print(f'  Order: {row.id}')
            print(f'    External Order ID: {row.external_order_id}')
            print(f'    Amount: {row.total_amount}')
            print(f'    Created: {row.created_at}')
            print(f'    Time after click: {row.created_at - clicked_at}')
        
        # 3. Check if billing event exists for this message
        print('\n--- 3. BILLING EVENTS FOR CLICKED MESSAGE ---')
        result = session.execute(
            text('''SELECT * FROM billing_events 
                    WHERE message_id = :message_id'''),
            {'message_id': clicked_message_id}
        )
        rows = result.fetchall()
        print(f'Billing events: {len(rows)}')
        for row in rows:
            print(f'  Billing Event: {row.id}')
            print(f'    Order: {row.order_id}')
            print(f'    Revenue: {row.revenue_amount}')
            print(f'    Fee: {row.calculated_fee}')
            print(f'    Status: {row.billing_status}')
        
        # 4. Check revenue_attributions for this message
        print('\n--- 4. REVENUE ATTRIBUTIONS FOR CLICKED MESSAGE ---')
        result = session.execute(
            text('''SELECT * FROM revenue_attributions 
                    WHERE message_id = :message_id'''),
            {'message_id': clicked_message_id}
        )
        rows = result.fetchall()
        print(f'Revenue attributions: {len(rows)}')
        for row in rows:
            print(f'  Attribution: {row.id}')
            print(f'    Order: {row.order_id}')
            print(f'    Amount: {row.attributed_amount}')
        
        # 5. Check the most recent order (2026-04-10 18:40:05)
        print('\n--- 5. MOST RECENT ORDER DETAILS ---')
        result = session.execute(
            text('''SELECT id, customer_id, store_id, total_amount, created_at, external_order_id FROM orders 
                    WHERE customer_id = :customer_id
                    ORDER BY created_at DESC LIMIT 1'''),
            {'customer_id': customer_id}
        )
        row = result.fetchone()
        if row:
            print(f'Order ID: {row.id}')
            print(f'  External Order ID: {row.external_order_id}')
            print(f'  Total Amount: {row.total_amount}')
            print(f'  Created: {row.created_at}')
            print(f'  Customer ID: {row.customer_id}')
            print(f'  Store ID: {row.store_id}')
            recent_order_id = row.id
            recent_order_created = row.created_at
        
        # 6. Check if attribution_service would find this order
        print('\n--- 6. ATTRIBUTION CHECK ---')
        print(f'Click time: {clicked_at}')
        print(f'Order time: {recent_order_created}')
        print(f'Difference: {recent_order_created - clicked_at}')
        
        if recent_order_created > clicked_at:
            print('✓ Order was placed AFTER click')
            if (recent_order_created - clicked_at).days <= 7:
                print('✓ Order is within 7-day attribution window')
                print('  → Billing event SHOULD have been created')
            else:
                print('✗ Order is outside 7-day window')
        else:
            print('✗ Order was placed BEFORE click')
        
        # 7. Check if order is already attributed to another message
        print('\n--- 7. CHECK IF ORDER ALREADY ATTRIBUTED ---')
        result = session.execute(
            text('''SELECT * FROM billing_events 
                    WHERE order_id = :order_id'''),
            {'order_id': recent_order_id}
        )
        row = result.fetchone()
        if row:
            print(f'✓ Order already has billing event')
            print(f'  Billing Event: {row.id}')
            print(f'  Message: {row.message_id}')
            print(f'  Status: {row.billing_status}')
        else:
            print('✗ Order does NOT have billing event')
            print('  → This is the gap!')
        
        # 8. Check revenue_attributions for this order
        result = session.execute(
            text('''SELECT * FROM revenue_attributions 
                    WHERE order_id = :order_id'''),
            {'order_id': recent_order_id}
        )
        row = result.fetchone()
        if row:
            print(f'✓ Order has revenue attribution')
            print(f'  Attribution: {row.id}')
            print(f'  Message: {row.message_id}')
        else:
            print('✗ Order does NOT have revenue attribution')
        
        # 9. Check store subscription and plan
        print('\n--- 8. STORE SUBSCRIPTION & PLAN ---')
        result = session.execute(
            text('''SELECT sub.*, p.name as plan_name, p.revenue_share_percentage, p.first_month_free
                    FROM subscriptions sub
                    JOIN plans p ON sub.plan_id = p.id
                    WHERE sub.store_id = :store_id'''),
            {'store_id': store_id}
        )
        row = result.fetchone()
        if row:
            print(f'Subscription: {row.id}')
            print(f'  Plan: {row.plan_name}')
            print(f'  Revenue Share: {row.revenue_share_percentage}%')
            print(f'  First Month Free: {row.first_month_free}')
            print(f'  Status: {row.status}')
            print(f'  Shopify Line Item ID: {row.shopify_line_item_id}')
        
        # 10. Check if there are any errors in logs (look at message status)
        print('\n--- 9. ALL MESSAGES FOR THIS CUSTOMER (Last 5) ---')
        result = session.execute(
            text('''SELECT id, campaign_type, status, sent_at, clicked_at
                    FROM messages
                    WHERE customer_id = :customer_id
                    ORDER BY sent_at DESC LIMIT 5'''),
            {'customer_id': customer_id}
        )
        rows = result.fetchall()
        for row in rows:
            print(f'  {row.id}')
            print(f'    Campaign: {row.campaign_type}, Status: {row.status}')
            print(f'    Sent: {row.sent_at}')
            print(f'    Clicked: {row.clicked_at}')
    
    print('\n' + '='*80)
    print('INVESTIGATION COMPLETE')
    print('='*80)

if __name__ == '__main__':
    asyncio.run(investigate_attribution())
