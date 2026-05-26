#!/usr/bin/env python3
"""Check and fix test store"""

from sqlalchemy import text
from app.db import engine

with engine.connect() as conn:
    result = conn.execute(text("""
        SELECT id, domain, status FROM stores WHERE domain = 'test-store.myshopify.com'
    """))
    store = result.fetchone()
    if store:
        print(f'Found test store: {store[0]} - {store[1]} - {store[2]}')
    else:
        print('Test store not found!')
        
    # List all stores
    result = conn.execute(text("SELECT id, domain FROM stores LIMIT 5"))
    stores = result.fetchall()
    print('\nAll stores:')
    for s in stores:
        print(f'  {s[0]} - {s[1]}')
