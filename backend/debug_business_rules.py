"""
Debug business rules to see which one is blocking
"""

import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import UUID

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


async def debug_business_rules():
    """Debug which business rule is blocking"""
    print("=" * 80)
    print("DEBUGGING BUSINESS RULES")
    print("=" * 80)
    
    with Session(engine) as session:
        # Get customer
        result = session.execute(
            text("""
                SELECT id, email, first_name, last_name, email_opt_in
                FROM customers
                WHERE id = :customer_id
            """),
            {"customer_id": CUSTOMER_ID}
        )
        row = result.fetchone()
        customer = {
            "id": str(row[0]),
            "email": row[1],
            "first_name": row[2] or "Test",
            "last_name": row[3] or "Customer",
            "email_opt_in": row[4] if row[4] is not None else True
        }
        
        print(f"\nCustomer: {customer}")
        
        # Get recent events
        result = session.execute(
            text("""
                SELECT id, event_type, occurred_at, payload
                FROM events
                WHERE customer_id = :customer_id
                ORDER BY occurred_at DESC
                LIMIT 10
            """),
            {"customer_id": CUSTOMER_ID}
        )
        events = result.fetchall()
        print(f"\nRecent events count: {len(events)}")
        
        # Get checkout events
        checkout_events = [e for e in events if e[1] == "checkout_started"]
        print(f"Checkout events: {len(checkout_events)}")
        
        if checkout_events:
            trigger_event = checkout_events[0]
            print(f"\nTrigger event:")
            print(f"  Event type: {trigger_event[1]}")
            print(f"  Occurred at: {trigger_event[2]}")
            
            import json
            payload = trigger_event[3] if trigger_event[3] else {}
            if isinstance(payload, str):
                payload = json.loads(payload)
            print(f"  Payload keys: {list(payload.keys()) if payload else []}")
            
            # Calculate cart value
            cart_value = 0
            if "line_items" in payload:
                for item in payload["line_items"]:
                    cart_value += float(item.get("price", 0)) * int(item.get("quantity", 1))
            print(f"  Cart value: ${cart_value}")
            
            # Check timestamp
            event_timestamp = trigger_event[2]
            print(f"  Event timestamp: {event_timestamp}")
            if event_timestamp:
                time_since_event = datetime.now(timezone.utc) - event_timestamp.replace(tzinfo=timezone.utc)
                print(f"  Time since event: {time_since_event}")
                print(f"  Is > 1 hour? {time_since_event > timedelta(hours=1)}")
        
        # Get email engagement
        result = session.execute(
            text("""
                SELECT 
                    COUNT(CASE WHEN opened_at IS NOT NULL THEN 1 END) as opens,
                    COUNT(CASE WHEN clicked_at IS NOT NULL THEN 1 END) as clicks
                FROM messages
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                AND sent_at >= NOW() - INTERVAL '7 days'
            """),
            {"customer_id": CUSTOMER_ID, "store_id": STORE_ID}
        )
        engagement_row = result.fetchone()
        opens_7d = engagement_row[0] or 0
        clicks_7d = engagement_row[1] or 0
        
        # Now manually check each rule
        print("\n" + "=" * 80)
        print("CHECKING EACH RULE")
        print("=" * 80)
        
        # Rule 1
        print("\nRule 1: Marketing consent")
        rule1_pass = customer.get("email_opt_in", False)
        print(f"  email_opt_in: {customer.get('email_opt_in', False)}")
        print(f"  Result: {'PASS' if rule1_pass else 'FAIL'}")
        
        # Rule 2
        print("\nRule 2: Cart value and inactivity")
        if checkout_events:
            trigger_event = checkout_events[0]
            import json
            payload = trigger_event[3] if trigger_event[3] else {}
            if isinstance(payload, str):
                payload = json.loads(payload)
            cart_value = 0
            if "line_items" in payload:
                for item in payload["line_items"]:
                    cart_value += float(item.get("price", 0)) * int(item.get("quantity", 1))
            print(f"  Cart value: ${cart_value} (threshold: $10)")
            print(f"  Cart value >= $10: {cart_value >= 10}")
            
            event_timestamp = trigger_event[2]
            if event_timestamp:
                time_since_event = datetime.now(timezone.utc) - event_timestamp.replace(tzinfo=timezone.utc)
                print(f"  Time since event: {time_since_event}")
                print(f"  Is > 1 hour? {time_since_event > timedelta(hours=1)}")
                rule2_pass = cart_value >= 10 and time_since_event > timedelta(hours=1)
            else:
                print(f"  No timestamp found!")
                rule2_pass = cart_value >= 10
            print(f"  Result: {'PASS' if rule2_pass else 'FAIL'}")
        else:
            print("  No checkout events found!")
            rule2_pass = False
        
        # Rule 3 (not applicable for checkout_abandonment)
        print("\nRule 3: Product views (not applicable for checkout_abandonment)")
        print(f"  Result: PASS (skipped)")
        
        # Rule 4
        print("\nRule 4: Email engagement")
        total_engagement = opens_7d + clicks_7d
        print(f"  Opens (7d): {opens_7d}")
        print(f"  Clicks (7d): {clicks_7d}")
        print(f"  Total engagement: {total_engagement} (threshold: 5)")
        print(f"  Total <= 5: {total_engagement <= 5}")
        rule4_pass = total_engagement <= 5
        print(f"  Result: {'PASS' if rule4_pass else 'FAIL'}")
        
        print("\n" + "=" * 80)
        print("SUMMARY")
        print("=" * 80)
        if not rule1_pass:
            print("❌ Rule 1 (Marketing consent) is FAILING")
        if not rule2_pass:
            print("❌ Rule 2 (Cart value/inactivity) is FAILING")
        if not rule4_pass:
            print("❌ Rule 4 (Email engagement) is FAILING")
        
        if rule1_pass and rule2_pass and rule4_pass:
            print("✅ All rules PASS - campaign should be sent!")


if __name__ == "__main__":
    asyncio.run(debug_business_rules())
