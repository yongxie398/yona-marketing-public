import asyncio
import json
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

async def get_store():
    with Session(engine) as session:
        # Get store info
        result = session.execute(
            text('SELECT id, name, domain, access_token FROM stores WHERE id = :id'),
            {'id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'}
        )
        store = result.fetchone()
        if store:
            print('Store ID:', store[0])
            print('Store Name:', store[1])
            print('Store Domain:', store[2])
            print('Access Token:', store[3][:20] + '...' if store[3] else None)
        else:
            print('Store not found')
        
        # Get a product from an order
        result = session.execute(
            text('SELECT payload FROM webhook_events WHERE store_id = :id AND event_type = :event LIMIT 1'),
            {'id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5', 'event': 'orders/create'}
        )
        order = result.fetchone()
        if order:
            payload = json.loads(order[0])
            if payload.get('line_items'):
                print('Product ID:', payload['line_items'][0].get('product_id'))
                print('Product Title:', payload['line_items'][0].get('title'))
        else:
            print('No orders found')

if __name__ == '__main__':
    asyncio.run(get_store())
