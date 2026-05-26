"""Check events data for store."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text
import json

def check_events():
    with engine.connect() as conn:
        # Check cart events for store
        print("=== CART EVENTS FOR STORE ===")
        result = conn.execute(text("""
            SELECT id, event_type, payload, occurred_at
            FROM events
            WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
            AND event_type LIKE '%cart%'
            ORDER BY occurred_at DESC
            LIMIT 5
        """))
        for row in result:
            event_id, event_type, payload, occurred_at = row
            print(f"\nEvent: {event_type}")
            print(f"  ID: {event_id}")
            print(f"  Time: {occurred_at}")
            if payload:
                print(f"  Payload keys: {list(payload.keys()) if isinstance(payload, dict) else 'N/A'}")
                if isinstance(payload, dict) and 'line_items' in payload:
                    print(f"  Line items: {len(payload['line_items'])}")
        
        # Check checkout events
        print("\n=== CHECKOUT EVENTS FOR STORE ===")
        result = conn.execute(text("""
            SELECT id, event_type, payload, occurred_at
            FROM events
            WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
            AND event_type LIKE '%checkout%'
            ORDER BY occurred_at DESC
            LIMIT 5
        """))
        for row in result:
            event_id, event_type, payload, occurred_at = row
            print(f"\nEvent: {event_type}")
            print(f"  ID: {event_id}")
            print(f"  Time: {occurred_at}")
            if payload:
                print(f"  Payload keys: {list(payload.keys()) if isinstance(payload, dict) else 'N/A'}")
        
        # Check order events
        print("\n=== ORDER EVENTS FOR STORE ===")
        result = conn.execute(text("""
            SELECT id, event_type, payload, occurred_at
            FROM events
            WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
            AND event_type LIKE '%order%'
            ORDER BY occurred_at DESC
            LIMIT 5
        """))
        for row in result:
            event_id, event_type, payload, occurred_at = row
            print(f"\nEvent: {event_type}")
            print(f"  ID: {event_id}")
            print(f"  Time: {occurred_at}")
            if payload:
                print(f"  Payload keys: {list(payload.keys()) if isinstance(payload, dict) else 'N/A'}")
                if isinstance(payload, dict) and 'line_items' in payload:
                    print(f"  Line items: {len(payload['line_items'])}")

check_events()
