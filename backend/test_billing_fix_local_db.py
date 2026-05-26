"""
Test script to verify the free_tier_remaining bug fix.
Uses local development database (no mocking).

Scenario: When free_tier_remaining is 0.00, it should NOT reset to 200.00
after update_recovered_revenue() is called.
"""

import asyncio
import sys
from datetime import datetime, timezone
from uuid import UUID

# Add the backend directory to path
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import engine
from app.models.billing import StoreBillingSummary
from app.services.cost_control_service import CostControlService

# Test configuration
TEST_STORE_ID = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
TEST_REVENUE_AMOUNT = 100.00
TEST_FREE_TIER_USED = 0.00  # Free tier is exhausted
TEST_BILLABLE_REVENUE = 100.00
TEST_CALCULATED_FEE = 8.00  # 8% of $100


def get_billing_summary(store_id: UUID):
    """Get current billing summary for store."""
    with Session(engine) as session:
        # Get current month's summary
        from datetime import date
        start_of_month = datetime(date.today().year, date.today().month, 1)
        
        summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.billing_period_start == start_of_month
        ).first()
        
        if summary:
            return {
                'id': str(summary.id),
                'free_tier_remaining': float(summary.free_tier_remaining),
                'total_recovered_revenue': float(summary.total_recovered_revenue),
                'billable_revenue': float(summary.billable_revenue),
                'calculated_fee': float(summary.calculated_fee),
            }
        return None


def set_free_tier_to_zero(store_id: UUID):
    """Manually set free_tier_remaining to 0 to simulate exhausted free tier."""
    with Session(engine) as session:
        from datetime import date
        start_of_month = datetime(date.today().year, date.today().month, 1)
        
        summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.billing_period_start == start_of_month
        ).first()
        
        if summary:
            old_value = float(summary.free_tier_remaining)
            summary.free_tier_remaining = 0.00
            session.commit()
            print(f"✓ Set free_tier_remaining from {old_value} to 0.00")
            return True
        else:
            print("✗ No billing summary found for store")
            return False


