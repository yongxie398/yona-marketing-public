#!/usr/bin/env python3
"""Test 3: Webhook Handler - Plan Change Application"""

import asyncio
from sqlalchemy import text
from datetime import datetime, timezone, timedelta
from app.db import engine
from app.api.v1.endpoints.shopify_webhooks import handle_subscription_update

TEST_SHOP_DOMAIN = 'test-store.myshopify.com'

async def test_webhook_apply():
    """Test that webhook correctly applies scheduled plan changes"""
    print("=" * 60)
    print("TEST 3: Webhook Handler - Plan Change Application")
    print("=" * 60)
    
    # Setup: Create subscription with scheduled change to Starter
    with engine.connect() as conn:
        conn.execute(text('''
            UPDATE subscriptions 
            SET 
                plan_id = (SELECT id FROM plans WHERE slug = 'growth'),
                scheduled_plan_id = (SELECT id FROM plans WHERE slug = 'starter'),
                scheduled_change_date = NOW() + INTERVAL '1 day',
                status = 'active',
                shopify_subscription_id = 'test_subscription_id_123'
            WHERE store_id = '11111111-1111-1111-1111-111111111111'::uuid
        '''))
        conn.commit()
        
        # Verify setup
        result = conn.execute(text('''
            SELECT s.id, p_current.name as current_plan, 
                   p_scheduled.name as scheduled_plan,
                   s.scheduled_change_date, s.shopify_subscription_id
            FROM subscriptions s
            JOIN plans p_current ON s.plan_id = p_current.id
            LEFT JOIN plans p_scheduled ON s.scheduled_plan_id = p_scheduled.id
            WHERE s.store_id = '11111111-1111-1111-1111-111111111111'::uuid
        '''))
        before = result.fetchone()
        print(f"\nBefore Webhook:")
        print(f"  Subscription ID: {before[0]}")
        print(f"  Current Plan: {before[1]}")
        print(f"  Scheduled Plan: {before[2]}")
        print(f"  Scheduled Change Date: {before[3]}")
        print(f"  Shopify Subscription ID: {before[4]}")
    
    # Simulate webhook payload with matching plan name
    webhook_payload = {
        "app_subscription": {
            "id": "gid://shopify/AppSubscription/test_subscription_id_123",
            "name": "Yona Marketing - Starter",
            "status": "ACTIVE",
            "current_period_end": "2026-12-31T00:00:00Z"
        },
        "shop_domain": TEST_SHOP_DOMAIN
    }
    
    print(f"\nSimulating webhook with payload:")
    print(f"  Subscription Name: {webhook_payload['app_subscription']['name']}")
    print(f"  Status: {webhook_payload['app_subscription']['status']}")
    
    try:
        result = await handle_subscription_update(webhook_payload)
        
        print(f"\nWebhook Result:")
        print(f"  Success: {result.get('success')}")
        print(f"  Subscription ID: {result.get('subscription_id')}")
        print(f"  Status: {result.get('status')}")
        print(f"  Action: {result.get('action')}")
        
        # Check state after webhook
        with engine.connect() as conn:
            result2 = conn.execute(text('''
                SELECT s.id, p.name as current_plan, 
                       s.scheduled_plan_id, s.scheduled_change_date
                FROM subscriptions s
                JOIN plans p ON s.plan_id = p.id
                WHERE s.store_id = '11111111-1111-1111-1111-111111111111'::uuid
            '''))
            after = result2.fetchone()
            print(f"\nAfter Webhook:")
            print(f"  Subscription ID: {after[0]}")
            print(f"  Current Plan: {after[1]}")
            print(f"  Scheduled Plan ID: {after[2]}")
            print(f"  Scheduled Change Date: {after[3]}")
        
        # Assertions
        assert result['success'] == True, "Webhook should return success"
        assert after[1] == 'Starter', "Current plan should be Starter (applied from scheduled)"
        assert after[2] is None, "Scheduled plan ID should be NULL (cleared after application)"
        assert after[3] is None, "Scheduled change date should be NULL (cleared after application)"
        
        print("\n" + "=" * 60)
        print("✅ TEST 3 PASSED: Webhook correctly applies scheduled plan changes")
        print("=" * 60)
        print("   - Webhook returns success")
        print("   - Current plan changed to Starter")
        print("   - Scheduled plan ID is cleared")
        print("   - Scheduled change date is cleared")
        
    except Exception as e:
        print(f"\n❌ TEST 3 FAILED: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test_webhook_apply())
