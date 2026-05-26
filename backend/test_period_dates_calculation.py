"""
Test script to verify current_period_start is calculated from current_period_end
when Shopify doesn't provide it.

This tests the fix for the issue where Shopify's AppSubscription API only returns
currentPeriodEnd, not currentPeriodStart.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock
import asyncio


async def test_calculate_start_from_end():
    """Test that current_period_start is calculated from current_period_end"""
    from app.services.subscription_sync_service import SubscriptionSyncService
    
    # Create a mock subscription with active status
    subscription = MagicMock()
    subscription.id = "test-sub-123"
    subscription.status = "active"
    subscription.shopify_subscription_id = "old_sub_id"
    subscription.updated_at = datetime.now(timezone.utc) - timedelta(hours=1)
    subscription.current_period_start = datetime(2026, 4, 12, 1, 18, 21, tzinfo=timezone.utc)
    subscription.current_period_end = datetime(2026, 5, 12, 1, 18, 21, tzinfo=timezone.utc)
    
    # Simulate Shopify data WITHOUT current_period_start (like the real API)
    shopify_data = {
        "id": "new_sub_id_456",
        "status": "active",
        "updated_at": (datetime.now(timezone.utc)).isoformat(),
        # Note: NO current_period_start - Shopify doesn't provide this
        "current_period_end": "2026-05-15T00:00:00Z"  # Only end date
    }
    
    print("=" * 60)
    print("TEST: Calculate current_period_start from current_period_end")
    print("=" * 60)
    print(f"\nBEFORE sync:")
    print(f"  Status: {subscription.status}")
    print(f"  current_period_start: {subscription.current_period_start}")
    print(f"  current_period_end: {subscription.current_period_end}")
    print(f"\nShopify data (no current_period_start):")
    print(f"  current_period_end: {shopify_data['current_period_end']}")
    
    # Call the sync service
    result = await SubscriptionSyncService.sync_from_shopify(
        subscription=subscription,
        shopify_data=shopify_data,
        source="test"
    )
    
    print(f"\nAFTER sync:")
    print(f"  current_period_start: {subscription.current_period_start}")
    print(f"  current_period_end: {subscription.current_period_end}")
    print(f"\nSync result: {result}")
    
    # Verify the results
    success = True
    
    # Check that current_period_end was updated
    expected_end = datetime(2026, 5, 15, 0, 0, 0, tzinfo=timezone.utc)
    if subscription.current_period_end != expected_end:
        print(f"\n❌ FAIL: current_period_end not updated correctly")
        print(f"   Expected: {expected_end}")
        print(f"   Got: {subscription.current_period_end}")
        success = False
    else:
        print(f"\n✅ PASS: current_period_end updated correctly")
    
    # Check that current_period_start was CALCULATED (end - 30 days)
    expected_start = datetime(2026, 4, 15, 0, 0, 0, tzinfo=timezone.utc)
    if subscription.current_period_start != expected_start:
        print(f"❌ FAIL: current_period_start not calculated correctly")
        print(f"   Expected: {expected_start} (end - 30 days)")
        print(f"   Got: {subscription.current_period_start}")
        success = False
    else:
        print(f"✅ PASS: current_period_start calculated correctly (end - 30 days)")
    
    # Check that sync returned True (changes were made)
    if not result:
        print(f"❌ FAIL: sync_from_shopify returned False, expected True")
        success = False
    else:
        print(f"✅ PASS: sync_from_shopify returned True")
    
    print("\n" + "=" * 60)
    if success:
        print("TEST PASSED: Period dates correctly calculated!")
    else:
        print("TEST FAILED: Some checks did not pass")
    print("=" * 60)
    
    return success


async def test_activate_app_subscription_returns_start():
    """Test that activate_app_subscription now returns current_period_start"""
    from app.services.shopify_billing_service import ShopifyBillingService
    
    print("\n" + "=" * 60)
    print("TEST: Verify activate_app_subscription returns current_period_start")
    print("=" * 60)
    
    # We can't actually call Shopify API in test, but we can verify the method exists
    # and has the right signature by checking the source
    import inspect
    
    # Get the source code of activate_app_subscription
    source = inspect.getsource(ShopifyBillingService.activate_app_subscription)
    
    # Check that current_period_start is in the return statement
    if '"current_period_start"' in source:
        print("\n✅ PASS: activate_app_subscription includes current_period_start in return")
        return True
    else:
        print("\n❌ FAIL: activate_app_subscription does not include current_period_start in return")
        return False


async def main():
    """Run all tests"""
    print("\n" + "=" * 60)
    print("PERIOD DATES CALCULATION TESTS")
    print("=" * 60)
    
    results = []
    
    try:
        results.append(await test_calculate_start_from_end())
    except Exception as e:
        print(f"\n❌ Test 1 failed with exception: {e}")
        import traceback
        traceback.print_exc()
        results.append(False)
    
    try:
        results.append(await test_activate_app_subscription_returns_start())
    except Exception as e:
        print(f"\n❌ Test 2 failed with exception: {e}")
        import traceback
        traceback.print_exc()
        results.append(False)
    
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    print(f"Tests passed: {sum(results)}/{len(results)}")
    
    if all(results):
        print("\n✅ ALL TESTS PASSED!")
        return 0
    else:
        print("\n❌ SOME TESTS FAILED")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
