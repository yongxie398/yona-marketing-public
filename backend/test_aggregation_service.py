#!/usr/bin/env python3
"""Test 3: MetricsAggregationService.aggregate_daily_metrics"""

import sys
import asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.metrics_aggregation_service import MetricsAggregationService

def test_aggregation_service():
    print("=" * 60)
    print("TEST 3: MetricsAggregationService.aggregate_daily_metrics")
    print("=" * 60)
    
    # Get a real store_id
    with Session(engine) as session:
        result = session.execute(text("SELECT id FROM stores LIMIT 1"))
        store_id = result.scalar()
        print(f"\nUsing store_id: {store_id}")
    
    yesterday = date.today() - timedelta(days=1)
    print(f"Testing date: {yesterday}")
    
    # Get expected values from source tables
    print("\n--- Source Table Data ---")
    with Session(engine) as session:
        # Check billing_events
        be_result = session.execute(
            text("""
                SELECT COALESCE(SUM(revenue_amount), 0.00),
                       COALESCE(SUM(calculated_fee), 0.00)
                FROM billing_events 
                WHERE store_id = :store_id AND DATE(created_at) = :date
            """),
            {"store_id": store_id, "date": yesterday}
        )
        be_row = be_result.fetchone()
        expected_revenue = be_row[0] if be_row else Decimal("0.00")
        expected_fee = be_row[1] if be_row else Decimal("0.00")
        print(f"  billing_events revenue: {expected_revenue}")
        print(f"  billing_events fee: {expected_fee}")
        
        # Check store_billing_summaries
        sbs_result = session.execute(
            text("""
                SELECT COALESCE(SUM(ai_messages_sent), 0),
                       COALESCE(SUM(emails_sent), 0),
                       COALESCE(SUM(ai_cost_incurred), 0.00)
                FROM store_billing_summaries 
                WHERE store_id = :store_id 
                AND DATE(billing_period_start) <= :date
                AND DATE(billing_period_end) >= :date
            """),
            {"store_id": store_id, "date": yesterday}
        )
        sbs_row = sbs_result.fetchone()
        expected_ai_messages = sbs_row[0] if sbs_row else 0
        expected_emails = sbs_row[1] if sbs_row else 0
        expected_ai_cost = sbs_row[2] if sbs_row else Decimal("0.00")
        print(f"  store_billing_summaries ai_messages: {expected_ai_messages}")
        print(f"  store_billing_summaries emails: {expected_emails}")
        print(f"  store_billing_summaries ai_cost: {expected_ai_cost}")
    
    # Run aggregation
    print("\n--- Running Aggregation ---")
    result = asyncio.run(MetricsAggregationService.aggregate_daily_metrics(
        store_id=store_id,
        target_date=yesterday
    ))
    
    print(f"✓ Aggregation completed")
    print(f"  Store: {result.store_id}")
    print(f"  Date: {result.date}")
    print(f"  Messages: {result.messages_sent}")
    print(f"  AI Messages: {result.ai_messages_sent}")
    print(f"  Emails: {result.emails_sent}")
    print(f"  Revenue: {result.revenue_attributed}")
    print(f"  Billable Revenue: {result.billable_revenue}")
    print(f"  Calculated Fee: {result.calculated_fee}")
    print(f"  AI Cost: {result.ai_cost_incurred}")
    
    # Verify data matches source tables
    print("\n--- Verification ---")
    
    # Revenue should match billing_events
    revenue_match = float(result.revenue_attributed) == float(expected_revenue)
    print(f"{'✓' if revenue_match else '✗'} Revenue matches: {result.revenue_attributed} == {expected_revenue}")
    
    # Fee should match billing_events
    fee_match = float(result.calculated_fee) == float(expected_fee)
    print(f"{'✓' if fee_match else '✗'} Fee matches: {result.calculated_fee} == {expected_fee}")
    
    # AI messages should match store_billing_summaries
    ai_messages_match = result.ai_messages_sent == expected_ai_messages
    print(f"{'✓' if ai_messages_match else '✗'} AI messages match: {result.ai_messages_sent} == {expected_ai_messages}")
    
    # Emails should match store_billing_summaries
    emails_match = result.emails_sent == expected_emails
    print(f"{'✓' if emails_match else '✗'} Emails match: {result.emails_sent} == {expected_emails}")
    
    # AI cost should match store_billing_summaries
    ai_cost_match = float(result.ai_cost_incurred) == float(expected_ai_cost)
    print(f"{'✓' if ai_cost_match else '✗'} AI cost matches: {result.ai_cost_incurred} == {expected_ai_cost}")
    
    # Billable revenue should be revenue - fee
    expected_billable = float(expected_revenue) - float(expected_fee)
    billable_match = abs(float(result.billable_revenue) - expected_billable) < 0.01
    print(f"{'✓' if billable_match else '✗'} Billable revenue correct: {result.billable_revenue} ≈ {expected_billable}")
    
    all_passed = all([
        revenue_match, fee_match, ai_messages_match, 
        emails_match, ai_cost_match, billable_match
    ])
    
    print("\n" + "=" * 60)
    if all_passed:
        print("TEST 3 PASSED: Aggregation data matches source tables")
    else:
        print("TEST 3 FAILED: Some data doesn't match source tables")
    print("=" * 60)
    
    return all_passed

if __name__ == "__main__":
    try:
        success = test_aggregation_service()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ TEST 3 FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
