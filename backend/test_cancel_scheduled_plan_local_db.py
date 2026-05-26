#!/usr/bin/env python3
"""
Test script for cancel scheduled plan change functionality using local database.
No mocks - uses real database operations.
"""
import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import UUID

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.billing import Subscription
from app.models.store_sqlalchemy import Store
from app.services.billing_service import BillingService

# Database connection
engine = create_engine(settings.DATABASE_URL)

# Test store ID - using an active subscription from the database
TEST_STORE_ID = UUID("70830f5b-47b2-40fa-85f6-8e578755623f")


def print_subscription_state(subscription: Subscription, label: str = ""):
    """Print current subscription state."""
    print(f"\n{'='*60}")
    print(f"Subscription State {label}")
    print(f"{'='*60}")
    print(f"ID: {subscription.id}")
    print(f"Store ID: {subscription.store_id}")
    print(f"Plan ID: {subscription.plan_id}")
    print(f"Status: {subscription.status}")
    print(f"Scheduled Plan ID: {subscription.scheduled_plan_id}")
    print(f"Scheduled Change Date: {subscription.scheduled_change_date}")
    print(f"Pending Cancellation: {subscription.pending_cancellation}")
    print(f"Pending Cancellation Created At: {subscription.pending_cancellation_created_at}")
    print(f"Updated At: {subscription.updated_at}")
    print(f"{'='*60}\n")


def setup_test_data():
    """Setup test data - set scheduled plan change."""
    print("\n[STEP 1] Setting up test data...")
    
    with Session(engine) as session:
        # Get the subscription
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status == "active"
        ).first()
        
        if not subscription:
            print(f"ERROR: No active subscription found for store {TEST_STORE_ID}")
            return None
        
        print(f"Found subscription: {subscription.id}")
        
        # Save original state for cleanup
        original_state = {
            'scheduled_plan_id': subscription.scheduled_plan_id,
            'scheduled_change_date': subscription.scheduled_change_date,
            'pending_cancellation': subscription.pending_cancellation,
            'pending_cancellation_created_at': subscription.pending_cancellation_created_at
        }
        
        # Get a different plan ID for scheduled change
        # Using a starter plan ID (assuming it exists)
        result = session.execute(text("""
            SELECT id FROM plans WHERE slug = 'starter' LIMIT 1
        """))
        starter_plan_id = result.fetchone()
        
        if not starter_plan_id:
            print("ERROR: No starter plan found")
            return None
        
        starter_plan_id = starter_plan_id[0]
        print(f"Using starter plan ID: {starter_plan_id}")
        
        # Set scheduled plan change
        subscription.scheduled_plan_id = starter_plan_id
        subscription.scheduled_change_date = datetime.now(timezone.utc) + timedelta(days=15)
        subscription.pending_cancellation = False
        subscription.pending_cancellation_created_at = None
        subscription.updated_at = datetime.now(timezone.utc)
        
        session.commit()
        
        print("Test data setup complete!")
        print_subscription_state(subscription, "AFTER SETUP")
        
        return original_state


async def test_cancel_scheduled_plan_change():
    """Test cancel_scheduled_plan_change - fields should NOT be cleared."""
    print("\n[STEP 2] Testing cancel_scheduled_plan_change...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status == "active"
        ).first()
        
        if not subscription:
            print("ERROR: Subscription not found")
            return False
        
        # Store values before cancellation
        scheduled_plan_id_before = subscription.scheduled_plan_id
        scheduled_change_date_before = subscription.scheduled_change_date
        
        print(f"Before cancellation:")
        print(f"  scheduled_plan_id: {scheduled_plan_id_before}")
        print(f"  scheduled_change_date: {scheduled_change_date_before}")
    
    # Call cancel_scheduled_plan_change
    # Note: This will fail because we don't have real Shopify credentials,
    # but we can test the database state before the Shopify API call
    try:
        result = await BillingService.cancel_scheduled_plan_change(TEST_STORE_ID)
        print(f"Cancel result: {result}")
    except Exception as e:
        print(f"Expected error (no Shopify credentials): {e}")
        print("This is expected - we're testing the database state logic")
    
    # Check database state after cancellation request
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status == "active"
        ).first()
        
        print_subscription_state(subscription, "AFTER CANCELLATION REQUEST")
        
        # Verify fields are NOT cleared (they should still be set)
        if subscription.scheduled_plan_id is None:
            print("FAIL: scheduled_plan_id was cleared immediately (should be preserved)")
            return False
        else:
            print("PASS: scheduled_plan_id is still set (preserved)")
        
        if subscription.scheduled_change_date is None:
            print("FAIL: scheduled_change_date was cleared immediately (should be preserved)")
            return False
        else:
            print("PASS: scheduled_change_date is still set (preserved)")
        
        # Verify pending_cancellation flag is set
        if subscription.pending_cancellation:
            print("PASS: pending_cancellation is TRUE")
        else:
            print("FAIL: pending_cancellation should be TRUE")
            return False
        
        if subscription.pending_cancellation_created_at:
            print("PASS: pending_cancellation_created_at is set")
        else:
            print("FAIL: pending_cancellation_created_at should be set")
            return False
    
    return True


