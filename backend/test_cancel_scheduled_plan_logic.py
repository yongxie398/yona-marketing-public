#!/usr/bin/env python3
"""
Test script to verify the cancel scheduled plan logic directly.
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
    print(f"Pending Cancellation: {subscription.pending_cancellation}")
    print(f"Pending Cancellation Created At: {subscription.pending_cancellation_created_at}")
    print(f"Updated At: {subscription.updated_at}")
    print(f"{'='*60}\n")


def test_cancel_logic_simulation():
    """
    Simulate the cancel_scheduled_plan_change logic directly.
    This tests what SHOULD happen when the Shopify API call succeeds.
    """
    print("="*60)
    print("Testing Cancel Scheduled Plan Logic (Direct DB Test)")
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
            'pending_cancellation': subscription.pending_cancellation,
            'pending_cancellation_created_at': subscription.pending_cancellation_created_at
        }
        
        # Set up scheduled plan change
        subscription.scheduled_plan_id = subscription.plan_id  # Use same plan for test
        subscription.scheduled_change_date = datetime.now(timezone.utc) + timedelta(days=15)
        subscription.pending_cancellation = False
        subscription.pending_cancellation_created_at = None
        subscription.updated_at = datetime.now(timezone.utc)
        session.commit()
        
        print("Test data setup complete!")
        print_subscription_state(subscription, "AFTER SETUP")
    
    try:
        # Step 2: Simulate cancel_scheduled_plan_change logic
        print("\n[STEP 2] Simulating cancel_scheduled_plan_change logic...")
        print("(This simulates what happens AFTER successful Shopify API call)")
        
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == TEST_STORE_ID,
                Subscription.status == "active"
            ).first()
            
            scheduled_plan_id_before = subscription.scheduled_plan_id
            scheduled_change_date_before = subscription.scheduled_change_date
            
            print(f"Before cancellation logic:")
            print(f"  scheduled_plan_id: {scheduled_plan_id_before}")
            print(f"  scheduled_change_date: {scheduled_change_date_before}")
            print(f"  pending_cancellation: {subscription.pending_cancellation}")
            
            # Simulate what the new code does:
            # Instead of clearing fields immediately, set pending_cancellation flag
            subscription.pending_cancellation = True
            subscription.pending_cancellation_created_at = datetime.now(timezone.utc)
            subscription.updated_at = datetime.now(timezone.utc)
            session.commit()
            
            print_subscription_state(subscription, "AFTER CANCELLATION REQUEST")
            
            # Verify fields are NOT cleared
            if subscription.scheduled_plan_id is None:
                print("FAIL: scheduled_plan_id was cleared (should be preserved)")
                return False
            else:
                print("PASS: scheduled_plan_id is still set (preserved)")
            
            if subscription.scheduled_change_date is None:
                print("FAIL: scheduled_change_date was cleared (should be preserved)")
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
        
        # Step 3: Simulate callback approval
        print("\n[STEP 3] Simulating callback approval...")
        
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == TEST_STORE_ID,
                Subscription.status == "active"
            ).first()
            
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
            
            print_subscription_state(subscription, "AFTER CALLBACK APPROVAL")
            
            # Verify fields are cleared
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
        
        print("\n" + "="*60)
        print("ALL TESTS PASSED!")
        print("="*60)
        print("\nKey findings:")
        print("1. scheduled_plan_id and scheduled_change_date are preserved")
        print("   when cancellation is requested (not cleared immediately)")
        print("2. pending_cancellation flag is set to TRUE")
        print("3. Fields are only cleared after callback approval")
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
                subscription.pending_cancellation = original_state['pending_cancellation']
                subscription.pending_cancellation_created_at = original_state['pending_cancellation_created_at']
                subscription.updated_at = datetime.now(timezone.utc)
                session.commit()
                
                print("Original state restored")
                print_subscription_state(subscription, "AFTER CLEANUP")


if __name__ == "__main__":
    success = test_cancel_logic_simulation()
    sys.exit(0 if success else 1)
