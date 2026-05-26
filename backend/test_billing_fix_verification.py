"""
Billing Fix Verification Test

This test verifies that the billing fix works correctly by checking that:
1. MetricsAggregationService.add_revenue() correctly uses billable_amount parameter
2. The billable_revenue in store_metrics_daily reflects the billable_amount (not revenue_amount)

Uses the local development database - NO MOCKS.
"""

import asyncio
import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session

# Add backend to path
import sys
sys.path.insert(0, 'e:/workspaces/ai_revenue_agent/yona-marketing/backend')

from app.db import engine
from app.services.metrics_aggregation_service import MetricsAggregationService

# Test configuration
TEST_STORE_ID = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'


async def test_billing_fix():
    """Test that the billing fix correctly passes billable_revenue."""
    print("="*70)
    print("BILLING FIX VERIFICATION TEST")
    print("="*70)
    print(f"Test Store: {TEST_STORE_ID}")
    print()
    
    today = datetime.now(timezone.utc).date()
    
    with Session(engine) as session:
        # Step 1: Get current values
        print("Step 1: Getting current store_metrics_daily values...")
        result = session.execute(
            text("""
                SELECT 
                    revenue_attributed,
                    billable_revenue,
                    calculated_fee,
                    net_revenue
                FROM store_metrics_daily
                WHERE store_id = :store_id AND date = :today
            """),
            {"store_id": TEST_STORE_ID, "today": today}
        )
        row = result.fetchone()
        
        if row:
            initial_revenue = float(row[0])
            initial_billable = float(row[1])
            initial_fee = float(row[2])
            initial_net = float(row[3])
            print(f"   Initial values:")
            print(f"     revenue_attributed: ${initial_revenue:.2f}")
            print(f"     billable_revenue:   ${initial_billable:.2f}")
            print(f"     calculated_fee:     ${initial_fee:.2f}")
            print(f"     net_revenue:        ${initial_net:.2f}")
        else:
            print("   No existing record - will create new one")
            initial_revenue = initial_billable = initial_fee = initial_net = 0.0
        print()
        
        # Step 2: Add revenue with billable_amount < revenue_amount
        test_revenue = 500.00
        test_billable = 300.00  # Simulating $200 free tier used
        test_fee = 15.00  # 5% of 300
        
        print("Step 2: Adding revenue via MetricsAggregationService...")
        print(f"   revenue_amount: ${test_revenue:.2f}")
        print(f"   billable_amount: ${test_billable:.2f} (simulating free tier deduction)")
        print(f"   fee_amount: ${test_fee:.2f}")
        
        await MetricsAggregationService.add_revenue(
            store_id=uuid.UUID(TEST_STORE_ID),
            target_date=today,
            revenue_amount=Decimal(str(test_revenue)),
            billable_amount=Decimal(str(test_billable)),
            fee_amount=Decimal(str(test_fee))
        )
        print("   ✓ Revenue added successfully")
        print()
        
        # Step 3: Verify the results
        print("Step 3: Verifying results...")
        result = session.execute(
            text("""
                SELECT 
                    revenue_attributed,
                    billable_revenue,
                    calculated_fee,
                    net_revenue
                FROM store_metrics_daily
                WHERE store_id = :store_id AND date = :today
            """),
            {"store_id": TEST_STORE_ID, "today": today}
        )
        row = result.fetchone()
        
        if not row:
            print("   ❌ FAIL: No store_metrics_daily record found!")
            return False
        
        final_revenue = float(row[0])
        final_billable = float(row[1])
        final_fee = float(row[2])
        final_net = float(row[3])
        
        print(f"\n   📊 Final values:")
        print(f"     revenue_attributed: ${final_revenue:.2f}")
        print(f"     billable_revenue:   ${final_billable:.2f}")
        print(f"     calculated_fee:     ${final_fee:.2f}")
        print(f"     net_revenue:        ${final_net:.2f}")
        
        # Calculate deltas
        delta_revenue = final_revenue - initial_revenue
        delta_billable = final_billable - initial_billable
        delta_fee = final_fee - initial_fee
        delta_net = final_net - initial_net
        
        print(f"\n   📈 Deltas (what was added):")
        print(f"     revenue_attributed: +${delta_revenue:.2f}")
        print(f"     billable_revenue:   +${delta_billable:.2f}")
        print(f"     calculated_fee:     +${delta_fee:.2f}")
        print(f"     net_revenue:        +${delta_net:.2f}")
        
        # Verify
        print(f"\n   ✅ VERIFICATION:")
        
        all_passed = True
        
        # Check 1: revenue_attributed should increase by test_revenue
        if abs(delta_revenue - test_revenue) < 0.01:
            print(f"   ✓ revenue_attributed increased by ${test_revenue:.2f}")
        else:
            print(f"   ❌ revenue_attributed delta mismatch!")
            print(f"     Expected: +${test_revenue:.2f}, Got: +${delta_revenue:.2f}")
            all_passed = False
        
        # Check 2: billable_revenue should increase by test_billable (THE KEY FIX!)
        if abs(delta_billable - test_billable) < 0.01:
            print(f"   ✓ billable_revenue increased by ${test_billable:.2f} (NOT ${test_revenue:.2f})")
            print(f"     This proves the fix is working! Free tier is being accounted for.")
        else:
            print(f"   ❌ billable_revenue delta mismatch!")
            print(f"     Expected: +${test_billable:.2f}, Got: +${delta_billable:.2f}")
            all_passed = False
        
        # Check 3: calculated_fee should increase by test_fee
        if abs(delta_fee - test_fee) < 0.01:
            print(f"   ✓ calculated_fee increased by ${test_fee:.2f}")
        else:
            print(f"   ❌ calculated_fee delta mismatch!")
            print(f"     Expected: +${test_fee:.2f}, Got: +${delta_fee:.2f}")
            all_passed = False
        
        # Check 4: net_revenue should increase by (revenue - fee)
        expected_net_delta = test_revenue - test_fee
        if abs(delta_net - expected_net_delta) < 0.01:
            print(f"   ✓ net_revenue increased by ${expected_net_delta:.2f} (revenue - fee)")
        else:
            print(f"   ❌ net_revenue delta mismatch!")
            print(f"     Expected: +${expected_net_delta:.2f}, Got: +${delta_net:.2f}")
            all_passed = False
        
        if all_passed:
            print(f"\n   🎉 ALL CHECKS PASSED!")
            print(f"   The billing fix is working correctly.")
            print(f"   billable_revenue now correctly reflects revenue after free tier deduction.")
        
        return all_passed


async def main():
    """Run the verification test."""
    success = await test_billing_fix()
    
    print("\n" + "="*70)
    if success:
        print("✅ TEST PASSED - Billing fix is working correctly!")
        return 0
    else:
        print("❌ TEST FAILED - Please review the output above.")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
