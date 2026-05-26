#!/usr/bin/env python3
"""
Test State-Lock Pattern compliance for cancel downgrade flow.
Uses real database - no mocks.
"""
import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import UUID

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.billing import Subscription
from app.services.subscription_sync_service import SubscriptionSyncService

# Test store - yona-prod.myshopify.com
TEST_STORE_ID = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")

engine = create_engine(settings.DATABASE_URL)


def print_subscription_state(subscription: Subscription, label: str = ""):
    """Print subscription state."""
    print(f"\n{'='*80}")
    print(f"Subscription State {label}")
    print(f"{'='*80}")
    print(f"ID: {subscription.id}")
    print(f"Store ID: {subscription.store_id}")
    print(f"Plan ID: {subscription.plan_id}")
    print(f"Status: {subscription.status}")
    print(f"Shopify Subscription ID: {subscription.shopify_subscription_id}")
    print(f"Shopify Recurring Charge ID: {subscription.shopify_recurring_charge_id}")
    print(f"Shopify Line Item ID: {subscription.shopify_line_item_id}")
    print(f"Current Period Start: {subscription.current_period_start}")
    print(f"Current Period End: {subscription.current_period_end}")
    print(f"Pending Downgrade: {subscription.pending_downgrade}")
    print(f"Pending Cancellation: {subscription.pending_cancellation}")
    print(f"Scheduled Plan ID: {subscription.scheduled_plan_id}")
    print(f"Updated At: {subscription.updated_at}")
    print(f"{'='*80}\n")


