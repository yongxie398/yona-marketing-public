"""
Script to retrieve ai_context for a specific event ID
"""

import asyncio
import sys
import json
from uuid import UUID

sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from app.services.database_service import DatabaseService

async def retrieve_ai_context(event_id: str):
    """Retrieve ai_context and event data for debugging"""
    
    db = DatabaseService()
    
    print("=" * 80)
    print(f"Retrieving data for event ID: {event_id}")
    print("=" * 80)
    
    # 1. Get the event record
    print("\n[1] Event Record:")
    event = await db.get_event(event_id)
    if event:
        print(f"  Event ID: {event.id}")
        print(f"  Event Type: {event.event_type}")
        print(f"  Store ID: {event.store_id}")
        print(f"  Customer ID: {event.customer_id}")
        print(f"  Payload Keys: {list(event.payload.keys()) if event.payload else 'None'}")
        print(f"  Full Payload:")
        print(json.dumps(event.payload, indent=2, default=str))
    else:
        print("  ❌ Event not found!")
    
    # 2. Get ai_contexts for this trigger_event
    print("\n[2] AI Contexts for this trigger_event:")
    try:
        from sqlalchemy import text
        from sqlalchemy.orm import Session
        from app.db import engine
        
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, store_id, customer_id, trigger_event_id, context_payload, created_at
                    FROM ai_contexts
                    WHERE trigger_event_id = :event_id
                    ORDER BY created_at DESC
                    LIMIT 5
                """),
                {"event_id": str(event_id)}
            )
            rows = result.fetchall()
            
            if rows:
                for i, row in enumerate(rows):
                    print(f"\n  [Context {i+1}] ID: {row[0]}")
                    print(f"    Store ID: {row[1]}")
                    print(f"    Customer ID: {row[2]}")
                    print(f"    Trigger Event ID: {row[3]}")
                    print(f"    Created At: {row[5]}")
                    
                    # Parse context_payload
                    context_payload = row[4]
                    if isinstance(context_payload, str):
                        try:
                            context_payload = json.loads(context_payload)
                        except:
                            pass
                    
                    if isinstance(context_payload, dict):
                        print(f"    Context Payload Keys: {list(context_payload.keys())}")
                        
                        # Check trigger_event in context
                        if 'trigger_event' in context_payload:
                            trigger_event = context_payload['trigger_event']
                            print(f"\n    [trigger_event in ai_context]:")
                            print(f"      ID: {trigger_event.get('id')}")
                            print(f"      Event Type: {trigger_event.get('event_type')}")
                            print(f"      Payload Keys: {list(trigger_event.get('payload', {}).keys())}")
                            print(f"      Full Payload:")
                            print(json.dumps(trigger_event.get('payload', {}), indent=6, default=str))
                    else:
                        print(f"    Context Payload: {context_payload}")
            else:
                print("  ❌ No ai_contexts found for this event!")
    except Exception as e:
        print(f"  ❌ Error retrieving ai_contexts: {e}")
    
    print("\n" + "=" * 80)
    print("Analysis Complete")
    print("=" * 80)

if __name__ == "__main__":
    event_id = "f44ef8b9-66b6-4326-bf6b-b0113dda8d61"
    asyncio.run(retrieve_ai_context(event_id))
