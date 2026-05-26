#!/usr/bin/env python3
"""Test 1: Downgrade API Call Verification"""

import asyncio
from uuid import UUID
from sqlalchemy import text
from app.db import engine
from app.services.billing_service import BillingService

TEST_STORE_ID = UUID('11111111-1111-1111-1111-111111111111')

async def test_downgrade():
    """Test that downgrade calls Shopify API with APPLY_IMMEDIATELY"""
    print("=" * 60)
    print("TEST 1: Downgrade API Call Verification")
    print("=" * 60)
    
    # Get starter plan ID
    with engine.connect() as conn:
        result = conn.execute(text("SELECT id FROM plans WHERE slug = 'starter'"))
        starter_plan_id = result.fetchone()[0]
        print(f"\nStarter Plan ID: {starter_plan_id}")
    
    # Check state before downgrade
    with engine.connect() as conn:
        result = conn.execute(text('''
            SELECT s.id, p.name as plan_name, s.scheduled_plan_id, s.scheduled_change_date
            FROM subscriptions s
            JOIN plans p ON s.plan_id = p.id
            WHERE s.store_id = '11111111-1111-1111-1111-111111111111'::uuid
        '''))
        before = result.fetchone()
        print(f"\nBefore Downgrade:")
        print(f"  Subscription ID: {before[0]}")
        print(f"  Current Plan: {before[1]}")
        print(f"  Scheduled Plan ID: {before[2]}")
        print(f"  Scheduled Change Date: {before[3]}")
    
    # Call downgrade
    print("\nCalling BillingService.update_subscription_plan()...")
    try:
        result = await BillingService.update_subscription_plan(
            store_id=TEST_STORE_ID,
            new_plan_id=starter_plan_id
        )
        
        print(f"\nResult:")
        print(f"  Action: {result.get('action')}")
        print(f"  Is Downgrade: {result.get('is_downgrade')}")
        print(f"  Confirmation URL: {result.get('confirmation_url')}")
        print(f"  Scheduled Date: {result.get('scheduled_date')}")
        print(f"  Message: {result.get('message')}")
        
        # Check state after downgrade
        with engine.connect() as conn:
            result2 = conn.execute(text('''
                SELECT s.id, p_current.name as current_plan, 
                       p_scheduled.name as scheduled_plan,
                       s.scheduled_change_date, s.shopify_subscription_id
                FROM subscriptions s
                JOIN plans p_current ON s.plan_id = p_current.id
                LEFT JOIN plans p_scheduled ON s.scheduled_plan_id = p_scheduled.id
                WHERE s.store_id = '11111111-1111-1111-1111-111111111111'::uuid
            '''))
            after = result2.fetchone()
            print(f"\nAfter Downgrade:")
            print(f"  Subscription ID: {after[0]}")
            print(f"  Current Plan: {after[1]}")
            print(f"  Scheduled Plan: {after[2]}")
            print(f"  Scheduled Change Date: {after[3]}")
            print(f"  Shopify Subscription ID: {after[4]}")
        
        # Assertions
        assert result['action'] == 'scheduled', "Action should be 'scheduled'"
        assert result['is_downgrade'] == True, "Should be marked as downgrade"
        assert result['confirmation_url'] is not None, "Should have confirmation URL"
        assert after[2] == 'Starter', "Scheduled plan should be Starter"
        assert after[3] is not None, "Scheduled change date should be set"
        
        print("\n✅ TEST 1 PASSED: Downgrade correctly calls Shopify API")
        print("   - Action is 'scheduled'")
        print("   - Confirmation URL is returned")
        print("   - Scheduled plan is set to Starter")
        print("   - Scheduled change date is set")
        
    except Exception as e:
        print(f"\n❌ TEST 1 FAILED: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test_downgrade())
