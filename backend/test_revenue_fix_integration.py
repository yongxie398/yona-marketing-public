"""
Integration test for revenue double counting fix.
Uses local development database (no mocking).
"""

import asyncio
import uuid
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.models.billing import BillingEvent as BillingEventSQL
from app.services.billing_retry_service import billing_retry_service
from app.services.metrics_aggregation_service import MetricsAggregationService
from app.db import engine

# Test configuration
TEST_STORE_ID = uuid.UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
TEST_CUSTOMER_ID = uuid.UUID('0c0aaf31-57ac-4e71-bca8-05820a31ec1c')
TEST_TENANT_ID = uuid.UUID('ee0f1fd7-11d1-464c-a8e5-16e27a6b439e')
TEST_ORDER_ID = uuid.uuid4()
TEST_BILLING_EVENT_ID = uuid.uuid4()
TEST_EXTERNAL_ORDER_ID = f'test_revenue_fix_{datetime.now().strftime("%Y%m%d_%H%M%S")}'


async def step_1_record_initial_state():
    """Step 1: Record initial store_metrics_daily state."""
    print("\n=== Step 1: Recording Initial State ===")
    
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT revenue_attributed, billable_revenue, calculated_fee
                FROM store_metrics_daily
                WHERE store_id = :store_id AND date = CURRENT_DATE
            """),
            {"store_id": str(TEST_STORE_ID)}
        ).fetchone()
        
        if result:
            initial_revenue = float(result[0])
            print(f"Initial revenue_attributed: ${initial_revenue}")
            print(f"Initial billable_revenue: ${float(result[1])}")
            print(f"Initial calculated_fee: ${float(result[2])}")
        else:
            initial_revenue = 0.0
            print("No existing record for today, starting from $0")
        
        return initial_revenue


async def step_2_create_test_order():
    """Step 2: Create test order."""
    print("\n=== Step 2: Creating Test Order ===")
    
    with Session(engine) as session:
        # Clean up any existing test data
        session.execute(
            text("""
                DELETE FROM billing_events 
                WHERE order_id IN (
                    SELECT id FROM orders WHERE external_order_id LIKE 'test_revenue_fix_%'
                )
            """)
        )
        session.execute(
            text("DELETE FROM orders WHERE external_order_id LIKE 'test_revenue_fix_%'")
        )
        session.commit()
        
        # Create test order
        session.execute(
            text("""
                INSERT INTO orders (id, store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at)
                VALUES (:id, :store_id, :customer_id, :external_order_id, :total_amount, 'USD', NOW(), NOW())
            """),
            {
                "id": str(TEST_ORDER_ID),
                "store_id": str(TEST_STORE_ID),
                "customer_id": str(TEST_CUSTOMER_ID),
                "external_order_id": TEST_EXTERNAL_ORDER_ID,
                "total_amount": 100.00
            }
        )
        session.commit()
        
        print(f"Created test order: {TEST_ORDER_ID}")
        print(f"External order ID: {TEST_EXTERNAL_ORDER_ID}")
        print(f"Amount: $100.00")
        
        return TEST_ORDER_ID


async def step_3_create_failed_billing_event(order_id):
    """Step 3: Create billing event with failed status."""
    print("\n=== Step 3: Creating Failed Billing Event ===")
    
    with Session(engine) as session:
        session.execute(
            text("""
                INSERT INTO billing_events (
                    id, tenant_id, store_id, order_id, revenue_amount, fee_percentage,
                    calculated_fee, billing_status, retry_count, metrics_updated, created_at, billed_at, plan_type
                )
                VALUES (
                    :id, :tenant_id, :store_id, :order_id, :revenue_amount, 5.00,
                    5.00, 'failed', 0, false, NOW(), NOW(), 'growth'
                )
            """),
            {
                "id": str(TEST_BILLING_EVENT_ID),
                "tenant_id": str(TEST_TENANT_ID),
                "store_id": str(TEST_STORE_ID),
                "order_id": str(order_id),
                "revenue_amount": 100.00
            }
        )
        session.commit()
        
        print(f"Created billing event: {TEST_BILLING_EVENT_ID}")
        print(f"Status: failed")
        print(f"metrics_updated: false")
        
        return TEST_BILLING_EVENT_ID


async def step_4_verify_no_metrics_update(initial_revenue):
    """Step 4: Verify metrics NOT updated for failed billing."""
    print("\n=== Step 4: Verifying No Metrics Update on Failure ===")
    
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT revenue_attributed
                FROM store_metrics_daily
                WHERE store_id = :store_id AND date = CURRENT_DATE
            """),
            {"store_id": str(TEST_STORE_ID)}
        ).fetchone()
        
        current_revenue = float(result[0]) if result else 0.0
        
        if abs(current_revenue - initial_revenue) < 0.01:
            print(f"✓ PASS: Revenue unchanged at ${current_revenue}")
            print("  (Failed billing correctly did NOT update metrics)")
        else:
            print(f"✗ FAIL: Revenue changed from ${initial_revenue} to ${current_revenue}")
            print("  (Failed billing should NOT update metrics)")
        
        return current_revenue


