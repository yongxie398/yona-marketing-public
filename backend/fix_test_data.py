#!/usr/bin/env python3
"""Fix test data to use correct store ID"""

from sqlalchemy import text
from app.db import engine

with engine.connect() as conn:
    # Get the actual test store ID
    result = conn.execute(text("""
        SELECT id FROM stores WHERE domain = 'test-store.myshopify.com'
    """))
    store_row = result.fetchone()
    actual_store_id = store_row[0]
    print(f'Actual test store ID: {actual_store_id}')
    
    # Update subscription to use correct store ID
    conn.execute(text(f"""
        UPDATE subscriptions 
        SET store_id = '{actual_store_id}'
        WHERE id = '22222222-2222-2222-2222-222222222222'::uuid
    """))
    
    # Also update the store's access token
    conn.execute(text(f"""
        UPDATE stores 
        SET access_token = 'test_access_token'
        WHERE id = '{actual_store_id}'
    """))
    
    conn.commit()
    
    # Verify
    result = conn.execute(text(f"""
        SELECT s.id, s.store_id, p.name as plan_name, s.shopify_subscription_id
        FROM subscriptions s
        JOIN plans p ON s.plan_id = p.id
        WHERE s.id = '22222222-2222-2222-2222-222222222222'::uuid
    """))
    sub = result.fetchone()
    print(f'\nUpdated subscription:')
    print(f'  ID: {sub[0]}')
    print(f'  Store ID: {sub[1]}')
    print(f'  Plan: {sub[2]}')
    print(f'  Shopify ID: {sub[3]}')
    print('\n✅ Test data fixed!')
