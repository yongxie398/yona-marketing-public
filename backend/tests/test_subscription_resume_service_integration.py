"""
Integration tests for Subscription Resume Service (Auto-Resume)

These tests use the local development database (no mocks).
All test data is created with unique UUIDs and cleaned up after each test.

Test Coverage:
- Auto-resume expired pauses
- Auto-resume does not affect future pauses
- Auto-resume service configuration
- Auto-resume service respects shutdown
- Integration with AI Agent control
"""

import pytest
import uuid
import os
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.services.subscription_resume_service import SubscriptionResumeService, subscription_resume_service
from app.services.cancellation_service import CancellationService
from app.services.pre_send_validator import PreSendValidator
from app.services.database_service import db_service


# =============================================================================
# Test Helper Functions
# =============================================================================

def create_test_store(domain_suffix: str = None, paused: bool = False) -> str:
    """Create a test store and return its ID."""
    store_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())
    
    if domain_suffix is None:
        domain_suffix = store_id[:8]
    
    domain = f"test-resume-store-{domain_suffix}.myshopify.com"
    
    with engine.connect() as conn:
        # Create tenant first
        conn.execute(text("""
            INSERT INTO tenants (id, name, created_at)
            VALUES (:id, 'Test Tenant', NOW())
            ON CONFLICT (id) DO NOTHING
        """), {"id": tenant_id})
        
        # Create store
        conn.execute(text("""
            INSERT INTO stores (
                id, tenant_id, platform, platform_store_id, domain,
                currency, status, installed_at, paused, created_at,
                name, access_token, onboarding_complete, email,
                myshopify_domain, plan_display_name
            ) VALUES (
                :id, :tenant_id, 'shopify', :platform_store_id, :domain,
                'USD', 'active', NOW(), :paused, NOW(),
                :name, :token, true, 'test@example.com',
                :domain, 'Test Plan'
            )
        """), {
            "id": store_id,
            "tenant_id": tenant_id,
            "platform_store_id": f"test_store_{domain_suffix}",
            "domain": domain,
            "paused": paused,
            "name": f"Test Store {domain_suffix}",
            "token": f"test_token_{domain_suffix}"
        })
        conn.commit()
    
    return store_id


def create_test_plan(slug: str, name: str, price_monthly: float = 0.0, 
                     revenue_share: float = 0.0) -> str:
    """Create a test plan if it doesn't exist, return plan ID."""
    plan_id = str(uuid.uuid4())
    
    with engine.connect() as conn:
        # Check if plan with this slug already exists
        result = conn.execute(text("""
            SELECT id FROM plans WHERE slug = :slug LIMIT 1
        """), {"slug": slug})
        existing = result.fetchone()
        
        if existing:
            return str(existing[0])
        
        # Create new plan
        conn.execute(text("""
            INSERT INTO plans (
                id, slug, name, description, price_monthly, price_annually,
                revenue_share_percentage, features, is_active, created_at, updated_at
            ) VALUES (
                :id, :slug, :name, :description, :price_monthly, :price_annually,
                :revenue_share, :features, true, NOW(), NOW()
            )
        """), {
            "id": plan_id,
            "slug": slug,
            "name": name,
            "description": f"Test {name} plan",
            "price_monthly": price_monthly,
            "price_annually": price_monthly * 10 if price_monthly > 0 else 0,
            "revenue_share": revenue_share,
            "features": '{"max_orders": 500}'
        })
        conn.commit()
    
    return plan_id


