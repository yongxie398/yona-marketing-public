"""
Execute pending campaign immediately by updating scheduled_at time
"""

import asyncio
import sys
import os
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


def update_and_execute():
    """Update scheduled_at to now and execute"""
    print("=" * 80)
    print("UPDATING & EXECUTING PENDING CAMPAIGN")
    print("=" * 80)
    
    with Session(engine) as session:
        # Update scheduled_at to now
        result = session.execute(
            text("""
                UPDATE campaign_execution
                SET scheduled_at = NOW()
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                AND status = 'pending'
                RETURNING id, decision_id, campaign_type
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        row = result.fetchone()
        session.commit()
        
        if row:
            print(f"✅ Updated campaign:")
            print(f"   Execution ID: {row[0]}")
            print(f"   Decision ID: {row[1]}")
            print(f"   Campaign: {row[2]}")
            return True
        else:
            print("❌ No pending campaigns found")
            return False


async def process_campaigns():
    """Process the scheduled campaigns"""
    from app.services.campaign_scheduler import campaign_scheduler
    
    print("\n🚀 Processing campaigns...")
    await campaign_scheduler._process_scheduled_campaigns()
    print("✅ Done!")


async def main():
    if update_and_execute():
        await process_campaigns()
    
    print("\n" + "=" * 80)
    print("DONE")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
