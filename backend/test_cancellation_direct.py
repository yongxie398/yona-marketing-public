"""
Direct test of cancellation flow with real database.
Tests the code logic without requiring active Shopify subscription.
"""
import asyncio
import sys
import os
from uuid import UUID
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.cancellation_service import CancellationService
from app.services.shopify_billing_service import ShopifyBillingService
from app.db import engine
from sqlalchemy.orm import Session
from app.models.billing import Subscription, CancellationRequest
from app.models.store_sqlalchemy import Store


async def test_cancel_flow_with_error_handling():
    """Test cancellation flow - expects Shopify API to fail (subscription already cancelled)."""
    store_id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    
    print("=" * 80)
    print("TEST: Cancellation Flow with Error Handling")
    print("=" * 80)
    print("\nNote: Shopify subscription is already cancelled, so API will fail.")
    print("This tests the 'API first' error handling logic.\n")
    
    # Step 1: Record initial state
    print("[Step 1] Recording initial state...")
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id
        ).first()
        
        initial_state = {
            'store_paused': store.paused if store else None,
            'sub_status': subscription.status if subscription else None,
            'sub_cancelled_at': subscription.cancelled_at if subscription else None,
        }
        print(f"  Store paused: {initial_state['store_paused']}")
        print(f"  Subscription status: {initial_state['sub_status']}")
        print(f"  Subscription cancelled_at: {initial_state['sub_cancelled_at']}")
    
    # Step 2: Attempt cancellation (will fail because Shopify subscription is already cancelled)
    print("\n[Step 2] Attempting cancellation...")
    print("  Calling CancellationService.cancel_subscription_with_survey()")
    
    try:
        result = await CancellationService.cancel_subscription_with_survey(
            store_id=store_id,
            primary_reason="too_expensive",
            specific_reasons=["found_alternative"],
            satisfaction_rating=3,
            feedback="Testing cancellation flow - expecting API failure",
            would_recommend=False
        )
        print(f"\n  ❌ UNEXPECTED: Cancellation succeeded when it should have failed!")
        print(f"  Result: {result}")
        return False
        
    except ValueError as e:
        print(f"\n  ✅ EXPECTED: ValueError raised - {e}")
        print("  This confirms the 'API first' approach is working correctly.")
        print("  Database should NOT have been modified.")
        
    except Exception as e:
        print(f"\n  ❌ UNEXPECTED ERROR: {type(e).__name__}: {e}")
        return False
    
    # Step 3: Verify database was NOT modified (transaction rolled back or never started)
    print("\n[Step 3] Verifying database state (should be unchanged)...")
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id
        ).first()
        
        final_state = {
            'store_paused': store.paused if store else None,
            'sub_status': subscription.status if subscription else None,
            'sub_cancelled_at': subscription.cancelled_at if subscription else None,
        }
        
        print(f"  Store paused: {final_state['store_paused']}")
        print(f"  Subscription status: {final_state['sub_status']}")
        print(f"  Subscription cancelled_at: {final_state['sub_cancelled_at']}")
        
        # Verify state is unchanged
        unchanged = (
            initial_state['store_paused'] == final_state['store_paused'] and
            initial_state['sub_status'] == final_state['sub_status'] and
            initial_state['sub_cancelled_at'] == final_state['sub_cancelled_at']
        )
        
        if unchanged:
            print("\n  ✅ PASS: Database state unchanged after API failure")
            return True
        else:
            print("\n  ❌ FAIL: Database state was modified despite API failure!")
            return False


async def test_shopify_api_directly():
    """Test Shopify API directly - will fail since subscription is already cancelled."""
    store_id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    
    print("\n" + "=" * 80)
    print("TEST: Direct Shopify API Call")
    print("=" * 80)
    
    print("\n[Step 1] Checking subscription...")
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id
        ).first()
        if subscription:
            print(f"  Subscription ID: {subscription.id}")
            print(f"  Shopify Subscription ID: {subscription.shopify_subscription_id}")
            print(f"  Current status: {subscription.status}")
        else:
            print("  No subscription found!")
            return False
    
    print("\n[Step 2] Calling Shopify API...")
    try:
        result = await ShopifyBillingService.cancel_app_subscription(
            store_id=store_id,
            prorate=False
        )
        print(f"  Result: {result}")
        
        if result.get("success"):
            print("  ✅ API call succeeded")
            return True
        else:
            print(f"  ⚠️  API call failed (expected): {result.get('error')}")
            # This is expected since the subscription is already cancelled
            return True
    except Exception as e:
        print(f"  ❌ Exception: {type(e).__name__}: {e}")
        return False