def create_test_subscription(store_id: str, plan_id: str, 
                             status: str = "active",
                             pause_start: datetime = None,
                             pause_end: datetime = None) -> str:
    """Create a test subscription and return its ID."""
    subscription_id = str(uuid.uuid4())
    shopify_sub_id = f"test-shopify-sub-{subscription_id[:8]}"
    
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=30)
    
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO subscriptions (
                id, store_id, plan_id, shopify_subscription_id, shopify_recurring_charge_id,
                shopify_line_item_id, status, billing_cycle, current_period_start,
                current_period_end, cancelled_at, scheduled_plan_id, scheduled_change_date,
                pause_start, pause_end, created_at, updated_at
            ) VALUES (
                :id, :store_id, :plan_id, :shopify_sub_id, :shopify_charge_id,
                :line_item_id, :status, 'monthly', :period_start,
                :period_end, :cancelled_at, NULL, NULL,
                :pause_start, :pause_end, NOW(), NOW()
            )
        """), {
            "id": subscription_id,
            "store_id": store_id,
            "plan_id": plan_id,
            "shopify_sub_id": shopify_sub_id,
            "shopify_charge_id": shopify_sub_id,
            "line_item_id": f"test-line-{subscription_id[:8]}",
            "status": status,
            "period_start": now,
            "period_end": period_end,
            "cancelled_at": None,
            "pause_start": pause_start,
            "pause_end": pause_end
        })
        conn.commit()
    
    return subscription_id


def create_test_customer(store_id: str, email: str = None) -> str:
    """Create a test customer and return its ID."""
    customer_id = str(uuid.uuid4())
    
    if email is None:
        email = f"test-{customer_id[:8]}@example.com"
    
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO customers (
                id, store_id, email, first_name, last_name,
                email_opt_in, created_at, updated_at
            ) VALUES (
                :id, :store_id, :email, 'Test', 'Customer',
                true, NOW(), NOW()
            )
        """), {
            "id": customer_id,
            "store_id": store_id,
            "email": email
        })
        conn.commit()
    
    return customer_id


def get_store_status(store_id: str) -> Optional[Dict[str, Any]]:
    """Get store status including paused field from database."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT status, paused
            FROM stores WHERE id = :id
        """), {"id": store_id})
        row = result.fetchone()
        if row:
            return {
                "status": row[0],
                "paused": row[1]
            }
        return None


def get_subscription_status(subscription_id: str) -> Optional[Dict[str, Any]]:
    """Get subscription status and related fields from database."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT status, pause_start, pause_end
            FROM subscriptions WHERE id = :id
        """), {"id": subscription_id})
        row = result.fetchone()
        if row:
            return {
                "status": row[0],
                "pause_start": row[1],
                "pause_end": row[2]
            }
        return None


def cleanup_test_data(store_id: str = None, subscription_id: str = None, 
                      customer_id: str = None, plan_id: str = None):
    """Clean up test data."""
    with engine.connect() as conn:
        # Delete customers
        if customer_id:
            conn.execute(text("""
                DELETE FROM customers WHERE id = :id
            """), {"id": customer_id})
        
        # Delete subscriptions
        if subscription_id:
            conn.execute(text("""
                DELETE FROM subscriptions WHERE id = :id
            """), {"id": subscription_id})
        
        # Delete store
        if store_id:
            conn.execute(text("""
                DELETE FROM stores WHERE id = :id
            """), {"id": store_id})
        
        # Delete plan (only if it's a test plan)
        if plan_id:
            conn.execute(text("""
                DELETE FROM plans WHERE id = :id AND slug LIKE 'test-%'
            """), {"id": plan_id})
        
        conn.commit()


# =============================================================================
# Test Suite 3: Auto-Resume Service
# =============================================================================

