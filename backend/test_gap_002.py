"""Test GAP-002: Billing reset on plan switch"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime, timezone
from uuid import UUID
from sqlalchemy.orm import Session
from app.db import engine
from app.models.billing import Subscription, Plan, StoreBillingSummary
from app.models.store_billing_quota import StoreBillingQuota
from app.services.billing_cycle_manager import BillingCycleManager

async def test_gap_002():
    """Test billing reset when switching to Starter plan"""
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    print("=" * 60)
    print("GAP-002 Test: Billing reset on plan switch")
    print("=" * 60)
    
    with Session(engine) as session:
        # Get subscription and starter plan
        sub = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status == 'active'
        ).first()
        
        starter_plan = session.query(Plan).filter(Plan.slug == 'starter').first()
        
        if not sub:
            print("❌ FAIL: No active subscription found")
            return False
        
        if not starter_plan:
            print("❌ FAIL: Starter plan not found")
            return False
        
        print(f"\nSubscription info:")
        print(f"  Current plan ID: {sub.plan_id}")
        print(f"  Starter plan ID: {starter_plan.id}")
        print(f"  Starter free tier: {starter_plan.free_tier_amount}")
        print(f"  Subscription period: {sub.current_period_start} to {sub.current_period_end}")
        
        # Get current summary state
        old_summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.status == 'open'
        ).first()
        
        if old_summary:
            print(f"\nOld billing summary state:")
            print(f"  ID: {old_summary.id}")
            print(f"  Status: {old_summary.status}")
            print(f"  Free tier remaining: {old_summary.free_tier_remaining}")
            print(f"  AI messages sent: {old_summary.ai_messages_sent}")
            print(f"  Period: {old_summary.billing_period_start} to {old_summary.billing_period_end}")
        else:
            print("\nNo existing open billing summary")
        
        # Get current quota state
        quota = session.query(StoreBillingQuota).filter(
            StoreBillingQuota.store_id == store_id
        ).first()
        
        if quota:
            print(f"\nOld quota state:")
            print(f"  Current monthly spent: {quota.current_monthly_spent}")
            print(f"  Current monthly recovered: {quota.current_monthly_recovered}")
        
        # Test the reset_for_plan_switch method
        print(f"\nCalling reset_for_plan_switch...")
        try:
            new_summary = BillingCycleManager.reset_for_plan_switch(
                session=session,
                store_id=store_id,
                subscription=sub,
                new_plan=starter_plan,
                now=datetime.now(timezone.utc)
            )
            session.commit()
            
            print(f"\nNew billing summary created:")
            print(f"  ID: {new_summary.id}")
            print(f"  Status: {new_summary.status}")
            print(f"  Free tier remaining: {new_summary.free_tier_remaining}")
            print(f"  AI messages sent: {new_summary.ai_messages_sent}")
            print(f"  Period: {new_summary.billing_period_start} to {new_summary.billing_period_end}")
            
            # Verify old summary is archived
            if old_summary:
                session.refresh(old_summary)
                print(f"\nOld summary status after reset: {old_summary.status}")
            
            # Verify quota is reset
            if quota:
                session.refresh(quota)
                print(f"Quota after reset:")
                print(f"  Current monthly spent: {quota.current_monthly_spent}")
                print(f"  Current monthly recovered: {quota.current_monthly_recovered}")
            
            # Validate results
            checks = []
            
            # Check 1: New summary has correct free tier
            if new_summary.free_tier_remaining == 200.0:
                checks.append(("Free tier is 200.00", True))
            else:
                checks.append(("Free tier is 200.00", False))
            
            # Check 2: New summary has 0 AI messages
            if new_summary.ai_messages_sent == 0:
                checks.append(("AI messages is 0", True))
            else:
                checks.append(("AI messages is 0", False))
            
            # Check 3: New summary status is open
            if new_summary.status == "open":
                checks.append(("Status is 'open'", True))
            else:
                checks.append(("Status is 'open'", False))
            
            # Check 4: Period aligns with subscription
            if (new_summary.billing_period_start == sub.current_period_start and
                new_summary.billing_period_end == sub.current_period_end):
                checks.append(("Period aligns with subscription", True))
            else:
                checks.append(("Period aligns with subscription", False))
            
            # Check 5: Old summary is archived
            if old_summary and old_summary.status == "closed":
                checks.append(("Old summary archived", True))
            elif not old_summary:
                checks.append(("Old summary archived", True))  # No old summary to archive
            else:
                checks.append(("Old summary archived", False))
            
            # Check 6: Quota is reset
            if quota and quota.current_monthly_spent == 0.0:
                checks.append(("Quota reset to 0", True))
            else:
                checks.append(("Quota reset to 0", False))
            
            print(f"\nValidation results:")
            all_passed = True
            for check_name, passed in checks:
                status = "✅ PASS" if passed else "❌ FAIL"
                print(f"  {status}: {check_name}")
                if not passed:
                    all_passed = False
            
            if all_passed:
                print(f"\n✅ GAP-002 TEST PASSED: Billing reset working correctly")
                return True
            else:
                print(f"\n❌ GAP-002 TEST FAILED: Some checks failed")
                return False
                
        except Exception as e:
            print(f"\n❌ FAIL: Exception during reset_for_plan_switch: {e}")
            import traceback
            traceback.print_exc()
            return False

if __name__ == "__main__":
    result = asyncio.run(test_gap_002())
    sys.exit(0 if result else 1)
