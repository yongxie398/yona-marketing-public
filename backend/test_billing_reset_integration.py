#!/usr/bin/env python3
"""
Billing Reset Integration Test - Real Development Database

Tests the billing reset fixes using the real PostgreSQL database (no mocks).
This validates that plan changes correctly update store_billing_summaries
and store_billing_quotas.

Prerequisites:
- Local PostgreSQL running with intelligent_sales_marketing database
- Backend virtual environment activated

Run with: python test_billing_reset_integration.py
"""

import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import UUID

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.orm import Session
from sqlalchemy import select, text
from app.db import engine
from app.models.billing import Subscription, Plan, StoreBillingSummary
from app.models.store_billing_quota import StoreBillingQuota
from app.services.billing_cycle_manager import BillingCycleManager
from app.services.subscription_sync_service import SubscriptionSyncService


class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    RESET = '\033[0m'


def print_success(message):
    print(f"{Colors.GREEN}✅ {message}{Colors.RESET}")


def print_error(message):
    print(f"{Colors.RED}❌ {message}{Colors.RESET}")


def print_info(message):
    print(f"{Colors.BLUE}ℹ️  {message}{Colors.RESET}")


def print_warning(message):
    print(f"{Colors.YELLOW}⚠️  {message}{Colors.RESET}")


def print_section(title):
    print(f"\n{'='*70}")
    print(f" {title}")
    print(f"{'='*70}")