async def step_5_run_billing_retry():
    """Step 5: Run billing retry service."""
    print("\n=== Step 5: Running Billing Retry Service ===")
    
    # Get the billing event
    with Session(engine) as session:
        billing_event = session.get(BillingEventSQL, TEST_BILLING_EVENT_ID)
        
        if not billing_event:
            print(f"✗ FAIL: Billing event {TEST_BILLING_EVENT_ID} not found")
            return False
        
        print(f"Before retry:")
        print(f"  billing_status: {billing_event.billing_status}")
        print(f"  metrics_updated: {billing_event.metrics_updated}")
        print(f"  retry_count: {billing_event.retry_count}")
        
        # Simulate successful retry by updating status to "charged"
        # (In real scenario, this would call Shopify API)
        billing_event.billing_status = "charged"
        billing_event.retry_count = 1
        session.commit()
        
        print(f"\nSimulated retry success:")
        print(f"  billing_status: charged")
        print(f"  retry_count: 1")
        
        # Now call _update_related_tables_on_retry_success
        print(f"\nCalling _update_related_tables_on_retry_success...")
        await billing_retry_service._update_related_tables_on_retry_success(billing_event)
        
        # Refresh to get updated values
        session.refresh(billing_event)
        
        print(f"\nAfter _update_related_tables_on_retry_success:")
        print(f"  billing_status: {billing_event.billing_status}")
        print(f"  metrics_updated: {billing_event.metrics_updated}")
        
        return billing_event.metrics_updated


