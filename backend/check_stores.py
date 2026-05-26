#!/usr/bin/env python3
"""Check stores"""

from sqlalchemy import text
from app.db import engine

with engine.connect() as conn:
    result = conn.execute(text("""
        SELECT id, domain, access_token FROM stores WHERE domain = 'test-store.myshopify.com'
    """))
    stores = result.fetchall()
    print(f'Found {len(stores)} stores with domain test-store.myshopify.com:')
    for s in stores:
        print(f'  ID: {s[0]}, Domain: {s[1]}, Token: {s[2]}')
    
    # Check subscriptions
    result = conn.execute(text("""
        SELECT s.id, s.store_id, p.name as plan_name, s.shopify_subscription_id
        FROM subscriptions s
        JOIN plans p ON s.plan_id = p.id
        WHERE s.id = '22222222-2222-2222-2222-222222222222'::uuid
    """))
    sub = result.fetchone()
    if sub:
        print(f'\nTest subscription:')
        print(f'  ID: {sub[0]}')
        print(f'  Store ID: {sub[1]}')
        print(f'  Plan: {sub[2]}')
        print(f'  Shopify ID: {sub[3]}')
    else:
        print('\nTest subscription not found')
