from app.services.event_processor import EventProcessor, EventType
from app.services.database_service import DatabaseService
from app.db import engine
from sqlalchemy import text
import json

def debug_detailed_processing():
    print("=== Detailed Event Processing Debug ===")
    
    # Create event processor
    ep = EventProcessor(DatabaseService)
    
    # Test the trigger function with the exact event types we have
    test_types = ['purchase_completed', 'customer_created', 'add_to_cart', 'checkout_started', 'product_view']
    
    print("Testing trigger conditions:")
    for event_type in test_types:
        should_trigger = ep._should_trigger_decision_engine(event_type)
        print(f"  {event_type}: {'✓ TRIGGERS' if should_trigger else '✗ NO TRIGGER'}")
    
    print("\n=== Checking events that SHOULD trigger AI engine ===")
    with engine.connect() as conn:
        result = conn.execute(text('''
            SELECT id, event_type, occurred_at, payload 
            FROM events 
            WHERE event_type IN ('purchase_completed', 'add_to_cart', 'checkout_started', 'product_view')
            ORDER BY occurred_at DESC 
            LIMIT 20
        '''))
        trigger_events = result.fetchall()
        
        print(f"Found {len(trigger_events)} events that should trigger AI engine:")
        for i, event in enumerate(trigger_events):
            print(f"  {i+1}. ID: {event[0]}, Type: {event[1]}, Time: {event[2]}")
    
    print("\n=== Verifying the trigger function implementation ===")
    # Check the actual implementation
    trigger_events_list = [
        EventType.ADD_TO_CART.value,
        EventType.CHECKOUT_STARTED.value,
        EventType.PURCHASE_COMPLETED.value,
        EventType.PRODUCT_VIEW.value
    ]
    print(f"Hardcoded trigger events: {trigger_events_list}")
    
    # Test the exact mapping
    for et in trigger_events_list:
        result = ep._should_trigger_decision_engine(et)
        print(f"  _should_trigger_decision_engine('{et}') = {result}")

if __name__ == "__main__":
    debug_detailed_processing()