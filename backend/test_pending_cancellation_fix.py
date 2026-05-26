#!/usr/bin/env python3
"""
Standalone test script for pending_cancellation feature access fix.

This script tests that the fix for pending_cancellation status works correctly.
It uses the actual development database (intelligent_sales_marketing).

Run with: python test_pending_cancellation_fix.py
"""

import asyncio
import os
import sys

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Force use of development database
os.environ['DATABASE_URL'] = 'postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing'

from uuid import UUID, uuid4
from datetime import datetime, timezone, timedelta
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker, Session

from app.db import engine as app_engine
from app.models.billing import Plan, Subscription
from app.services.cost_control_service import CostControlService

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=app_engine)


def create_test_data(session: Session):
    """Create test store and subscription"""
    store_id = str(uuid4())
    tenant_id = str(uuid4())
    
    # Create tenant
    session.execute(text("""
        INSERT INTO tenants (id, name, plan, status, created_at)
        VALUES (:id, :name, :plan, :status, :created_at)
    """), {
        'id': tenant_id,
        'name': f'Test Tenant {tenant_id[:8]}',
        'plan': 'free',
        'status': 'active',
        'created_at': datetime.now(timezone.utc)
    })
    
    # Create store
    session.execute(text("""
        INSERT INTO stores (
            id, tenant_id, domain, platform, platform_store_id, name,
            currency, brand_tone, status, access_token, hmac_secret, created_at
        ) VALUES (
            :id, :tenant_id, :domain, :platform, :platform_store_id, :name,
            :currency, :brand_tone, :status, :access_token, :hmac_secret, :created_at
        )
    """), {
        'id': store_id,
        'tenant_id': tenant_id,
        'domain': f'test-{store_id[:8]}.myshopify.com',
        'platform': 'shopify',
        'platform_store_id': f'shop_{store_id[:8]}',
        'name': f'Test Store {store_id[:8]}',
        'currency': 'USD',
        'brand_tone': 'friendly',
        'status': 'active',
        'access_token': 'test_token',
        'hmac_secret': 'test_secret',
        'created_at': datetime.now(timezone.utc)
    })
    
    session.commit()
    
    return store_id, tenant_id


def create_subscription(session: Session, store_id: str, plan_id: str, status: str):
    """Create a test subscription"""
    subscription_id = str(uuid4())
    
    session.execute(text("""
        INSERT INTO subscriptions (
            id, store_id, plan_id, status, current_period_start, current_period_end,
            created_at, updated_at
        ) VALUES (
            :id, :store_id, :plan_id, :status, :current_period_start, :current_period_end,
            :created_at, :updated_at
        )
    """), {
        'id': subscription_id,
        'store_id': store_id,
        'plan_id': plan_id,
        'status': status,
        'current_period_start': datetime.utcnow(),
        'current_period_end': datetime.utcnow() + timedelta(days=30),
        'created_at': datetime.utcnow(),
        'updated_at': datetime.utcnow()
    })
    
    session.commit()
    return subscription_id


def cleanup_test_data(session: Session, store_id: str, tenant_id: str, subscription_id: str = None):
    """Clean up test data"""
    if subscription_id:
        session.execute(text("DELETE FROM subscriptions WHERE id = :id"), {'id': subscription_id})
    session.execute(text("DELETE FROM stores WHERE id = :id"), {'id': store_id})
    session.execute(text("DELETE FROM tenants WHERE id = :id"), {'id': tenant_id})
    session.commit()


async def test_growth_pending_cancellation_can_access_advanced_analytics():
    """Test that Growth plan with 'pending_cancellation' status can access advanced_analytics."""
    print("\n" + "="*70)
    print("TEST 1: Growth plan with pending_cancellation can access advanced_analytics")
    print("="*70)
    
    session = SessionLocal()
    store_id = None
    tenant_id = None
    subscription_id = None
    
    try:
        # Get Growth plan
        growth_plan = session.query(Plan).filter(Plan.slug == 'growth').first()
        assert growth_plan is not None, "Growth plan not found in database"
        print(f"✓ Found Growth plan: {growth_plan.id}")
        
        # Create test store
        store_id, tenant_id = create_test_data(session)
        print(f"✓ Created test store: {store_id}")
        
        # Create subscription with pending_cancellation status
        subscription_id = create_subscription(
            session, store_id, str(growth_plan.id), 'pending_cancellation'
        )
        print(f"✓ Created subscription with pending_cancellation status: {subscription_id}")
        
        # Check feature access
        access = await CostControlService.can_access_feature(
            UUID(store_id), 'advanced_analytics'
        )
        
        print(f"\nAccess result: {access}")
        
        # Assert - Should be allowed
        assert access['allowed'] is True, f"Expected allowed=True, got {access}"
        assert access['plan'] == 'growth', f"Expected plan='growth', got {access['plan']}"
        assert access['upgrade_required'] is False, f"Expected upgrade_required=False"
        
        print("\n✅ TEST PASSED: Growth plan with pending_cancellation can access advanced_analytics")
        
    finally:
        if store_id and tenant_id:
            cleanup_test_data(session, store_id, tenant_id, subscription_id)
            print(f"✓ Cleaned up test data")
        session.close()


