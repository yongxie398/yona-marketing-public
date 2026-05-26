from app.services.event_processor import EventProcessor
from app.services.database_service import DatabaseService
from datetime import datetime

def debug_event_processing():
    print("=== Debug Event Processing ===")
    
    # Create event processor
    ep = EventProcessor(DatabaseService)
    
    # Check if purchase_completed triggers the decision engine
    should_trigger = ep._should_trigger_decision_engine('purchase_completed')
    print(f"Does 'purchase_completed' trigger decision engine? {should_trigger}")
    
    # Let's also check the actual events in the database to see what types exist
    print("\n=== Checking existing events ===")
    from app.db import engine
    from sqlalchemy import text
    
    with engine.connect() as conn:
        result = conn.execute(text('SELECT id, event_type, occurred_at, payload FROM events ORDER BY occurred_at DESC LIMIT 10'))
        events = result.fetchall()
        
        print(f"Found {len(events)} events in database:")
        for i, event in enumerate(events):
            print(f"  {i+1}. ID: {event[0]}, Type: {event[1]}, Time: {event[2]}")
            # Print a brief summary of payload
            payload = event[3]
            if isinstance(payload, dict):
                print(f"     Payload keys: {list(payload.keys())[:5]}")  # Show first 5 keys
            else:
                print(f"     Payload type: {type(payload)}")
            print()

if __name__ == "__main__":
    debug_event_processing()