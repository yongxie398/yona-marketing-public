#!/usr/bin/env python3
"""
Test script to verify webhook-only resume handling.
Uses local development database directly (no mocking).
"""

import asyncio
import sys
from datetime import datetime, timezone
from uuid import UUID

from app.db import SessionLocal
from app.models.billing import Subscription, StoreBillingSummary
from app.services.subscription_sync_service import SubscriptionSyncService

# Test store ID
STORE_ID = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
SUBSCRIPTION_ID = UUID('fd8efe0a-3564-4112-9f01-da7331c91aee')


def get_current_state(session):
    """Get current state of subscription and billing summary."""
    subscription = session.query(Subscription).filter(
        Subscription.id == SUBSCRIPTION_ID
    ).first()
    
    summary = session.query(StoreBillingSummary).filter(
        StoreBillingSummary.store_id == STORE_ID,
        StoreBillingSummary.status == 'open'
    ).first()
    
    return subscription, summary


def print_state(label, subscription, summary):
    """Print current state."""
    print(f"\n=== {label} ===")
    if subscription:
        print(f"Subscription Status: {subscription.status}")
        print(f"Pause Start: {subscription.pause_start}")
        print(f"Pause End: {subscription.pause_end}")
        print(f"Period Start: {subscription.current_period_start}")
        print(f"Period End: {subscription.current_period_end}")
        print(f"Shopify Status: {subscription.shopify_status}")
    else:
        print("Subscription: NOT FOUND")
    
    if summary:
        print(f"Billing Summary ID: {summary.id}")
        print(f"Summary Status: {summary.status}")
        print(f"Free Tier Remaining: {summary.free_tier_remaining}")
        print(f"Period Start: {summary.billing_period_start}")
    else:
        print("Billing Summary: NOT FOUND")


async def test_webhook_resume():
    """Test that webhook-only resume works with minimal payload."""
    
    session = SessionLocal()
    try:
        # Step 1: Get initial state
        print("=" * 60)
        print("TEST: Webhook-Only Resume with Minimal Payload")
        print("=" * 60)
        
        subscription, summary = get_current_state(session)
        print_state("INITIAL STATE", subscription, summary)
        
        if not subscription:
            print("ERROR: Subscription not found!")
            return False
        
        # Step 2: Manually set subscription to paused state for testing
        print("\n--- Setting subscription to PAUSED state ---")
        subscription.status = 'paused'
        subscription.pause_start = datetime.now(timezone.utc)
        subscription.pause_end = datetime.now(timezone.utc)
        subscription.shopify_status = 'CANCELLED'
        session.commit()
        
        subscription, summary = get_current_state(session)
        print_state("AFTER PAUSE", subscription, summary)
        
        # Step 3: Simulate webhook with MINIMAL payload (no period dates)
        print("\n--- Calling sync_from_shopify with MINIMAL webhook payload ---")
        
        # Minimal webhook payload (like the real Shopify webhook)
        minimal_webhook_data = {
            'id': '35997057312',
            'status': 'ACTIVE',
            'name': 'Growth',
            'updated_at': datetime.now(timezone.utc).isoformat(),
            # NO current_period_start
            # NO current_period_end
            # NO line_items
        }
        
        # Call sync_from_shopify
        changes_made = await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=minimal_webhook_data,
            source='webhook',
            session=session
        )
        
        print(f"\nChanges made: {changes_made}")
        
        # Step 4: Verify results
        print("\n--- VERIFYING RESULTS ---")
        session.refresh(subscription)
        
        subscription, summary = get_current_state(session)
        print_state("AFTER SYNC", subscription, summary)
        
        # Check all expected changes
        checks = []
        
        # Check 1: Subscription status is active
        if subscription and subscription.status == 'active':
            checks.append(("✅", "Subscription status is 'active'"))
        else:
            checks.append(("❌", f"Subscription status is '{subscription.status if subscription else 'N/A'}' (expected 'active')"))
        
        # Check 2: Pause fields are cleared
        if subscription and subscription.pause_start is None and subscription.pause_end is None:
            checks.append(("✅", "Pause fields are cleared"))
        else:
            checks.append(("❌", "Pause fields not cleared"))
        
        # Check 3: Period dates were updated (even with minimal payload)
        if subscription and subscription.current_period_start:
            checks.append(("✅", f"Period start updated: {subscription.current_period_start}"))
        else:
            checks.append(("❌", "Period start not updated"))
        
        # Check 4: New billing summary exists with correct data
        new_summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == STORE_ID,
            StoreBillingSummary.status == 'open'
        ).order_by(StoreBillingSummary.created_at.desc()).first()
        
        if new_summary:
            checks.append(("✅", f"New billing summary exists (ID: {new_summary.id})"))
            
            # Check free_tier_remaining for Growth plan
            if new_summary.free_tier_remaining == 0:
                checks.append(("✅", f"free_tier_remaining is 0.00 (correct for Growth plan)"))
            else:
                checks.append(("❌", f"free_tier_remaining is {new_summary.free_tier_remaining} (expected 0.00 for Growth plan)"))
        else:
            checks.append(("❌", "No new billing summary created"))
        
        # Print results
        print("\n" + "=" * 60)
        print("TEST RESULTS:")
        print("=" * 60)
        for status, message in checks:
            print(f"{status} {message}")
        
        # Overall result
        all_passed = all(status == "✅" for status, _ in checks)
        print("\n" + "=" * 60)
        if all_passed:
            print("🎉 ALL CHECKS PASSED!")
        else:
            print("⚠️  SOME CHECKS FAILED - Fix needs more work")
        print("=" * 60)
        
        return all_passed
        
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        session.close()


if __name__ == "__main__":
    result = asyncio.run(test_webhook_resume())
    sys.exit(0 if result else 1)