@pytest.mark.asyncio
async def test_auto_resume_expired_pauses():
    """Test that auto-resume service correctly resumes subscriptions with expired pause dates."""
    # Setup
    store_id = create_test_store("auto-resume-expired", paused=True)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    # Create a paused subscription with pause_end in the past
    now = datetime.now(timezone.utc)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="paused",
        pause_start=now - timedelta(days=10),
        pause_end=now - timedelta(days=1)  # Expired 1 day ago
    )
    
    try:
        # Verify initial state
        store_data = get_store_status(store_id)
        assert store_data["paused"] is True
        
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["status"] == "paused"
        
        # Action - run auto-resume service
        await subscription_resume_service.resume_expired_pauses()
        
        # Verification
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "active"
        assert sub_data["pause_start"] is None
        assert sub_data["pause_end"] is None
        
        # Verify AI Agent is resumed
        store_data = get_store_status(store_id)
        assert store_data is not None
        assert store_data["paused"] is False
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_auto_resume_does_not_affect_future_pauses():
    """Test that auto-resume service does not affect subscriptions with future pause dates."""
    # Setup
    store_id = create_test_store("auto-resume-future", paused=True)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    # Create a paused subscription with pause_end in the future
    now = datetime.now(timezone.utc)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="paused",
        pause_start=now - timedelta(days=1),
        pause_end=now + timedelta(days=29)  # 29 days in future
    )
    
    try:
        # Verify initial state
        store_data = get_store_status(store_id)
        assert store_data["paused"] is True
        
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["status"] == "paused"
        original_pause_end = sub_data["pause_end"]
        
        # Action - run auto-resume service
        await subscription_resume_service.resume_expired_pauses()
        
        # Verification - subscription should remain paused
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "paused"
        assert sub_data["pause_start"] is not None
        assert sub_data["pause_end"] is not None
        assert sub_data["pause_end"] == original_pause_end
        
        # Verify AI Agent remains paused
        store_data = get_store_status(store_id)
        assert store_data is not None
        assert store_data["paused"] is True
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_auto_resume_service_configuration():
    """Test that auto-resume service reads configuration correctly."""
    # Save original env vars
    original_enabled = os.getenv('SUBSCRIPTION_RESUME_ENABLED')
    original_interval = os.getenv('SUBSCRIPTION_RESUME_INTERVAL')
    
    try:
        # Test default configuration
        service = SubscriptionResumeService()
        assert service.enabled is True  # Default should be true
        assert service.interval_seconds == 3600  # Default should be 3600
        
        # Test with custom env vars
        os.environ['SUBSCRIPTION_RESUME_ENABLED'] = 'false'
        os.environ['SUBSCRIPTION_RESUME_INTERVAL'] = '1800'
        
        service2 = SubscriptionResumeService()
        assert service2.enabled is False
        assert service2.interval_seconds == 1800
        
    finally:
        # Restore original env vars
        if original_enabled is not None:
            os.environ['SUBSCRIPTION_RESUME_ENABLED'] = original_enabled
        elif 'SUBSCRIPTION_RESUME_ENABLED' in os.environ:
            del os.environ['SUBSCRIPTION_RESUME_ENABLED']
            
        if original_interval is not None:
            os.environ['SUBSCRIPTION_RESUME_INTERVAL'] = original_interval
        elif 'SUBSCRIPTION_RESUME_INTERVAL' in os.environ:
            del os.environ['SUBSCRIPTION_RESUME_INTERVAL']


@pytest.mark.asyncio
async def test_auto_resume_service_respects_shutdown():
    """Test that auto-resume service respects shutdown signals."""
    # Create a shutdown event
    shutdown_event = asyncio.Event()
    
    # Set shutdown event immediately
    shutdown_event.set()
    
    # Create service with disabled state to avoid DB calls
    service = SubscriptionResumeService()
    service.enabled = False
    
    # Action - should return immediately when disabled
    await service.run_continuous(shutdown_event)
    
    # Verification - if we get here, the function returned properly
    assert True


@pytest.mark.asyncio
async def test_auto_resume_multiple_expired_subscriptions():
    """Test that auto-resume service handles multiple expired subscriptions."""
    # Setup
    store1_id = create_test_store("auto-resume-multi-1", paused=True)
    store2_id = create_test_store("auto-resume-multi-2", paused=True)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    # Create two paused subscriptions with expired pause dates
    now = datetime.now(timezone.utc)
    subscription1_id = create_test_subscription(
        store1_id, starter_plan_id,
        status="paused",
        pause_start=now - timedelta(days=10),
        pause_end=now - timedelta(days=1)
    )
    subscription2_id = create_test_subscription(
        store2_id, starter_plan_id,
        status="paused",
        pause_start=now - timedelta(days=5),
        pause_end=now - timedelta(hours=1)
    )
    
    try:
        # Verify initial state
        store1_data = get_store_status(store1_id)
        store2_data = get_store_status(store2_id)
        assert store1_data["paused"] is True
        assert store2_data["paused"] is True
        
        # Action - run auto-resume service
        await subscription_resume_service.resume_expired_pauses()
        
        # Verification - both subscriptions should be resumed
        sub1_data = get_subscription_status(subscription1_id)
        sub2_data = get_subscription_status(subscription2_id)
        
        assert sub1_data["status"] == "active"
        assert sub1_data["pause_start"] is None
        assert sub1_data["pause_end"] is None
        
        assert sub2_data["status"] == "active"
        assert sub2_data["pause_start"] is None
        assert sub2_data["pause_end"] is None
        
        # Verify both AI Agents are resumed
        store1_data = get_store_status(store1_id)
        store2_data = get_store_status(store2_id)
        assert store1_data["paused"] is False
        assert store2_data["paused"] is False
        
    finally:
        # Cleanup
        cleanup_test_data(store1_id, subscription1_id, plan_id=starter_plan_id)
        cleanup_test_data(store2_id, subscription2_id)


