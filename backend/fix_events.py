"""
Fix events with future timestamps
"""

import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


def fix_events():
    """Update events with future timestamps to be in the past"""
    print("Fixing events with future timestamps...")
    
    with Session(engine) as session:
        # Update all checkout_started events to have occurred 3 hours ago
        # This handles timezone issues by setting them to a time in the past
        result = session.execute(
            text("""
                UPDATE events 
                SET occurred_at = (NOW() AT TIME ZONE 'UTC' - INTERVAL '3 hours')
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                AND event_type = 'checkout_started'
            """),
            {"customer_id": CUSTOMER_ID, "store_id": STORE_ID}
        )
        session.commit()
        print(f"✅ Updated {result.rowcount} events")
        
        # Show current events
        result = session.execute(
            text("""
                SELECT id, event_type, occurred_at, created_at
                FROM events
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                ORDER BY occurred_at DESC
                LIMIT 5
            """),
            {"customer_id": CUSTOMER_ID, "store_id": STORE_ID}
        )
        print("\nCurrent events:")
        for row in result.fetchall():
            print(f"  {row[1]}: {row[2]} (created: {row[3]})")


if __name__ == "__main__":
    fix_events()
