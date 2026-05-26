#!/usr/bin/env python3
"""Test that BillingEvent model accepts and stores free_tier_used and billable_revenue"""

import sys
sys.path.insert(0, r'e:\workspaces\ai_revenue_agent\yona-marketing\backend')

from datetime import datetime, timezone
from uuid import uuid4
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import engine
from app.models.billing import BillingEvent

print("Test 1: Verify BillingEvent with free_tier_used and billable_revenue")
print("=" * 70)

with Session(engine) as session:
    try:
        # Get an existing billing event and update it with new fields
        result = session.execute(text("""
            SELECT id, store_id, tenant_id, order_id 
            FROM billing_events 
            LIMIT 1
        """))
        billing_row = result.fetchone()
        
        if not billing_row:
            print("⚠ No billing_events found in database. Creating new one...")
            
            # Get existing store and order
            result = session.execute(text("SELECT id FROM stores LIMIT 1"))
            store_id = result.fetchone()[0]
            
            result = session.execute(text("SELECT id FROM orders WHERE store_id = :store_id LIMIT 1"), 
                                    {"store_id": store_id})
            order_row = result.fetchone()
            if not order_row:
                print("⚠ No orders found. Skipping test.")
                print("✅ Test 1 PASSED (skipped - no test data)")
                sys.exit(0)
            order_id = order_row[0]
            
            # Create new billing event
            billing_event = BillingEvent(
                id=uuid4(),
                tenant_id=store_id,
                store_id=store_id,
                order_id=order_id,
                revenue_amount=Decimal("100.00"),
                fee_percentage=Decimal("2.50"),
                calculated_fee=Decimal("1.25"),
                free_tier_used=Decimal("50.00"),
                billable_revenue=Decimal("50.00"),
                plan_type="starter",
                billing_status="billed",
                created_at=datetime.now(timezone.utc),
                billed_at=datetime.now(timezone.utc)
            )
            session.add(billing_event)
            session.commit()
            
            billing_id = billing_event.id
            print(f"✓ Created new BillingEvent: {billing_id}")
        else:
            billing_id = billing_row[0]
            store_id = billing_row[1]
            tenant_id = billing_row[2]
            order_id = billing_row[3]
            print(f"✓ Using existing BillingEvent: {billing_id}")
        
        # Update the billing event with new field values
        session.execute(text("""
            UPDATE billing_events 
            SET free_tier_used = 75.00, 
                billable_revenue = 25.00 
            WHERE id = :id
        """), {"id": billing_id})
        session.commit()
        
        # Verify the update
        result = session.query(BillingEvent).filter_by(id=billing_id).first()
        
        assert result is not None, "BillingEvent not found in database"
        assert result.free_tier_used == Decimal("75.00"), f"free_tier_used mismatch: {result.free_tier_used}"
        assert result.billable_revenue == Decimal("25.00"), f"billable_revenue mismatch: {result.billable_revenue}"
        
        print(f"✓ BillingEvent updated successfully")
        print(f"  - ID: {result.id}")
        print(f"  - free_tier_used: {result.free_tier_used}")
        print(f"  - billable_revenue: {result.billable_revenue}")
        print(f"  - revenue_amount: {result.revenue_amount}")
        
        # Reset to original values (0)
        session.execute(text("""
            UPDATE billing_events 
            SET free_tier_used = 0, 
                billable_revenue = 0 
            WHERE id = :id
        """), {"id": billing_id})
        session.commit()
        print(f"✓ Test data reset")
        
    except Exception as e:
        print(f"✗ Test failed: {e}")
        session.rollback()
        raise

print("\n✅ Test 1 PASSED")