def setup_test_state():
    """Setup test state with pending_cancellation."""
    print("\n[SETUP] Setting up test state...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            print(f"ERROR: No subscription found for store {TEST_STORE_ID}")
            return None
        
        # Save original state for cleanup
        original_state = {
            'status': subscription.status,
            'pending_cancellation': subscription.pending_cancellation,
            'pending_downgrade': subscription.pending_downgrade,
            'shopify_subscription_id': subscription.shopify_subscription_id,
            'shopify_recurring_charge_id': subscription.shopify_recurring_charge_id,
            'shopify_line_item_id': subscription.shopify_line_item_id,
            'current_period_start': subscription.current_period_start,
            'current_period_end': subscription.current_period_end,
            'updated_at': subscription.updated_at,
        }
        
        # Set test state
        subscription.status = "active"
        subscription.pending_cancellation = True
        subscription.pending_downgrade = True
        subscription.updated_at = datetime.now(timezone.utc) - timedelta(minutes=5)  # Set to past for idempotency test
        session.commit()
        
        print("✓ Test state set:")
        print(f"  - status: active")
        print(f"  - pending_cancellation: True")
        print(f"  - pending_downgrade: True")
        
        return original_state


async def test_subscription_sync_service():
    """Test SubscriptionSyncService handles cancel downgrade correctly."""
    print("\n[TEST 1] Testing SubscriptionSyncService with cancelled + pending_cancellation...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            print("ERROR: No subscription found")
            return False
        
        print_subscription_state(subscription, "BEFORE SYNC")
        
        # Simulate webhook data for cancelled status with new subscription info
        shopify_data = {
            "id": "35975332128",  # New subscription ID
            "status": "cancelled",  # Old subscription cancelled
            "name": "Growth",
            "updated_at": datetime.now(timezone.utc).isoformat(),  # Newer than local
            "current_period_start": "2026-04-21T10:00:00Z",
            "current_period_end": "2026-05-21T10:00:00Z",
            "line_items": [{"id": "gid://shopify/AppSubscriptionLineItem/35975332128"}]
        }
        
        # Call SubscriptionSyncService
        sync_result = await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data,
            source="webhook"
        )
        
        session.commit()
        
        print(f"\n✓ Sync result: {sync_result}")
        print_subscription_state(subscription, "AFTER SYNC")
        
        # Verify results
        checks = [
            (subscription.status == "active", f"Status is active (got {subscription.status})"),
            (subscription.pending_cancellation == False, f"pending_cancellation is False (got {subscription.pending_cancellation})"),
            (subscription.pending_downgrade == False, f"pending_downgrade is False (got {subscription.pending_downgrade})"),
            (subscription.shopify_subscription_id == "35975332128", f"shopify_subscription_id updated (got {subscription.shopify_subscription_id})"),
            (subscription.shopify_recurring_charge_id == "35975332128", f"shopify_recurring_charge_id updated (got {subscription.shopify_recurring_charge_id})"),
            (subscription.shopify_line_item_id == "gid://shopify/AppSubscriptionLineItem/35975332128", 
             f"shopify_line_item_id updated (got {subscription.shopify_line_item_id})"),
        ]
        
        all_passed = True
        for passed, message in checks:
            status = "✓ PASS" if passed else "✗ FAIL"
            print(f"{status}: {message}")
            if not passed:
                all_passed = False
        
        return all_passed


async def test_idempotency():
    """Test that sync is idempotent (won't update if data is older)."""
    print("\n[TEST 2] Testing idempotency (should skip if Shopify data is older)...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            print("ERROR: No subscription found")
            return False
        
        # Store current updated_at
        current_updated_at = subscription.updated_at
        
        # Try to sync with older data
        old_shopify_data = {
            "id": "35975332128",
            "status": "cancelled",
            "name": "Growth",
            "updated_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),  # Older
            "current_period_start": "2026-04-21T10:00:00Z",
            "current_period_end": "2026-05-21T10:00:00Z",
        }
        
        sync_result = await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=old_shopify_data,
            source="webhook"
        )
        
        session.commit()
        
        print(f"\n✓ Sync result: {sync_result} (False means skipped as expected)")
        
        # Verify no changes were made
        if sync_result == False:
            print("✓ PASS: Sync correctly skipped due to idempotency check")
            return True
        else:
            print("✗ FAIL: Sync should have been skipped")
            return False


def cleanup(original_state):
    """Restore original subscription state."""
    print("\n[CLEANUP] Restoring original state...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).order_by(Subscription.created_at.desc()).first()
        
        if subscription and original_state:
            subscription.status = original_state['status']
            subscription.pending_cancellation = original_state['pending_cancellation']
            subscription.pending_downgrade = original_state['pending_downgrade']
            subscription.shopify_subscription_id = original_state['shopify_subscription_id']
            subscription.shopify_recurring_charge_id = original_state['shopify_recurring_charge_id']
            subscription.shopify_line_item_id = original_state['shopify_line_item_id']
            subscription.current_period_start = original_state['current_period_start']
            subscription.current_period_end = original_state['current_period_end']
            subscription.updated_at = original_state['updated_at']
            session.commit()
            
            print("✓ Original state restored")
            print_subscription_state(subscription, "AFTER CLEANUP")


async def main():
    """Main test function."""
    print("="*80)
    print("Testing State-Lock Pattern Compliance")
    print("="*80)
    print(f"Test Store ID: {TEST_STORE_ID}")
    print(f"Database: {settings.DATABASE_URL}")
    
    # Setup test state
    original_state = setup_test_state()
    if not original_state:
        print("\nCannot proceed - setup failed")
        return
    
    try:
        # Run tests
        all_passed = True
        
        # Test 1: SubscriptionSyncService handles cancel downgrade
        if not await test_subscription_sync_service():
            all_passed = False
        
        # Test 2: Idempotency check
        if not await test_idempotency():
            all_passed = False
        
        print("\n" + "="*80)
        if all_passed:
            print("✓ ALL TESTS PASSED!")
            print("✓ State-Lock Pattern is correctly implemented")
        else:
            print("✗ SOME TESTS FAILED!")
        print("="*80)
        
    finally:
        # Cleanup
        cleanup(original_state)


if __name__ == "__main__":
    asyncio.run(main())
