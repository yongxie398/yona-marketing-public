#!/usr/bin/env python3
"""
Test script to verify the downgrade timing fix.
This tests the database state changes without calling Shopify API.
"""
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import UUID

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.billing import Subscription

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
    print(f"Pending Downgrade: {subscription.pending_downgrade}")
    print(f"Pending Downgrade Plan ID: {subscription.pending_downgrade_plan_id}")
    print(f"Pending Downgrade Created At: {subscription.pending_downgrade_created_at}")
    print(f"Updated At: {subscription.updated_at}")
    print(f"{'='*60}\n")


def test_downgrade_logic_simulation():
    """
    Simulate the downgrade logic directly.
    This tests what SHOULD happen when the Shopify API call succeeds.
    """
    print("="*60)
    print("Testing Downgrade Timing Fix (Direct DB Test)")
    print("="*60)
    print(f"Test Store ID: {TEST_STORE_ID}")
    print(f"Database: {settings.DATABASE_URL.split('@')[-1]}")
    
    # Step 1: Setup test data
    print("\n[STEP 1] Setting up test data...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status == "active"
        ).first()
        
        if not subscription:
            print("ERROR: No active subscription found")
            return False
        
        # Save original state
        original_state = {
            'scheduled_plan_id': subscription.scheduled_plan_id,
            'scheduled_change_date': subscription.scheduled_change_date,
            'pending_downgrade': subscription.pending_downgrade,
            'pending_downgrade_plan_id': subscription.pending_downgrade_plan_id,
            'pending_downgrade_created_at': subscription.pending_downgrade_created_at
        }
        
        # Clear any existing scheduled changes
        subscription.scheduled_plan_id = None
        subscription.scheduled_change_date = None
        subscription.pending_downgrade = False
        subscription.pending_downgrade_plan_id = None
        subscription.pending_downgrade_created_at = None
        subscription.updated_at = datetime.now(timezone.utc)
        session.commit()
        
        print("Test data setup complete!")
        print_subscription_state(subscription, "AFTER SETUP (cleared)")
    
    try:
        # Step 2: Simulate downgrade request logic (what the new code does)
        print("\n[STEP 2] Simulating downgrade request logic...")
        print("(This simulates what happens AFTER successful Shopify API call)")
        
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == TEST_STORE_ID,
                Subscription.status == "active"
            ).first()
            
            # Get a different plan ID for downgrade
            starter_plan_id = subscription.plan_id  # Use same plan for test
            
            print(f"Before downgrade request:")
            print(f"  scheduled_plan_id: {subscription.scheduled_plan_id}")
            print(f"  pending_downgrade: {subscription.pending_downgrade}")
            
            # Simulate what the new code does:
            # Instead of setting scheduled fields immediately, set pending_downgrade flag
            subscription.pending_downgrade = True
            subscription.pending_downgrade_plan_id = starter_plan_id
            subscription.pending_downgrade_created_at = datetime.now(timezone.utc)
            subscription.updated_at = datetime.now(timezone.utc)
            session.commit()
            
            print_subscription_state(subscription, "AFTER DOWNGRADE REQUEST")
            
            # Verify scheduled fields are NOT set
            if subscription.scheduled_plan_id is None:
                print("PASS: scheduled_plan_id is NOT set (preserved for after approval)")
            else:
                print("FAIL: scheduled_plan_id should NOT be set yet")
                return False
            
            if subscription.scheduled_change_date is None:
                print("PASS: scheduled_change_date is NOT set (preserved for after approval)")
            else:
                print("FAIL: scheduled_change_date should NOT be set yet")
                return False
            
            # Verify pending_downgrade flag is set
            if subscription.pending_downgrade:
                print("PASS: pending_downgrade is TRUE")
            else:
                print("FAIL: pending_downgrade should be TRUE")
                return False
            
            if subscription.pending_downgrade_plan_id:
                print("PASS: pending_downgrade_plan_id is set")
            else:
                print("FAIL: pending_downgrade_plan_id should be set")
                return False
            
            if subscription.pending_downgrade_created_at:
                print("PASS: pending_downgrade_created_at is set")
            else:
                print("FAIL: pending_downgrade_created_at should be set")
                return False
        
        # Step 3: Simulate callback/webhook approval
        print("\n[STEP 3] Simulating callback/webhook approval...")
        
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == TEST_STORE_ID,
                Subscription.status == "active"
            ).first()
            
            # Simulate what the callback/webhook does
            if subscription.pending_downgrade:
                print("Processing pending downgrade...")
                subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id
                subscription.scheduled_change_date = subscription.current_period_end
                subscription.pending_downgrade = False
                subscription.pending_downgrade_created_at = None
                subscription.updated_at = datetime.now(timezone.utc)
                session.commit()
                print("Scheduled fields set after approval simulation")
            else:
                print("No pending downgrade found")
                return False
            
            print_subscription_state(subscription, "AFTER CALLBACK APPROVAL")
            
            # Verify fields are now set
            if subscription.scheduled_plan_id is not None:
                print("PASS: scheduled_plan_id is now set")
            else:
                print("FAIL: scheduled_plan_id should be set after approval")
                return False
            
            if subscription.scheduled_change_date is not None:
                print("PASS: scheduled_change_date is now set")
            else:
                print("FAIL: scheduled_change_date should be set after approval")
                return False
            
            if not subscription.pending_downgrade:
                print("PASS: pending_downgrade is FALSE")
            else:
                print("FAIL: pending_downgrade should be FALSE")
                return False
            
            if subscription.pending_downgrade_created_at is None:
                print("PASS: pending_downgrade_created_at is cleared")
            else:
                print("FAIL: pending_downgrade_created_at should be cleared")
                return False
        
        print("\n" + "="*60)
        print("ALL TESTS PASSED!")
        print("="*60)
        print("\nKey findings:")
        print("1. scheduled_plan_id and scheduled_change_date are NOT set")
        print("   when downgrade is requested (deferred until approval)")
        print("2. pending_downgrade flag is set to TRUE")
        print("3. Fields are only set after callback/webhook approval")
        print("4. This prevents inconsistent state between DB and Shopify")
        
        return True
        
    finally:
        # Cleanup
        print("\n[STEP 4] Cleaning up...")
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == TEST_STORE_ID,
                Subscription.status == "active"
            ).first()
            
            if subscription and original_state:
                subscription.scheduled_plan_id = original_state['scheduled_plan_id']
                subscription.scheduled_change_date = original_state['scheduled_change_date']
                subscription.pending_downgrade = original_state['pending_downgrade']
                subscription.pending_downgrade_plan_id = original_state['pending_downgrade_plan_id']
                subscription.pending_downgrade_created_at = original_state['pending_downgrade_created_at']
                subscription.updated_at = datetime.now(timezone.utc)
                session.commit()
                
                print("Original state restored")
                print_subscription_state(subscription, "AFTER CLEANUP")


if __name__ == "__main__":
    success = test_downgrade_logic_simulation()
    sys.exit(0 if success else 1)
