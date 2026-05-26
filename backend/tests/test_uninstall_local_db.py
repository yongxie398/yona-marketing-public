#!/usr/bin/env python3
"""
Test Uninstall Functionality with Local Database

This test uses the actual local PostgreSQL database without any mocking.
It tests the uninstall_store() method to verify:
1. Store status is set to 'uninstalled'
2. Store paused is set to TRUE
3. Store uninstalled_at is set to current timestamp

Run with: python tests/test_uninstall_local_db.py
"""
import sys
import os
from datetime import datetime, timezone
from uuid import uuid4, UUID

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.services.multitenancy_service import StoreService
from app.models.multitenancy import StoreCreate

# Test configuration
TEST_DOMAIN = f"test-uninstall-{datetime.now().strftime('%Y%m%d%H%M%S')}.myshopify.com"
TEST_PLATFORM_STORE_ID = f"test-store-{uuid4().hex[:8]}"


def get_db_engine():
    """Get database engine"""
    return create_engine(settings.DATABASE_URL)


def create_test_tenant(session) -> UUID:
    """Create a test tenant"""
    result = session.execute(
        text("""
            INSERT INTO tenants (name, plan, status, created_at)
            VALUES (:name, :plan, :status, NOW())
            RETURNING id
        """),
        {
            "name": f"Test Tenant {datetime.now().strftime('%Y%m%d%H%M%S')}",
            "plan": "free",
            "status": "active"
        }
    )
    tenant_id = result.fetchone()[0]
    session.commit()
    print(f"✓ Created test tenant: {tenant_id}")
    return tenant_id


def create_test_store(session, tenant_id: UUID) -> UUID:
    """Create a test store"""
    result = session.execute(
        text("""
            INSERT INTO stores (
                tenant_id, platform, platform_store_id, domain, currency, 
                brand_tone, status, frequency_caps, paused, installed_at, created_at,
                name, access_token, hmac_secret
            )
            VALUES (
                :tenant_id, :platform, :platform_store_id, :domain, :currency,
                :brand_tone, :status, :frequency_caps, :paused, NOW(), NOW(),
                :name, :access_token, :hmac_secret
            )
            RETURNING id
        """),
        {
            "tenant_id": str(tenant_id),
            "platform": "shopify",
            "platform_store_id": TEST_PLATFORM_STORE_ID,
            "domain": TEST_DOMAIN,
            "currency": "USD",
            "brand_tone": "friendly",
            "status": "active",
            "frequency_caps": '{"daily": 1, "weekly": 3}',
            "paused": False,
            "name": "Test Store for Uninstall",
            "access_token": "test_access_token",
            "hmac_secret": "test_hmac_secret"
        }
    )
    store_id = result.fetchone()[0]
    session.commit()
    print(f"✓ Created test store: {store_id}")
    return store_id


def create_test_subscription(session, store_id: UUID, plan_id: UUID = None) -> UUID:
    """Create a test subscription"""
    # If no plan_id provided, get the first active plan
    if plan_id is None:
        plan_result = session.execute(
            text("SELECT id FROM plans WHERE is_active = TRUE LIMIT 1")
        )
        plan_row = plan_result.fetchone()
        if plan_row:
            plan_id = plan_row[0]
        else:
            # Create a test plan if none exists
            plan_result = session.execute(
                text("""
                    INSERT INTO plans (name, slug, description, price_monthly, revenue_share_percentage, is_active, created_at, updated_at)
                    VALUES ('Test Plan', 'test-plan', 'Test plan for uninstall', 0, 5, TRUE, NOW(), NOW())
                    RETURNING id
                """)
            )
            plan_id = plan_result.fetchone()[0]
            session.commit()
            print(f"✓ Created test plan: {plan_id}")
    
    result = session.execute(
        text("""
            INSERT INTO subscriptions (
                store_id, plan_id, status, billing_cycle, 
                current_period_start, current_period_end, created_at, updated_at
            )
            VALUES (
                :store_id, :plan_id, :status, :billing_cycle,
                NOW(), NOW() + INTERVAL '30 days', NOW(), NOW()
            )
            RETURNING id
        """),
        {
            "store_id": str(store_id),
            "plan_id": str(plan_id),
            "status": "active",
            "billing_cycle": "monthly"
        }
    )
    subscription_id = result.fetchone()[0]
    session.commit()
    print(f"✓ Created test subscription: {subscription_id}")
    return subscription_id


