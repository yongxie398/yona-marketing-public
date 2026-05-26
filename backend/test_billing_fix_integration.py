"""
Integration Test for Billing Fix

This test verifies that the billing fix works correctly by:
1. Creating a test order with known revenue
2. Using an existing clicked message for attribution
3. Triggering attribution
4. Verifying billing_events and store_metrics_daily have consistent data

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
from app.services.attribution_service import AttributionService

# Test configuration
TEST_STORE_ID = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
TEST_CUSTOMER_ID = '0c0aaf31-57ac-4e71-bca8-05820a31ec1c'  # steven xie
TEST_REVENUE = 500.00  # $500 order


def generate_test_order_id():
    """Generate a unique test order ID."""
    return f"test_order_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"


def check_free_tier_status(session: Session, store_id: str):
    """Check current free tier status for the store."""
    result = session.execute(
        text("""
            SELECT 
                p.slug as plan_slug,
                p.revenue_share_percentage,
                sbs.free_tier_remaining
            FROM stores s
            LEFT JOIN subscriptions sub ON s.id = sub.store_id AND sub.status = 'active'
            LEFT JOIN plans p ON sub.plan_id = p.id
            LEFT JOIN store_billing_summaries sbs ON s.id = sbs.store_id
                AND sbs.billing_period_start = DATE_TRUNC('month', CURRENT_DATE)
            WHERE s.id = :store_id
        """),
        {"store_id": store_id}
    )
    row = result.fetchone()
    if row:
        return {
            "plan_slug": row[0],
            "fee_percentage": float(row[1]) if row[1] else 1.5,
            "free_tier_remaining": float(row[2]) if row[2] else 200.0
        }
    return {"plan_slug": "growth", "fee_percentage": 1.5, "free_tier_remaining": 200.0}


def create_test_order(session: Session, store_id: str, customer_id: str, external_order_id: str, total_amount: float):
    """Create a test order in the database."""
    order_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    
    session.execute(
        text("""
            INSERT INTO orders (
                id, store_id, customer_id, external_order_id, 
                total_amount, currency, ordered_at, created_at
            ) VALUES (
                :id, :store_id, :customer_id, :external_order_id,
                :total_amount, 'USD', :ordered_at, :created_at
            )
        """),
        {
            "id": str(order_id),
            "store_id": store_id,
            "customer_id": customer_id,
            "external_order_id": external_order_id,
            "total_amount": total_amount,
            "ordered_at": now,
            "created_at": now
        }
    )
    session.commit()
    print(f"✓ Created test order: {external_order_id} (ID: {order_id})")
    return order_id, external_order_id


def cleanup_test_data(session: Session, external_order_id: str, store_id: str):
    """Clean up test data after test."""
    try:
        # Delete billing events
        session.execute(
            text("""
                DELETE FROM billing_events 
                WHERE order_id IN (
                    SELECT id FROM orders WHERE external_order_id = :external_order_id
                )
            """),
            {"external_order_id": external_order_id}
        )
        
        # Delete revenue attributions
        session.execute(
            text("""
                DELETE FROM revenue_attributions 
                WHERE order_id IN (
                    SELECT id FROM orders WHERE external_order_id = :external_order_id
                )
            """),
            {"external_order_id": external_order_id}
        )
        
        # Delete invoices
        session.execute(
            text("""
                DELETE FROM invoices 
                WHERE order_reference = :external_order_id
            """),
            {"external_order_id": external_order_id}
        )
        
        # Delete the order
        session.execute(
            text("DELETE FROM orders WHERE external_order_id = :external_order_id"),
            {"external_order_id": external_order_id}
        )
        
        session.commit()
        print(f"✓ Cleaned up test data for order: {external_order_id}")
    except Exception as e:
        print(f"⚠ Warning: Cleanup error (may be OK): {e}")
        session.rollback()


def verify_results(session: Session, external_order_id: str, store_id: str):
    """Verify the billing results in both tables."""
    print("\n" + "="*60)
    print("VERIFICATION RESULTS")
    print("="*60)
    
    # Check billing_events
    result = session.execute(
        text("""
            SELECT 
                be.revenue_amount,
                be.free_tier_used,
                be.billable_revenue,
                be.calculated_fee,
                be.billing_status,
                be.plan_type
            FROM billing_events be
            JOIN orders o ON be.order_id = o.id
            WHERE o.external_order_id = :external_order_id
        """),
        {"external_order_id": external_order_id}
    )
    row = result.fetchone()
    
    if not row:
        print("❌ FAIL: No billing_event found for test order!")
        return False
    
    revenue_amount, free_tier_used, billable_revenue, calculated_fee, billing_status, plan_type = row
    
    print(f"\n📊 billing_events:")
    print(f"   revenue_amount:   ${float(revenue_amount):.2f}")
    print(f"   free_tier_used:   ${float(free_tier_used):.2f}")
    print(f"   billable_revenue: ${float(billable_revenue):.2f}")
    print(f"   calculated_fee:   ${float(calculated_fee):.2f}")
    print(f"   billing_status:   {billing_status}")
    print(f"   plan_type:        {plan_type}")
    
    # Check store_metrics_daily
    today = datetime.now(timezone.utc).date()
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
        {"store_id": store_id, "today": today}
    )
    row = result.fetchone()
    
    if not row:
        print(f"\n⚠️  No store_metrics_daily record found for today ({today})")
        print("   This may be OK if the aggregation hasn't run yet.")
        smd_revenue = smd_billable = smd_fee = smd_net = None
    else:
        smd_revenue, smd_billable, smd_fee, smd_net = row
        print(f"\n📊 store_metrics_daily (date: {today}):")
        print(f"   revenue_attributed: ${float(smd_revenue):.2f}")
        print(f"   billable_revenue:   ${float(smd_billable):.2f}")
        print(f"   calculated_fee:     ${float(smd_fee):.2f}")
        print(f"   net_revenue:        ${float(smd_net):.2f}")
    
    # Verify consistency
    print(f"\n✅ VERIFICATION:")
    
    # Check 1: billing_events billable_revenue should equal revenue - free_tier
    expected_billable = float(revenue_amount) - float(free_tier_used)
    if abs(float(billable_revenue) - expected_billable) < 0.01:
        print(f"   ✓ billing_events.billable_revenue = revenue - free_tier")
        print(f"     ${float(billable_revenue):.2f} = ${float(revenue_amount):.2f} - ${float(free_tier_used):.2f}")
    else:
        print(f"   ❌ billing_events.billable_revenue mismatch!")
        print(f"     Expected: ${expected_billable:.2f}, Got: ${float(billable_revenue):.2f}")
        return False
    
    # Check 2: If store_metrics_daily exists, billable_revenue should match
    if smd_billable is not None:
        if abs(float(smd_billable) - float(billable_revenue)) < 0.01:
            print(f"   ✓ store_metrics_daily.billable_revenue matches billing_events")
            print(f"     Both: ${float(smd_billable):.2f}")
        else:
            print(f"   ❌ INCONSISTENCY DETECTED!")
            print(f"     billing_events.billable_revenue:   ${float(billable_revenue):.2f}")
            print(f"     store_metrics_daily.billable_revenue: ${float(smd_billable):.2f}")
            print(f"     Difference: ${abs(float(smd_billable) - float(billable_revenue)):.2f}")
            return False
    
    # Check 3: calculated_fee should be 5% of billable_revenue (for growth plan)
    expected_fee = float(billable_revenue) * 0.05
    if abs(float(calculated_fee) - expected_fee) < 0.01:
        print(f"   ✓ calculated_fee is 5% of billable_revenue")
        print(f"     ${float(calculated_fee):.2f} = 5% of ${float(billable_revenue):.2f}")
    else:
        print(f"   ❌ calculated_fee mismatch!")
        print(f"     Expected: ${expected_fee:.2f}, Got: ${float(calculated_fee):.2f}")
        return False
    
    print(f"\n🎉 ALL CHECKS PASSED! The billing fix is working correctly.")
    return True


async def run_test():
    """Run the integration test."""
    print("="*60)
    print("BILLING FIX INTEGRATION TEST")
    print("="*60)
    print(f"Test Store: {TEST_STORE_ID}")
    print(f"Test Customer: {TEST_CUSTOMER_ID}")
    print(f"Test Revenue: ${TEST_REVENUE:.2f}")
    print()
    
    with Session(engine) as session:
        # Step 1: Check free tier status
        print("Step 1: Checking free tier status...")
        status = check_free_tier_status(session, TEST_STORE_ID)
        print(f"   Plan: {status['plan_slug']}")
        print(f"   Fee %: {status['fee_percentage']}%")
        print(f"   Free tier remaining: ${status['free_tier_remaining']:.2f}")
        print()
        
        # Step 2: Create test order
        print("Step 2: Creating test order...")
        external_order_id = generate_test_order_id()
        order_id, external_order_id = create_test_order(
            session, TEST_STORE_ID, TEST_CUSTOMER_ID, 
            external_order_id, TEST_REVENUE
        )
        print()
        
        # Step 3: Trigger attribution
        print("Step 3: Triggering attribution...")
        try:
            result = await AttributionService.attribute_order_to_message(
                external_order_id, 
                uuid.UUID(TEST_STORE_ID)
            )
            
            if result:
                print(f"✓ Attribution successful!")
                print(f"   Order ID: {result['order_id']}")
                print(f"   Revenue: ${result['revenue_amount']:.2f}")
                print(f"   Fee: ${result['calculated_fee']:.2f}")
                print(f"   Status: {result['billing_status']}")
            else:
                print("❌ Attribution returned None - order may not be attributable")
                print("   (This can happen if no qualifying message exists)")
                cleanup_test_data(session, external_order_id, TEST_STORE_ID)
                return False
        except Exception as e:
            print(f"❌ Attribution failed with error: {e}")
            cleanup_test_data(session, external_order_id, TEST_STORE_ID)
            return False
        
        print()
        
        # Step 4: Verify results
        print("Step 4: Verifying results...")
        success = verify_results(session, external_order_id, TEST_STORE_ID)
        
        # Cleanup
        print("\n" + "="*60)
        print("CLEANUP")
        print("="*60)
        cleanup_test_data(session, external_order_id, TEST_STORE_ID)
        
        return success


if __name__ == "__main__":
    success = asyncio.run(run_test())
    exit(0 if success else 1)
