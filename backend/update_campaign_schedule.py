"""
Update campaign execution scheduled_at time
"""

import sys
import os
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

# Campaign execution ID to update
EXECUTION_ID = "b621df63-da21-45dc-a703-d164bdff3c61"

# Target scheduled time: 2026-04-01 06:30:03.707056 UTC
TARGET_SCHEDULED_AT = datetime(2026, 4, 1, 6, 30, 3, 707056, tzinfo=timezone.utc)


def update_scheduled_at():
    """Update scheduled_at to the specified datetime"""
    print("=" * 80)
    print("UPDATING CAMPAIGN EXECUTION SCHEDULED_AT")
    print("=" * 80)
    print(f"Execution ID: {EXECUTION_ID}")
    print(f"New scheduled_at: {TARGET_SCHEDULED_AT}")
    print("-" * 80)

    with Session(engine) as session:
        # First, check current state
        check_result = session.execute(
            text("""
                SELECT id, store_id, customer_id, campaign_type, status, scheduled_at
                FROM campaign_execution
                WHERE id = :execution_id
            """),
            {"execution_id": EXECUTION_ID}
        )
        current_row = check_result.fetchone()

        if not current_row:
            print(f"❌ No campaign execution found with ID: {EXECUTION_ID}")
            return False

        print(f"Current state:")
        print(f"   ID: {current_row[0]}")
        print(f"   Store ID: {current_row[1]}")
        print(f"   Customer ID: {current_row[2]}")
        print(f"   Campaign Type: {current_row[3]}")
        print(f"   Status: {current_row[4]}")
        print(f"   Current scheduled_at: {current_row[5]}")
        print()

        # Update scheduled_at
        result = session.execute(
            text("""
                UPDATE campaign_execution
                SET scheduled_at = :scheduled_at
                WHERE id = :execution_id
                RETURNING id, store_id, customer_id, campaign_type, status, scheduled_at
            """),
            {
                "execution_id": EXECUTION_ID,
                "scheduled_at": TARGET_SCHEDULED_AT
            }
        )
        row = result.fetchone()
        session.commit()

        if row:
            print(f"✅ Updated campaign execution:")
            print(f"   ID: {row[0]}")
            print(f"   Store ID: {row[1]}")
            print(f"   Customer ID: {row[2]}")
            print(f"   Campaign Type: {row[3]}")
            print(f"   Status: {row[4]}")
            print(f"   New scheduled_at: {row[5]}")
            return True
        else:
            print("❌ Failed to update campaign execution")
            return False


if __name__ == "__main__":
    success = update_scheduled_at()

    print("\n" + "=" * 80)
    if success:
        print("DONE - Campaign execution updated successfully")
    else:
        print("FAILED - Could not update campaign execution")
    print("=" * 80)

    sys.exit(0 if success else 1)