class TestBillingResetIntegration:
    """Integration tests for billing reset on plan changes."""

    # Test store with active Growth subscription
    TEST_STORE_ID = UUID('f4eb11e0-daf3-4428-bffe-59e2762daddf')
    TEST_SUBSCRIPTION_ID = UUID('0158fb47-c1b0-474b-82fa-f1e8b1041c32')

    # Plan IDs
    STARTER_PLAN_ID = UUID('4961ace7-8048-49ee-96ef-5255e721e69c')
    GROWTH_PLAN_ID = UUID('cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b')

    def __init__(self):
        self.original_states = {}
        self.test_results = []

    def capture_original_state(self, session):
        """Capture original database state for rollback."""
        sub = session.get(Subscription, self.TEST_SUBSCRIPTION_ID)
        summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == self.TEST_STORE_ID,
            StoreBillingSummary.status == 'open'
        ).first()
        quota = session.query(StoreBillingQuota).filter(
            StoreBillingQuota.store_id == self.TEST_STORE_ID
        ).first()

        self.original_states = {
            'subscription': {
                'plan_id': sub.plan_id,
                'status': sub.status,
                'scheduled_plan_id': sub.scheduled_plan_id,
                'scheduled_change_date': sub.current_period_end,
                'current_period_start': sub.current_period_start,
                'current_period_end': sub.current_period_end,
                'pending_downgrade': sub.pending_downgrade,
                'pending_downgrade_plan_id': sub.pending_downgrade_plan_id,
            },
            'summary': {
                'id': summary.id if summary else None,
                'free_tier_remaining': summary.free_tier_remaining if summary else None,
                'status': summary.status if summary else None,
                'billing_period_start': summary.billing_period_start if summary else None,
                'billing_period_end': summary.billing_period_end if summary else None,
            },
            'quota': {
                'current_monthly_spent': quota.current_monthly_spent if quota else 0.0,
                'current_monthly_recovered': quota.current_monthly_recovered if quota else 0.0,
            }
        }
        print_info("Original state captured for rollback")

    def restore_original_state(self, session):
        """Restore original database state after tests."""
        print_info("Restoring original state...")

        # Restore subscription
        sub = session.get(Subscription, self.TEST_SUBSCRIPTION_ID)
        if sub:
            orig = self.original_states['subscription']
            sub.plan_id = orig['plan_id']
            sub.status = orig['status']
            sub.scheduled_plan_id = orig['scheduled_plan_id']
            sub.current_period_start = orig['current_period_start']
            sub.current_period_end = orig['scheduled_change_date']
            sub.pending_downgrade = orig['pending_downgrade']
            sub.pending_downgrade_plan_id = orig['pending_downgrade_plan_id']

        # Restore summary
        orig_summary = self.original_states['summary']
        if orig_summary['id']:
            summary = session.get(StoreBillingSummary, orig_summary['id'])
            if summary:
                summary.free_tier_remaining = orig_summary['free_tier_remaining']
                summary.status = orig_summary['status']
                summary.billing_period_start = orig_summary['billing_period_start']
                summary.billing_period_end = orig_summary['billing_period_end']

        # Delete any test-created summaries (not the original)
        test_summaries = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == self.TEST_STORE_ID,
            StoreBillingSummary.status == 'open',
            StoreBillingSummary.id != orig_summary['id']
        ).all()
        for ts in test_summaries:
            session.delete(ts)
            print_info(f"Deleted test summary: {ts.id}")

        # Restore quota
        orig_quota = self.original_states['quota']
        quota = session.query(StoreBillingQuota).filter(
            StoreBillingQuota.store_id == self.TEST_STORE_ID
        ).first()
        if quota:
            quota.current_monthly_spent = orig_quota['current_monthly_spent']
            quota.current_monthly_recovered = orig_quota['current_monthly_recovered']

        session.commit()
        print_success("Original state restored")

    def setup_test_data(self):
        """Verify test store exists and capture initial state."""
        print_section("TEST SETUP")

        with Session(engine) as session:
            sub = session.get(Subscription, self.TEST_SUBSCRIPTION_ID)
            if not sub:
                print_error(f"Test subscription {self.TEST_SUBSCRIPTION_ID} not found")
                return False

            if sub.store_id != self.TEST_STORE_ID:
                print_error(f"Subscription store_id mismatch: {sub.store_id} != {self.TEST_STORE_ID}")
                return False

            print_info(f"Test store: {self.TEST_STORE_ID}")
            print_info(f"Test subscription: {self.TEST_SUBSCRIPTION_ID}")
            print_info(f"Current plan: {sub.plan_id}")
            print_info(f"Status: {sub.status}")
            print_info(f"Period: {sub.current_period_start} to {sub.current_period_end}")

            # Ensure subscription is active for tests
            if sub.status != 'active':
                print_warning(f"Subscription status is '{sub.status}', setting to 'active' for tests")
                sub.status = 'active'
                session.commit()

            self.capture_original_state(session)
            return True

    # ==========================================================================
    # TEST 1: Downgrade with Existing Summary (Same Period)
    # ==========================================================================
    def test_1_downgrade_with_billing_reset(self):
        """Test downgrade creates new billing summary with correct free tier."""
        print_section("TEST 1: Downgrade with Billing Reset (Growth → Starter)")

        with Session(engine) as session:
            # Setup: Ensure subscription is on Growth plan
            sub = session.get(Subscription, self.TEST_SUBSCRIPTION_ID)
            sub.plan_id = self.GROWTH_PLAN_ID
            sub.status = 'active'
            sub.scheduled_plan_id = None
            sub.scheduled_change_date = None
            sub.pending_downgrade = False
            sub.pending_downgrade_plan_id = None

            # Set a new period (simulating Shopify creating new subscription)
            now = datetime.now(timezone.utc)
            sub.current_period_start = now
            sub.current_period_end = now + timedelta(days=30)
            session.commit()

            # Archive any existing open summary to simulate fresh downgrade scenario
            old_summaries = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.TEST_STORE_ID,
                StoreBillingSummary.status == 'open'
            ).all()
            for s in old_summaries:
                s.status = 'closed'
            session.commit()

            print_info(f"Before: plan={sub.plan_id}, old_summaries_archived={len(old_summaries)}")

            # Action: Call _apply_plan_change_core with new period
            shopify_data = {
                "id": "35997122848",
                "name": "Yona Marketing - Starter",
                "status": "ACTIVE",
                "current_period_start": sub.current_period_start.isoformat(),
                "current_period_end": sub.current_period_end.isoformat(),
                "created_at": sub.current_period_start.isoformat()
            }

            result = asyncio.run(SubscriptionSyncService._apply_plan_change_core(
                subscription=sub,
                new_plan_id=self.STARTER_PLAN_ID,
                new_shopify_data=shopify_data,
                is_downgrade=True,
                session=session
            ))
            session.commit()

            # Verify
            session.refresh(sub)

            # Find the new summary
            new_summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.TEST_STORE_ID,
                StoreBillingSummary.status == 'open'
            ).first()

            print_info(f"After: plan={sub.plan_id}, new_summary={new_summary.id if new_summary else None}")

            checks = []

            # Check 1: Plan changed to Starter
            if sub.plan_id == self.STARTER_PLAN_ID:
                checks.append(("Plan changed to Starter", True))
            else:
                checks.append(("Plan changed to Starter", False))

            # Check 2: New summary created
            if new_summary:
                checks.append(("New billing summary created", True))
            else:
                checks.append(("New billing summary created", False))

            # Check 3: Free tier is 200.00 (Starter plan)
            if new_summary and float(new_summary.free_tier_remaining) == 200.00:
                checks.append(("Free tier = 200.00 (Starter)", True))
            else:
                checks.append(("Free tier = 200.00 (Starter)", False))

            # Check 4: Period aligns with subscription
            if (new_summary and
                new_summary.billing_period_start == sub.current_period_start and
                new_summary.billing_period_end == sub.current_period_end):
                checks.append(("Period aligns with subscription", True))
            else:
                checks.append(("Period aligns with subscription", False))

            all_passed = all(passed for _, passed in checks)

            for check_name, passed in checks:
                status = print_success if passed else print_error
                status(check_name)

            return all_passed

    # ==========================================================================
    # TEST 2: Downgrade with New Period (No Existing Summary)
    # ==========================================================================
    def test_2_downgrade_new_period(self):
        """Test downgrade when new period has no existing summary."""
        print_section("TEST 2: Downgrade with New Period (No Existing Summary)")

        with Session(engine) as session:
            # Setup: Ensure subscription is on Growth plan
            sub = session.get(Subscription, self.TEST_SUBSCRIPTION_ID)
            sub.plan_id = self.GROWTH_PLAN_ID
            sub.status = 'active'
            sub.scheduled_plan_id = None
            sub.scheduled_change_date = None
            session.commit()

            # Archive existing summary to simulate "no existing summary for new period"
            old_summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.TEST_STORE_ID,
                StoreBillingSummary.status == 'open'
            ).first()
            old_summary_id = old_summary.id if old_summary else None
            if old_summary:
                old_summary.status = 'closed'
                session.commit()

            # Set a new period
            new_start = datetime.now(timezone.utc)
            new_end = new_start + timedelta(days=30)
            sub.current_period_start = new_start
            sub.current_period_end = new_end
            session.commit()

            print_info(f"Before: plan={sub.plan_id}, old_summary_archived={old_summary_id is not None}")

            # Action: Call _apply_plan_change_core with new period
            shopify_data = {
                "id": "35997122848",
                "name": "Yona Marketing - Starter",
                "status": "ACTIVE",
                "current_period_start": new_start.isoformat(),
                "current_period_end": new_end.isoformat(),
                "created_at": new_start.isoformat()
            }

            result = asyncio.run(SubscriptionSyncService._apply_plan_change_core(
                subscription=sub,
                new_plan_id=self.STARTER_PLAN_ID,
                new_shopify_data=shopify_data,
                is_downgrade=True,
                session=session
            ))
            session.commit()

            # Verify
            session.refresh(sub)

            # Find new summary
            new_summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.TEST_STORE_ID,
                StoreBillingSummary.status == 'open'
            ).first()

            print_info(f"After: plan={sub.plan_id}, new_summary={new_summary.id if new_summary else None}")

            checks = []

            # Check 1: Plan changed to Starter
            if sub.plan_id == self.STARTER_PLAN_ID:
                checks.append(("Plan changed to Starter", True))
            else:
                checks.append(("Plan changed to Starter", False))

            # Check 2: New summary created
            if new_summary and new_summary.id != old_summary_id:
                checks.append(("New summary created", True))
            else:
                checks.append(("New summary created", False))

            # Check 3: New summary has correct free tier
            if new_summary and float(new_summary.free_tier_remaining) == 200.00:
                checks.append(("New summary free tier = 200.00", True))
            else:
                checks.append(("New summary free tier = 200.00", False))

            # Check 4: New summary period aligns with subscription
            if (new_summary and
                new_summary.billing_period_start == sub.current_period_start and
                new_summary.billing_period_end == sub.current_period_end):
                checks.append(("Period aligns with subscription", True))
            else:
                checks.append(("Period aligns with subscription", False))

            all_passed = all(passed for _, passed in checks)

            for check_name, passed in checks:
                status = print_success if passed else print_error
                status(check_name)

            return all_passed

    # ==========================================================================
    # TEST 3: Upgrade
    # ==========================================================================
    def test_3_upgrade(self):
        """Test upgrade from Starter to Growth."""
        print_section("TEST 3: Upgrade (Starter → Growth)")

        with Session(engine) as session:
            # Setup: Set subscription to Starter
            sub = session.get(Subscription, self.TEST_SUBSCRIPTION_ID)
            sub.plan_id = self.STARTER_PLAN_ID
            sub.status = 'active'
            sub.scheduled_plan_id = None
            sub.scheduled_change_date = None
            session.commit()

            # Ensure summary has Starter free tier
            summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.TEST_STORE_ID,
                StoreBillingSummary.status == 'open'
            ).first()
            if summary:
                summary.free_tier_remaining = 200.00
                session.commit()

            print_info(f"Before: plan={sub.plan_id}, free_tier={summary.free_tier_remaining if summary else 'N/A'}")

            # Action: Call _apply_plan_change_core for upgrade
            shopify_data = {
                "id": "35997057312",
                "name": "Yona Marketing - Growth",
                "status": "ACTIVE",
                "current_period_start": sub.current_period_start.isoformat(),
                "current_period_end": sub.current_period_end.isoformat(),
                "created_at": sub.current_period_start.isoformat()
            }

            result = asyncio.run(SubscriptionSyncService._apply_plan_change_core(
                subscription=sub,
                new_plan_id=self.GROWTH_PLAN_ID,
                new_shopify_data=shopify_data,
                is_downgrade=False,
                session=session
            ))
            session.commit()

            # Verify
            session.refresh(sub)
            if summary:
                session.refresh(summary)

            print_info(f"After: plan={sub.plan_id}, free_tier={summary.free_tier_remaining if summary else 'N/A'}")

            checks = []

            # Check 1: Plan changed to Growth
            if sub.plan_id == self.GROWTH_PLAN_ID:
                checks.append(("Plan changed to Growth", True))
            else:
                checks.append(("Plan changed to Growth", False))

            # Check 2: Free tier updated to 0.00
            current_summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.TEST_STORE_ID,
                StoreBillingSummary.status == 'open'
            ).first()
            if current_summary and float(current_summary.free_tier_remaining) == 0.00:
                checks.append(("Free tier updated to 0.00", True))
            else:
                checks.append(("Free tier updated to 0.00", False))

            all_passed = all(passed for _, passed in checks)

            for check_name, passed in checks:
                status = print_success if passed else print_error
                status(check_name)

            return all_passed

    # ==========================================================================
    # TEST 4: Next Cycle Downgrade (No Billing Reset)
    # ==========================================================================
    def test_4_next_cycle_downgrade(self):
        """Test next_cycle downgrade does NOT reset billing immediately."""
        print_section("TEST 4: Next Cycle Downgrade (No Immediate Billing Reset)")

        with Session(engine) as session:
            # Setup: Ensure subscription is on Growth with future period end
            sub = session.get(Subscription, self.TEST_SUBSCRIPTION_ID)
            sub.plan_id = self.GROWTH_PLAN_ID
            sub.status = 'active'
            sub.scheduled_plan_id = None
            sub.scheduled_change_date = None
            sub.pending_downgrade = True
            sub.pending_downgrade_plan_id = self.STARTER_PLAN_ID

            # Set period end in the future
            now = datetime.now(timezone.utc)
            sub.current_period_start = now - timedelta(days=5)
            sub.current_period_end = now + timedelta(days=25)
            session.commit()

            # Ensure summary has Growth free tier (0.00)
            summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.TEST_STORE_ID,
                StoreBillingSummary.status == 'open'
            ).first()
            if summary:
                summary.free_tier_remaining = 0.00
                session.commit()

            original_free_tier = summary.free_tier_remaining if summary else 0.00

            print_info(f"Before: plan={sub.plan_id}, free_tier={original_free_tier}")
            print_info(f"Period end: {sub.current_period_end}")

            # Action: Call _apply_plan_change_core with next_cycle timing
            # new_period_start ≈ old_period_end (within 1 hour)
            new_start = sub.current_period_end  # Exactly at period end = next_cycle
            new_end = new_start + timedelta(days=30)

            shopify_data = {
                "id": "35997122848",
                "name": "Yona Marketing - Starter",
                "status": "ACTIVE",
                "current_period_start": new_start.isoformat(),
                "current_period_end": new_end.isoformat(),
                "created_at": new_start.isoformat()
            }

            result = asyncio.run(SubscriptionSyncService._apply_plan_change_core(
                subscription=sub,
                new_plan_id=self.STARTER_PLAN_ID,
                new_shopify_data=shopify_data,
                is_downgrade=True,
                session=session
            ))
            session.commit()

            # Verify
            session.refresh(sub)
            if summary:
                session.refresh(summary)

            print_info(f"After: plan={sub.plan_id}, scheduled_plan={sub.scheduled_plan_id}")
            print_info(f"Free tier: {summary.free_tier_remaining if summary else 'N/A'}")

            checks = []

            # Check 1: Plan ID stays as Growth
            if sub.plan_id == self.GROWTH_PLAN_ID:
                checks.append(("Plan stays as Growth", True))
            else:
                checks.append(("Plan stays as Growth", False))

            # Check 2: Scheduled plan set to Starter
            if sub.scheduled_plan_id == self.STARTER_PLAN_ID:
                checks.append(("Scheduled plan set to Starter", True))
            else:
                checks.append(("Scheduled plan set to Starter", False))

            # Check 3: Free tier NOT changed (still 0.00 for Growth)
            current_summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.TEST_STORE_ID,
                StoreBillingSummary.status == 'open'
            ).first()
            if current_summary and float(current_summary.free_tier_remaining) == 0.00:
                checks.append(("Free tier unchanged (0.00 for Growth)", True))
            else:
                checks.append(("Free tier unchanged (0.00 for Growth)", False))

            all_passed = all(passed for _, passed in checks)

            for check_name, passed in checks:
                status = print_success if passed else print_error
                status(check_name)

            return all_passed

    # ==========================================================================
    # TEST 5: Resubscribe Callback Billing Reset
    # ==========================================================================
    def test_5_resubscribe_callback(self):
        """Test resubscribe callback resets billing."""
        print_section("TEST 5: Resubscribe Callback Billing Reset")

        with Session(engine) as session:
            # Setup: Simulate cancelled subscription state
            sub = session.get(Subscription, self.TEST_SUBSCRIPTION_ID)
            sub.plan_id = self.STARTER_PLAN_ID
            sub.status = 'active'  # After resubscribe, status becomes active
            sub.cancelled_at = None

            now = datetime.now(timezone.utc)
            sub.current_period_start = now
            sub.current_period_end = now + timedelta(days=30)
            session.commit()

            # Archive any existing open summary
            old_summaries = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.TEST_STORE_ID,
                StoreBillingSummary.status == 'open'
            ).all()
            for s in old_summaries:
                s.status = 'closed'
            session.commit()

            print_info(f"Before: {len(old_summaries)} old summaries archived")

            # Action: Call reset_for_subscription_activation
            new_summary = BillingCycleManager.reset_for_subscription_activation(
                session=session,
                store_id=self.TEST_STORE_ID,
                subscription=sub,
                activation_type="resubscribe",
                now=now
            )
            session.commit()

            # Verify
            print_info(f"After: new_summary={new_summary.id}, free_tier={new_summary.free_tier_remaining}")

            checks = []

            # Check 1: New summary created
            if new_summary:
                checks.append(("New summary created", True))
            else:
                checks.append(("New summary created", False))

            # Check 2: Free tier matches Starter plan
            if new_summary and float(new_summary.free_tier_remaining) == 200.00:
                checks.append(("Free tier = 200.00 (Starter)", True))
            else:
                checks.append(("Free tier = 200.00 (Starter)", False))

            # Check 3: Period aligns with subscription
            if (new_summary and
                new_summary.billing_period_start == sub.current_period_start and
                new_summary.billing_period_end == sub.current_period_end):
                checks.append(("Period aligns with subscription", True))
            else:
                checks.append(("Period aligns with subscription", False))

            # Check 4: Status is open
            if new_summary and new_summary.status == "open":
                checks.append(("Status is 'open'", True))
            else:
                checks.append(("Status is 'open'", False))

            all_passed = all(passed for _, passed in checks)

            for check_name, passed in checks:
                status = print_success if passed else print_error
                status(check_name)

            return all_passed

    def run_all_tests(self):
        """Run all tests and print summary."""
        print_info("=" * 70)
        print_info("BILLING RESET INTEGRATION TEST SUITE")
        print_info("Using real development database (no mocks)")
        print_info("=" * 70)

        # Setup
        if not self.setup_test_data():
            print_error("Failed to setup test data")
            return False

        results = []

        try:
            results.append(("Test 1: Downgrade with billing reset", self.test_1_downgrade_with_billing_reset()))
            results.append(("Test 2: Downgrade with new period", self.test_2_downgrade_new_period()))
            results.append(("Test 3: Upgrade", self.test_3_upgrade()))
            results.append(("Test 4: Next cycle downgrade", self.test_4_next_cycle_downgrade()))
            results.append(("Test 5: Resubscribe callback", self.test_5_resubscribe_callback()))
        finally:
            # Cleanup
            with Session(engine) as session:
                self.restore_original_state(session)

        # Print summary
        print_section("TEST SUMMARY")
        passed = sum(1 for _, result in results if result)
        failed = sum(1 for _, result in results if not result)

        for test_name, result in results:
            status = "✅ PASSED" if result else "❌ FAILED"
            print(f"  {status}: {test_name}")

        print_info(f"\nTotal: {passed} passed, {failed} failed")

        if failed == 0:
            print_success("ALL TESTS PASSED!")
            return True
        else:
            print_error(f"{failed} test(s) failed")
            return False


import asyncio


if __name__ == "__main__":
    tester = TestBillingResetIntegration()
    success = tester.run_all_tests()
    sys.exit(0 if success else 1)
