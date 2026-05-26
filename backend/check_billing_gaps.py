"""
Check billing gaps for store c0bd2655-f86e-4441-bf59-a7080e72f3e5
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

async def check_billing_gaps():
    store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
    message_id = 'a9aa842e-6cf6-4779-9118-5c05985bd024'
    
    print('='*80)
    print('BILLING GAPS INVESTIGATION')
    print('='*80)
    print(f'Store ID: {store_id}')
    print(f'Message ID: {message_id}')
    print('='*80)
    
    with Session(engine) as session:
        # 1. Check all messages for this store
        print('\n--- 1. ALL MESSAGES FOR STORE ---')
        result = session.execute(
            text('''SELECT id, decision_id, customer_id, status, sent_at, clicked_at, opened_at, campaign_type 
                    FROM messages 
                    WHERE store_id = :store_id 
                    ORDER BY sent_at DESC'''),
            {'store_id': store_id}
        )
        rows = result.fetchall()
        print(f'Total messages: {len(rows)}')
        for row in rows:
            print(f'  Message: {row.id}')
            print(f'    Status: {row.status}, Sent: {row.sent_at}')
            print(f'    Clicked: {row.clicked_at}, Opened: {row.opened_at}')
            print(f'    Campaign: {row.campaign_type}')
        
        # 2. Check if message was clicked
        print('\n--- 2. MESSAGE CLICK TRACKING ---')
        result = session.execute(
            text('SELECT clicked_at FROM messages WHERE id = :message_id'),
            {'message_id': message_id}
        )
        row = result.fetchone()
        if row:
            print(f'Message clicked_at: {row.clicked_at}')
            if row.clicked_at is None:
                print('  ⚠️ Message was NOT clicked - no attribution will occur')
        
        # 3. Check orders for customers of this store
        print('\n--- 3. ORDERS FOR STORE CUSTOMERS ---')
        result = session.execute(
            text('''SELECT o.id, o.customer_id, o.total_amount, o.created_at
                    FROM orders o
                    JOIN customers c ON o.customer_id = c.id
                    WHERE c.store_id = :store_id
                    ORDER BY o.created_at DESC'''),
            {'store_id': store_id}
        )
        rows = result.fetchall()
        print(f'Total orders: {len(rows)}')
        for row in rows:
            print(f'  Order: {row.id}')
            print(f'    Customer: {row.customer_id}')
            print(f'    Amount: {row.total_amount}')
            print(f'    Created: {row.created_at}')
        
        # 4. Check all billing_events for this store
        print('\n--- 4. ALL BILLING EVENTS FOR STORE ---')
        result = session.execute(
            text('''SELECT * FROM billing_events 
                    WHERE store_id = :store_id 
                    ORDER BY created_at DESC'''),
            {'store_id': store_id}
        )
        rows = result.fetchall()
        print(f'Total billing events: {len(rows)}')
        for row in rows:
            print(f'  Billing Event: {row.id}')
            print(f'    Order: {row.order_id}, Message: {row.message_id}')
            print(f'    Revenue: {row.revenue_amount}, Fee: {row.calculated_fee}')
            print(f'    Status: {row.billing_status}')
        
        # 5. Check revenue_attributions
        print('\n--- 5. ALL REVENUE ATTRIBUTIONS FOR STORE ---')
        result = session.execute(
            text('''SELECT * FROM revenue_attributions 
                    WHERE store_id = :store_id 
                    ORDER BY attributed_at DESC'''),
            {'store_id': store_id}
        )
        rows = result.fetchall()
        print(f'Total attributions: {len(rows)}')
        for row in rows:
            print(f'  Attribution: {row.id}')
            print(f'    Order: {row.order_id}, Message: {row.message_id}')
            print(f'    Amount: {row.attributed_amount}')
        
        # 6. Check if attribution_service would find a clicked message
        print('\n--- 6. ATTRIBUTION WINDOW CHECK ---')
        result = session.execute(
            text('''SELECT m.id, m.clicked_at, m.customer_id
                    FROM messages m
                    WHERE m.store_id = :store_id
                    AND m.clicked_at IS NOT NULL
                    AND m.status = 'sent'
                    ORDER BY m.clicked_at DESC'''),
            {'store_id': store_id}
        )
        rows = result.fetchall()
        print(f'Messages with clicks: {len(rows)}')
        for row in rows:
            print(f'  Message: {row.id}, Clicked: {row.clicked_at}, Customer: {row.customer_id}')
        
        # 7. Check orders within 7 days of message sent
        print('\n--- 7. ORDERS WITHIN 7 DAYS OF MESSAGE ---')
        result = session.execute(
            text('''SELECT o.id, o.customer_id, o.total_amount, o.created_at,
                           m.id as message_id, m.sent_at, m.clicked_at
                    FROM orders o
                    JOIN customers c ON o.customer_id = c.id
                    JOIN messages m ON c.id = m.customer_id
                    WHERE m.id = :message_id
                    AND o.created_at BETWEEN m.sent_at AND m.sent_at + INTERVAL '7 days'
                    ORDER BY o.created_at'''),
            {'message_id': message_id}
        )
        rows = result.fetchall()
        print(f'Orders within 7 days: {len(rows)}')
        for row in rows:
            print(f'  Order: {row.id}')
            print(f'    Amount: {row.total_amount}, Created: {row.created_at}')
            print(f'    Message sent: {row.sent_at}')
        
        # 8. Check store_billing_quotas
        print('\n--- 8. STORE BILLING QUOTAS ---')
        result = session.execute(
            text('SELECT * FROM store_billing_quotas WHERE store_id = :store_id'),
            {'store_id': store_id}
        )
        row = result.fetchone()
        if row:
            print(f'✓ Record exists')
            print(f'  monthly_budget: {row.monthly_budget}')
            print(f'  current_monthly_spent: {row.current_monthly_spent}')
            print(f'  current_monthly_recovered: {row.current_monthly_recovered}')
        else:
            print('✗ No billing quota record - this is a GAP')
        
        # 9. Check store_billing_summaries
        print('\n--- 9. STORE BILLING SUMMARIES ---')
        result = session.execute(
            text('''SELECT * FROM store_billing_summaries 
                    WHERE store_id = :store_id
                    ORDER BY billing_period_start DESC'''),
            {'store_id': store_id}
        )
        rows = result.fetchall()
        print(f'Total summaries: {len(rows)}')
        for row in rows:
            print(f'  Period: {row.billing_period_start} to {row.billing_period_end}')
            print(f'    Recovered: {row.total_recovered_revenue}')
            print(f'    AI messages: {row.ai_messages_sent}')
            print(f'    Emails: {row.emails_sent}')
        
        # 10. Check cost_control_service tracking
        print('\n--- 10. COST CONTROL TRACKING ---')
        result = session.execute(
            text('''SELECT COUNT(*) as message_count
                    FROM messages 
                    WHERE store_id = :store_id 
                    AND status = 'sent'
                    AND sent_at >= DATE_TRUNC('month', CURRENT_DATE)'''),
            {'store_id': store_id}
        )
        row = result.fetchone()
        print(f'Messages sent this month: {row.message_count}')
        
        # Compare with billing summary
        result = session.execute(
            text('''SELECT ai_messages_sent, emails_sent 
                    FROM store_billing_summaries 
                    WHERE store_id = :store_id
                    AND billing_period_start <= CURRENT_DATE
                    AND billing_period_end >= CURRENT_DATE'''),
            {'store_id': store_id}
        )
        row = result.fetchone()
        if row:
            print(f'Billing summary - AI messages: {row.ai_messages_sent}, Emails: {row.emails_sent}')
        else:
            print('✗ No billing summary for current period')
    
    print('\n' + '='*80)
    print('INVESTIGATION COMPLETE')
    print('='*80)

if __name__ == '__main__':
    asyncio.run(check_billing_gaps())
