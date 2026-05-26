import asyncio
from app.services.ai_decision_engine import AIDecisionEngine
from app.services.database_service import DatabaseService
from app.db import engine
from sqlalchemy import text

async def debug_decision_engine():
    print("=== Async Debug Decision Engine ===")
    
    # Create services
    decision_engine = AIDecisionEngine(DatabaseService, None)
    
    print(f"Decision Engine created: {decision_engine is not None}")
    
    # Check latest events that should trigger AI decisions
    with engine.connect() as conn:
        result = conn.execute(text('''
            SELECT id, event_type, store_id, customer_id, occurred_at 
            FROM events 
            WHERE event_type = 'purchase_completed'
            ORDER BY occurred_at DESC 
            LIMIT 5
        '''))
        events = result.fetchall()
        
        print(f"\nFound {len(events)} purchase_completed events:")
        for i, event in enumerate(events):
            print(f"  {i+1}. ID: {event[0]}, Store: {event[2]}, Customer: {event[3]}, Time: {event[4]}")
            print(f"     (Use EventProcessor to process these events)")
    
    # Check stores that might be inactive
    print(f"\n=== Checking store statuses ===")
    with engine.connect() as conn:
        result = conn.execute(text('SELECT id, status FROM stores LIMIT 10'))
        stores = result.fetchall()
        for store in stores:
            print(f"  Store {store[0][:8]}..., Status: {store[1]}")

def main():
    asyncio.run(debug_decision_engine())

if __name__ == "__main__":
    main()
