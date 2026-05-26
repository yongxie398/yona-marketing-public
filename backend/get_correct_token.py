"""
Get the correct access token from database
"""

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

def get_store_token():
    with Session(engine) as session:
        result = session.execute(
            text('SELECT id, name, domain, access_token FROM stores WHERE id = :id'),
            {'id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'}
        )
        store = result.fetchone()
        if store:
            print('Store ID:', store[0])
            print('Store Name:', store[1])
            print('Store Domain:', store[2])
            print('Access Token (full):', store[3])
            print('Token Length:', len(store[3]) if store[3] else 0)
        else:
            print('Store not found')

if __name__ == '__main__':
    get_store_token()
