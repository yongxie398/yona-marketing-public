#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
import json

decision_id = '4ccaeb63-6046-49f7-b950-b2880167f020'

with engine.connect() as conn:
    # Get decision details
    result = conn.execute(text("""
        SELECT d.id, d.campaign_type, d.context_id, d.store_id, d.created_at
        FROM ai_decisions d
        WHERE d.id = :decision_id
    """), {'decision_id': decision_id})
    
    row = result.fetchone()
    if row:
        print('=== Decision Details ===')
        print(f'ID: {row[0]}')
        print(f'Campaign Type: {row[1]}')
        print(f'Context ID: {row[2]}')
        print(f'Store ID: {row[3]}')
        print(f'Created At: {row[4]}')
        
        # Get context from ai_contexts
        if row[2]:
            context_result = conn.execute(text("""
                SELECT id, context_payload, customer_id, trigger_event_id, created_at
                FROM ai_contexts
                WHERE id = :context_id
            """), {'context_id': row[2]})
            
            context_row = context_result.fetchone()
            if context_row:
                print('\n=== AI Context ===')
                print(f'ID: {context_row[0]}')
                print(f'Customer ID: {context_row[2]}')
                print(f'Trigger Event ID: {context_row[3]}')
                print(f'Created At: {context_row[4]}')
                print(f'Context Payload:')
                try:
                    context_data = context_row[1]
                    if isinstance(context_data, str):
                        context_data = json.loads(context_data)
                    print(json.dumps(context_data, indent=2))
                except Exception as e:
                    print(f'Error parsing context: {e}')
                    print(context_row[1])
                
                # Get trigger event payload from events table
                if context_row[3]:
                    event_result = conn.execute(text("""
                        SELECT id, event_type, payload, customer_id, store_id, created_at
                        FROM events
                        WHERE id = :event_id
                    """), {'event_id': context_row[3]})
                    
                    event_row = event_result.fetchone()
                    if event_row:
                        print('\n=== Trigger Event ===')
                        print(f'ID: {event_row[0]}')
                        print(f'Event Type: {event_row[1]}')
                        print(f'Customer ID: {event_row[2]}')
                        print(f'Store ID: {event_row[3]}')
                        print(f'Created At: {event_row[4]}')
                        print(f'Payload:')
                        try:
                            payload = event_row[5]
                            if isinstance(payload, str):
                                payload = json.loads(payload)
                            print(json.dumps(payload, indent=2))
                        except Exception as e:
                            print(f'Error parsing payload: {e}')
                            print(event_row[5])
                
                # Get customer details
                if context_row[2]:
                    cust_result = conn.execute(text("""
                        SELECT id, first_name, last_name, email, shopify_customer_id, created_at
                        FROM customers
                        WHERE id = :customer_id
                    """), {'customer_id': context_row[2]})
                    
                    cust_row = cust_result.fetchone()
                    if cust_row:
                        print('\n=== Customer Details ===')
                        print(f'ID: {cust_row[0]}')
                        print(f'First Name: {repr(cust_row[1])}')
                        print(f'Last Name: {repr(cust_row[2])}')
                        print(f'Email: {cust_row[3]}')
                        print(f'Shopify Customer ID: {cust_row[4]}')
                        print(f'Created At: {cust_row[5]}')
    else:
        print(f'Decision {decision_id} not found')
