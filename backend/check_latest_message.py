import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

with Session(engine) as session:
    # Get the most recent message for checkout abandonment
    result = session.execute(
        text('''SELECT m.id, m.status, m.sent_at, m.campaign_type, 
                       ce.id as execution_id, ce.context_id
                FROM messages m
                LEFT JOIN campaign_execution ce ON m.decision_id = ce.decision_id
                WHERE m.store_id = :store_id
                AND m.campaign_type = 'checkout_abandonment'
                ORDER BY m.sent_at DESC NULLS LAST
                LIMIT 1'''),
        {'store_id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'}
    )
    row = result.fetchone()
    if row:
        print(f"Message ID: {row[0]}")
        print(f"Status: {row[1]}")
        print(f"Sent At: {row[2]}")
        print(f"Campaign Type: {row[3]}")
        print(f"Execution ID: {row[4]}")
        print(f"Context ID: {row[5]}")
        
        # Get the context to verify the data
        if row[5]:
            result2 = session.execute(
                text('SELECT context_payload FROM ai_contexts WHERE id = :id'),
                {'id': row[5]}
            )
            context_row = result2.fetchone()
            if context_row and context_row[0]:
                import json
                payload = context_row[0]
                if isinstance(payload, str):
                    payload = json.loads(payload)
                print("\nContext Data:")
                customer = payload.get('customer', {})
                print(f"  Customer first_name: {customer.get('first_name')}")
                
                trigger_event = payload.get('trigger_event', {})
                if trigger_event:
                    print(f"  Has trigger_event: Yes")
                    te_payload = trigger_event.get('payload', {})
                    line_items = te_payload.get('line_items', [])
                    print(f"  Line items count: {len(line_items)}")
                    for item in line_items:
                        print(f"    - {item.get('title')}: ${item.get('price')}")
                else:
                    print(f"  Has trigger_event: No")
    else:
        print("No messages found")
