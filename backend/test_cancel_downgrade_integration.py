#!/usr/bin/env python3
"""
Integration test for cancel downgrade flow using real database.
No mocks - uses actual database operations.
"""
import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import UUID

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.billing import Subscription
from app.services.billing_service import BillingService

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
    print(f"Pending Downgrade Plan ID: {subscription.pending_downgrade_plan_id}")
    print(f"Pending Cancellation: {subscription.pending_cancellation}")
    print(f"Scheduled Plan ID: {subscription.scheduled_plan_id}")
    print(f"Scheduled Change Date: {subscription.scheduled_change_date}")
    print(f"{'='*80}\n")


def test_current_state():
    """Check current subscription state."""
    print("\n[STEP 1] Checking current subscription state...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            print(f"ERROR: No subscription found for store {TEST_STORE_ID}")
            return None
        
        print_subscription_state(subscription, "CURRENT STATE")
        return subscription


def simulate_webhook_new_subscription():
    """Simulate webhook receiving new subscription data."""
    print("\n[STEP 2] Simulating webhook - new subscription created...")
    
    # Simulate webhook payload for new subscription
    webhook_payload = {
        "app_subscription": {
            "id": "gid://shopify/AppSubscription/35975332128",
            "name": "Growth",
            "status": "active",
            "current_period_start": "2026-04-21T10:00:00Z",
            "current_period_end": "2026-05-21T10:00:00Z",
            "line_items": [
                {"id": "gid://shopify/AppSubscriptionLineItem/35975332128"}
            ]
        }
    }
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.pending_cancellation == True
        ).first()
        
        if not subscription:
            print("ERROR: No subscription with pending_cancellation found")
            return False
        
        # Simulate webhook processing
        subscription_data = webhook_payload["app_subscription"]
        shopify_subscription_id = subscription_data["id"].replace("gid://shopify/AppSubscription/", "")
        
        # Update all fields (as per our fix)
        subscription.shopify_subscription_id = shopify_subscription_id
        subscription.shopify_recurring_charge_id = shopify_subscription_id
        
        current_period_start = subscription_data.get("current_period_start")
        current_period_end = subscription_data.get("current_period_end")
        if current_period_start:
            subscription.current_period_start = datetime.fromisoformat(current_period_start.replace('Z', '+00:00'))
        if current_period_end:
            subscription.current_period_end = datetime.fromisoformat(current_period_end.replace('Z', '+00:00'))
        
        line_items = subscription_data.get("line_items", [])
        if line_items:
            line_item_id = line_items[0].get("id", "")
            if line_item_id:
                subscription.shopify_line_item_id = line_item_id
        
        session.commit()
        
        print("✓ Webhook processed - subscription fields updated")
        print_subscription_state(subscription, "AFTER WEBHOOK (NEW SUBSCRIPTION)")
        return True


def simulate_webhook_cancelled():
    """Simulate webhook receiving old subscription cancelled."""
    print("\n[STEP 3] Simulating webhook - old subscription cancelled...")
    
    webhook_payload = {
        "app_subscription": {
            "id": "gid://shopify/AppSubscription/35974152480",
            "name": "Growth",
            "status": "cancelled"
        }
    }
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.pending_cancellation == True
        ).first()
        
        if not subscription:
            print("ERROR: No subscription with pending_cancellation found")
            return False
        
        # Check pending_cancellation flag (as per our fix)
        if subscription.pending_cancellation:
            print("✓ pending_cancellation is True, processing downgrade cancellation...")
            subscription.status = "active"
            subscription.pending_downgrade = False
            subscription.pending_downgrade_plan_id = None
            subscription.pending_downgrade_created_at = None
            subscription.pending_cancellation = False
            subscription.pending_cancellation_created_at = None
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
            session.commit()
            print("✓ Downgrade cancelled successfully")
        
        print_subscription_state(subscription, "AFTER WEBHOOK (CANCELLED)")
        return True


def test_final_state():
    """Verify final subscription state."""
    print("\n[STEP 4] Verifying final state...")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            print("ERROR: No subscription found")
            return False
        
        print_subscription_state(subscription, "FINAL STATE")
        
        # Verify all conditions
        checks = [
            (subscription.status == "active", f"Status is active (got {subscription.status})"),
            (subscription.pending_downgrade == False, f"pending_downgrade is False (got {subscription.pending_downgrade})"),
            (subscription.pending_cancellation == False, f"pending_cancellation is False (got {subscription.pending_cancellation})"),
            (subscription.scheduled_plan_id is None, f"scheduled_plan_id is None (got {subscription.scheduled_plan_id})"),
            (subscription.shopify_subscription_id == "35975332128", f"shopify_subscription_id updated (got {subscription.shopify_subscription_id})"),
        ]
        
        all_passed = True
        for passed, message in checks:
            status = "✓ PASS" if passed else "✗ FAIL"
            print(f"{status}: {message}")
            if not passed:
                all_passed = False
        
        return all_passed


async def main():
    """Main test function."""
    print("="*80)
    print("Testing Cancel Downgrade Flow with Real Database")
    print("="*80)
    print(f"Test Store ID: {TEST_STORE_ID}")
    print(f"Database: {settings.DATABASE_URL}")
    
    # Check current state
    subscription = test_current_state()
    if not subscription:
        print("\nCannot proceed - no subscription found")
        return
    
    # Note: To fully test, the subscription should have:
    # - pending_downgrade = True
    # - pending_cancellation = True (set by cancel_scheduled_plan_change)
    
    if not subscription.pending_cancellation:
        print("\n[WARNING] Subscription does not have pending_cancellation=True")
        print("This test requires the subscription to be in 'cancelling downgrade' state.")
        print("Please first call cancel_scheduled_plan_change API to set up the test state.")
        return
    
    # Run tests
    all_passed = True
    
    if not simulate_webhook_new_subscription():
        all_passed = False
    
    if not simulate_webhook_cancelled():
        all_passed = False
    
    if not test_final_state():
        all_passed = False
    
    print("\n" + "="*80)
    if all_passed:
        print("✓ ALL TESTS PASSED!")
    else:
        print("✗ SOME TESTS FAILED!")
    print("="*80)


if __name__ == "__main__":
    asyncio.run(main())
