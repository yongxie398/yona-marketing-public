#!/usr/bin/env python3
"""Test 4: Real-time Increment Operations"""

import sys
import asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from datetime import date
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.models.store_metrics_daily_sqlalchemy import StoreMetricsDailySQL
from app.services.metrics_aggregation_service import MetricsAggregationService

def test_increment_operations():
    print("=" * 60)
    print("TEST 4: Real-time Increment Operations")
    print("=" * 60)
    
    # Get a real store_id
    with Session(engine) as session:
        result = session.execute(text("SELECT id FROM stores LIMIT 1"))
        store_id = result.scalar()
        print(f"\nUsing store_id: {store_id}")
    
    today = date.today()
    print(f"Testing date: {today}")
    
    # Get or create initial record
    print("\n--- Setup: Get/Create Initial Record ---")
    with Session(engine) as session:
        initial = session.query(StoreMetricsDailySQL).filter_by(
            store_id=store_id, date=today
        ).first()
        
        if not initial:
            initial = StoreMetricsDailySQL(
                store_id=store_id,
                date=today,
                messages_sent=0,
                emails_sent=0,
                ai_messages_sent=0,
                revenue_attributed=Decimal("0.00"),
                billable_revenue=Decimal("0.00"),
                calculated_fee=Decimal("0.00"),
                ai_cost_incurred=Decimal("0.00"),
                product_views=0,
                cart_adds=0
            )
            session.add(initial)
            session.commit()
            print("✓ Created new record")
        else:
            print("✓ Using existing record")
        
        initial_messages = initial.ai_messages_sent
        initial_emails = initial.emails_sent
        initial_revenue = initial.revenue_attributed
        initial_fee = initial.calculated_fee
        
        print(f"  Initial AI messages: {initial_messages}")
        print(f"  Initial emails: {initial_emails}")
        print(f"  Initial revenue: {initial_revenue}")
        print(f"  Initial fee: {initial_fee}")
    
    # Test increment AI message count
    print("\n--- Test: Increment AI Message Count ---")
    asyncio.run(MetricsAggregationService.increment_message_count(
        store_id=store_id,
        target_date=today,
        message_type="ai"
    ))
    print("✓ Incremented AI message count")
    
    # Test increment email count
    print("\n--- Test: Increment Email Count ---")
    asyncio.run(MetricsAggregationService.increment_message_count(
        store_id=store_id,
        target_date=today,
        message_type="email"
    ))
    print("✓ Incremented email count")
    
    # Test add revenue
    print("\n--- Test: Add Revenue ---")
    asyncio.run(MetricsAggregationService.add_revenue(
        store_id=store_id,
        target_date=today,
        revenue_amount=Decimal("100.00"),
        billable_amount=Decimal("95.00"),
        fee_amount=Decimal("5.00")
    ))
    print("✓ Added revenue")
    
    # Verify increments
    print("\n--- Verification ---")
    with Session(engine) as session:
        updated = session.query(StoreMetricsDailySQL).filter_by(
            store_id=store_id, date=today
        ).first()
        
        # Check AI messages incremented
        ai_messages_match = updated.ai_messages_sent == initial_messages + 1
        print(f"{'✓' if ai_messages_match else '✗'} AI messages: {updated.ai_messages_sent} == {initial_messages} + 1")
        
        # Check emails incremented
        emails_match = updated.emails_sent == initial_emails + 1
        print(f"{'✓' if emails_match else '✗'} Emails: {updated.emails_sent} == {initial_emails} + 1")
        
        # Check revenue added
        revenue_match = float(updated.revenue_attributed) == float(initial_revenue + Decimal("100.00"))
        print(f"{'✓' if revenue_match else '✗'} Revenue: {updated.revenue_attributed} == {initial_revenue} + 100.00")
        
        # Check fee added
        fee_match = float(updated.calculated_fee) == float(initial_fee + Decimal("5.00"))
        print(f"{'✓' if fee_match else '✗'} Fee: {updated.calculated_fee} == {initial_fee} + 5.00")
        
        # Check billable revenue
        expected_billable = float(initial_revenue + Decimal("95.00"))
        billable_match = abs(float(updated.billable_revenue) - expected_billable) < 0.01
        print(f"{'✓' if billable_match else '✗'} Billable: {updated.billable_revenue} ≈ {expected_billable}")
    
    all_passed = all([
        ai_messages_match, emails_match, revenue_match, fee_match, billable_match
    ])
    
    print("\n" + "=" * 60)
    if all_passed:
        print("TEST 4 PASSED: Increment operations work correctly")
    else:
        print("TEST 4 FAILED: Some increments didn't work")
    print("=" * 60)
    
    return all_passed

if __name__ == "__main__":
    try:
        success = test_increment_operations()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ TEST 4 FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
