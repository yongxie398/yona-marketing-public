#!/usr/bin/env python3
"""Test 2: Cancel Scheduled Change API Call Verification"""

import asyncio
from unittest.mock import patch, AsyncMock
from uuid import UUID
from sqlalchemy import text
from datetime import datetime, timezone, timedelta
from app.db import engine
from app.services.billing_service import BillingService

TEST_STORE_ID = UUID('11111111-1111-1111-1111-111111111111')

async def test_cancel_scheduled():
    """Test that cancel scheduled change calls Shopify API with APPLY_IMMEDIATELY"""
    print("=" * 60)
    print("TEST 2: Cancel Scheduled Change API Call Verification")
    print("=" * 60)
    
    # Setup: Create subscription with scheduled change
    with engine.connect() as conn:
        conn.execute(text('''
            UPDATE subscriptions 
            SET 
                scheduled_plan_id = (SELECT id FROM plans WHERE slug = 'starter'),
                scheduled_change_date = NOW() + INTERVAL '15 days'
            WHERE store_id = '11111111-1111-1111-1111-111111111111'::uuid
        '''))
        conn.commit()
        
        # Verify setup
        result = conn.execute(text('''
            SELECT s.id, p_current.name as current_plan, 
                   p_scheduled.name as scheduled_plan,
                   s.scheduled_change_date
            FROM subscriptions s
            JOIN plans p_current ON s.plan_id = p_current.id
            LEFT JOIN plans p_scheduled ON s.scheduled_plan_id = p_scheduled.id
            WHERE s.store_id = '11111111-1111-1111-1111-111111111111'::uuid
        '''))
        before = result.fetchone()
        print(f"\nBefore Cancel:")
        print(f"  Subscription ID: {before[0]}")
        print(f"  Current Plan: {before[1]}")
        print(f"  Scheduled Plan: {before[2]}")
        print(f"  Scheduled Change Date: {before[3]}")
    
    # Mock the Shopify API call
    mock_shopify_result = {
        "success": True,
        "confirmation_url": "https://test-store.myshopify.com/admin/charges/456/confirm",
        "subscription_id": "test_subscription_id_123"
    }
    
    print("\nCalling BillingService.cancel_scheduled_plan_change() with mocked Shopify API...")
    
    with patch('app.services.billing_service.ShopifyBillingService.update_app_subscription_plan', 
               new_callable=AsyncMock) as mock_update:
        mock_update.return_value = mock_shopify_result
        
        try:
            result = await BillingService.cancel_scheduled_plan_change(
                store_id=TEST_STORE_ID
            )
            
            print(f"\nResult:")
            print(f"  Success: {result.get('success')}")
            print(f"  Message: {result.get('message')}")
            print(f"  Confirmation URL: {result.get('confirmation_url')}")
            print(f"  Cancelled Plan ID: {result.get('cancelled_plan_id')}")
            print(f"  Current Plan Name: {result.get('current_plan_name')}")
            
            # Verify Shopify API was called with correct parameters
            mock_update.assert_called_once()
            call_args = mock_update.call_args
            print(f"\nShopify API called with:")
            print(f"  store_id: {call_args.kwargs.get('store_id')}")
            print(f"  replacement_behavior: {call_args.kwargs.get('replacement_behavior')}")
            print(f"  new_plan_name: {call_args.kwargs.get('new_plan_name')}")
            print(f"  new_plan_slug: {call_args.kwargs.get('new_plan_slug')}")
            
            # Check state after cancel
            with engine.connect() as conn:
                result2 = conn.execute(text('''
                    SELECT s.id, p_current.name as current_plan, 
                           s.scheduled_plan_id, s.scheduled_change_date
                    FROM subscriptions s
                    JOIN plans p_current ON s.plan_id = p_current.id
                    WHERE s.store_id = '11111111-1111-1111-1111-111111111111'::uuid
                '''))
                after = result2.fetchone()
                print(f"\nAfter Cancel:")
                print(f"  Subscription ID: {after[0]}")
                print(f"  Current Plan: {after[1]}")
                print(f"  Scheduled Plan ID: {after[2]}")
                print(f"  Scheduled Change Date: {after[3]}")
            
            # Assertions
            assert result['success'] == True, "Should return success=True"
            assert result['confirmation_url'] == "https://test-store.myshopify.com/admin/charges/456/confirm", "Should have confirmation URL"
            assert call_args.kwargs.get('replacement_behavior') == 'APPLY_IMMEDIATELY', \
                "Should use APPLY_IMMEDIATELY to cancel scheduled change"
            assert call_args.kwargs.get('new_plan_name') == 'Growth', \
                "Should call with current plan (Growth) to keep it active"
            assert after[2] is None, "Scheduled plan ID should be NULL"
            assert after[3] is None, "Scheduled change date should be NULL"
            
            print("\n" + "=" * 60)
            print("✅ TEST 2 PASSED: Cancel scheduled change logic is correct")
            print("=" * 60)
            print("   - Success is True")
            print("   - Confirmation URL is returned")
            print("   - Shopify API called with APPLY_IMMEDIATELY")
            print("   - Shopify API called with current plan (Growth)")
            print("   - Scheduled plan ID is cleared")
            print("   - Scheduled change date is cleared")
            
        except Exception as e:
            print(f"\n❌ TEST 2 FAILED: {e}")
            import traceback
            traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test_cancel_scheduled())
