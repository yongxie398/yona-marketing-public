#!/usr/bin/env python3
"""Test script to verify first month free calculation fix"""

import asyncio
import os
import sys
from datetime import datetime, timezone

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.attribution_service import AttributionService
from app.db import SessionLocal
from sqlalchemy import text

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"

async def test_attribution_service():
    """Test AttributionService.get_first_month_free_status"""
    print("\n" + "="*60)
    print("Test 1: AttributionService.get_first_month_free_status()")
    print("="*60)

    status = await AttributionService.get_first_month_free_status(STORE_ID)

    print(f"Store ID: {STORE_ID}")
    print(f"First Month Free: {status['first_month_free']}")
    print(f"Days Remaining: {status['days_remaining']}")
    print(f"Plan: {status['plan']}")
    print(f"Subscription Started (period_start): {status['subscription_started']}")

    return status

def test_database_query():
    """Test direct database query"""
    print("\n" + "="*60)
    print("Test 2: Direct Database Query")
    print("="*60)

    with SessionLocal() as session:
        # Query with current_period_start (new logic)
        result = session.execute(
            text("""
                SELECT p.slug, p.first_month_free, sub.current_period_start, sub.created_at
                FROM stores s
                LEFT JOIN subscriptions sub ON s.id = sub.store_id AND sub.status = 'active'
                LEFT JOIN plans p ON sub.plan_id = p.id
                WHERE s.id = :store_id
            """),
            {"store_id": STORE_ID}
        )
        row = result.fetchone()

        if row:
            plan_slug, first_month_free, period_start, created_at = row
            print(f"Plan: {plan_slug}")
            print(f"First Month Free: {first_month_free}")
            print(f"Current Period Start: {period_start}")
            print(f"Created At: {created_at}")

            if period_start:
                days_since = (datetime.now(timezone.utc) - period_start).days
                days_remaining = max(0, 30 - days_since)
                print(f"Days Since Period Start: {days_since}")
                print(f"Days Remaining (calculated): {days_remaining}")

            if created_at:
                days_since_created = (datetime.now(timezone.utc) - created_at).days
                days_remaining_created = max(0, 30 - days_since_created)
                print(f"Days Since Created: {days_since_created}")
                print(f"Days Remaining (if using created_at): {days_remaining_created}")

        return row

async def main():
    print("\n" + "="*60)
    print("Testing First Month Free Calculation Fix")
    print("="*60)
    print(f"Current Time: {datetime.now(timezone.utc).isoformat()}")
    print(f"Store ID: {STORE_ID}")

    # Test 1: AttributionService
    status = await test_attribution_service()

    # Test 2: Database Query
    db_row = test_database_query()

    # Summary
    print("\n" + "="*60)
    print("Test Summary")
    print("="*60)

    if status['first_month_free']:
        print(f"✅ First month free is ACTIVE")
        print(f"✅ Days remaining: {status['days_remaining']}")

        # Verify the calculation is based on current_period_start
        if db_row:
            _, _, period_start, created_at = db_row
            if period_start:
                expected_days = max(0, 30 - (datetime.now(timezone.utc) - period_start).days)
                if abs(status['days_remaining'] - expected_days) <= 1:
                    print(f"✅ Days remaining calculation is CORRECT (based on current_period_start)")
                else:
                    print(f"❌ Days remaining calculation seems incorrect")
                    print(f"   Expected: ~{expected_days}, Got: {status['days_remaining']}")
    else:
        print("⚠️ First month free is NOT active")

    print("\n" + "="*60)

if __name__ == "__main__":
    asyncio.run(main())
