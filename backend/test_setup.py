#!/usr/bin/env python3
"""Test setup script for upgrade/downgrade tests"""

from sqlalchemy import text
from app.db import engine

def setup_test_data():
    """Create test data in database"""
    with engine.connect() as conn:
        # Create test store
        conn.execute(text('''
            INSERT INTO stores (id, domain, access_token, status, created_at, config_updated_at)
            VALUES (
                '11111111-1111-1111-1111-111111111111'::uuid,
                'test-store.myshopify.com',
                'test_access_token',
                'active',
                NOW(),
                NOW()
            )
            ON CONFLICT (id) DO UPDATE SET
                domain = EXCLUDED.domain,
                access_token = EXCLUDED.access_token,
                status = EXCLUDED.status,
                config_updated_at = NOW()
        '''))

        # Verify plans exist
        result = conn.execute(text("SELECT id, name, slug FROM plans WHERE slug IN ('starter', 'growth')"))
        plans = result.fetchall()
        print(f'Found {len(plans)} plans:')
        for plan in plans:
            print(f'  - {plan[1]} ({plan[2]}): {plan[0]}')

        # Create test subscription on Growth plan
        conn.execute(text('''
            INSERT INTO subscriptions (
                id, store_id, plan_id, status,
                current_period_start, current_period_end,
                shopify_subscription_id, created_at, updated_at
            )
            SELECT
                '22222222-2222-2222-2222-222222222222'::uuid,
                '11111111-1111-1111-1111-111111111111'::uuid,
                (SELECT id FROM plans WHERE slug = 'growth'),
                'active',
                NOW(),
                NOW() + INTERVAL '30 days',
                'test_subscription_id_123',
                NOW(),
                NOW()
            WHERE NOT EXISTS (
                SELECT 1 FROM subscriptions
                WHERE id = '22222222-2222-2222-2222-222222222222'::uuid
            )
        '''))

        # Reset subscription state
        conn.execute(text('''
            UPDATE subscriptions
            SET
                plan_id = (SELECT id FROM plans WHERE slug = 'growth'),
                scheduled_plan_id = NULL,
                scheduled_change_date = NULL,
                status = 'active',
                shopify_subscription_id = 'test_subscription_id_123',
                updated_at = NOW()
            WHERE id = '22222222-2222-2222-2222-222222222222'::uuid
        '''))

        conn.commit()

        # Verify test data
        result = conn.execute(text('''
            SELECT s.id, s.store_id, p.name as plan_name, s.status,
                   s.scheduled_plan_id, s.shopify_subscription_id
            FROM subscriptions s
            JOIN plans p ON s.plan_id = p.id
            WHERE s.id = '22222222-2222-2222-2222-222222222222'::uuid
        '''))
        sub = result.fetchone()
        if sub:
            print(f'\nTest subscription created:')
            print(f'  ID: {sub[0]}')
            print(f'  Store: {sub[1]}')
            print(f'  Plan: {sub[2]}')
            print(f'  Status: {sub[3]}')
            print(f'  Scheduled Plan: {sub[4]}')
            print(f'  Shopify ID: {sub[5]}')
            print('\n✅ Test data setup complete!')
        else:
            print('ERROR: Subscription not found!')

if __name__ == '__main__':
    setup_test_data()
