#!/usr/bin/env python3
"""Test 5: Subscription Sync Scheduler"""

import asyncio
from unittest.mock import patch, AsyncMock
from sqlalchemy import text
from datetime import datetime, timezone, timedelta
from uuid import UUID
from app.db import engine
from app.services.subscription_sync_scheduler import subscription_sync_scheduler

TEST_STORE_ID = UUID('11111111-1111-1111-1111-111111111111')

async def test_sync_scheduler():
    """Test that sync scheduler finds and processes overdue scheduled changes"""
    print("=" * 60)
    print("TEST 5: Subscription Sync Scheduler")
    print("=" * 60)
    
    # Setup: Create subscription with OVERDUE scheduled change
    with engine.connect() as conn:
        conn.execute(text('''
            UPDATE subscriptions 
            SET 
                plan_id = (SELECT id FROM plans WHERE slug = 'growth'),
                scheduled_plan_id = (SELECT id FROM plans WHERE slug = 'starter'),
                scheduled_change_date = NOW() - INTERVAL '1 day',  -- OVERDUE!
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
        print(f"\nBefore Sync:")
        print(f"  Subscription ID: {before[0]}")
        print(f"  Current Plan: {before[1]}")
        print(f"  Scheduled Plan: {before[2]}")
        print(f"  Scheduled Change Date: {before[3]} (OVERDUE)")
        print(f"  Shopify Subscription ID: {before[4]}")
    
    # Mock Shopify API response showing the change was applied
    mock_shopify_result = {
        "success": True,
        "subscription_id": "test_subscription_id_123",
        "name": "Yona Marketing - Starter",  # Shopify shows Starter plan
        "status": "ACTIVE"
    }
    
    print(f"\nCalling subscription_sync_scheduler.sync_single_subscription() with mocked Shopify API...")
    
    with patch('app.services.shopify_billing_service.ShopifyBillingService.get_app_subscription',
               new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_shopify_result
        
        try:
            result = await subscription_sync_scheduler.sync_single_subscription(TEST_STORE_ID)
            
            print(f"\nSync Result:")
            print(f"  Success: {result.get('success')}")
            print(f"  Message: {result.get('message')}")
            print(f"  Subscription ID: {result.get('subscription_id')}")
            
            # Verify Shopify API was called
            mock_get.assert_called_once()
            print(f"\nShopify API called to get subscription details")
            
            # Check state after sync
            with engine.connect() as conn:
                result2 = conn.execute(text('''
                    SELECT s.id, p.name as current_plan, 
                           s.scheduled_plan_id, s.scheduled_change_date
                    FROM subscriptions s
                    JOIN plans p ON s.plan_id = p.id
                    WHERE s.store_id = '11111111-1111-1111-1111-111111111111'::uuid
                '''))
                after = result2.fetchone()
                print(f"\nAfter Sync:")
                print(f"  Subscription ID: {after[0]}")
                print(f"  Current Plan: {after[1]}")
                print(f"  Scheduled Plan ID: {after[2]}")
                print(f"  Scheduled Change Date: {after[3]}")
            
            # Assertions
            assert result['success'] == True, "Sync should return success"
            assert after[1] == 'Starter', "Current plan should be Starter (synced from Shopify)"
            assert after[2] is None, "Scheduled plan ID should be NULL (applied)"
            assert after[3] is None, "Scheduled change date should be NULL (applied)"
            
            print("\n" + "=" * 60)
            print("✅ TEST 5 PASSED: Sync scheduler correctly processes overdue changes")
            print("=" * 60)
            print("   - Sync returns success")
            print("   - Shopify API queried for subscription state")
            print("   - Current plan changed to Starter (matches Shopify)")
            print("   - Scheduled plan ID is cleared")
            print("   - Scheduled change date is cleared")
            
        except Exception as e:
            print(f"\n❌ TEST 5 FAILED: {e}")
            import traceback
            traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test_sync_scheduler())
