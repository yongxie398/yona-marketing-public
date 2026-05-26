"""
Check the status of checkout abandoned campaign for store c0bd2655-f86e-4441-bf59-a7080e72f3e5
"""

import asyncio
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
    print("CHECKING CHECKOUT ABANDONED CAMPAIGN STATUS")
    print(f"Store: {STORE_ID}")
    print(f"Customer: {CUSTOMER_ID}")
    print("=" * 80)
    
    with Session(engine) as session:
        # 1. Check latest ai_decisions
        print("\n[1] Latest AI Decisions:")
        result = session.execute(
            text("""
                SELECT id, decision_type, campaign_type, scheduled_at, decision_reason, created_at
                FROM ai_decisions
                WHERE store_id = :store_id
                ORDER BY created_at DESC
                LIMIT 5
            """),
            {"store_id": STORE_ID}
        )
        rows = result.fetchall()
        if rows:
            for row in rows:
                print(f"\n   ID: {row[0]}")
                print(f"   Type: {row[1]} | Campaign: {row[2]}")
                print(f"   Scheduled: {row[3]}")
                print(f"   Created: {row[5]}")
        else:
            print("   No decisions found")
        
        # 2. Check campaign_execution
        print("\n[2] Campaign Execution Records:")
        result = session.execute(
            text("""
                SELECT id, decision_id, campaign_type, status, scheduled_at, executed_at, error_message, created_at
                FROM campaign_execution
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY created_at DESC
                LIMIT 5
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        rows = result.fetchall()
        if rows:
            for row in rows:
                print(f"\n   Execution ID: {row[0]}")
                print(f"   Decision ID: {row[1]}")
                print(f"   Campaign: {row[2]}")
                print(f"   Status: {row[3]}")
                print(f"   Scheduled: {row[4]}")
                print(f"   Executed: {row[5]}")
                if row[6]:
                    print(f"   Error: {row[6]}")
        else:
            print("   No execution records found")
        
        # 3. Check messages (with available columns)
        print("\n[3] Messages:")
        try:
            result = session.execute(
                text("""
                    SELECT id, decision_id, status, sent_at, opened_at, created_at
                    FROM messages
                    WHERE store_id = :store_id
                    AND customer_id = :customer_id
                    ORDER BY created_at DESC
                    LIMIT 5
                """),
                {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
            )
            rows = result.fetchall()
            if rows:
                for row in rows:
                    print(f"\n   Message ID: {row[0]}")
                    print(f"   Decision ID: {row[1]}")
                    print(f"   Status: {row[2]}")
                    print(f"   Sent At: {row[3]}")
                    print(f"   Opened At: {row[4]}")
                    print(f"   Created: {row[5]}")
            else:
                print("   No messages found")
        except Exception as e:
            print(f"   Error querying messages: {e}")
        
        # 4. Check campaign_triggers
        print("\n[4] Campaign Triggers:")
        result = session.execute(
            text("""
                SELECT id, event_type, campaign_type, triggered_at, cooldown_until, status
                FROM campaign_triggers
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY triggered_at DESC
                LIMIT 5
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        rows = result.fetchall()
        if rows:
            for row in rows:
                print(f"\n   Trigger ID: {row[0]}")
                print(f"   Event: {row[1]} -> {row[2]}")
                print(f"   Triggered: {row[3]}")
                print(f"   Cooldown Until: {row[4]}")
                print(f"   Status: {row[5]}")
        else:
            print("   No triggers found")
        
        # 5. Check pending scheduled campaigns
        print("\n[5] Pending Scheduled Campaigns:")
        result = session.execute(
            text("""
                SELECT id, campaign_type, status, scheduled_at, created_at
                FROM campaign_execution
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                AND status = 'pending'
                ORDER BY scheduled_at
                LIMIT 5
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        rows = result.fetchall()
        if rows:
            for row in rows:
                print(f"\n   ID: {row[0]}")
                print(f"   Campaign: {row[1]}")
                print(f"   Status: {row[2]}")
                print(f"   Scheduled: {row[3]}")
        else:
            print("   No pending campaigns")
    
    print("\n" + "=" * 80)
    print("ANALYSIS")
    print("=" * 80)
    print("""
Looking at the data:
1. AI Decisions are being created for checkout_abandonment
2. Campaign Execution records show some failures with "No context data found"
3. The scheduler may not be processing pending campaigns

To trigger the campaign immediately, you can:
1. Restart the scheduler service
2. Manually trigger the scheduler API
3. Check if there are any pending campaigns in the queue
""")


if __name__ == "__main__":
    check_status()
