#!/usr/bin/env python3
"""Test 1: Downgrade Logic Verification (without actual Shopify API call)"""

import asyncio
from unittest.mock import patch, AsyncMock
from uuid import UUID
from sqlalchemy import text
from app.db import engine
from app.services.billing_service import BillingService

TEST_STORE_ID = UUID('11111111-1111-1111-1111-111111111111')

async def test_downgrade_logic():
    """Test that downgrade logic is correct (mocking Shopify API)"""
    print("=" * 60)
    print("TEST 1: Downgrade Logic Verification (Mocked)")
    print("=" * 60)
    
    # Get starter plan ID
    with engine.connect() as conn:
        result = conn.execute(text("SELECT id FROM plans WHERE slug = 'starter'"))
        starter_plan_id = result.fetchone()[0]
        print(f"\nStarter Plan ID: {starter_plan_id}")
    
    # Check state before downgrade
    with engine.connect() as conn:
        result = conn.execute(text('''
            SELECT s.id, p.name as plan_name, s.scheduled_plan_id, s.scheduled_change_date
            FROM subscriptions s
            JOIN plans p ON s.plan_id = p.id
            WHERE s.store_id = '11111111-1111-1111-1111-111111111111'::uuid
        '''))
        before = result.fetchone()
        print(f"\nBefore Downgrade:")
        print(f"  Subscription ID: {before[0]}")
        print(f"  Current Plan: {before[1]}")
        print(f"  Scheduled Plan ID: {before[2]}")
        print(f"  Scheduled Change Date: {before[3]}")
    
    # Mock the Shopify API call
    mock_shopify_result = {
        "success": True,
        "confirmation_url": "https://test-store.myshopify.com/admin/charges/123/confirm",
        "subscription_id": "test_subscription_id_123"
    }
    
    print("\nCalling BillingService.update_subscription_plan() with mocked Shopify API...")
    
    with patch('app.services.billing_service.ShopifyBillingService.update_app_subscription_plan', 
               new_callable=AsyncMock) as mock_update:
        mock_update.return_value = mock_shopify_result
        
        try:
            result = await BillingService.update_subscription_plan(
                store_id=TEST_STORE_ID,
                new_plan_id=starter_plan_id
            )
            
            print(f"\nResult:")
            print(f"  Action: {result.get('action')}")
            print(f"  Is Downgrade: {result.get('is_downgrade')}")
            print(f"  Confirmation URL: {result.get('confirmation_url')}")
            print(f"  Scheduled Date: {result.get('scheduled_date')}")
            print(f"  Message: {result.get('message')}")
            
            # Verify Shopify API was called with correct parameters
            mock_update.assert_called_once()
            call_args = mock_update.call_args
            print(f"\nShopify API called with:")
            print(f"  store_id: {call_args.kwargs.get('store_id')}")
            print(f"  replacement_behavior: {call_args.kwargs.get('replacement_behavior')}")
            print(f"  new_plan_name: {call_args.kwargs.get('new_plan_name')}")
            
            # Check state after downgrade
            with engine.connect() as conn:
                result2 = conn.execute(text('''
                    SELECT s.id, p_current.name as current_plan, 
                           p_scheduled.name as scheduled_plan,
                           s.scheduled_change_date, s.shopify_subscription_id
                    FROM subscriptions s
                    JOIN plans p_current ON s.plan_id = p_current.id
                    LEFT JOIN plans p_scheduled ON s.scheduled_plan_id = p_scheduled.id
                    WHERE s.store_id = '11111111-1111-1111-1111-111111111111'::uuid
                '''))
                after = result2.fetchone()
                print(f"\nAfter Downgrade:")
                print(f"  Subscription ID: {after[0]}")
                print(f"  Current Plan: {after[1]}")
                print(f"  Scheduled Plan: {after[2]}")
                print(f"  Scheduled Change Date: {after[3]}")
                print(f"  Shopify Subscription ID: {after[4]}")
            
            # Assertions
            assert result['action'] == 'scheduled', "Action should be 'scheduled'"
            assert result['is_downgrade'] == True, "Should be marked as downgrade"
            assert result['confirmation_url'] == "https://test-store.myshopify.com/admin/charges/123/confirm", "Should have confirmation URL"
            assert call_args.kwargs.get('replacement_behavior') == 'APPLY_IMMEDIATELY', \
                "Should use APPLY_IMMEDIATELY"
            assert after[2] == 'Starter', "Scheduled plan should be Starter"
            assert after[3] is not None, "Scheduled change date should be set"
            
            print("\n" + "=" * 60)
            print("✅ TEST 1 PASSED: Downgrade logic is correct")
            print("=" * 60)
            print("   - Action is 'scheduled'")
            print("   - Confirmation URL is returned")
            print("   - Shopify API called with APPLY_IMMEDIATELY")
            print("   - Scheduled plan is set to Starter")
            print("   - Scheduled change date is set")
            
        except Exception as e:
            print(f"\n❌ TEST 1 FAILED: {e}")
            import traceback
            traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test_downgrade_logic())