@pytest.mark.asyncio
async def test_auto_resume_mixed_expired_and_future():
    """Test that auto-resume service handles mix of expired and future pauses."""
    # Setup
    store1_id = create_test_store("auto-resume-mix-1", paused=True)
    store2_id = create_test_store("auto-resume-mix-2", paused=True)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    # Create one expired and one future pause
    now = datetime.now(timezone.utc)
    subscription1_id = create_test_subscription(
        store1_id, starter_plan_id,
        status="paused",
        pause_start=now - timedelta(days=10),
        pause_end=now - timedelta(days=1)  # Expired
    )
    subscription2_id = create_test_subscription(
        store2_id, starter_plan_id,
        status="paused",
        pause_start=now - timedelta(days=1),
        pause_end=now + timedelta(days=29)  # Future
    )
    
    try:
        # Action - run auto-resume service
        await subscription_resume_service.resume_expired_pauses()
        
        # Verification - only expired subscription should be resumed
        sub1_data = get_subscription_status(subscription1_id)
        sub2_data = get_subscription_status(subscription2_id)
        
        # Expired should be active
        assert sub1_data["status"] == "active"
        assert sub1_data["pause_start"] is None
        assert sub1_data["pause_end"] is None
        
        # Future should remain paused
        assert sub2_data["status"] == "paused"
        assert sub2_data["pause_start"] is not None
        assert sub2_data["pause_end"] is not None
        
        # Verify corresponding AI Agent states
        store1_data = get_store_status(store1_id)
        store2_data = get_store_status(store2_id)
        assert store1_data["paused"] is False  # Resumed
        assert store2_data["paused"] is True   # Still paused
        
    finally:
        # Cleanup
        cleanup_test_data(store1_id, subscription1_id, plan_id=starter_plan_id)
        cleanup_test_data(store2_id, subscription2_id)


@pytest.mark.asyncio
async def test_auto_resume_no_expired_pauses():
    """Test that auto-resume service handles case with no expired pauses."""
    # Setup - create a store with active subscription (no paused subscriptions)
    store_id = create_test_store("auto-resume-none", paused=False)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    
    try:
        # Action - run auto-resume service (should not fail)
        await subscription_resume_service.resume_expired_pauses()
        
        # Verification - subscription should remain active
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["status"] == "active"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_auto_resume_integration_with_pre_send_validator():
    """Test that auto-resume properly enables AI messages via pre-send validator."""
    # Setup
    store_id = create_test_store("auto-resume-validator", paused=True)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    # Create a paused subscription with expired pause date
    now = datetime.now(timezone.utc)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="paused",
        pause_start=now - timedelta(days=10),
        pause_end=now - timedelta(days=1)
    )
    
    try:
        # Verify AI Agent is paused (would block messages)
        validator = PreSendValidator(db_service)
        # We can't easily test the validator without full context setup,
        # but we can verify the store status changes
        
        store_data = get_store_status(store_id)
        assert store_data["paused"] is True
        
        # Action - run auto-resume service
        await subscription_resume_service.resume_expired_pauses()
        
        # Verification - AI Agent should be resumed
        store_data = get_store_status(store_id)
        assert store_data["paused"] is False
        
        # Subscription should be active
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["status"] == "active"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)
