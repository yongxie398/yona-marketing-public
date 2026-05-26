#!/usr/bin/env python3
"""Cleanup duplicate stores"""

from sqlalchemy import text
from app.db import engine

with engine.connect() as conn:
    # Delete the duplicate store (11111111...) and keep the one with the subscription (1ed86eda...)
    conn.execute(text("""
        DELETE FROM stores WHERE id = '11111111-1111-1111-1111-111111111111'::uuid
    """))
    conn.commit()
    print('Deleted duplicate store')
    
    # Verify
    result = conn.execute(text("""
        SELECT id, domain FROM stores WHERE domain = 'test-store.myshopify.com'
    """))
    stores = result.fetchall()
    print(f'\nRemaining stores: {len(stores)}')
    for s in stores:
        print(f'  ID: {s[0]}, Domain: {s[1]}')
