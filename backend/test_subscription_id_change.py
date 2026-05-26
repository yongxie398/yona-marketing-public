#!/usr/bin/env python3
"""Test 6: Subscription ID Change Handling"""

import asyncio
from sqlalchemy import text
from app.db import engine
from app.api.v1.endpoints.shopify_webhooks import handle_subscription_update

TEST_SHOP_DOMAIN = 'test-store.myshopify.com'

async def test_subscription_id_change():
    """Test that webhook handles subscription ID changes"""
    print("=" * 60)
    print("TEST 6: Subscription ID Change Handling")
    print("=" * 60)
    
    # Get the actual store ID
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id FROM stores WHERE domain = 'test-store.myshopify.com'
        """))
        store_row = result.fetchone()
        actual_store_id = store_row[0]  # This is already a UUID object
        print(f"\nUsing actual store ID: {actual_store_id}")
    
    # Setup: Create subscription with OLD Shopify subscription ID
    with engine.connect() as conn:
        # Use parameterized query
        conn.execute(
            text("""
                UPDATE subscriptions 
                SET 
                    plan_id = (SELECT id FROM plans WHERE slug = 'growth'),
                    scheduled_plan_id = NULL,
                    scheduled_change_date = NULL,
                    status = 'active',
                    shopify_subscription_id = 'old_subscription_id_123'
                WHERE store_id = :store_id
            """),
            {"store_id": actual_store_id}
        )
        conn.commit()
        
        # Verify setup
        result = conn.execute(
            text("""
                SELECT s.id, p.name as plan_name, s.shopify_subscription_id
                FROM subscriptions s
                JOIN plans p ON s.plan_id = p.id
                WHERE s.store_id = :store_id
            """),
            {"store_id": actual_store_id}
        )
        before = result.fetchone()
        print(f"\nBefore Webhook:")
        print(f"  Subscription ID: {before[0]}")
        print(f"  Current Plan: {before[1]}")
        print(f"  Shopify Subscription ID: {before[2]}")
    
    # Simulate webhook with NEW subscription ID
    webhook_payload = {
        "app_subscription": {
            "id": "gid://shopify/AppSubscription/new_subscription_id_456",  # NEW ID
            "name": "Yona Marketing - Growth",
            "status": "ACTIVE"
        },
        "shop_domain": TEST_SHOP_DOMAIN
    }
    
    print(f"\nSimulating webhook with NEW subscription ID:")
    print(f"  Old ID: old_subscription_id_123")
    print(f"  New ID: new_subscription_id_456")
    print(f"  Subscription Name: {webhook_payload['app_subscription']['name']}")
    
    try:
        result = await handle_subscription_update(webhook_payload)
        
        print(f"\nWebhook Result:")
        print(f"  Success: {result.get('success')}")
        print(f"  Subscription ID: {result.get('subscription_id')}")
        print(f"  Status: {result.get('status')}")
        print(f"  Action: {result.get('action')}")
        
        # Check state after webhook
        with engine.connect() as conn:
            result2 = conn.execute(
                text("""
                    SELECT s.id, p.name as plan_name, s.shopify_subscription_id
                    FROM subscriptions s
                    JOIN plans p ON s.plan_id = p.id
                    WHERE s.store_id = :store_id
                """),
                {"store_id": actual_store_id}
            )
            after = result2.fetchone()
            print(f"\nAfter Webhook:")
            print(f"  Subscription ID: {after[0]}")
            print(f"  Current Plan: {after[1]}")
            print(f"  Shopify Subscription ID: {after[2]}")
        
        # Assertions
        assert result['success'] == True, "Webhook should return success"
        assert after[1] == 'Growth', "Current plan should still be Growth"
        assert after[2] == 'new_subscription_id_456', "Shopify subscription ID should be updated to new ID"
        
        print("\n" + "=" * 60)
        print("✅ TEST 6 PASSED: Webhook correctly handles subscription ID changes")
        print("=" * 60)
        print("   - Webhook returns success")
        print("   - Current plan remains Growth")
        print("   - Shopify subscription ID updated to new value")
        
    except Exception as e:
        print(f"\n❌ TEST 6 FAILED: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test_subscription_id_change())