def get_store_status(session, store_id: UUID) -> dict:
    """Get current store status from database"""
    result = session.execute(
        text("""
            SELECT id, status, paused, uninstalled_at, domain
            FROM stores
            WHERE id = :store_id
        """),
        {"store_id": str(store_id)}
    )
    row = result.fetchone()
    if row:
        return {
            "id": row[0],
            "status": row[1],
            "paused": row[2],
            "uninstalled_at": row[3],
            "domain": row[4]
        }
    return None


def cleanup_test_data(session, store_id: UUID, tenant_id: UUID, subscription_id: UUID = None):
    """Clean up test data"""
    try:
        # Delete subscription if created
        if subscription_id:
            session.execute(
                text("DELETE FROM subscriptions WHERE id = :id"),
                {"id": str(subscription_id)}
            )
            print(f"✓ Deleted test subscription: {subscription_id}")
        
        # Delete store
        session.execute(
            text("DELETE FROM stores WHERE id = :id"),
            {"id": str(store_id)}
        )
        print(f"✓ Deleted test store: {store_id}")
        
        # Delete tenant
        session.execute(
            text("DELETE FROM tenants WHERE id = :id"),
            {"id": str(tenant_id)}
        )
        print(f"✓ Deleted test tenant: {tenant_id}")
        
        session.commit()
        print("✓ Cleanup completed")
    except Exception as e:
        print(f"⚠️  Cleanup warning: {e}")
        session.rollback()