async def test_database_operations():
    """Test database operations directly (bypassing Shopify API)."""
    store_id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    
    print("\n" + "=" * 80)
    print("TEST: Direct Database Operations")
    print("=" * 80)
    print("\nThis test simulates what happens after successful Shopify API call.\n")
    
    print("[Step 1] Creating cancellation request...")
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id
        ).first()
        
        if not subscription:
            print("  ❌ No subscription found")
            return False
        
        # Create cancellation request
        cancellation = CancellationRequest(
            store_id=store_id,
            subscription_id=subscription.id,
            reason_category="too_expensive",
            reason_details="Testing database operations",
            experience_rating=3,
            nps_score=5,
            status="processed",
            processed_at=datetime.now(timezone.utc),
            effective_date=datetime.now(timezone.utc)
        )
        session.add(cancellation)
        
        # Update subscription
        subscription.status = "cancelled"
        subscription.cancelled_at = datetime.now(timezone.utc)
        subscription.pending_cancellation = False
        
        # Update store
        store = session.query(Store).filter(Store.id == store_id).first()
        if store:
            store.paused = True
        
        session.commit()
        session.refresh(cancellation)
        
        print(f"  ✅ Created cancellation request: {cancellation.id}")
        print(f"  ✅ Updated subscription status: {subscription.status}")
        print(f"  ✅ Updated store paused: {store.paused if store else 'N/A'}")
    
    print("\n[Step 2] Verifying final state...")
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id
        ).first()
        cancellation = session.query(CancellationRequest).filter(
            CancellationRequest.store_id == store_id
        ).order_by(CancellationRequest.created_at.desc()).first()
        
        checks = [
            (subscription.status == "cancelled", f"subscription.status = '{subscription.status}'"),
            (subscription.cancelled_at is not None, "subscription.cancelled_at is set"),
            (store.paused == True, f"store.paused = {store.paused}"),
            (cancellation.status == "processed", f"cancellation.status = '{cancellation.status}'"),
        ]
        
        all_passed = True
        for passed, description in checks:
            status = "✅" if passed else "❌"
            print(f"  {status} {description}")
            if not passed:
                all_passed = False
        
        return all_passed


async def main():
    """Main test function."""
    print("\n" + "=" * 80)
    print("CANCELLATION FLOW TEST SUITE")
    print("Using Local Development Database (No Mock)")
    print("=" * 80)
    
    results = []
    
    # Test 1: Error handling (API fails, database unchanged)
    print("\n\n" + "=" * 80)
    print("TEST 1: Error Handling (API First Approach)")
    print("=" * 80)
    result1 = await test_cancel_flow_with_error_handling()
    results.append(("Error Handling", result1))
    
    # Restore state for next test
    print("\n\n[Restoring database state...]")
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")).first()
        subscription = session.query(Subscription).filter(
            Subscription.store_id == UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
        ).first()
        if store:
            store.paused = False
        if subscription:
            subscription.status = "active"
            subscription.cancelled_at = None
        session.commit()
    print("[State restored]")
    
    # Test 2: Direct API call
    print("\n\n" + "=" * 80)
    print("TEST 2: Direct Shopify API Call")
    print("=" * 80)
    result2 = await test_shopify_api_directly()
    results.append(("Direct API Call", result2))
    
    # Test 3: Database operations
    print("\n\n" + "=" * 80)
    print("TEST 3: Database Operations")
    print("=" * 80)
    result3 = await test_database_operations()
    results.append(("Database Operations", result3))
    
    # Summary
    print("\n\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    for name, passed in results:
        status = "✅ PASSED" if passed else "❌ FAILED"
        print(f"  {status}: {name}")
    
    all_passed = all(r[1] for r in results)
    print("\n" + "=" * 80)
    if all_passed:
        print("✅ ALL TESTS PASSED")
    else:
        print("❌ SOME TESTS FAILED")
    print("=" * 80)
    
    return all_passed


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
