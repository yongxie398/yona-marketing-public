"""
Billing Scenarios Test - Local Development Database

This test file validates all billing scenarios using the local PostgreSQL database.
No mocking - uses real database and API endpoints.

Prerequisites:
- Local PostgreSQL running
- Backend server running (or use direct service calls)
- Test store exists in database

Run with: python test_billing_scenarios_local_db.py
"""

import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import UUID

# Add the app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from sqlalchemy.orm import Session
from app.db import engine
from app.models.billing import Subscription, Plan, CancellationRequest
from app.models.store_sqlalchemy import Store
from app.services.cancellation_service import CancellationService
from app.services.billing_service import BillingService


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


class TestBillingScenariosLocalDB:
    """Test billing scenarios with local development database."""
    
    def __init__(self):
        self.test_store_id = None
        self.test_subscription_id = None
        self.original_status = None
        self.original_plan_id = None
        
    def setup_test_store(self):
        """Find or create a test store with active subscription."""
        print_info("Setting up test store...")
        
        with Session(engine) as session:
            # First try to find a store with active subscription
            subscription = session.query(Subscription).filter(
                Subscription.status == "active"
            ).first()
            
            if subscription:
                self.test_store_id = subscription.store_id
                self.test_subscription_id = subscription.id
                self.original_status = subscription.status
                self.original_plan_id = subscription.plan_id
                print_success(f"Found test store: {self.test_store_id}")
                print_info(f"Subscription ID: {self.test_subscription_id}")
                return True
            
            # If no active subscription, find any store and create subscription
            store = session.query(Store).first()
            if store:
                self.test_store_id = store.id
                
                # Get starter plan
                starter_plan = session.query(Plan).filter(
                    Plan.slug == "starter"
                ).first()
                
                if not starter_plan:
                    print_error("No 'starter' plan found in database")
                    return False
                
                # Create subscription
                subscription = Subscription(
                    store_id=store.id,
                    plan_id=starter_plan.id,
                    status="active",
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc)
                )
                session.add(subscription)
                session.commit()
                session.refresh(subscription)
                
                self.test_subscription_id = subscription.id
                self.original_status = "active"
                self.original_plan_id = starter_plan.id
                print_success(f"Created test subscription: {subscription.id}")
                return True
            
            print_error("No store found in database")
            return False
    
    def cleanup(self):
        """Restore original subscription state."""
        print_info("\nCleaning up - restoring original state...")
        
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            
            if subscription:
                subscription.status = self.original_status
                subscription.plan_id = self.original_plan_id
                subscription.pause_start = None
                subscription.pause_end = None
                subscription.cancelled_at = None
                session.commit()
                print_success("Restored original subscription state")
    
    async def test_active_subscription_dashboard(self):
        """Test 1: Verify active subscription returns correct dashboard data."""
        print_info("\n--- Test 1: Active Subscription Dashboard ---")
        
        # Ensure subscription is active
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            subscription.status = "active"
            session.commit()
        
        # Import here to avoid circular imports
        from app.api.v1.endpoints.billing import get_billing_dashboard
        
        # Call dashboard API
        dashboard = await get_billing_dashboard(self.test_store_id)
        
        # Assertions
        assert dashboard.subscription_status == "active", f"Expected 'active', got '{dashboard.subscription_status}'"
        assert dashboard.plan is not None, "Plan should not be None"
        assert dashboard.subscription_status_details is None, "Active subscription should have no status details"
        
        print_success(f"Dashboard returns correct status: {dashboard.subscription_status}")
        print_info(f"Plan: {dashboard.plan['name']} ({dashboard.plan['type']})")
        return True
    
    async def test_pause_and_resume_subscription(self):
        """Test 2: Pause and resume subscription flow."""
        print_info("\n--- Test 2: Pause and Resume Subscription ---")
        
        # Ensure subscription is active first
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            subscription.status = "active"
            subscription.pause_start = None
            subscription.pause_end = None
            session.commit()
        
        # Pause subscription
        print_info("Pausing subscription for 7 days...")
        pause_result = await CancellationService.pause_subscription(
            store_id=self.test_store_id,
            days=7
        )
        
        if not pause_result:
            print_error("Pause operation failed")
            return False
        
        print_success("Subscription paused successfully")
        
        # Verify in database
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            
            if subscription.status != "paused":
                print_error(f"Expected status 'paused', got '{subscription.status}'")
                return False
            
            if subscription.pause_start is None:
                print_error("pause_start should be set")
                return False
            
            if subscription.pause_end is None:
                print_error("pause_end should be set")
                return False
            
            print_success(f"Database shows paused until {subscription.pause_end}")
        
        # Invalidate cache and check dashboard
        from app.api.v1.endpoints.billing import get_billing_dashboard
        BillingService.invalidate_store_cache(self.test_store_id)
        dashboard = await get_billing_dashboard(self.test_store_id)
        
        if dashboard.subscription_status != "paused":
            print_error(f"Dashboard should show 'paused', got '{dashboard.subscription_status}'")
            return False
        
        if dashboard.subscription_status_details is None:
            print_error("Dashboard should have status details for paused subscription")
            return False
        
        print_success("Dashboard correctly shows paused status")
        
        # Resume subscription
        print_info("Resuming subscription...")
        resume_result = await CancellationService.resume_subscription(
            store_id=self.test_store_id
        )
        
        if not resume_result.get("success"):
            print_error(f"Resume failed: {resume_result.get('message')}")
            return False
        
        print_success("Subscription resumed successfully")
        
        # Verify in database
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            
            if subscription.status != "active":
                print_error(f"Expected status 'active', got '{subscription.status}'")
                return False
            
            if subscription.pause_start is not None:
                print_error("pause_start should be None after resume")
                return False
            
            if subscription.pause_end is not None:
                print_error("pause_end should be None after resume")
                return False
            
            print_success("Database shows active subscription with no pause dates")
        
        return True
    
    async def test_pending_cancellation_and_reactivate(self):
        """Test 3: Pending cancellation and reactivation flow."""
        print_info("\n--- Test 3: Pending Cancellation and Reactivation ---")
        
        # Ensure subscription is active
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            subscription.status = "active"
            session.commit()
        
        # Create cancellation request
        print_info("Creating cancellation request...")
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            
            cancellation = CancellationRequest(
                store_id=self.test_store_id,
                subscription_id=subscription.id,
                reason_category="testing",
                reason_details="Test cancellation for billing scenarios",
                experience_rating=5,
                nps_score=8,
                status="pending"
            )
            session.add(cancellation)
            session.commit()
            session.refresh(cancellation)
            cancellation_id = cancellation.id
            print_info(f"Created cancellation request: {cancellation_id}")
        
        # Process cancellation
        print_info("Processing cancellation...")
        cancel_result = await CancellationService.process_cancellation(cancellation_id)
        
        if not cancel_result:
            print_error("Cancellation processing failed")
            return False
        
        print_success("Cancellation processed successfully")
        
        # Verify in database
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            
            if subscription.status != "pending_cancellation":
                print_error(f"Expected status 'pending_cancellation', got '{subscription.status}'")
                return False
            
            print_success(f"Database shows pending cancellation until {subscription.current_period_end}")
        
        # Invalidate cache and check dashboard
        from app.api.v1.endpoints.billing import get_billing_dashboard
        BillingService.invalidate_store_cache(self.test_store_id)
        dashboard = await get_billing_dashboard(self.test_store_id)
        
        if dashboard.subscription_status != "pending_cancellation":
            print_error(f"Dashboard should show 'pending_cancellation', got '{dashboard.subscription_status}'")
            return False
        
        if dashboard.subscription_status_details is None:
            print_error("Dashboard should have status details for pending cancellation")
            return False
        
        if dashboard.subscription_status_details.get("effective_date") is None:
            print_error("Dashboard should have effective_date for pending cancellation")
            return False
        
        print_success("Dashboard correctly shows pending cancellation status")
        
        # Reactivate subscription
        print_info("Reactivating subscription...")
        reactivate_result = await CancellationService.reactivate_subscription(
            store_id=self.test_store_id
        )
        
        if not reactivate_result:
            print_error("Reactivation failed")
            return False
        
        print_success("Subscription reactivated successfully")
        
        # Verify in database
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            
            if subscription.status != "active":
                print_error(f"Expected status 'active', got '{subscription.status}'")
                return False
            
            print_success("Database shows active subscription")
        
        return True
    
    async def test_cancelled_subscription_dashboard(self):
        """Test 4: Cancelled subscription dashboard."""
        print_info("\n--- Test 4: Cancelled Subscription Dashboard ---")
        
        # Set subscription to cancelled
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == self.test_subscription_id
            ).first()
            subscription.status = "cancelled"
            subscription.cancelled_at = datetime.now(timezone.utc)
            session.commit()
        
        # Invalidate cache and check dashboard
        from app.api.v1.endpoints.billing import get_billing_dashboard
        BillingService.invalidate_store_cache(self.test_store_id)
        dashboard = await get_billing_dashboard(self.test_store_id)
        
        if dashboard.subscription_status != "cancelled":
            print_error(f"Expected 'cancelled', got '{dashboard.subscription_status}'")
            return False
        
        if dashboard.subscription_status_details is None:
            print_error("Dashboard should have status details for cancelled subscription")
            return False
        
        if dashboard.subscription_status_details.get("cancelled_at") is None:
            print_error("Dashboard should have cancelled_at for cancelled subscription")
            return False
        
        print_success(f"Dashboard correctly shows cancelled status")
        print_info(f"Cancelled at: {dashboard.subscription_status_details['cancelled_at']}")
        
        return True
    
    async def run_all_tests(self):
        """Run all billing scenario tests."""
        print_info("=" * 60)
        print_info("BILLING SCENARIOS TEST - LOCAL DATABASE")
        print_info("=" * 60)
        
        # Setup
        if not self.setup_test_store():
            print_error("Failed to setup test store")
            return False
        
        results = []
        
        try:
            # Run tests
            results.append(("Active Subscription Dashboard", await self.test_active_subscription_dashboard()))
            results.append(("Pause and Resume", await self.test_pause_and_resume_subscription()))
            results.append(("Pending Cancellation and Reactivate", await self.test_pending_cancellation_and_reactivate()))
            results.append(("Cancelled Subscription Dashboard", await self.test_cancelled_subscription_dashboard()))
            
        finally:
            # Cleanup
            self.cleanup()
        
        # Print summary
        print_info("\n" + "=" * 60)
        print_info("TEST SUMMARY")
        print_info("=" * 60)
        
        passed = sum(1 for _, result in results if result)
        failed = sum(1 for _, result in results if not result)
        
        for test_name, result in results:
            if result:
                print_success(f"{test_name}: PASSED")
            else:
                print_error(f"{test_name}: FAILED")
        
        print_info("-" * 60)
        print_info(f"Total: {len(results)} tests")
        print_success(f"Passed: {passed}")
        if failed > 0:
            print_error(f"Failed: {failed}")
        
        return failed == 0


async def main():
    """Main entry point."""
    tester = TestBillingScenariosLocalDB()
    success = await tester.run_all_tests()
    
    if success:
        print_success("\n🎉 All tests passed!")
        sys.exit(0)
    else:
        print_error("\n💥 Some tests failed!")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