async def test_growth_active_can_access_advanced_analytics():
    """Test that Growth plan with 'active' status can access advanced_analytics."""
    print("\n" + "="*70)
    print("TEST 2: Growth plan with active status can access advanced_analytics")
    print("="*70)
    
    session = SessionLocal()
    store_id = None
    tenant_id = None
    subscription_id = None
    
    try:
        # Get Growth plan
        growth_plan = session.query(Plan).filter(Plan.slug == 'growth').first()
        assert growth_plan is not None, "Growth plan not found in database"
        
        # Create test store
        store_id, tenant_id = create_test_data(session)
        print(f"✓ Created test store: {store_id}")
        
        # Create subscription with active status
        subscription_id = create_subscription(
            session, store_id, str(growth_plan.id), 'active'
        )
        print(f"✓ Created subscription with active status: {subscription_id}")
        
        # Check feature access
        access = await CostControlService.can_access_feature(
            UUID(store_id), 'advanced_analytics'
        )
        
        print(f"\nAccess result: {access}")
        
        # Assert - Should be allowed
        assert access['allowed'] is True, f"Expected allowed=True, got {access}"
        assert access['plan'] == 'growth', f"Expected plan='growth', got {access['plan']}"
        
        print("\n✅ TEST PASSED: Growth plan with active status can access advanced_analytics")
        
    finally:
        if store_id and tenant_id:
            cleanup_test_data(session, store_id, tenant_id, subscription_id)
            print(f"✓ Cleaned up test data")
        session.close()


async def test_starter_cannot_access_advanced_analytics():
    """Test that Starter plan cannot access advanced_analytics."""
    print("\n" + "="*70)
    print("TEST 3: Starter plan cannot access advanced_analytics")
    print("="*70)
    
    session = SessionLocal()
    store_id = None
    tenant_id = None
    subscription_id = None
    
    try:
        # Get Starter plan
        starter_plan = session.query(Plan).filter(Plan.slug == 'starter').first()
        assert starter_plan is not None, "Starter plan not found in database"
        print(f"✓ Found Starter plan: {starter_plan.id}")
        
        # Create test store
        store_id, tenant_id = create_test_data(session)
        print(f"✓ Created test store: {store_id}")
        
        # Create subscription with active status
        subscription_id = create_subscription(
            session, store_id, str(starter_plan.id), 'active'
        )
        print(f"✓ Created subscription with active status: {subscription_id}")
        
        # Check feature access
        access = await CostControlService.can_access_feature(
            UUID(store_id), 'advanced_analytics'
        )
        
        print(f"\nAccess result: {access}")
        
        # Assert - Should NOT be allowed
        assert access['allowed'] is False, f"Expected allowed=False, got {access}"
        assert access['plan'] == 'starter', f"Expected plan='starter', got {access['plan']}"
        assert access['upgrade_required'] is True, f"Expected upgrade_required=True"
        
        print("\n✅ TEST PASSED: Starter plan correctly blocked from advanced_analytics")
        
    finally:
        if store_id and tenant_id:
            cleanup_test_data(session, store_id, tenant_id, subscription_id)
            print(f"✓ Cleaned up test data")
        session.close()


async def test_existing_store_with_pending_cancellation():
    """Test the actual store from the error logs."""
    print("\n" + "="*70)
    print("TEST 4: Verify fix for existing store (c0bd2655-f86e-4441-bf59-a7080e72f3e5)")
    print("="*70)
    
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    # Check feature access
    access = await CostControlService.can_access_feature(
        store_id, 'advanced_analytics'
    )
    
    print(f"Access result: {access}")
    
    # Assert - Should be allowed (this store has Growth plan with pending_cancellation)
    assert access['allowed'] is True, f"Expected allowed=True, got {access}"
    assert access['plan'] == 'growth', f"Expected plan='growth', got {access['plan']}"
    assert access['upgrade_required'] is False, f"Expected upgrade_required=False"
    
    print("\n✅ TEST PASSED: Existing store with pending_cancellation can access advanced_analytics")


async def main():
    """Run all tests"""
    print("\n" + "="*70)
    print("PENDING CANCELLATION FEATURE ACCESS TESTS")
    print("Using database: postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing")
    print("="*70)
    
    try:
        await test_growth_pending_cancellation_can_access_advanced_analytics()
        await test_growth_active_can_access_advanced_analytics()
        await test_starter_cannot_access_advanced_analytics()
        await test_existing_store_with_pending_cancellation()
        
        print("\n" + "="*70)
        print("ALL TESTS PASSED! ✅")
        print("="*70 + "\n")
        return 0
        
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}\n")
        return 1
    except Exception as e:
        print(f"\n❌ ERROR: {e}\n")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
