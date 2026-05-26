"""
Replay a missing orders/create event for a specific Shopify order.

This script replays the orders/create event that was lost during processing,
triggering the full event pipeline including the decision engine and campaign creation.

Usage:
    python replay_order_event.py --store_id <UUID> --order_id <ShopifyOrderID>

Example:
    python replay_order_event.py --store_id c0bd2655-f86e-4441-bf59-a7080e72f3e5 --order_id 7035517468960
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from uuid import UUID

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session


async def replay_order_event(store_id: str, shopify_order_id: str):
    from app.services.event_processor import EventProcessor
    from app.services.database_service import DatabaseService

    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT payload FROM events
                WHERE store_id = :store_id
                AND payload->>'id' = :order_id
                LIMIT 1
            """),
            {"store_id": store_id, "order_id": shopify_order_id}
        )
        row = result.fetchone()
        if not row:
            print(f"ERROR: No event found with payload->>'id' = {shopify_order_id} for store {store_id}")
            return

        payload = row[0] if isinstance(row[0], dict) else json.loads(row[0])

    event_data = {
        "id": str(__import__("uuid").uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "verb": "orders/create",
        "payload": payload
    }

    print(f"Replaying orders/create event for order {shopify_order_id}...")
    print(f"  Store ID: {store_id}")
    print(f"  Customer: {payload.get('email', 'unknown')}")
    print(f"  Order total: {payload.get('total_price', 'unknown')}")

    event_processor = EventProcessor(DatabaseService)
    result = await event_processor.process_event(event_data, store_id)

    print(f"\nResult: {json.dumps(result, indent=2, default=str)}")

    if result.get("event_id"):
        print(f"\nSUCCESS: Event stored with ID: {result['event_id']}")
        print("The decision engine should now trigger a post_purchase campaign.")
    elif result.get("message") == "Duplicate event skipped":
        print(f"\nSKIPPED: {result.get('message')}")
        print("A purchase_completed event for this order already exists.")
    else:
        print(f"\nFAILED: {result}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Replay a missing orders/create event")
    parser.add_argument("--store_id", required=True, help="Store UUID")
    parser.add_argument("--order_id", required=True, help="Shopify order ID")
    args = parser.parse_args()

    asyncio.run(replay_order_event(args.store_id, args.order_id))
