import asyncio
from app.services.ai_decision_engine import AIDecisionEngine
from app.services.database_service import DatabaseService
from app.db import engine
from sqlalchemy import text

async def test_context_and_decision():
    print("=== Testing Context Building and Decision Making ===")
    
    # Create decision engine
    decision_engine = AIDecisionEngine(DatabaseService, None)
    
    print(f"Decision Engine created successfully: {decision_engine is not None}")
    
    # Check for events to process
    with engine.connect() as conn:
        result = conn.execute(text('''
            SELECT id, event_type, store_id, customer_id, occurred_at 
            FROM events 
            ORDER BY occurred_at DESC 
            LIMIT 5
        '''))
        events = result.fetchall()
        
        print(f"\nFound {len(events)} recent events:")
        for i, event in enumerate(events):
            print(f"  {i+1}. ID: {event[0]}, Type: {event[1]}, Store: {event[2]}, Customer: {event[3]}")
    
    print("\nNote: Use EventProcessor to process events through the production flow.")

def main():
    asyncio.run(test_context_and_decision())

if __name__ == "__main__":
    main()
