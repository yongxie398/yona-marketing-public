import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session
import json

with Session(engine) as session:
    result = session.execute(
        text('''SELECT id, context_payload, created_at
                FROM ai_contexts
                WHERE store_id = :store_id
                ORDER BY created_at DESC
                LIMIT 3'''),
        {'store_id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'}
    )
    rows = result.fetchall()
    for row in rows:
        print('Context ID:', row[0])
        print('Created At:', row[2])
        print('='*80)
        payload = row[1]
        if isinstance(payload, str):
            payload = json.loads(payload)
        # Check for trigger_event
        if 'trigger_event' in payload:
            print('Has trigger_event')
            te = payload['trigger_event']
            if 'payload' in te:
                print('  trigger_event has payload')
                if 'line_items' in te['payload']:
                    print(f'  line_items found: {len(te["payload"]["line_items"])} items')
                else:
                    print('  No line_items in trigger_event.payload')
            else:
                print('  No payload in trigger_event')
        else:
            print('Missing trigger_event')

        # Check customer first_name
        customer = payload.get('customer', {})
        print(f'Customer first_name: {customer.get("first_name")}')
        print()
