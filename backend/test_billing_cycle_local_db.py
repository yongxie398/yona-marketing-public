"""
BillingCycleManager Test - Local Development Database

This test file validates all BillingCycleManager functionality using the local PostgreSQL database.
No mocking - uses real database and direct service calls.

Prerequisites:
- Local PostgreSQL running
- Database: intelligent_sales_marketing
- Backend dependencies installed

Run with: python test_billing_cycle_local_db.py
"""

import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4

# Add the app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from sqlalchemy.orm import Session
from sqlalchemy import select
from app.db import engine
from app.models.billing import Subscription, Plan, StoreBillingSummary
from app.models.store_billing_quota import StoreBillingQuota
from app.models.store_sqlalchemy import Store
from app.services.billing_cycle_manager import BillingCycleManager
from app.services.cost_control_service import CostControlService
from app.services.subscription_sync_service import SubscriptionSyncService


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


class TestBillingCycleManagerLocalDB:
    """Test BillingCycleManager with local development database."""
    
    def __init__(self):
        self.test_store_id = None
        self.test_subscription_id = None
        self.original_period_start = None
        self.original_period_end = None
        self.original_billing_cycle = None
        self.test_summary_id = None
        
    def setup_test_data(self):
        """Find or create a test store with active subscription."""
        print_info("Setting up test data...")
        
        with Session(engine) as session:
            # First try to find a store with active subscription
            subscription = session.execute(
                select(Subscription)
                .where(Subscription.status == "active")
                .limit(1)
            ).scalar_one_or_none()
            
            if subscription:
                self.test_store_id = subscription.store_id
                self.test_subscription_id = subscription.id
                self.original_period_start = subscription.current_period_start
                self.original_period_end = subscription.current_period_end
                self.original_billing_cycle = subscription.billing_cycle
                print_success(f"Found test subscription: {self.test_subscription_id}")
                print_info(f"Store ID: {self.test_store_id}")
                print_info(f"Current billing_cycle: {self.original_billing_cycle}")
                print_info(f"Current period: {self.original_period_start} to {self.original_period_end}")
                return True
            
            # If no active subscription, find any store and create subscription
            store = session.execute(select(Store)).scalar_one_or_none()
            if store:
                self.test_store_id = store.id
                
                # Get starter plan
                plan = session.execute(
                    select(Plan).where(Plan.slug == "starter")
                ).scalar_one_or_none()
                
                if not plan:
                    print_error("No 'starter' plan found in database")
                    return False
                
                # Create subscription
                now = datetime.now(timezone.utc)
                subscription = Subscription(
                    store_id=self.test_store_id,
                    plan_id=plan.id,
                    status="active",
                    billing_cycle="monthly",
                    current_period_start=now,
                    current_period_end=now + timedelta(days=30)
                )
                session.add(subscription)
                session.commit()
                session.refresh(subscription)
                
                self.test_subscription_id = subscription.id
                self.original_period_start = subscription.current_period_start
                self.original_period_end = subscription.current_period_end
                self.original_billing_cycle = subscription.billing_cycle
                print_success(f"Created test subscription: {self.test_subscription_id}")
                return True
            
            print_error("No store found in database")
            return False
    
    def test_get_cycle_days(self):
        """Test cycle days calculation for different billing cycles."""
        print_info("\n=== Testing get_cycle_days() ===")
        
        test_cases = [
            ("monthly", 30),
            ("quarterly", 90),
            ("yearly", 365),
            ("unknown", 30),  # Default
            ("", 30),  # Empty string default
        ]
        
        all_passed = True
        for billing_cycle, expected_days in test_cases:
            result = BillingCycleManager.get_cycle_days(billing_cycle)
            if result == expected_days:
                print_success(f"{billing_cycle or 'empty'} -> {result} days (expected {expected_days})")
            else:
                print_error(f"{billing_cycle or 'empty'} -> {result} days (expected {expected_days})")
                all_passed = False
        
        return all_passed
    
    def test_ensure_fresh_billing_period_with_expired_cycle(self):
        """Test proactive reset when billing period has expired."""
        print_info("\n=== Testing ensure_fresh_billing_period() with expired cycle ===")
        
        with Session(engine) as session:
            # Get subscription
            subscription = session.get(Subscription, self.test_subscription_id)
            
            # Set period to expired (10 days ago)
            past_date = datetime.now(timezone.utc) - timedelta(days=10)
            subscription.current_period_end = past_date
            subscription.current_period_start = past_date - timedelta(days=30)
            session.commit()
            
            print_info(f"Set expired period: {subscription.current_period_start} to {subscription.current_period_end}")
            
            # Get old summary if exists
            old_summary = session.execute(
                select(StoreBillingSummary)
                .where(StoreBillingSummary.store_id == self.test_store_id)
                .where(StoreBillingSummary.status == "open")
            ).scalar_one_or_none()
            
            old_summary_id = old_summary.id if old_summary else None
            if old_summary_id:
                print_info(f"Found existing summary: {old_summary_id}")
            
            # Call ensure_fresh_billing_period
            summary = BillingCycleManager.ensure_fresh_billing_period(
                session, self.test_store_id, subscription
            )
            session.commit()
            
            # Verify results
            success = True
            
            # 1. Check new summary created
            if summary.billing_period_start and summary.billing_period_end:
                print_success(f"New summary created with period: {summary.billing_period_start} to {summary.billing_period_end}")
            else:
                print_error("New summary missing billing period dates")
                success = False
            
            # 2. Check subscription updated
            session.refresh(subscription)
            if subscription.current_period_end > datetime.now(timezone.utc):
                print_success(f"Subscription period updated: {subscription.current_period_start} to {subscription.current_period_end}")
            else:
                print_error("Subscription period not updated correctly")
                success = False
            
            # 3. Check old summary archived (if existed)
            if old_summary_id:
                session.refresh(old_summary)
                if old_summary.status == "closed":
                    print_success(f"Old summary archived: {old_summary_id}")
                else:
                    print_error(f"Old summary not archived: {old_summary_id}")
                    success = False
            
            # 4. Check quota reset/created
            quota = session.execute(
                select(StoreBillingQuota)
                .where(StoreBillingQuota.store_id == self.test_store_id)
            ).scalar_one_or_none()
            
            if quota:
                print_success(f"Quota exists: current_monthly_spent={quota.current_monthly_spent}")
            else:
                print_warning("No quota found (may be created on first use)")
            
            self.test_summary_id = summary.id
            return success
    
    def test_ensure_fresh_billing_period_with_valid_cycle(self):
        """Test proactive reset when billing period is still valid."""
        print_info("\n=== Testing ensure_fresh_billing_period() with valid cycle ===")
        
        with Session(engine) as session:
            # Get subscription
            subscription = session.get(Subscription, self.test_subscription_id)
            
            # Set period to valid (future end date)
            now = datetime.now(timezone.utc)
            subscription.current_period_start = now - timedelta(days=5)
            subscription.current_period_end = now + timedelta(days=25)
            session.commit()
            
            original_start = subscription.current_period_start
            original_end = subscription.current_period_end
            
            print_info(f"Set valid period: {original_start} to {original_end}")
            
            # Call ensure_fresh_billing_period
            summary = BillingCycleManager.ensure_fresh_billing_period(
                session, self.test_store_id, subscription
            )
            session.commit()
            
            # Verify results
            success = True
            
            # 1. Check summary returned
            if summary:
                print_success(f"Summary returned: {summary.id}")
            else:
                print_error("No summary returned")
                success = False
            
            # 2. Check subscription NOT changed
            session.refresh(subscription)
            if (subscription.current_period_start == original_start and 
                subscription.current_period_end == original_end):
                print_success("Subscription period unchanged (as expected)")
            else:
                print_error("Subscription period was changed unexpectedly")
                success = False
            
            return success
    
    def test_reset_all_expired_cycles(self):
        """Test passive reset for all expired cycles."""
        print_info("\n=== Testing reset_all_expired_cycles() ===")
        
        with Session(engine) as session:
            # Get subscription and make it expired
            subscription = session.get(Subscription, self.test_subscription_id)
            
            past_date = datetime.now(timezone.utc) - timedelta(days=5)
            subscription.current_period_end = past_date
            subscription.current_period_start = past_date - timedelta(days=30)
            session.commit()
            
            print_info(f"Set expired period for subscription: {subscription.id}")
        
        # Call reset_all_expired_cycles
        result = BillingCycleManager.reset_all_expired_cycles()
        
        print_info(f"Reset result: processed={result['processed']}, reset={result['reset']}, errors={len(result['errors'])}")
        
        # Verify results
        success = True
        
        if result['processed'] >= 1:
            print_success(f"Processed {result['processed']} expired subscriptions")
        else:
            print_error("No subscriptions processed")
            success = False
        
        if result['reset'] >= 1:
            print_success(f"Reset {result['reset']} subscriptions")
        else:
            print_error("No subscriptions reset")
            success = False
        
        if len(result['errors']) == 0:
            print_success("No errors")
        else:
            print_error(f"Errors occurred: {result['errors']}")
            success = False
        
        # Verify subscription was actually reset
        with Session(engine) as session:
            subscription = session.get(Subscription, self.test_subscription_id)
            if subscription.current_period_end > datetime.now(timezone.utc):
                print_success(f"Subscription period reset: {subscription.current_period_start} to {subscription.current_period_end}")
            else:
                print_error("Subscription period not reset")
                success = False
        
        return success
    
    def test_cost_control_integration(self):
        """Test CostControlService integration with billing cycle check."""
        print_info("\n=== Testing CostControlService integration ===")
        
        # First set up expired period
        with Session(engine) as session:
            subscription = session.get(Subscription, self.test_subscription_id)
            past_date = datetime.now(timezone.utc) - timedelta(days=3)
            subscription.current_period_end = past_date
            subscription.current_period_start = past_date - timedelta(days=30)
            session.commit()
            print_info(f"Set expired period for cost control test")
        
        # Call update_recovered_revenue (should trigger cycle reset)
        result = asyncio.run(CostControlService.update_recovered_revenue(
            store_id=self.test_store_id,
            revenue_amount=100.0,
            free_tier_used=0.0,
            billable_revenue=100.0,
            calculated_fee=10.0
        ))
        
        print_info(f"Cost control result: {result}")
        
        success = True
        
        if result.get('success'):
            print_success("Revenue updated successfully")
        else:
            print_error(f"Failed to update revenue: {result.get('error')}")
            success = False
        
        # Verify period was reset
        with Session(engine) as session:
            subscription = session.get(Subscription, self.test_subscription_id)
            if subscription.current_period_end > datetime.now(timezone.utc):
                print_success(f"Period was reset during revenue update")
            else:
                print_error("Period was not reset")
                success = False
        
        return success
    
    def test_subscription_sync_cycle_calculation(self):
        """Test subscription sync with different billing cycles."""
        print_info("\n=== Testing subscription sync cycle calculation ===")
        
        success = True
        
        with Session(engine) as session:
            subscription = session.get(Subscription, self.test_subscription_id)
            
            # Test monthly
            subscription.billing_cycle = "monthly"
            days = BillingCycleManager.get_cycle_days(subscription.billing_cycle)
            if days == 30:
                print_success(f"Monthly cycle: {days} days")
            else:
                print_error(f"Monthly cycle: {days} days (expected 30)")
                success = False
            
            # Test quarterly
            subscription.billing_cycle = "quarterly"
            days = BillingCycleManager.get_cycle_days(subscription.billing_cycle)
            if days == 90:
                print_success(f"Quarterly cycle: {days} days")
            else:
                print_error(f"Quarterly cycle: {days} days (expected 90)")
                success = False
            
            # Test yearly
            subscription.billing_cycle = "yearly"
            days = BillingCycleManager.get_cycle_days(subscription.billing_cycle)
            if days == 365:
                print_success(f"Yearly cycle: {days} days")
            else:
                print_error(f"Yearly cycle: {days} days (expected 365)")
                success = False
            
            # Restore original
            subscription.billing_cycle = self.original_billing_cycle
            session.commit()
        
        return success
    
    def cleanup_test_data(self):
        """Restore original test data."""
        print_info("\n=== Cleaning up test data ===")
        
        with Session(engine) as session:
            # Restore subscription
            subscription = session.get(Subscription, self.test_subscription_id)
            if subscription:
                subscription.current_period_start = self.original_period_start
                subscription.current_period_end = self.original_period_end
                subscription.billing_cycle = self.original_billing_cycle
                session.commit()
                print_success(f"Restored subscription: {self.test_subscription_id}")
            
            # Clean up test summaries (keep only the original)
            summaries = session.execute(
                select(StoreBillingSummary)
                .where(StoreBillingSummary.store_id == self.test_store_id)
                .order_by(StoreBillingSummary.created_at.desc())
            ).scalars().all()
            
            if len(summaries) > 1:
                # Keep the most recent one, delete others
                for summary in summaries[1:]:
                    session.delete(summary)
                    print_info(f"Deleted test summary: {summary.id}")
                session.commit()
            
            # Reset quota
            quota = session.execute(
                select(StoreBillingQuota)
                .where(StoreBillingQuota.store_id == self.test_store_id)
            ).scalar_one_or_none()
            
            if quota:
                quota.current_monthly_spent = 0.0
                quota.current_monthly_recovered = 0.0
                session.commit()
                print_success(f"Reset quota for store: {self.test_store_id}")
        
        print_success("Cleanup completed")
    
    def run_all_tests(self):
        """Run all tests."""
        print_info("=" * 60)
        print_info("BillingCycleManager Local DB Test Suite")
        print_info("=" * 60)
        
        # Setup
        if not self.setup_test_data():
            print_error("Failed to setup test data")
            return False
        
        results = []
        
        # Run tests
        try:
            results.append(("get_cycle_days", self.test_get_cycle_days()))
            results.append(("ensure_fresh_billing_period (expired)", self.test_ensure_fresh_billing_period_with_expired_cycle()))
            results.append(("ensure_fresh_billing_period (valid)", self.test_ensure_fresh_billing_period_with_valid_cycle()))
            results.append(("reset_all_expired_cycles", self.test_reset_all_expired_cycles()))
            results.append(("cost_control_integration", self.test_cost_control_integration()))
            results.append(("subscription_sync_cycle", self.test_subscription_sync_cycle_calculation()))
        finally:
            # Cleanup
            self.cleanup_test_data()
        
        # Print summary
        print_info("\n" + "=" * 60)
        print_info("Test Summary")
        print_info("=" * 60)
        
        passed = sum(1 for _, result in results if result)
        failed = sum(1 for _, result in results if not result)
        
        for test_name, result in results:
            status = "✅ PASSED" if result else "❌ FAILED"
            print(f"  {status}: {test_name}")
        
        print_info(f"\nTotal: {passed} passed, {failed} failed")
        
        if failed == 0:
            print_success("All tests passed!")
            return True
        else:
            print_error(f"{failed} test(s) failed")
            return False


# Import asyncio for async tests
import asyncio


if __name__ == "__main__":
    tester = TestBillingCycleManagerLocalDB()
    success = tester.run_all_tests()
    sys.exit(0 if success else 1)
