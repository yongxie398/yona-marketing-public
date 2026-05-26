"""
Investigate Shopify billing issue
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

async def investigate_shopify_billing():
    store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
    
    print('='*80)
    print('SHOPIFY BILLING INVESTIGATION')
    print('='*80)
    print(f'Store ID: {store_id}')
    print('='*80)
    
    with Session(engine) as session:
        # 1. Check store details
        print('\n--- 1. STORE DETAILS ---')
        result = session.execute(
            text('SELECT id, domain, access_token, currency, status FROM stores WHERE id = :store_id'),
            {'store_id': store_id}
        )
        row = result.fetchone()
        if row:
            print(f'Store Domain: {row.domain}')
            print(f'  Currency: {row.currency}')
            print(f'  Status: {row.status}')
            print(f'  Access Token: {"✓ Present" if row.access_token else "✗ Missing"}')
        
        # 2. Check subscription details
        print('\n--- 2. SUBSCRIPTION DETAILS ---')
        result = session.execute(
            text('''SELECT id, store_id, plan_id, shopify_subscription_id, shopify_recurring_charge_id, 
                           shopify_line_item_id, status, billing_cycle, current_period_start, current_period_end
                    FROM subscriptions 
                    WHERE store_id = :store_id'''),
            {'store_id': store_id}
        )
        row = result.fetchone()
        if row:
            print(f'Subscription ID: {row.id}')
            print(f'  Plan ID: {row.plan_id}')
            print(f'  Status: {row.status}')
            print(f'  Shopify Subscription ID: {row.shopify_subscription_id}')
            print(f'  Shopify Recurring Charge ID: {row.shopify_recurring_charge_id}')
            print(f'  Shopify Line Item ID: {row.shopify_line_item_id}')
            print(f'  Billing Cycle: {row.billing_cycle}')
            print(f'  Period: {row.current_period_start} to {row.current_period_end}')
        else:
            print('✗ No subscription found')
        
        # 3. Check plan details
        print('\n--- 3. PLAN DETAILS ---')
        result = session.execute(
            text('''SELECT p.* FROM plans p
                    JOIN subscriptions sub ON p.id = sub.plan_id
                    WHERE sub.store_id = :store_id'''),
            {'store_id': store_id}
        )
        row = result.fetchone()
        if row:
            print(f'Plan: {row.name} ({row.slug})')
            print(f'  Price Monthly: ${row.price_monthly}')
            print(f'  Revenue Share: {row.revenue_share_percentage}%')
            print(f'  First Month Free: {row.first_month_free}')
        
        # 4. Check billing events
        print('\n--- 4. BILLING EVENTS ---')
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
            print(f'    Order: {row.order_id}')
            print(f'    Revenue: {row.revenue_amount}')
            print(f'    Fee: {row.calculated_fee}')
            print(f'    Status: {row.billing_status}')
            print(f'    Shopify Charge ID: {row.shopify_usage_charge_id}')
        
        # 5. Check invoices
        print('\n--- 5. INVOICES ---')
        result = session.execute(
            text('''SELECT * FROM invoices 
                    WHERE store_id = :store_id 
                    ORDER BY created_at DESC'''),
            {'store_id': store_id}
        )
        rows = result.fetchall()
        print(f'Total invoices: {len(rows)}')
        for row in rows:
            print(f'  Invoice: {row.number}')
            print(f'    Amount: ${row.amount}')
            print(f'    Status: {row.status}')
            print(f'    Order Ref: {row.order_reference}')
            print(f'    Shopify Charge ID: {row.shopify_usage_charge_id}')
        
        # 6. Check if subscription is actually active in Shopify
        print('\n--- 6. SUBSCRIPTION STATUS CHECK ---')
        result = session.execute(
            text('''SELECT status, shopify_subscription_id, current_period_end
                    FROM subscriptions 
                    WHERE store_id = :store_id'''),
            {'store_id': store_id}
        )
        row = result.fetchone()
        if row:
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc)
            period_end = row.current_period_end
            
            print(f'Subscription Status: {row.status}')
            print(f'Current Period End: {period_end}')
            print(f'Current Time: {now}')
            
            if row.status != 'active':
                print('  ✗ Subscription is NOT active')
            elif period_end and period_end < now:
                print('  ✗ Subscription period has EXPIRED')
            else:
                print('  ✓ Subscription should be active')
            
            if not row.shopify_subscription_id:
                print('  ✗ No Shopify Subscription ID - merchant may not have approved subscription')
    
    print('\n' + '='*80)
    print('INVESTIGATION COMPLETE')
    print('='*80)

if __name__ == '__main__':
    asyncio.run(investigate_shopify_billing())
