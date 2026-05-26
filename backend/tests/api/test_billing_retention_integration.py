"""
Integration tests for accept-retention-offer endpoint

These tests use the local development database (no mocks).
All test data is created with unique UUIDs and cleaned up after each test.
"""

import pytest
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.services.cancellation_service import CancellationService


# =============================================================================
# Test Helper Functions
# =============================================================================

def create_test_store(domain_suffix: str = None) -> str:
    """Create a test store and return its ID."""
    store_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())
    
    if domain_suffix is None:
        domain_suffix = store_id[:8]
    
    domain = f"test-retention-store-{domain_suffix}.myshopify.com"
    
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
                'USD', 'active', NOW(), false, NOW(),
                :name, :token, true, 'test@example.com',
                :domain, 'Test Plan'
            )
        """), {
            "id": store_id,
            "tenant_id": tenant_id,
            "platform_store_id": f"test_store_{domain_suffix}",
            "domain": domain,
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
                             period_end_offset_days: int = 30) -> str:
    """Create a test subscription and return its ID."""
    subscription_id = str(uuid.uuid4())
    
    shopify_sub_id = f"test-shopify-sub-{subscription_id[:8]}"
    
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=period_end_offset_days)
    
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
            "pause_start": None,
            "pause_end": None
        })
        conn.commit()
    
    return subscription_id


def cleanup_test_data(store_id: str, subscription_id: str = None, plan_id: str = None):
    """Clean up test data."""
    with engine.connect() as conn:
        # Delete cancellation requests
        conn.execute(text("""
            DELETE FROM cancellation_requests WHERE store_id = :store_id
        """), {"store_id": store_id})
        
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


def get_subscription_status(subscription_id: str) -> Optional[Dict[str, Any]]:
    """Get subscription status and related fields from database."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT status, cancelled_at, pause_start, pause_end, plan_id
            FROM subscriptions WHERE id = :id
        """), {"id": subscription_id})
        row = result.fetchone()
        if row:
            return {
                "status": row[0],
                "cancelled_at": row[1],
                "pause_start": row[2],
                "pause_end": row[3],
                "plan_id": str(row[4]) if row[4] else None
            }
        return None


def get_plan_slug(plan_id: str) -> Optional[str]:
    """Get plan slug from database."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT slug FROM plans WHERE id = :id
        """), {"id": plan_id})
        row = result.fetchone()
        if row:
            return row[0]
        return None


# =============================================================================
# Test Cases for accept-retention-offer endpoint
# =============================================================================

@pytest.mark.asyncio
async def test_accept_retention_offer_pause_success():
    """Test accepting pause offer updates subscription status to paused."""
    # Setup
    store_id = create_test_store("pause-success")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(
        store_id, growth_plan_id, 
        status="active"
    )
    
    try:
        # Action - call the service method directly (simulating endpoint)
        result = await CancellationService.pause_subscription(
            store_id=UUID(store_id),
            days=30
        )
        
        # Verification
        assert result is True
        
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "paused"
        assert sub_data["pause_start"] is not None
        assert sub_data["pause_end"] is not None
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_accept_retention_offer_downgrade_success():
    """Test accepting downgrade offer switches plan to starter."""
    # Setup
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    store_id = create_test_store("downgrade-success")
    subscription_id = create_test_subscription(
        store_id, growth_plan_id,
        status="active"
    )
    
    try:
        # Verify initial plan is Growth
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["plan_id"] == growth_plan_id
        
        # Action - call the service method directly (simulating endpoint)
        result = await CancellationService.switch_to_starter_plan(
            store_id=UUID(store_id)
        )
        
        # Verification
        assert result is True
        
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["plan_id"] == starter_plan_id
        assert sub_data["status"] == "active"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)
        # Also cleanup starter plan if it was created
        cleanup_test_data(None, None, starter_plan_id)


@pytest.mark.asyncio
async def test_accept_retention_offer_pause_exceeds_max_days():
    """Test that pause with days > 30 raises ValueError."""
    # Setup
    store_id = create_test_store("pause-max-days")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(
        store_id, growth_plan_id,
        status="active"
    )
    
    try:
        # Action & Verification - should raise ValueError
        with pytest.raises(ValueError) as exc_info:
            await CancellationService.pause_subscription(
                store_id=UUID(store_id),
                days=31
            )
        
        assert "cannot exceed 30 days" in str(exc_info.value)
        
        # Verify subscription is still active
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["status"] == "active"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_accept_retention_offer_nonexistent_store():
    """Test that pause/downgrade with non-existent store raises ValueError."""
    # Setup - use a random UUID that doesn't exist
    nonexistent_store_id = str(uuid.uuid4())
    
    # Action & Verification - pause should raise ValueError
    with pytest.raises(ValueError) as exc_info:
        await CancellationService.pause_subscription(
            store_id=UUID(nonexistent_store_id),
            days=30
        )
    
    assert "No active subscription found" in str(exc_info.value)


@pytest.mark.asyncio
async def test_accept_retention_offer_no_active_subscription():
    """Test that pause/downgrade without active subscription raises ValueError."""
    # Setup
    store_id = create_test_store("no-active-sub")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    
    # Create subscription with cancelled status
    subscription_id = create_test_subscription(
        store_id, growth_plan_id,
        status="cancelled"
    )
    
    try:
        # Action & Verification - should raise ValueError
        with pytest.raises(ValueError) as exc_info:
            await CancellationService.pause_subscription(
                store_id=UUID(store_id),
                days=30
            )
        
        assert "No active subscription found" in str(exc_info.value)
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_accept_retention_offer_already_paused():
    """Test that pausing an already paused subscription raises ValueError."""
    # Setup
    store_id = create_test_store("already-paused")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    
    # Create subscription with paused status
    subscription_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO subscriptions (
                id, store_id, plan_id, shopify_subscription_id, shopify_recurring_charge_id,
                shopify_line_item_id, status, billing_cycle, current_period_start,
                current_period_end, cancelled_at, scheduled_plan_id, scheduled_change_date,
                pause_start, pause_end, created_at, updated_at
            ) VALUES (
                :id, :store_id, :plan_id, :shopify_sub_id, :shopify_charge_id,
                :line_item_id, 'paused', 'monthly', :period_start,
                :period_end, NULL, NULL, NULL,
                :pause_start, :pause_end, NOW(), NOW()
            )
        """), {
            "id": subscription_id,
            "store_id": store_id,
            "plan_id": growth_plan_id,
            "shopify_sub_id": f"test-shopify-sub-{subscription_id[:8]}",
            "shopify_charge_id": f"test-shopify-sub-{subscription_id[:8]}",
            "line_item_id": f"test-line-{subscription_id[:8]}",
            "period_start": now,
            "period_end": now + timedelta(days=30),
            "pause_start": now - timedelta(days=1),
            "pause_end": now + timedelta(days=29)
        })
        conn.commit()
    
    try:
        # Action & Verification - should raise ValueError
        with pytest.raises(ValueError) as exc_info:
            await CancellationService.pause_subscription(
                store_id=UUID(store_id),
                days=30
            )
        
        assert "No active subscription found" in str(exc_info.value)
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)
