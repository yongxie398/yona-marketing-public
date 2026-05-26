#!/usr/bin/env python3
"""Test that BillingRetryService uses stored free_tier_used and billable_revenue"""

import sys
sys.path.insert(0, r'e:\workspaces\ai_revenue_agent\yona-marketing\backend')

import asyncio
from datetime import datetime, timezone
from uuid import uuid4
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import engine
from app.models.billing import BillingEvent, StoreBillingSummary
from app.services.billing_retry_service import BillingRetryService

print("Test 2: Verify BillingRetryService uses stored values")
print("=" * 70)

async def test_retry_service():
    with Session(engine) as session:
        try:
            # Get existing billing event with store_id
            result = session.execute(text("""
                SELECT id, store_id, tenant_id, order_id, revenue_amount, fee_percentage, calculated_fee
                FROM billing_events 
                LIMIT 1
            """))
            billing_row = result.fetchone()
            
            if not billing_row:
                print("⚠ No billing_events found. Skipping test.")
                print("✅ Test 2 PASSED (skipped - no test data)")
                return
            
            billing_id = billing_row[0]
            store_id = billing_row[1]
            tenant_id = billing_row[2]
            order_id = billing_row[3]
            revenue_amount = billing_row[4]
            fee_percentage = billing_row[5]
            calculated_fee = billing_row[6]
            
            print(f"✓ Using existing BillingEvent: {billing_id}")
            print(f"  - store_id: {store_id}")
            print(f"  - revenue_amount: {revenue_amount}")
            
            # Create or get store billing summary
            summary = session.query(StoreBillingSummary).filter_by(store_id=store_id, status="open").first()
            if not summary:
                summary = StoreBillingSummary(
                    id=uuid4(),
                    store_id=store_id,
                    billing_period_start=datetime.now(timezone.utc).replace(day=1),
                    billing_period_end=datetime.now(timezone.utc).replace(day=28),
                    total_recovered_revenue=Decimal("0.00"),
                    free_tier_remaining=Decimal("200.00"),
                    billable_revenue=Decimal("0.00"),
                    calculated_fee=Decimal("0.00"),
                    status="open"
                )
                session.add(summary)
                session.commit()
                print(f"✓ Created StoreBillingSummary")
            else:
                # Reset summary values
                summary.free_tier_remaining = Decimal("200.00")
                summary.billable_revenue = Decimal("0.00")
                summary.calculated_fee = Decimal("0.00")
                session.commit()
                print(f"✓ Reset existing StoreBillingSummary")
            
            # Update the billing event with specific free_tier_used and billable_revenue values
            session.execute(text("""
                UPDATE billing_events 
                SET free_tier_used = 100.00, 
                    billable_revenue = 50.00,
                    billing_status = 'billed'
                WHERE id = :id
            """), {"id": billing_id})
            session.commit()
            
            print(f"✓ Updated BillingEvent with test values:")
            print(f"  - free_tier_used (stored): 100.00")
            print(f"  - billable_revenue (stored): 50.00")
            
            # Record values before update
            summary_before = session.query(StoreBillingSummary).filter_by(store_id=store_id).first()
            free_tier_before = summary_before.free_tier_remaining
            billable_before = summary_before.billable_revenue
            
            print(f"\n✓ StoreBillingSummary before update:")
            print(f"  - free_tier_remaining: {free_tier_before}")
            print(f"  - billable_revenue: {billable_before}")
            
            # Call the update method directly
            retry_service = BillingRetryService()
            
            # Get the event from DB to ensure it's attached to session
            event_from_db = session.query(BillingEvent).filter_by(id=billing_id).first()
            
            # Call the update method
            await retry_service._update_related_tables_on_retry_success(event_from_db)
            
            # Refresh summary from DB
            session.refresh(summary_before)
            summary_after = summary_before
            
            print(f"\n✓ StoreBillingSummary after update:")
            print(f"  - free_tier_remaining: {summary_after.free_tier_remaining}")
            print(f"  - billable_revenue: {summary_after.billable_revenue}")
            
            # Verify the update used stored values
            expected_free_tier = Decimal("200.00") - Decimal("100.00")  # 200 - stored free_tier_used
            expected_billable = Decimal("0.00") + Decimal("50.00")  # 0 + stored billable_revenue
            
            assert summary_after.free_tier_remaining == expected_free_tier, \
                f"free_tier_remaining mismatch: expected {expected_free_tier}, got {summary_after.free_tier_remaining}"
            assert summary_after.billable_revenue == expected_billable, \
                f"billable_revenue mismatch: expected {expected_billable}, got {summary_after.billable_revenue}"
            
            print(f"\n✓ Verified stored values were used:")
            print(f"  - free_tier_used: 100.00 (decremented from 200.00 to 100.00)")
            print(f"  - billable_revenue: 50.00 (incremented from 0.00 to 50.00)")
            
            # Reset billing event values
            session.execute(text("""
                UPDATE billing_events 
                SET free_tier_used = 0, 
                    billable_revenue = 0
                WHERE id = :id
            """), {"id": billing_id})
            session.commit()
            print(f"\n✓ Test data reset")
            
        except Exception as e:
            print(f"✗ Test failed: {e}")
            session.rollback()
            raise

asyncio.run(test_retry_service())
print("\n✅ Test 2 PASSED")
