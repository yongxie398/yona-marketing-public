"""
Check final campaign status
"""

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


def check_status():
    """Check campaign status"""
    print("=" * 80)
    print("FINAL CAMPAIGN STATUS")
    print("=" * 80)
    
    with Session(engine) as session:
        # Check latest campaign execution
        result = session.execute(
            text("""
                SELECT id, decision_id, campaign_type, status, scheduled_at, executed_at, error_message
                FROM campaign_execution
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY scheduled_at DESC
                LIMIT 5
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        rows = result.fetchall()
        
        print("\nRecent Campaign Executions:")
        if rows:
            for row in rows:
                print(f"\n   ID: {row[0]}")
                print(f"   Decision ID: {row[1]}")
                print(f"   Campaign: {row[2]}")
                print(f"   Status: {row[3]}")
                print(f"   Scheduled: {row[4]}")
                print(f"   Executed: {row[5]}")
                if row[6]:
                    print(f"   Error: {row[6]}")
        else:
            print("   No campaigns found")
        
        # Check messages
        result = session.execute(
            text("""
                SELECT id, status, sent_at
                FROM messages
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY sent_at DESC NULLS LAST
                LIMIT 5
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        rows = result.fetchall()
        
        print("\n\nRecent Messages:")
        if rows:
            for row in rows:
                print(f"\n   ID: {row[0]}")
                print(f"   Status: {row[1]}")
                print(f"   Sent At: {row[2]}")
        else:
            print("   No messages found")
    
    print("\n" + "=" * 80)


if __name__ == "__main__":
    check_status()
