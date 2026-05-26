import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session
import json
from datetime import datetime, timedelta

with Session(engine) as session:
    # Find messages sent around 3:04 AM (6 hours ago from current time 02:43)
    # So around 02:43 - 6 hours = 20:43 yesterday, but user said 3:04 AM which would be 03:04 today
    # Let's search for messages sent between 02:00 and 04:00 today
    result = session.execute(
        text('''SELECT m.id, m.sent_at, m.campaign_type, m.decision_id, 
                       ce.context_id, m.content_template_id
                FROM messages m
                LEFT JOIN campaign_execution ce ON m.decision_id = ce.decision_id
                WHERE m.store_id = :store_id
                AND m.campaign_type = 'checkout_abandonment'
                AND m.sent_at >= :start_time
                AND m.sent_at <= :end_time
                ORDER BY m.sent_at DESC'''),
        {
            'store_id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5',
            'start_time': datetime(2026, 4, 1, 18, 0, 0),  # 02:00 local = 18:00 UTC
            'end_time': datetime(2026, 4, 1, 22, 0, 0)     # 04:00 local = 20:00 UTC (adjusted)
        }
    )
    rows = result.fetchall()
    
    print(f"Found {len(rows)} messages around 3-4 AM")
    print()
    
    for row in rows:
        print(f"Message ID: {row[0]}")
        print(f"Sent At: {row[1]}")
        print(f"Campaign Type: {row[2]}")
        print(f"Decision ID: {row[3]}")
        print(f"Context ID: {row[4]}")
        print(f"Content Template ID: {row[5]}")
        
        # Get context to analyze line_items
        if row[4]:
            result2 = session.execute(
                text('SELECT context_payload FROM ai_contexts WHERE id = :id'),
                {'id': row[4]}
            )
            context_row = result2.fetchone()
            if context_row and context_row[0]:
                payload = context_row[0]
                if isinstance(payload, str):
                    payload = json.loads(payload)
                
                trigger_event = payload.get('trigger_event', {})
                event_payload = trigger_event.get('payload', {})
                line_items = event_payload.get('line_items', [])
                
                print(f"\n  Line items in context: {len(line_items)}")
                for idx, item in enumerate(line_items):
                    print(f"    {idx+1}. {item.get('title')} - ${item.get('price')}")
                    print(f"       Product ID: {item.get('product_id')}")
                    print(f"       Has image in payload: {bool(item.get('image') or item.get('featured_image'))}")
        
        print("="*80)