async def step_6_verify_metrics_updated_once(initial_revenue):
    """Step 6: Verify metrics updated exactly once."""
    print("\n=== Step 6: Verifying Metrics Updated Once ===")
    
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT revenue_attributed
                FROM store_metrics_daily
                WHERE store_id = :store_id AND date = CURRENT_DATE
            """),
            {"store_id": str(TEST_STORE_ID)}
        ).fetchone()
        
        current_revenue = float(result[0]) if result else 0.0
        expected_revenue = initial_revenue + 100.00
        
        if abs(current_revenue - expected_revenue) < 0.01:
            print(f"✓ PASS: Revenue increased by exactly $100.00")
            print(f"  Before: ${initial_revenue}")
            print(f"  After: ${current_revenue}")
            print(f"  Expected: ${expected_revenue}")
        else:
            print(f"✗ FAIL: Revenue did not increase by exactly $100.00")
            print(f"  Before: ${initial_revenue}")
            print(f"  After: ${current_revenue}")
            print(f"  Expected: ${expected_revenue}")
        
        return current_revenue


async def step_7_test_idempotency(current_revenue):
    """Step 7: Test idempotency - call again and verify no duplicate update."""
    print("\n=== Step 7: Testing Idempotency ===")
    
    with Session(engine) as session:
        billing_event = session.get(BillingEventSQL, TEST_BILLING_EVENT_ID)
        
        if not billing_event:
            print(f"✗ FAIL: Billing event not found")
            return False
        
        print(f"Before second call:")
        print(f"  metrics_updated: {billing_event.metrics_updated}")
        print(f"  revenue_attributed: ${current_revenue}")
        
        # Call _update_related_tables_on_retry_success again
        print(f"\nCalling _update_related_tables_on_retry_success again...")
        await billing_retry_service._update_related_tables_on_retry_success(billing_event)
        
        # Check if revenue changed
        result = session.execute(
            text("""
                SELECT revenue_attributed
                FROM store_metrics_daily
                WHERE store_id = :store_id AND date = CURRENT_DATE
            """),
            {"store_id": str(TEST_STORE_ID)}
        ).fetchone()
        
        new_revenue = float(result[0]) if result else 0.0
        
        if abs(new_revenue - current_revenue) < 0.01:
            print(f"✓ PASS: Revenue unchanged at ${new_revenue}")
            print("  (Duplicate call correctly skipped due to metrics_updated flag)")
        else:
            print(f"✗ FAIL: Revenue changed from ${current_revenue} to ${new_revenue}")
            print("  (Duplicate call should have been skipped)")
        
        return new_revenue


async def step_8_cleanup():
    """Step 8: Clean up test data."""
    print("\n=== Step 8: Cleaning Up Test Data ===")
    
    with Session(engine) as session:
        # Delete billing event
        session.execute(
            text("DELETE FROM billing_events WHERE id = :id"),
            {"id": str(TEST_BILLING_EVENT_ID)}
        )
        
        # Delete order
        session.execute(
            text("DELETE FROM orders WHERE id = :id"),
            {"id": str(TEST_ORDER_ID)}
        )
        
        session.commit()
        
        print(f"Deleted billing event: {TEST_BILLING_EVENT_ID}")
        print(f"Deleted order: {TEST_ORDER_ID}")
        print("✓ Cleanup complete")


async def run_all_tests():
    """Run all test steps."""
    print("=" * 60)
    print("REVENUE FIX INTEGRATION TEST")
    print("=" * 60)
    print(f"Test Store ID: {TEST_STORE_ID}")
    print(f"Test Order ID: {TEST_ORDER_ID}")
    print(f"Test Billing Event ID: {TEST_BILLING_EVENT_ID}")
    
    try:
        # Run all steps
        initial_revenue = await step_1_record_initial_state()
        order_id = await step_2_create_test_order()
        billing_event_id = await step_3_create_failed_billing_event(order_id)
        await step_4_verify_no_metrics_update(initial_revenue)
        metrics_updated = await step_5_run_billing_retry()
        current_revenue = await step_6_verify_metrics_updated_once(initial_revenue)
        final_revenue = await step_7_test_idempotency(current_revenue)
        await step_8_cleanup()
        
        # Summary
        print("\n" + "=" * 60)
        print("TEST SUMMARY")
        print("=" * 60)
        print(f"Initial Revenue: ${initial_revenue}")
        print(f"Final Revenue: ${final_revenue}")
        print(f"Increase: ${final_revenue - initial_revenue}")
        print(f"Expected Increase: $100.00")
        
        if abs((final_revenue - initial_revenue) - 100.00) < 0.01:
            print("\n✓ ALL TESTS PASSED!")
            print("  Revenue fix is working correctly.")
            print("  - Failed billing does NOT update metrics")
            print("  - Retry success updates metrics exactly once")
            print("  - Duplicate calls are prevented by metrics_updated flag")
        else:
            print("\n✗ TESTS FAILED")
            print("  Revenue increase does not match expected value")
        
        print("=" * 60)
        
    except Exception as e:
        print(f"\n✗ TEST ERROR: {e}")
        import traceback
        traceback.print_exc()
        # Try to cleanup even on error
        try:
            await step_8_cleanup()
        except:
            pass


if __name__ == "__main__":
    asyncio.run(run_all_tests())