async def test_get_pending_plan_change():
    """Test get_pending_plan_change behavior."""
    print("\n[STEP 3] Testing get_pending_plan_change...")
    
    result = await BillingService.get_pending_plan_change(TEST_STORE_ID)
    
    if result:
        print(f"Pending change found: {result}")
        
        if result.get('cancellation_pending'):
            print("PASS: cancellation_pending is True")
        else:
            print("FAIL: cancellation_pending should be True")
            return False
        
        if not result.get('can_cancel'):
            print("PASS: can_cancel is False (already cancelling)")
        else:
            print("FAIL: can_cancel should be False")
            return False
        
        if 'cancellation_message' in result:
            print("PASS: cancellation_message is present")
        else:
            print("FAIL: cancellation_message should be present")
            return False
    else:
        print("FAIL: No pending change found (should have one)")
        return False
    
    return True


def simulate_callback_approval():
    """Simulate merchant approval via callback - fields should be cleared."""
    print("\n[STEP 4] Simulating callback approval...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status == "active"
        ).first()
        
        if not subscription:
            print("ERROR: Subscription not found")
            return False
        
        # Simulate what the callback does
        if subscription.pending_cancellation:
            print("Processing pending cancellation...")
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
            subscription.pending_cancellation = False
            subscription.pending_cancellation_created_at = None
            subscription.updated_at = datetime.now(timezone.utc)
            session.commit()
            print("Fields cleared after approval simulation")
        else:
            print("No pending cancellation found")
            return False
    
    # Verify state after callback
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status == "active"
        ).first()
        
        print_subscription_state(subscription, "AFTER CALLBACK APPROVAL")
        
        if subscription.scheduled_plan_id is None:
            print("PASS: scheduled_plan_id is cleared")
        else:
            print("FAIL: scheduled_plan_id should be cleared")
            return False
        
        if subscription.scheduled_change_date is None:
            print("PASS: scheduled_change_date is cleared")
        else:
            print("FAIL: scheduled_change_date should be cleared")
            return False
        
        if not subscription.pending_cancellation:
            print("PASS: pending_cancellation is FALSE")
        else:
            print("FAIL: pending_cancellation should be FALSE")
            return False
        
        if subscription.pending_cancellation_created_at is None:
            print("PASS: pending_cancellation_created_at is cleared")
        else:
            print("FAIL: pending_cancellation_created_at should be cleared")
            return False
    
    return True


async def test_get_pending_plan_change_after_callback():
    """Test get_pending_plan_change after callback - should return None."""
    print("\n[STEP 5] Testing get_pending_plan_change after callback...")
    
    result = await BillingService.get_pending_plan_change(TEST_STORE_ID)
    
    if result is None:
        print("PASS: No pending change found (correct - cancellation complete)")
        return True
    else:
        print(f"FAIL: Unexpected pending change found: {result}")
        return False


def cleanup(original_state):
    """Cleanup - restore original state."""
    print("\n[STEP 6] Cleaning up...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status == "active"
        ).first()
        
        if subscription and original_state:
            subscription.scheduled_plan_id = original_state['scheduled_plan_id']
            subscription.scheduled_change_date = original_state['scheduled_change_date']
            subscription.pending_cancellation = original_state['pending_cancellation']
            subscription.pending_cancellation_created_at = original_state['pending_cancellation_created_at']
            subscription.updated_at = datetime.now(timezone.utc)
            session.commit()
            
            print("Original state restored")
            print_subscription_state(subscription, "AFTER CLEANUP")


async def main():
    """Main test function."""
    print("="*60)
    print("Testing Cancel Scheduled Plan Change with Local DB")
    print("="*60)
    print(f"Test Store ID: {TEST_STORE_ID}")
    print(f"Database: {settings.DATABASE_URL.split('@')[-1]}")
    
    # Setup test data
    original_state = setup_test_data()
    if not original_state:
        print("Setup failed, exiting")
        return
    
    try:
        # Run tests
        all_passed = True
        
        # Test 1: Cancel scheduled plan change
        if not await test_cancel_scheduled_plan_change():
            all_passed = False
        
        # Test 2: Get pending plan change (should show cancellation pending)
        if not await test_get_pending_plan_change():
            all_passed = False
        
        # Test 3: Simulate callback approval
        if not simulate_callback_approval():
            all_passed = False
        
        # Test 4: Get pending plan change after callback (should return None)
        if not await test_get_pending_plan_change_after_callback():
            all_passed = False
        
        print("\n" + "="*60)
        if all_passed:
            print("ALL TESTS PASSED!")
        else:
            print("SOME TESTS FAILED!")
        print("="*60)
        
    finally:
        # Cleanup
        cleanup(original_state)


if __name__ == "__main__":
    asyncio.run(main())
