"""
Direct Integration Test for Billing Fix

This test verifies the billing fix by directly testing the metrics aggregation
without relying on Shopify API calls. It simulates a successful billing scenario.

Uses the local development database - NO MOCKS for database operations.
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
TEST_REVENUE = 500.00
TEST_FREE_TIER_USED = 200.00
TEST_BILLABLE_REVENUE = 300.00  # 500 - 200
TEST_CALCULATED_FEE = 15.00  # 5% of 300


async def test_metrics_aggregation():
    """Test that metrics aggregation correctly uses billable_revenue."""
    print("="*60)
    print("BILLING FIX DIRECT TEST")
    print("="*60)
    print(f"Test Store: {TEST_STORE_ID}")
    print(f"Test Revenue: ${TEST_REVENUE:.2f}")
    print(f"Free Tier Used: ${TEST_FREE_TIER_USED:.2f}")
    print(f"Expected Billable: ${TEST_BILLABLE_REVENUE:.2f}")
    print()
    
    today = datetime.now(timezone.utc).date()
    
    with Session(engine) as session:
        # Step 1: Check current metrics
        print("Step 1: Checking current store_metrics_daily...")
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
            print(f"   Current values:")
            print(f"     revenue_attributed: ${float(row[0]):.2f}")
            print(f"     billable_revenue:   ${float(row[1]):.2f}")
            print(f"     calculated_fee:     ${float(row[2]):.2f}")
            print(f"     net_revenue:        ${float(row[3]):.2f}")
        else:
            print("   No existing record for today")
        print()
        
        # Step 2: Directly add revenue with billable_amount
        print("Step 2: Adding revenue via MetricsAggregationService...")
        print(f"   revenue_amount: {TEST_REVENUE}")
        print(f"   billable_amount: {TEST_BILLABLE_REVENUE} (after free tier)")
        print(f"   fee_amount: {TEST_CALCULATED_FEE}")
        
        await MetricsAggregationService.add_revenue(
            store_id=uuid.UUID(TEST_STORE_ID),
            target_date=today,
            revenue_amount=Decimal(str(TEST_REVENUE)),
            billable_amount=Decimal(str(TEST_BILLABLE_REVENUE)),
            fee_amount=Decimal(str(TEST_CALCULATED_FEE))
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
        
        smd_revenue, smd_billable, smd_fee, smd_net = row
        
        print(f"\n   📊 store_metrics_daily after update:")
        print(f"     revenue_attributed: ${float(smd_revenue):.2f}")
        print(f"     billable_revenue:   ${float(smd_billable):.2f}")
        print(f"     calculated_fee:     ${float(smd_fee):.2f}")
        print(f"     net_revenue:        ${float(smd_net):.2f}")
        
        # Verify
        print(f"\n   ✅ VERIFICATION:")
        
        # Check 1: billable_revenue should be the value we passed (TEST_BILLABLE_REVENUE)
        expected_billable = TEST_BILLABLE_REVENUE
        if abs(float(smd_billable) - expected_billable) < 0.01:
            print(f"   ✓ billable_revenue correctly set to ${float(smd_billable):.2f}")
        else:
            print(f"   ❌ billable_revenue mismatch!")
            print(f"     Expected: ${expected_billable:.2f}")
            print(f"     Got: ${float(smd_billable):.2f}")
            return False
        
        # Check 2: revenue_attributed should include our TEST_REVENUE
        if float(smd_revenue) >= TEST_REVENUE:
            print(f"   ✓ revenue_attributed includes test revenue (${float(smd_revenue):.2f})")
        else:
            print(f"   ⚠ revenue_attributed (${float(smd_revenue):.2f}) seems low")
        
        # Check 3: net_revenue should be revenue - fee
        expected_net = float(smd_revenue) - float(smd_fee)
        if abs(float(smd_net) - expected_net) < 0.01:
            print(f"   ✓ net_revenue = revenue_attributed - calculated_fee")
            print(f"     ${float(smd_net):.2f} = ${float(smd_revenue):.2f} - ${float(smd_fee):.2f}")
        else:
            print(f"   ❌ net_revenue calculation error!")
            return False
        
        print(f"\n   🎉 ALL CHECKS PASSED!")
        print(f"   The fix correctly passes billable_revenue to store_metrics_daily.")
        
        return True


async def test_aggregate_daily_metrics():
    """Test the aggregate_daily_metrics method reads billable_revenue from billing_events."""
    print("\n" + "="*60)
    print("TEST: aggregate_daily_metrics reads from billing_events")
    print("="*60)
    
    # Create a test billing event
    test_order_id = uuid.uuid4()
    test_message_id = uuid.uuid4()
    test_billing_event_id = uuid.uuid4()
    
    today = datetime.now(timezone.utc).date()
    
    with Session(engine) as session:
        # Insert a test billing event
        print("Step 1: Creating test billing event...")
        session.execute(
            text("""
                INSERT INTO billing_events (
                    id, tenant_id, store_id, order_id, message_id,
                    revenue_amount, fee_percentage, calculated_fee,
                    free_tier_used, billable_revenue, plan_type,
                    attribution_window_days, billing_status, created_at
                ) VALUES (
                    :id, :tenant_id, :store_id, :order_id, :message_id,
                    :revenue_amount, :fee_percentage, :calculated_fee,
                    :free_tier_used, :billable_revenue, :plan_type,
                    :attribution_window_days, :billing_status, :created_at
                )
            """),
            {
                "id": str(test_billing_event_id),
                "tenant_id": TEST_STORE_ID,
                "store_id": TEST_STORE_ID,
                "order_id": str(test_order_id),
                "message_id": str(test_message_id),
                "revenue_amount": 750.00,
                "fee_percentage": 1.5,
                "calculated_fee": 9.75,
                "free_tier_used": 100.00,
                "billable_revenue": 650.00,  # 750 - 100 = 650
                "plan_type": "growth",
                "attribution_window_days": 7,
                "billing_status": "billed",
                "created_at": datetime.now(timezone.utc)
            }
        )
        session.commit()
        print("   ✓ Test billing event created")
        print(f"     revenue: $750.00, free_tier: $100.00, billable: $650.00")
        print()
        
        # Run aggregation
        print("Step 2: Running aggregate_daily_metrics...")
        await MetricsAggregationService.aggregate_daily_metrics(
            store_id=uuid.UUID(TEST_STORE_ID),
            target_date=today,
            session=session
        )
        session.commit()
        print("   ✓ Aggregation complete")
        print()
        
        # Verify
        print("Step 3: Verifying aggregation results...")
        result = session.execute(
            text("""
                SELECT 
                    revenue_attributed,
                    billable_revenue,
                    calculated_fee
                FROM store_metrics_daily
                WHERE store_id = :store_id AND date = :today
            """),
            {"store_id": TEST_STORE_ID, "today": today}
        )
        row = result.fetchone()
        
        if not row:
            print("   ❌ FAIL: No store_metrics_daily record found!")
            return False
        
        smd_revenue, smd_billable, smd_fee = row
        
        print(f"\n   📊 Results:")
        print(f"     revenue_attributed: ${float(smd_revenue):.2f}")
        print(f"     billable_revenue:   ${float(smd_billable):.2f}")
        print(f"     calculated_fee:     ${float(smd_fee):.2f}")
        
        # The key check: billable_revenue should be 650.00 (from billing_events)
        expected_billable = 650.00
        if abs(float(smd_billable) - expected_billable) < 0.01:
            print(f"\n   ✅ SUCCESS!")
            print(f"   billable_revenue (${float(smd_billable):.2f}) matches billing_events")
            print(f"   The fix correctly reads billable_revenue from billing_events!")
            success = True
        else:
            print(f"\n   ❌ FAIL!")
            print(f"   Expected billable_revenue: ${expected_billable:.2f}")
            print(f"   Got: ${float(smd_billable):.2f}")
            success = False
        
        # Cleanup
        print("\n   Cleaning up test billing event...")
        session.execute(
            text("DELETE FROM billing_events WHERE id = :id"),
            {"id": str(test_billing_event_id)}
        )
        session.commit()
        print("   ✓ Cleanup complete")
        
        return success


async def main():
    """Run all tests."""
    print("\n" + "="*70)
    print("BILLING FIX VERIFICATION - Using Local Development Database")
    print("="*70)
    print()
    
    # Test 1: Direct metrics aggregation
    success1 = await test_metrics_aggregation()
    
    # Test 2: Aggregate from billing_events
    success2 = await test_aggregate_daily_metrics()
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    print(f"Test 1 (Direct aggregation): {'✅ PASSED' if success1 else '❌ FAILED'}")
    print(f"Test 2 (Aggregate from billing_events): {'✅ PASSED' if success2 else '❌ FAILED'}")
    
    if success1 and success2:
        print("\n🎉 ALL TESTS PASSED! The billing fix is working correctly.")
        return 0
    else:
        print("\n❌ Some tests failed. Please review the output above.")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
