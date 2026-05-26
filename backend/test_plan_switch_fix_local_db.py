"""
Test Plan Switch Fix - Local Development Database

This test validates that BillingCycleManager.reset_for_plan_switch() correctly
closes ALL open billing summaries (not just the first one).

Prerequisites:
- Local PostgreSQL running
- Database: intelligent_sales_marketing
- Backend dependencies installed

Run with: python test_plan_switch_fix_local_db.py
"""

import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import uuid4

# Add the app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from sqlalchemy.orm import Session
from sqlalchemy import select, func
from app.db import engine
from app.models.billing import Subscription, Plan, StoreBillingSummary
from app.models.store_billing_quota import StoreBillingQuota
from app.models.store_sqlalchemy import Store
from app.services.billing_cycle_manager import BillingCycleManager


class Colors:
    """ANSI color codes for terminal output."""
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


class TestPlanSwitchFix:
    """Test that plan switch closes ALL open billing summaries."""
    
    def __init__(self):
        self.test_store_id = None
        self.test_subscription_id = None
        self.summary1_id = None
        self.summary2_id = None
        self.new_summary_id = None
        self.growth_plan_id = None
        
    def setup_test_data(self):
        """Create test store with TWO open billing summaries."""
        print_info("Setting up test data...")
        
        with Session(engine) as session:
            # Get Growth plan
            growth_plan = session.execute(
                select(Plan).where(Plan.slug == "growth")
            ).scalar_one_or_none()
            
            if not growth_plan:
                print_error("No 'growth' plan found in database")
                return False
            
            self.growth_plan_id = growth_plan.id
            print_info(f"Found Growth plan: {self.growth_plan_id}")
            
            # Create test store
            store = Store(
                id=uuid4(),
                domain="test-plan-switch-fix.local",
                myshopify_domain="test-plan-switch-fix.myshopify.com",
                status="active",
                platform="shopify"
            )
            session.add(store)
            session.commit()
            self.test_store_id = store.id
            print_success(f"Created test store: {self.test_store_id}")
            
            # Create subscription
            now = datetime.now(timezone.utc)
            subscription = Subscription(
                id=uuid4(),
                store_id=self.test_store_id,
                plan_id=self.growth_plan_id,
                status="active",
                billing_cycle="monthly",
                current_period_start=now,
                current_period_end=now + timedelta(days=30),
                shopify_subscription_id="test-subscription-id"
            )
            session.add(subscription)
            session.commit()
            self.test_subscription_id = subscription.id
            print_success(f"Created test subscription: {self.test_subscription_id}")
            
            # Create TWO open billing summaries (simulating the bug condition)
            # Use different periods to avoid unique constraint violation
            summary1 = StoreBillingSummary(
                id=uuid4(),
                store_id=self.test_store_id,
                billing_period_start=now - timedelta(days=2),
                billing_period_end=now + timedelta(days=28),
                status="open",
                free_tier_remaining=200.0,
                total_recovered_revenue=0.0,
                billable_revenue=0.0,
                calculated_fee=0.0,
                ai_messages_sent=0,
                ai_cost_incurred=0.0,
                emails_sent=0
            )
            session.add(summary1)
            
            summary2 = StoreBillingSummary(
                id=uuid4(),
                store_id=self.test_store_id,
                billing_period_start=now - timedelta(days=1),
                billing_period_end=now + timedelta(days=29),
                status="open",
                free_tier_remaining=0.0,  # Growth has no free tier
                total_recovered_revenue=0.0,
                billable_revenue=0.0,
                calculated_fee=0.0,
                ai_messages_sent=0,
                ai_cost_incurred=0.0,
                emails_sent=0
            )
            session.add(summary2)
            session.commit()
            
            self.summary1_id = summary1.id
            self.summary2_id = summary2.id
            
            print_success(f"Created TWO open billing summaries:")
            print_info(f"  Summary 1: {self.summary1_id} (free_tier=200)")
            print_info(f"  Summary 2: {self.summary2_id} (free_tier=0)")
            
            # Verify we have 2 open summaries
            open_count = session.execute(
                select(func.count()).select_from(StoreBillingSummary)
                .where(StoreBillingSummary.store_id == self.test_store_id)
                .where(StoreBillingSummary.status == "open")
            ).scalar()
            
            if open_count == 2:
                print_success(f"Confirmed: {open_count} open billing summaries exist")
                return True
            else:
                print_error(f"Expected 2 open summaries, found {open_count}")
                return False
    
    def test_plan_switch_closes_all_summaries(self):
        """Test that reset_for_plan_switch closes ALL open summaries."""
        print_info("\n=== Testing reset_for_plan_switch() ===")
        
        with Session(engine) as session:
            # Get subscription and plan
            subscription = session.get(Subscription, self.test_subscription_id)
            growth_plan = session.get(Plan, self.growth_plan_id)
            
            print_info(f"Calling reset_for_plan_switch for store {self.test_store_id}")
            print_info(f"Subscription period: {subscription.current_period_start} to {subscription.current_period_end}")
            
            # Call the method under test
            now = datetime.now(timezone.utc)
            new_summary = BillingCycleManager.reset_for_plan_switch(
                session=session,
                store_id=self.test_store_id,
                subscription=subscription,
                new_plan=growth_plan,
                now=now
            )
            
            session.commit()
            self.new_summary_id = new_summary.id
            
            print_success(f"New billing summary created: {self.new_summary_id}")
            print_info(f"  Period: {new_summary.billing_period_start} to {new_summary.billing_period_end}")
            print_info(f"  Free tier remaining: {new_summary.free_tier_remaining}")
            
            # Verify results
            success = True
            
            # 1. Check both old summaries are closed
            summary1 = session.get(StoreBillingSummary, self.summary1_id)
            summary2 = session.get(StoreBillingSummary, self.summary2_id)
            
            if summary1.status == "closed":
                print_success(f"Summary 1 is closed: {self.summary1_id}")
            else:
                print_error(f"Summary 1 is NOT closed: {self.summary1_id} (status={summary1.status})")
                success = False
            
            if summary2.status == "closed":
                print_success(f"Summary 2 is closed: {self.summary2_id}")
            else:
                print_error(f"Summary 2 is NOT closed: {self.summary2_id} (status={summary2.status})")
                success = False
            
            # 2. Check new summary is open
            if new_summary.status == "open":
                print_success(f"New summary is open: {self.new_summary_id}")
            else:
                print_error(f"New summary is NOT open: {self.new_summary_id} (status={new_summary.status})")
                success = False
            
            # 3. Check total open count is 1 (only the new one)
            open_count = session.execute(
                select(func.count()).select_from(StoreBillingSummary)
                .where(StoreBillingSummary.store_id == self.test_store_id)
                .where(StoreBillingSummary.status == "open")
            ).scalar()
            
            if open_count == 1:
                print_success(f"Only 1 open summary exists (as expected)")
            else:
                print_error(f"Expected 1 open summary, found {open_count}")
                success = False
            
            # 4. Check total closed count is 2
            closed_count = session.execute(
                select(func.count()).select_from(StoreBillingSummary)
                .where(StoreBillingSummary.store_id == self.test_store_id)
                .where(StoreBillingSummary.status == "closed")
            ).scalar()
            
            if closed_count == 2:
                print_success(f"2 closed summaries exist (as expected)")
            else:
                print_error(f"Expected 2 closed summaries, found {closed_count}")
                success = False
            
            # 5. Check new summary has correct free tier (0 for Growth)
            if new_summary.free_tier_remaining == 0.0:
                print_success(f"New summary has free_tier_remaining=0 (Growth plan)")
            else:
                print_error(f"New summary has free_tier_remaining={new_summary.free_tier_remaining} (expected 0)")
                success = False
            
            return success
    
    def cleanup_test_data(self):
        """Delete all test data."""
        print_info("\n=== Cleaning up test data ===")
        
        with Session(engine) as session:
            # Delete billing summaries
            session.execute(
                select(StoreBillingSummary)
                .where(StoreBillingSummary.store_id == self.test_store_id)
            )
            session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == self.test_store_id
            ).delete(synchronize_session=False)
            
            # Delete subscription
            session.query(Subscription).filter(
                Subscription.store_id == self.test_store_id
            ).delete(synchronize_session=False)
            
            # Delete quota
            session.query(StoreBillingQuota).filter(
                StoreBillingQuota.store_id == self.test_store_id
            ).delete(synchronize_session=False)
            
            # Delete store
            session.query(Store).filter(
                Store.id == self.test_store_id
            ).delete(synchronize_session=False)
            
            session.commit()
            print_success(f"Deleted all test data for store {self.test_store_id}")
    
    def run_test(self):
        """Run the complete test."""
        print_info("=" * 60)
        print_info("Plan Switch Fix Test - Local Database")
        print_info("=" * 60)
        print_info("Testing that reset_for_plan_switch() closes ALL open summaries")
        print_info("=" * 60)
        
        try:
            # Setup
            if not self.setup_test_data():
                print_error("Failed to setup test data")
                return False
            
            # Run test
            result = self.test_plan_switch_closes_all_summaries()
            
            if result:
                print_success("\n" + "=" * 60)
                print_success("TEST PASSED: All open summaries were closed correctly")
                print_success("=" * 60)
            else:
                print_error("\n" + "=" * 60)
                print_error("TEST FAILED: Some open summaries were not closed")
                print_error("=" * 60)
            
            return result
            
        finally:
            # Cleanup
            self.cleanup_test_data()


if __name__ == "__main__":
    tester = TestPlanSwitchFix()
    success = tester.run_test()
    sys.exit(0 if success else 1)
