"""
Test script for cancellation flow using local development database.
This script tests the cancellation functionality without mocking.
"""
import asyncio
import sys
import os
from uuid import UUID
from datetime import datetime, timezone

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.cancellation_service import CancellationService
from app.services.shopify_billing_service import ShopifyBillingService
from app.db import engine
from sqlalchemy.orm import Session
from app.models.billing import Subscription, CancellationRequest
from app.models.store_sqlalchemy import Store


async def test_cancel_subscription_with_survey():
    """Test the cancel_subscription_with_survey method."""
    store_id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    
    print("=" * 80)
    print("TEST: cancel_subscription_with_survey()")
    print("=" * 80)
    
    # Step 1: Check initial state
    print("\n[Step 1] Checking initial state...")
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id
        ).first()
        
        print(f"  Store: {store.domain if store else 'NOT FOUND'}")
        print(f"  Store paused: {store.paused if store else 'N/A'}")
        print(f"  Subscription status: {subscription.status if subscription else 'NOT FOUND'}")
        print(f"  Subscription shopify_status: {subscription.shopify_status if subscription else 'N/A'}")
        print(f"  Subscription cancelled_at: {subscription.cancelled_at if subscription else 'N/A'}")
    
    # Step 2: Try to cancel
    print("\n[Step 2] Executing cancellation...")
    try:
        result = await CancellationService.cancel_subscription_with_survey(
            store_id=store_id,
            primary_reason="too_expensive",
            specific_reasons=["found_alternative"],
            satisfaction_rating=3,
            feedback="Testing cancellation flow with real database",
            would_recommend=False
        )
        print(f"  Result: {result}")
    except ValueError as e:
        print(f"  ValueError: {e}")
        return False
    except Exception as e:
        print(f"  Exception: {type(e).__name__}: {e}")
        return False
    
    # Step 3: Verify final state
    print("\n[Step 3] Verifying final state...")
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id
        ).first()
        cancellation = session.query(CancellationRequest).filter(
            CancellationRequest.store_id == store_id
        ).order_by(CancellationRequest.created_at.desc()).first()
        
        print(f"  Store paused: {store.paused if store else 'N/A'}")
        print(f"  Subscription status: {subscription.status if subscription else 'N/A'}")
        print(f"  Subscription cancelled_at: {subscription.cancelled_at if subscription else 'N/A'}")
        print(f"  Cancellation request status: {cancellation.status if cancellation else 'N/A'}")
        print(f"  Cancellation effective_date: {cancellation.effective_date if cancellation else 'N/A'}")
        
        # Verify expectations
        success = True
        if subscription and subscription.status != "cancelled":
            print(f"  ❌ FAIL: subscription.status should be 'cancelled', got '{subscription.status}'")
            success = False
        else:
            print(f"  ✅ PASS: subscription.status is 'cancelled'")
            
        if subscription and not subscription.cancelled_at:
            print(f"  ❌ FAIL: subscription.cancelled_at should be set")
            success = False
        else:
            print(f"  ✅ PASS: subscription.cancelled_at is set")
            
        if store and not store.paused:
            print(f"  ❌ FAIL: store.paused should be True")
            success = False
        else:
            print(f"  ✅ PASS: store.paused is True")
            
        if cancellation and cancellation.status != "processed":
            print(f"  ❌ FAIL: cancellation.status should be 'processed', got '{cancellation.status}'")
            success = False
        else:
            print(f"  ✅ PASS: cancellation.status is 'processed'")
        
        return success


async def test_shopify_api_directly():
    """Test the Shopify billing service directly."""
    store_id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    
    print("\n" + "=" * 80)
    print("TEST: ShopifyBillingService.cancel_app_subscription()")
    print("=" * 80)
    
    # Check current subscription
    print("\n[Step 1] Checking current subscription...")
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
    
    # Try to cancel via Shopify API
    print("\n[Step 2] Calling Shopify API...")
    try:
        result = await ShopifyBillingService.cancel_app_subscription(
            store_id=store_id,
            prorate=False
        )
        print(f"  Result: {result}")
        
        if result.get("success"):
            print("  ✅ Shopify API call succeeded")
            return True
        else:
            print(f"  ❌ Shopify API call failed: {result.get('error')}")
            return False
    except Exception as e:
        print(f"  ❌ Exception: {type(e).__name__}: {e}")
        return False


async def restore_subscription_for_testing():
    """Restore the subscription to active state for testing."""
    store_id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    
    print("\n" + "=" * 80)
    print("RESTORE: Resetting subscription to active state")
    print("=" * 80)
    
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id
        ).first()
        
        if store:
            store.paused = False
            print(f"  Reset store.paused = False")
            
        if subscription:
            subscription.status = "active"
            subscription.cancelled_at = None
            subscription.pending_cancellation = False
            subscription.shopify_status = "ACTIVE"
            print(f"  Reset subscription.status = 'active'")
            print(f"  Reset subscription.cancelled_at = None")
        
        session.commit()
        print("  Changes committed to database")
        
    print("\n  ⚠️  WARNING: Database state restored, but Shopify subscription is still cancelled!")
    print("  You need to manually reactivate the subscription in Shopify partner dashboard.")
    print("  Or create a new subscription via the billing flow.")


async def main():
    """Main test function."""
    print("\n" + "=" * 80)
    print("CANCELLATION FLOW TEST - Using Local Development Database")
    print("=" * 80)
    
    # Show menu
    print("\nSelect test to run:")
    print("  1. Test cancel_subscription_with_survey() - Full flow test")
    print("  2. Test ShopifyBillingService.cancel_app_subscription() - Direct API test")
    print("  3. Restore subscription state (for re-testing)")
    print("  4. Run all tests")
    print("  q. Quit")
    
    choice = input("\nEnter choice (1-4 or q): ").strip()
    
    if choice == "1":
        success = await test_cancel_subscription_with_survey()
    elif choice == "2":
        success = await test_shopify_api_directly()
    elif choice == "3":
        await restore_subscription_for_testing()
        success = True
    elif choice == "4":
        success1 = await test_cancel_subscription_with_survey()
        success2 = await test_shopify_api_directly()
        success = success1 and success2
    elif choice.lower() == "q":
        print("\nExiting...")
        return
    else:
        print("\nInvalid choice!")
        return
    
    print("\n" + "=" * 80)
    if success:
        print("✅ TEST PASSED")
    else:
        print("❌ TEST FAILED")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
