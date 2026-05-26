#!/usr/bin/env python3
"""
Downgrade Flow Test - Local Database
Tests the downgrade endpoint with real database (no mocks)
"""

import asyncio
import sys
import os
from datetime import datetime
from uuid import UUID

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# Configuration
DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"
STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"

def print_section(title):
    print(f"\n{'='*60}")
    print(f" {title}")
    print(f"{'='*60}")

def print_subscription_state(row, label=""):
    if row is None:
        print(f"{label} No subscription found!")
        return
    
    print(f"{label} Subscription ID: {row.id}")
    print(f"{label} Store ID: {row.store_id}")
    print(f"{label} Plan ID: {row.plan_id}")
    print(f"{label} Status: {row.status}")
    print(f"{label} Current Period Start: {row.current_period_start}")
    print(f"{label} Current Period End: {row.current_period_end}")
    print(f"{label} Scheduled Plan ID: {row.scheduled_plan_id}")
    print(f"{label} Scheduled Change Date: {row.scheduled_change_date}")
    print(f"{label} Updated At: {row.updated_at}")

async def test_downgrade_flow():
    """Test the downgrade flow with local database"""
    
    # Import app services (need to be imported after setting up path)
    from app.services.billing_service import BillingService
    from app.db import engine
    
    print_section("DOWNGRADE FLOW TEST - LOCAL DATABASE")
    print(f"Store ID: {STORE_ID}")
    print(f"Database: {DATABASE_URL}")
    print(f"Test Time: {datetime.now()}")
    
    # 1. Capture pre-test state
    print_section("STEP 1: PRE-TEST STATE")
    
    with engine.connect() as conn:
        result = conn.execute(text(
            "SELECT * FROM subscriptions WHERE store_id = :store_id"
        ), {"store_id": STORE_ID})
        pre_state = result.fetchone()
    
    if pre_state is None:
        print(f"ERROR: No subscription found for store {STORE_ID}")
        return False
    
    print_subscription_state(pre_state, "BEFORE:")
    
    # Store pre-test values for comparison
    pre_scheduled_plan_id = pre_state.scheduled_plan_id
    pre_scheduled_change_date = pre_state.scheduled_change_date
    pre_updated_at = pre_state.updated_at
    
    # 2. Call the downgrade service directly
    print_section("STEP 2: CALLING DOWNGRADE SERVICE")
    
    try:
        # Get the starter plan ID
        from app.models.billing import Plan
        from sqlalchemy.orm import Session
        
        with Session(engine) as session:
            starter_plan = session.query(Plan).filter(Plan.slug == "starter").first()
            if not starter_plan:
                print("ERROR: Starter plan not found in database")
                return False
            
            print(f"Starter Plan ID: {starter_plan.id}")
            print(f"Starter Plan Name: {starter_plan.name}")
            print(f"Starter Plan Price: ${starter_plan.price_monthly}")
        
        # Call the billing service directly (no HTTP request needed)
        result = await BillingService.update_subscription_plan(
            store_id=UUID(STORE_ID),
            new_plan_id=starter_plan.id
        )
        
        print(f"\nService Result:")
        print(f"  Action: {result.get('action')}")
        print(f"  Message: {result.get('message')}")
        print(f"  Is Downgrade: {result.get('is_downgrade')}")
        print(f"  Scheduled Date: {result.get('scheduled_date')}")
        print(f"  Confirmation URL: {result.get('confirmation_url')}")
        
    except Exception as e:
        print(f"ERROR calling downgrade service: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    # 3. Verify API response
    print_section("STEP 3: VERIFY API RESPONSE")
    
    # Check confirmation_url is present
    if "confirmation_url" not in result:
        print("FAIL: confirmation_url is MISSING from response!")
        return False
    
    confirmation_url = result.get("confirmation_url")
    if confirmation_url is None:
        print("FAIL: confirmation_url is NULL!")
        return False
    
    print(f"✓ confirmation_url is present: {confirmation_url[:80]}...")
    
    # Check other expected fields
    if result.get("action") != "scheduled":
        print(f"FAIL: Expected action='scheduled', got '{result.get('action')}'")
        return False
    print("✓ action is 'scheduled'")
    
    if result.get("is_downgrade") != True:
        print(f"FAIL: Expected is_downgrade=True, got '{result.get('is_downgrade')}'")
        return False
    print("✓ is_downgrade is True")
    
    # 4. Capture post-test state
    print_section("STEP 4: POST-TEST DATABASE STATE")
    
    with engine.connect() as conn:
        result2 = conn.execute(text(
            "SELECT * FROM subscriptions WHERE store_id = :store_id"
        ), {"store_id": STORE_ID})
        post_state = result2.fetchone()
    
    print_subscription_state(post_state, "AFTER:")
    
    # 5. Verify database changes
    print_section("STEP 5: VERIFY DATABASE CHANGES")
    
    # Check scheduled_plan_id is set
    if post_state.scheduled_plan_id is None:
        print("FAIL: scheduled_plan_id is NULL in database!")
        return False
    print(f"✓ scheduled_plan_id is set: {post_state.scheduled_plan_id}")
    
    # Check scheduled_change_date is set
    if post_state.scheduled_change_date is None:
        print("FAIL: scheduled_change_date is NULL in database!")
        return False
    print(f"✓ scheduled_change_date is set: {post_state.scheduled_change_date}")
    
    # Check plan_id is unchanged
    if post_state.plan_id != pre_state.plan_id:
        print(f"FAIL: plan_id changed from {pre_state.plan_id} to {post_state.plan_id}")
        return False
    print(f"✓ plan_id is unchanged: {post_state.plan_id}")
    
    # Check updated_at was updated
    if post_state.updated_at <= pre_updated_at:
        print(f"FAIL: updated_at was not updated")
        return False
    print(f"✓ updated_at was updated: {pre_updated_at} -> {post_state.updated_at}")
    
    # 6. Summary
    print_section("TEST RESULT: PASSED ✓")
    print("\nAll checks passed:")
    print("  ✓ confirmation_url is present in API response")
    print("  ✓ scheduled_plan_id is set in database")
    print("  ✓ scheduled_change_date is set in database")
    print("  ✓ plan_id remains unchanged (current plan)")
    print("  ✓ updated_at was updated")
    
    print("\n" + "="*60)
    print("The downgrade fix is working correctly!")
    print("Merchant can now use the confirmation_url to approve")
    print("the scheduled downgrade in Shopify.")
    print("="*60)
    
    return True

if __name__ == "__main__":
    success = asyncio.run(test_downgrade_flow())
    sys.exit(0 if success else 1)