async def test_free_tier_bug_fix():
    """Test that free_tier_remaining doesn't reset when it's 0."""
    print("=" * 70)
    print("TESTING: free_tier_remaining bug fix")
    print("=" * 70)
    print()
    
    # Step 1: Get initial state
    print("Step 1: Getting initial billing summary...")
    initial_state = get_billing_summary(TEST_STORE_ID)
    
    if not initial_state:
        print("✗ No billing summary found. Creating one...")
        # Create a summary if it doesn't exist
        result = await CostControlService.initialize_store_billing_summary(TEST_STORE_ID)
        print(f"  Create result: {result}")
        initial_state = get_billing_summary(TEST_STORE_ID)
    
    print(f"  Initial state:")
    print(f"    free_tier_remaining: ${initial_state['free_tier_remaining']:.2f}")
    print(f"    total_recovered_revenue: ${initial_state['total_recovered_revenue']:.2f}")
    print(f"    billable_revenue: ${initial_state['billable_revenue']:.2f}")
    print(f"    calculated_fee: ${initial_state['calculated_fee']:.2f}")
    print()
    
    # Step 2: Set free_tier_remaining to 0 to simulate exhausted free tier
    print("Step 2: Setting free_tier_remaining to $0.00...")
    if not set_free_tier_to_zero(TEST_STORE_ID):
        print("✗ Failed to set free_tier_remaining to 0")
        return False
    print()
    
    # Verify it's now 0
    state_before = get_billing_summary(TEST_STORE_ID)
    print(f"  State before test:")
    print(f"    free_tier_remaining: ${state_before['free_tier_remaining']:.2f}")
    print()
    
    # Step 3: Call update_recovered_revenue (this is where the bug was)
    print("Step 3: Calling update_recovered_revenue()...")
    print(f"  Parameters:")
    print(f"    revenue_amount: ${TEST_REVENUE_AMOUNT:.2f}")
    print(f"    free_tier_used: ${TEST_FREE_TIER_USED:.2f}")
    print(f"    billable_revenue: ${TEST_BILLABLE_REVENUE:.2f}")
    print(f"    calculated_fee: ${TEST_CALCULATED_FEE:.2f}")
    print()
    
    result = await CostControlService.update_recovered_revenue(
        store_id=TEST_STORE_ID,
        revenue_amount=TEST_REVENUE_AMOUNT,
        free_tier_used=TEST_FREE_TIER_USED,
        billable_revenue=TEST_BILLABLE_REVENUE,
        calculated_fee=TEST_CALCULATED_FEE
    )
    
    print(f"  Result: {result}")
    print()
    
    # Step 4: Verify the results
    print("Step 4: Verifying results...")
    final_state = get_billing_summary(TEST_STORE_ID)
    
    print(f"  Final state:")
    print(f"    free_tier_remaining: ${final_state['free_tier_remaining']:.2f}")
    print(f"    total_recovered_revenue: ${final_state['total_recovered_revenue']:.2f}")
    print(f"    billable_revenue: ${final_state['billable_revenue']:.2f}")
    print(f"    calculated_fee: ${final_state['calculated_fee']:.2f}")
    print()
    
    # Check if the bug is fixed
    success = True
    
    # CRITICAL CHECK: free_tier_remaining should NOT be 200.00
    if final_state['free_tier_remaining'] == 200.00:
        print("✗ BUG STILL EXISTS: free_tier_remaining reset to $200.00!")
        success = False
    elif final_state['free_tier_remaining'] == 0.00:
        print("✓ BUG FIXED: free_tier_remaining correctly stayed at $0.00")
    else:
        print(f"? Unexpected value: free_tier_remaining = ${final_state['free_tier_remaining']:.2f}")
        success = False
    
    # Check other metrics updated correctly
    expected_recovered = state_before['total_recovered_revenue'] + TEST_REVENUE_AMOUNT
    expected_billable = state_before['billable_revenue'] + TEST_BILLABLE_REVENUE
    expected_fee = state_before['calculated_fee'] + TEST_CALCULATED_FEE
    
    if abs(final_state['total_recovered_revenue'] - expected_recovered) < 0.01:
        print(f"✓ total_recovered_revenue correctly increased by ${TEST_REVENUE_AMOUNT:.2f}")
    else:
        print(f"✗ total_recovered_revenue incorrect: expected ${expected_recovered:.2f}, got ${final_state['total_recovered_revenue']:.2f}")
        success = False
    
    if abs(final_state['billable_revenue'] - expected_billable) < 0.01:
        print(f"✓ billable_revenue correctly increased by ${TEST_BILLABLE_REVENUE:.2f}")
    else:
        print(f"✗ billable_revenue incorrect: expected ${expected_billable:.2f}, got ${final_state['billable_revenue']:.2f}")
        success = False
    
    if abs(final_state['calculated_fee'] - expected_fee) < 0.01:
        print(f"✓ calculated_fee correctly increased by ${TEST_CALCULATED_FEE:.2f}")
    else:
        print(f"✗ calculated_fee incorrect: expected ${expected_fee:.2f}, got ${final_state['calculated_fee']:.2f}")
        success = False
    
    print()
    print("=" * 70)
    if success:
        print("✓ ALL TESTS PASSED - Bug is fixed!")
    else:
        print("✗ TESTS FAILED - Bug still exists or other issues found")
    print("=" * 70)
    
    return success


def restore_original_values(original_state):
    """Restore original values after test."""
    print()
    print("Cleaning up: Restoring original values...")
    with Session(engine) as session:
        from datetime import date
        start_of_month = datetime(date.today().year, date.today().month, 1)
        
        summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == TEST_STORE_ID,
            StoreBillingSummary.billing_period_start == start_of_month
        ).first()
        
        if summary and original_state:
            summary.free_tier_remaining = original_state['free_tier_remaining']
            summary.total_recovered_revenue = original_state['total_recovered_revenue']
            summary.billable_revenue = original_state['billable_revenue']
            summary.calculated_fee = original_state['calculated_fee']
            session.commit()
            print("✓ Original values restored")


if __name__ == "__main__":
    # Store original state for cleanup
    original_state = get_billing_summary(TEST_STORE_ID)
    
    try:
        # Run the test
        success = asyncio.run(test_free_tier_bug_fix())
        
        # Restore original values
        restore_original_values(original_state)
        
        # Exit with appropriate code
        sys.exit(0 if success else 1)
        
    except Exception as e:
        print(f"✗ Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        
        # Try to restore even on failure
        try:
            restore_original_values(original_state)
        except:
            pass
        
        sys.exit(1)
