"""
Post-Purchase Campaign Database Verification Script
Decision ID: b7e469af-7b94-4563-851f-e5d816c47cc2
Message ID: a9aa842e-6cf6-4779-9118-5c05985bd024
Customer ID: 0c0aaf31-57ac-4e71-bca8-05820a31ec1c
"""
import asyncio
import os
import sys

# Add the backend directory to path
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

async def verify_campaign_data():
    decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2'
    message_id = 'a9aa842e-6cf6-4779-9118-5c05985bd024'
    customer_id = '0c0aaf31-57ac-4e71-bca8-05820a31ec1c'
    
    print('='*80)
    print('POST-PURCHASE CAMPAIGN DATABASE VERIFICATION')
    print('='*80)
    print(f'Decision ID: {decision_id}')
    print(f'Message ID: {message_id}')
    print(f'Customer ID: {customer_id}')
    print('='*80)
    
    with Session(engine) as session:
        # 1. Check ai_decisions
        print('\n--- 1. AI_DECISIONS ---')
        result = session.execute(
            text('SELECT * FROM ai_decisions WHERE id = :decision_id'),
            {'decision_id': decision_id}
        )
        row = result.fetchone()
        if row:
            print(f'✓ Record exists')
            print(f'  decision_type: {row.decision_type}')
            print(f'  campaign_type: {row.campaign_type}')
            print(f'  store_id: {row.store_id}')
            print(f'  context_id: {row.context_id}')
            print(f'  created_at: {row.created_at}')
            context_id = row.context_id
            store_id = row.store_id
        else:
            print('✗ Record NOT FOUND')
            return
        
        # 2. Check campaign_execution
        print('\n--- 2. CAMPAIGN_EXECUTION ---')
        result = session.execute(
            text('SELECT * FROM campaign_execution WHERE decision_id = :decision_id'),
            {'decision_id': decision_id}
        )
        row = result.fetchone()
        if row:
            print(f'✓ Record exists')
            print(f'  status: {row.status}')
            print(f'  customer_id: {row.customer_id}')
            print(f'  campaign_type: {row.campaign_type}')
            print(f'  scheduled_at: {row.scheduled_at}')
            print(f'  executed_at: {row.executed_at}')
            print(f'  completed_at: {row.completed_at}')
            print(f'  message_id: {row.message_id}')
            print(f'  context_id: {row.context_id}')
            print(f'  error_message: {row.error_message}')
            execution_message_id = row.message_id
            execution_store_id = row.store_id
        else:
            print('✗ Record NOT FOUND')
        
        # 3. Check ai_contexts
        print('\n--- 3. AI_CONTEXTS ---')
        if context_id:
            result = session.execute(
                text('SELECT * FROM ai_contexts WHERE id = :context_id'),
                {'context_id': context_id}
            )
            row = result.fetchone()
            if row:
                print(f'✓ Record exists')
                print(f'  store_id: {row.store_id}')
                print(f'  customer_id: {row.customer_id}')
                print(f'  trigger_event_id: {row.trigger_event_id}')
                payload_keys = list(row.context_payload.keys()) if row.context_payload else None
                print(f'  context_payload keys: {payload_keys}')
            else:
                print('✗ Record NOT FOUND')
        
        # 4. Check messages
        print('\n--- 4. MESSAGES ---')
        result = session.execute(
            text('SELECT * FROM messages WHERE id = :message_id'),
            {'message_id': message_id}
        )
        row = result.fetchone()
        if row:
            print(f'✓ Record exists')
            print(f'  decision_id: {row.decision_id}')
            print(f'  customer_id: {row.customer_id}')
            print(f'  store_id: {row.store_id}')
            print(f'  status: {row.status}')
            print(f'  channel: {row.channel}')
            print(f'  sent_at: {row.sent_at}')
            print(f'  campaign_type: {row.campaign_type}')
            print(f'  content_template_id: {row.content_template_id}')
        else:
            print('✗ Record NOT FOUND')
        
        # 5. Check customers
        print('\n--- 5. CUSTOMERS ---')
        result = session.execute(
            text('SELECT * FROM customers WHERE id = :customer_id'),
            {'customer_id': customer_id}
        )
        row = result.fetchone()
        if row:
            print(f'✓ Record exists')
            print(f'  email: {row.email}')
            print(f'  store_id: {row.store_id}')
            print(f'  first_name: {row.first_name}')
            print(f'  last_name: {row.last_name}')
        else:
            print('✗ Record NOT FOUND')
        
        # 6. Check stores
        print('\n--- 6. STORES ---')
        if execution_store_id:
            result = session.execute(
                text('SELECT * FROM stores WHERE id = :store_id'),
                {'store_id': execution_store_id}
            )
            row = result.fetchone()
            if row:
                print(f'✓ Record exists')
                print(f'  tenant_id: {row.tenant_id}')
                print(f'  platform_store_id: {row.platform_store_id}')
                print(f'  domain: {row.domain}')
                print(f'  name: {row.name}')
                store_id_for_billing = row.id
            else:
                print('✗ Record NOT FOUND')
                store_id_for_billing = None
        
        # 7. Check billing_events
        print('\n--- 7. BILLING_EVENTS ---')
        result = session.execute(
            text('SELECT * FROM billing_events WHERE message_id = :message_id'),
            {'message_id': message_id}
        )
        row = result.fetchone()
        if row:
            print(f'✓ Record exists')
            print(f'  order_id: {row.order_id}')
            print(f'  revenue_amount: {row.revenue_amount}')
            print(f'  fee_percentage: {row.fee_percentage}')
            print(f'  calculated_fee: {row.calculated_fee}')
            print(f'  billing_status: {row.billing_status}')
            print(f'  plan_type: {row.plan_type}')
        else:
            print('ℹ No billing event (customer may not have placed an order yet)')
        
        # 8. Check revenue_attributions
        print('\n--- 8. REVENUE_ATTRIBUTIONS ---')
        result = session.execute(
            text('SELECT * FROM revenue_attributions WHERE message_id = :message_id'),
            {'message_id': message_id}
        )
        row = result.fetchone()
        if row:
            print(f'✓ Record exists')
            print(f'  order_id: {row.order_id}')
            print(f'  attributed_amount: {row.attributed_amount}')
            print(f'  attribution_model: {row.attribution_model}')
        else:
            print('ℹ No revenue attribution (customer may not have placed an order yet)')
        
        # 9. Check store_billing_quotas
        print('\n--- 9. STORE_BILLING_QUOTAS ---')
        if store_id_for_billing:
            result = session.execute(
                text('SELECT * FROM store_billing_quotas WHERE store_id = :store_id'),
                {'store_id': store_id_for_billing}
            )
            row = result.fetchone()
            if row:
                print(f'✓ Record exists')
                print(f'  monthly_budget: {row.monthly_budget}')
                print(f'  current_monthly_spent: {row.current_monthly_spent}')
                print(f'  current_monthly_recovered: {row.current_monthly_recovered}')
            else:
                print('ℹ No billing quota record')
        
        # 10. Check store_billing_summaries
        print('\n--- 10. STORE_BILLING_SUMMARIES ---')
        if store_id_for_billing:
            result = session.execute(
                text("""SELECT * FROM store_billing_summaries 
                        WHERE store_id = :store_id 
                        AND billing_period_start <= CURRENT_DATE 
                        AND billing_period_end >= CURRENT_DATE"""),
                {'store_id': store_id_for_billing}
            )
            row = result.fetchone()
            if row:
                print(f'✓ Record exists')
                print(f'  total_recovered_revenue: {row.total_recovered_revenue}')
                print(f'  free_tier_remaining: {row.free_tier_remaining}')
                print(f'  ai_messages_sent: {row.ai_messages_sent}')
                print(f'  emails_sent: {row.emails_sent}')
            else:
                print('ℹ No billing summary for current period')
        
        # 11. Check subscriptions
        print('\n--- 11. SUBSCRIPTIONS ---')
        if store_id_for_billing:
            result = session.execute(
                text('SELECT * FROM subscriptions WHERE store_id = :store_id'),
                {'store_id': store_id_for_billing}
            )
            row = result.fetchone()
            if row:
                print(f'✓ Record exists')
                print(f'  plan_id: {row.plan_id}')
                print(f'  status: {row.status}')
                print(f'  shopify_subscription_id: {row.shopify_subscription_id}')
            else:
                print('ℹ No subscription record')
        
        # 12. Check plans
        print('\n--- 12. PLANS ---')
        if store_id_for_billing:
            result = session.execute(
                text("""SELECT p.* FROM plans p 
                        JOIN subscriptions sub ON p.id = sub.plan_id 
                        WHERE sub.store_id = :store_id"""),
                {'store_id': store_id_for_billing}
            )
            row = result.fetchone()
            if row:
                print(f'✓ Record exists')
                print(f'  name: {row.name}')
                print(f'  slug: {row.slug}')
                print(f'  revenue_share_percentage: {row.revenue_share_percentage}')
                print(f'  first_month_free: {row.first_month_free}')
            else:
                print('ℹ No plan record')
        
        # 13. Data consistency checks
        print('\n' + '='*80)
        print('DATA CONSISTENCY CHECKS')
        print('='*80)
        
        # Check timestamp ordering
        result = session.execute(
            text("""SELECT ce.scheduled_at, ce.executed_at, ce.completed_at, m.sent_at
                    FROM campaign_execution ce
                    LEFT JOIN messages m ON ce.message_id = m.id
                    WHERE ce.decision_id = :decision_id"""),
            {'decision_id': decision_id}
        )
        row = result.fetchone()
        if row:
            print(f'\nTimestamp Check:')
            print(f'  scheduled_at: {row.scheduled_at}')
            print(f'  executed_at: {row.executed_at}')
            print(f'  completed_at: {row.completed_at}')
            print(f'  sent_at: {row.sent_at}')
            
            issues = []
            if row.scheduled_at and row.executed_at and row.scheduled_at > row.executed_at:
                issues.append('ERROR: scheduled_at > executed_at')
            if row.executed_at and row.completed_at and row.executed_at > row.completed_at:
                issues.append('ERROR: executed_at > completed_at')
            
            if issues:
                for issue in issues:
                    print(f'  ✗ {issue}')
            else:
                print('  ✓ Timestamp ordering is correct')
        
        print('\n' + '='*80)
        print('VERIFICATION COMPLETE')
        print('='*80)

if __name__ == '__main__':
    asyncio.run(verify_campaign_data())
