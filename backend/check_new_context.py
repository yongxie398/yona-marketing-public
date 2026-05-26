import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session
import json

with Session(engine) as session:
    # Get the most recent ai_contexts
    result = session.execute(
        text('''SELECT id, context_payload, created_at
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
        
        print(f"Context ID: {row[0]}")
        print(f"Created At: {row[2]}")
        print()
        
        # Check store data
        store = payload.get('store', {})
        print("Store data:")
        print(f"  ID: {store.get('id')}")
        print(f"  Domain: {store.get('domain', 'NOT FOUND')}")
        print(f"  Access Token: {'Yes' if store.get('access_token') else 'No'}")
        print(f"  Name: {store.get('name', 'NOT FOUND')}")
    else:
        print("No context found")
