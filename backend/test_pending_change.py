"""Test script to debug pending plan change issue"""
import os
import sys

# Add the parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

# Database connection
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing")
engine = create_engine(DATABASE_URL)

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"

def test_subscription():
    """Test if subscription exists and has scheduled_plan_id"""
    print(f"Testing store_id: {STORE_ID}")
    print("=" * 60)

    with Session(engine) as session:
        # Query 1: Get subscription by store_id
        query = text("""
            SELECT id, store_id, plan_id, status, current_period_end,
                   scheduled_plan_id, scheduled_change_date, created_at, updated_at
            FROM subscriptions
            WHERE store_id = :store_id
        """)

        result = session.execute(query, {"store_id": STORE_ID})
        row = result.fetchone()

        if not row:
            print(f"❌ No subscription found for store {STORE_ID}")
            return

        print(f"✅ Subscription found:")
        print(f"   ID: {row.id}")
        print(f"   Store ID: {row.store_id}")
        print(f"   Plan ID: {row.plan_id}")
        print(f"   Status: {row.status}")
        print(f"   Current Period End: {row.current_period_end}")
        print(f"   Scheduled Plan ID: {row.scheduled_plan_id}")
        print(f"   Scheduled Change Date: {row.scheduled_change_date}")
        print(f"   Created At: {row.created_at}")
        print(f"   Updated At: {row.updated_at}")
        print()

        # Check if scheduled_plan_id exists
        if row.scheduled_plan_id:
            print(f"✅ scheduled_plan_id is set: {row.scheduled_plan_id}")

            # Query 2: Check if the scheduled plan exists
            plan_query = text("SELECT id, name, slug FROM plans WHERE id = :plan_id")
            plan_result = session.execute(plan_query, {"plan_id": str(row.scheduled_plan_id)})
            plan_row = plan_result.fetchone()

            if plan_row:
                print(f"✅ Scheduled plan found: {plan_row.name} ({plan_row.slug})")
            else:
                print(f"❌ Scheduled plan NOT found for id: {row.scheduled_plan_id}")
        else:
            print(f"❌ scheduled_plan_id is NULL")

        # Check status
        if row.status == "active":
            print(f"✅ Subscription status is 'active'")
        else:
            print(f"❌ Subscription status is '{row.status}', expected 'active'")

        print()
        print("=" * 60)
        print("Summary:")
        if row.scheduled_plan_id and row.status == "active":
            print("✅ All conditions met for pending change banner")
        else:
            print("❌ Conditions NOT met:")
            if not row.scheduled_plan_id:
                print("   - scheduled_plan_id is NULL")
            if row.status != "active":
                print(f"   - status is '{row.status}', not 'active'")

if __name__ == "__main__":
    test_subscription()
