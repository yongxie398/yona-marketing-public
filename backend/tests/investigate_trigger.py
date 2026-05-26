"""
Investigate why checkout_started triggers post_purchase campaign

Context ID: dcf0c233-8fd5-4b22-945d-079cc0c59e17
Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
Customer ID: 0c0aaf31-57ac-4e71-bca8-05820a31ec1c
"""

import asyncio
import sys
import os
import json
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

# IDs from the log
CONTEXT_ID = "dcf0c233-8fd5-4b22-945d-079cc0c59e17"
STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


async def investigate():
    """Investigate the trigger event and context"""
    
    print("=" * 70)
    print("Investigating: checkout_started -> post_purchase campaign")
    print("=" * 70)
    
    with Session(engine) as session:
        # 1. Get the ai_contexts record
        print("\n1. AI Contexts Record:")
        print("-" * 70)
        result = session.execute(
            text("""
                SELECT id, store_id, customer_id, trigger_event_id, context_payload, created_at
                FROM ai_contexts
                WHERE id = :context_id
            """),
            {"context_id": CONTEXT_ID}
        )
        
        row = result.fetchone()
        if row:
            print(f"Context ID: {row[0]}")
            print(f"Store ID: {row[1]}")
            print(f"Customer ID: {row[2]}")
            print(f"Trigger Event ID: {row[3]}")
            print(f"Created At: {row[5]}")
            
            # Parse context_payload
            try:
                payload = row[4]
                if isinstance(payload, str):
                    payload = json.loads(payload)
                
                print("\nContext Payload:")
                print(json.dumps(payload, indent=2))
                
                # Check trigger_event type
                trigger_event = payload.get('trigger_event', {})
                event_type = trigger_event.get('event_type', 'N/A')
                print(f"\n>>> Trigger Event Type in payload: {event_type}")
                
            except Exception as e:
                print(f"Error parsing payload: {e}")
        else:
            print("❌ Context not found")
        
        # 2. Get the trigger_event record
        print("\n\n2. Trigger Event Record:")
        print("-" * 70)
        
        # First get the trigger_event_id from context
        if row and row[3]:
            trigger_event_id = row[3]
            result = session.execute(
                text("""
                    SELECT id, event_type, payload, created_at
                    FROM trigger_events
                    WHERE id = :event_id
                """),
                {"event_id": trigger_event_id}
            )
            
            event_row = result.fetchone()
            if event_row:
                print(f"Event ID: {event_row[0]}")
                print(f"Event Type: {event_row[1]}")
                print(f"Created At: {event_row[3]}")
                
                try:
                    event_payload = event_row[2]
                    if isinstance(event_payload, str):
                        event_payload = json.loads(event_payload)
                    
                    print("\nEvent Payload:")
                    print(json.dumps(event_payload, indent=2)[:1000] + "...")
                    
                except Exception as e:
                    print(f"Error parsing event payload: {e}")
            else:
                print("❌ Trigger event not found")
        
        # 3. Check customer's recent orders
        print("\n\n3. Customer's Recent Orders:")
        print("-" * 70)
        
        result = session.execute(
            text("""
                SELECT id, name, total_price, created_at, financial_status
                FROM orders
                WHERE customer_id = :customer_id
                ORDER BY created_at DESC
                LIMIT 5
            """),
            {"customer_id": CUSTOMER_ID}
        )
        
        orders = result.fetchall()
        if orders:
            for order in orders:
                print(f"Order: {order[1]}, Total: ${order[2]}, Status: {order[4]}, Created: {order[3]}")
        else:
            print("No orders found for this customer")
        
        # 4. Check recent trigger events for this customer
        print("\n\n4. Recent Trigger Events for Customer:")
        print("-" * 70)
        
        result = session.execute(
            text("""
                SELECT id, event_type, payload, created_at
                FROM trigger_events
                WHERE customer_id = :customer_id
                ORDER BY created_at DESC
                LIMIT 10
            """),
            {"customer_id": CUSTOMER_ID}
        )
        
        events = result.fetchall()
        if events:
            for event in events:
                print(f"Event: {event[1]}, Created: {event[3]}")
                try:
                    payload = event[2]
                    if isinstance(payload, str):
                        payload = json.loads(payload)
                    # Show order info if present
                    if 'order' in payload:
                        order = payload['order']
                        print(f"  -> Order: {order.get('name', 'N/A')}, ID: {order.get('id', 'N/A')[:20]}...")
                except:
                    pass
        else:
            print("No trigger events found")
        
        # 5. Check if there's a checkout_started event that should map to post_purchase
        print("\n\n5. Analysis:")
        print("-" * 70)
        print("The log shows:")
        print("  - Trigger: checkout_started")
        print("  - Campaign: post_purchase")
        print("")
        print("This suggests either:")
        print("  a) The trigger_event_type in ai_contexts is 'checkout_started' but")
        print("     the system is incorrectly mapping it to post_purchase")
        print("  b) There's a completed order associated with this checkout")
        print("  c) The context was created for checkout_started but decision logic")
        print("     is selecting post_purchase based on other criteria")


if __name__ == "__main__":
    asyncio.run(investigate())