async def test_uninstall_with_subscription():
    """Test 1: Uninstall store with active subscription"""
    print("\n" + "="*60)
    print("TEST 1: Uninstall Store with Active Subscription")
    print("="*60)
    
    engine = get_db_engine()
    store_id = None
    tenant_id = None
    subscription_id = None
    
    try:
        with Session(engine) as session:
            # Setup: Create test data
            print("\n--- Setup: Creating test data ---")
            tenant_id = create_test_tenant(session)
            store_id = create_test_store(session, tenant_id)
            subscription_id = create_test_subscription(session, store_id)
            
            # Verify initial state
            print("\n--- Initial State ---")
            initial_status = get_store_status(session, store_id)
            print(f"Store status: {initial_status['status']}")
            print(f"Store paused: {initial_status['paused']}")
            print(f"Store uninstalled_at: {initial_status['uninstalled_at']}")
            
            assert initial_status['status'] == 'active', "Initial status should be 'active'"
            assert initial_status['paused'] == False, "Initial paused should be False"
            assert initial_status['uninstalled_at'] is None, "Initial uninstalled_at should be None"
            
            # Execute: Call uninstall_store
            print("\n--- Executing Uninstall ---")
            uninstalled_store = await StoreService.uninstall_store(store_id)
            
            # Verify: Check database state
            print("\n--- Verification ---")
            final_status = get_store_status(session, store_id)
            print(f"Store status: {final_status['status']}")
            print(f"Store paused: {final_status['paused']}")
            print(f"Store uninstalled_at: {final_status['uninstalled_at']}")
            
            # Assertions
            assert final_status['status'] == 'uninstalled', f"Status should be 'uninstalled', got '{final_status['status']}'"
            assert final_status['paused'] == True, f"Paused should be True, got {final_status['paused']}"
            assert final_status['uninstalled_at'] is not None, "uninstalled_at should be set"
            
            # Verify the timestamp is recent (within last minute)
            now = datetime.now(timezone.utc)
            diff = now - final_status['uninstalled_at'].replace(tzinfo=timezone.utc)
            assert diff.total_seconds() < 60, f"uninstalled_at should be recent, but diff is {diff.total_seconds()} seconds"
            
            print("\n✅ TEST 1 PASSED: Store uninstalled successfully with all fields updated")
            
    except Exception as e:
        print(f"\n❌ TEST 1 FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        # Cleanup
        if store_id and tenant_id:
            print("\n--- Cleanup ---")
            with Session(engine) as session:
                cleanup_test_data(session, store_id, tenant_id, subscription_id)
    
    return True


async def test_uninstall_without_subscription():
    """Test 2: Uninstall store without subscription"""
    print("\n" + "="*60)
    print("TEST 2: Uninstall Store without Subscription")
    print("="*60)
    
    engine = get_db_engine()
    store_id = None
    tenant_id = None
    
    try:
        with Session(engine) as session:
            # Setup: Create test data (no subscription)
            print("\n--- Setup: Creating test data ---")
            tenant_id = create_test_tenant(session)
            store_id = create_test_store(session, tenant_id)
            
            # Verify initial state
            print("\n--- Initial State ---")
            initial_status = get_store_status(session, store_id)
            print(f"Store status: {initial_status['status']}")
            print(f"Store paused: {initial_status['paused']}")
            print(f"Store uninstalled_at: {initial_status['uninstalled_at']}")
            
            # Execute: Call uninstall_store
            print("\n--- Executing Uninstall ---")
            uninstalled_store = await StoreService.uninstall_store(store_id)
            
            # Verify: Check database state
            print("\n--- Verification ---")
            final_status = get_store_status(session, store_id)
            print(f"Store status: {final_status['status']}")
            print(f"Store paused: {final_status['paused']}")
            print(f"Store uninstalled_at: {final_status['uninstalled_at']}")
            
            # Assertions
            assert final_status['status'] == 'uninstalled', f"Status should be 'uninstalled', got '{final_status['status']}'"
            assert final_status['paused'] == True, f"Paused should be True, got {final_status['paused']}"
            assert final_status['uninstalled_at'] is not None, "uninstalled_at should be set"
            
            print("\n✅ TEST 2 PASSED: Store uninstalled successfully without subscription")
            
    except Exception as e:
        print(f"\n❌ TEST 2 FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        # Cleanup
        if store_id and tenant_id:
            print("\n--- Cleanup ---")
            with Session(engine) as session:
                cleanup_test_data(session, store_id, tenant_id)
    
    return True


async def test_reinstall_after_uninstall():
    """Test 3: Reinstall store after uninstall"""
    print("\n" + "="*60)
    print("TEST 3: Reinstall Store after Uninstall")
    print("="*60)
    
    engine = get_db_engine()
    store_id = None
    tenant_id = None
    
    try:
        with Session(engine) as session:
            # Setup: Create and uninstall test store
            print("\n--- Setup: Creating and uninstalling test store ---")
            tenant_id = create_test_tenant(session)
            store_id = create_test_store(session, tenant_id)
            
            # Uninstall first
            await StoreService.uninstall_store(store_id)
            
            # Verify uninstalled state
            uninstalled_status = get_store_status(session, store_id)
            print(f"After uninstall - status: {uninstalled_status['status']}, paused: {uninstalled_status['paused']}")
            
            # Execute: Reactivate store
            print("\n--- Executing Reinstall ---")
            reactivated_store = await StoreService.reactivate_store_full(store_id)
            
            # Verify: Check database state
            print("\n--- Verification ---")
            final_status = get_store_status(session, store_id)
            print(f"Store status: {final_status['status']}")
            print(f"Store paused: {final_status['paused']}")
            print(f"Store uninstalled_at: {final_status['uninstalled_at']}")
            
            # Assertions
            assert final_status['status'] == 'active', f"Status should be 'active', got '{final_status['status']}'"
            # Note: paused may remain True after reactivation (depends on business logic)
            # uninstalled_at should remain set (historical record)
            
            print("\n✅ TEST 3 PASSED: Store reactivated successfully")
            
    except Exception as e:
        print(f"\n❌ TEST 3 FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        # Cleanup
        if store_id and tenant_id:
            print("\n--- Cleanup ---")
            with Session(engine) as session:
                cleanup_test_data(session, store_id, tenant_id)
    
    return True


async def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("UNINSTALL FUNCTIONALITY TEST SUITE")
    print("Using Local Database: " + settings.DATABASE_URL.split('@')[-1])
    print("="*60)
    
    results = []
    
    # Run tests
    results.append(("Uninstall with Subscription", await test_uninstall_with_subscription()))
    results.append(("Uninstall without Subscription", await test_uninstall_without_subscription()))
    results.append(("Reinstall after Uninstall", await test_reinstall_after_uninstall()))
    
    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    
    passed = sum(1 for _, result in results if result)
    failed = sum(1 for _, result in results if not result)
    
    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{status}: {test_name}")
    
    print(f"\nTotal: {passed} passed, {failed} failed out of {len(results)} tests")
    
    if failed == 0:
        print("\n🎉 All tests passed!")
        return 0
    else:
        print(f"\n⚠️  {failed} test(s) failed")
        return 1


if __name__ == "__main__":
    import asyncio
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
