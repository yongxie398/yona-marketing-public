"""
Check campaign status and trigger new campaign if needed
"""

import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import uuid4, UUID

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


def check_status():
    """Check current campaign status"""
    print("=" * 80)
    print("CHECKING CAMPAIGN STATUS")
    print("=" * 80)
    
    with Session(engine) as session:
        # Check latest campaign execution
        result = session.execute(
            text("""
                SELECT id, campaign_type, status, scheduled_at, executed_at, error_message
                FROM campaign_execution
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY scheduled_at DESC
                LIMIT 3
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        rows = result.fetchall()
        
        print("\nRecent Campaign Executions:")
        if rows:
            for row in rows:
                print(f"\n   ID: {row[0]}")
                print(f"   Campaign: {row[1]}")
                print(f"   Status: {row[2]}")
                print(f"   Scheduled: {row[3]}")
                print(f"   Executed: {row[4]}")
                if row[5]:
                    print(f"   Error: {row[5]}")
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
                LIMIT 3
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        rows = result.fetchall()
        
        print("\nRecent Messages:")
        if rows:
            for row in rows:
                print(f"\n   ID: {row[0]}")
                print(f"   Status: {row[1]}")
                print(f"   Sent At: {row[2]}")
        else:
            print("   No messages found")


async def clear_and_trigger():
    """Clear deduplication and trigger new campaign"""
    print("\n" + "=" * 80)
    print("CLEARING DEDUPLICATION & TRIGGERING NEW CAMPAIGN")
    print("=" * 80)
    
    with Session(engine) as session:
        # Clear campaign triggers
        result = session.execute(
            text("""
                DELETE FROM campaign_triggers
                WHERE customer_id = :customer_id
                AND store_id = :store_id
            """),
            {"customer_id": CUSTOMER_ID, "store_id": STORE_ID}
        )
        session.commit()
        print(f"✅ Cleared {result.rowcount} campaign triggers")
    
    # Now trigger new campaign
    from app.models.event import EventCreateInternal
    from app.services.database_service import DatabaseService
    from app.services.ai_decision_engine import AIDecisionEngine
    from app.services.ai_service import AIService
    from app.services.campaign_scheduler import campaign_scheduler
    
    # Get customer info
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT email, first_name, last_name
                FROM customers
                WHERE id = :customer_id
            """),
            {"customer_id": CUSTOMER_ID}
        )
        row = result.fetchone()
        customer = {
            "email": row[0],
            "first_name": row[1] or "Test",
            "last_name": row[2] or "Customer"
        }
    
    # Create event
    payload = {
        "customer": {
            "id": CUSTOMER_ID,
            "email": customer["email"],
            "first_name": customer["first_name"],
            "last_name": customer["last_name"]
        },
        "line_items": [
            {
                "id": "item_1",
                "product_id": "prod_123",
                "title": "Premium Yoga Mat",
                "quantity": 1,
                "price": "59.99"
            }
        ],
        "total_price": "59.99",
        "currency": "USD",
        "abandoned_checkout_url": f"https://yona-prod.myshopify.com/checkouts/{uuid4()}",
        "checkout_id": str(uuid4())
    }
    
    event_data = EventCreateInternal(
        store_id=UUID(STORE_ID),
        customer_id=UUID(CUSTOMER_ID),
        event_type="checkout_started",
        occurred_at=datetime.now(timezone.utc) - timedelta(hours=2),
        payload=payload
    )
    
    print("\n📝 Creating checkout_started event...")
    event_record = await DatabaseService.create_event(event_data)
    print(f"✅ Event created: {event_record.id}")
    
    # Process through AI decision engine
    print("\n🤖 Processing through AI decision engine...")
    decision_engine = AIDecisionEngine(DatabaseService, AIService())
    decision = await decision_engine.process_event(event_record)
    
    if not decision or decision.get("decision_type") != "send":
        print(f"❌ Campaign skipped: {decision.get('decision_reason') if decision else 'No decision'}")
        return
    
    print(f"✅ Decision: {decision.get('campaign_type')}")
    
    # Schedule campaign
    print("\n📅 Scheduling campaign...")
    context = {
        "decision": decision,
        "event_id": str(event_record.id),
        "event_type": event_record.event_type,
        "event_payload": payload,
        "customer": customer
    }
    
    decision_id = await campaign_scheduler.schedule_campaign(
        store_id=STORE_ID,
        customer_id=CUSTOMER_ID,
        campaign_type=decision.get("campaign_type"),
        context=context,
        custom_delay_minutes=0
    )
    
    if decision_id:
        print(f"✅ Campaign scheduled: {decision_id}")
        
        # Execute immediately
        print("\n🚀 Executing campaign immediately...")
        # Get the execution ID
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id FROM campaign_execution
                    WHERE decision_id = :decision_id
                """),
                {"decision_id": decision_id}
            )
            row = result.fetchone()
            if row:
                execution_id = row[0]
                await campaign_scheduler.execute_campaign(execution_id)
                print(f"✅ Campaign executed!")
    else:
        print("❌ Failed to schedule")


async def main():
    check_status()
    await clear_and_trigger()
    check_status()


if __name__ == "__main__":
    asyncio.run(main())
