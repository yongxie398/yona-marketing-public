import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session
import json

with Session(engine) as session:
    # Get the most recent ai_contexts for checkout abandonment
    result = session.execute(
        text('''SELECT id, context_payload
                FROM ai_contexts
                WHERE store_id = :store_id
                ORDER BY created_at DESC
                LIMIT 1'''),
        {'store_id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'}
    )
    row = result.fetchone()
    if row and row[1]:
        payload = row[1]
        if isinstance(payload, str):
            payload = json.loads(payload)
        
        trigger_event = payload.get('trigger_event', {})
        event_payload = trigger_event.get('payload', {})
        line_items = event_payload.get('line_items', [])
        
        print(f"Found {len(line_items)} line items:")
        for idx, item in enumerate(line_items):
            print(f"\nItem {idx + 1}:")
            print(f"  Title: {item.get('title')}")
            print(f"  Product ID: {item.get('product_id')}")
            print(f"  Variant ID: {item.get('variant_id')}")
            print(f"  Image: {item.get('image', 'NOT FOUND')}")
            print(f"  Featured Image: {item.get('featured_image', 'NOT FOUND')}")
            print(f"  Product Image: {item.get('product_image', 'NOT FOUND')}")
            
            # Check variant
            variant = item.get('variant', {})
            if variant:
                print(f"  Variant Image: {variant.get('image', 'NOT FOUND')}")
                print(f"  Variant Featured Image: {variant.get('featured_image', 'NOT FOUND')}")
            
            # Print all keys to see what's available
            print(f"  All keys: {list(item.keys())}")
    else:
        print("No context found")
