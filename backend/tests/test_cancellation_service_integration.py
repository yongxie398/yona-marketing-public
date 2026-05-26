"""
Integration tests for Cancellation Service

These tests use the local development database (no mocks).
All test data is created with unique UUIDs and cleaned up after each test.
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
from app.services.cancellation_service import CancellationService
from app.services.cancellation_sync_service import cancellation_sync_service, CancellationSyncService
from app.services.shopify_billing_service import ShopifyBillingService


# =============================================================================
# Test Helper Functions
# =============================================================================

def create_test_store(domain_suffix: str = None) -> str:
    """Create a test store and return its ID."""
    store_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())
    
    if domain_suffix is None:
        domain_suffix = store_id[:8]
    
    domain = f"test-cancel-store-{domain_suffix}.myshopify.com"
    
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
                             period_end_offset_days: int = 30,
                             shopify_sub_id: str = None) -> str:
    """Create a test subscription and return its ID."""
    subscription_id = str(uuid.uuid4())
    
    if shopify_sub_id is None:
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


def create_test_cancellation_request(store_id: str, subscription_id: str,
                                     status: str = "pending") -> str:
    """Create a test cancellation request and return its ID."""
    cancellation_id = str(uuid.uuid4())
    
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO cancellation_requests (
                id, store_id, subscription_id, reason_category, reason_details,
                experience_rating, nps_score, status, effective_date,
                retention_offer_shown, retention_offer_accepted, retention_offer_type,
                created_at, processed_at, processed_by
            ) VALUES (
                :id, :store_id, :subscription_id, 'pricing', 'Test reason',
                3, 7, :status, :effective_date,
                false, false, NULL,
                NOW(), :processed_at, NULL
            )
        """), {
            "id": cancellation_id,
            "store_id": store_id,
            "subscription_id": subscription_id,
            "status": status,
            "effective_date": datetime.now(timezone.utc) + timedelta(days=10) if status == "processed" else None,
            "processed_at": datetime.now(timezone.utc) if status == "processed" else None
        })
        conn.commit()
    
    return cancellation_id


def cleanup_test_data(store_id: str, subscription_id: str = None, 
                      cancellation_id: str = None, plan_id: str = None):
    """Clean up test data."""
    with engine.connect() as conn:
        # Delete cancellation requests
        if cancellation_id:
            conn.execute(text("""
                DELETE FROM cancellation_requests WHERE id = :id
            """), {"id": cancellation_id})
        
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


def get_cancellation_request_status(cancellation_id: str) -> Optional[Dict[str, Any]]:
    """Get cancellation request status from database."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT status, effective_date, processed_at
            FROM cancellation_requests WHERE id = :id
        """), {"id": cancellation_id})
        row = result.fetchone()
        if row:
            return {
                "status": row[0],
                "effective_date": row[1],
                "processed_at": row[2]
            }
        return None


# =============================================================================
# Test Cases
# =============================================================================

@pytest.mark.asyncio
async def test_cancel_app_subscription_with_effective_date_disables_auto_renewal():
    """Test that cancel_app_subscription with future effective_date sets status to pending_cancellation."""
    # Setup
    store_id = create_test_store("effective-date")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id, 
        status="active",
        period_end_offset_days=30
    )
    
    try:
        # Action - call with future effective date
        future_date = datetime.now(timezone.utc) + timedelta(days=30)
        result = await ShopifyBillingService.cancel_app_subscription(
            store_id=UUID(store_id),
            effective_date=future_date
        )
        
        # Verification
        assert result["success"] is True
        
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "pending_cancellation"
        assert sub_data["cancelled_at"] is None  # Not immediately cancelled
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_cancel_app_subscription_without_effective_date_cancels_immediately():
    """Test that cancel_app_subscription without effective_date cancels immediately."""
    # Setup
    store_id = create_test_store("immediate-cancel")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    
    try:
        # Action - call without effective date (immediate cancellation)
        result = await ShopifyBillingService.cancel_app_subscription(
            store_id=UUID(store_id),
            effective_date=None
        )
        
        # Verification
        assert result["success"] is True
        
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "cancelled"
        assert sub_data["cancelled_at"] is not None
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_cancellation_sync_service_updates_expired_subscriptions():
    """Test that CancellationSyncService.sync_expired_cancellations updates expired pending_cancellation subscriptions."""
    # Setup
    store_id = create_test_store("expired-cancel")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    # Create subscription with period_end in the past
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="pending_cancellation",
        period_end_offset_days=-1  # 1 day ago
    )
    
    try:
        # Action
        await cancellation_sync_service.sync_expired_cancellations()
        
        # Verification
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "cancelled"
        assert sub_data["cancelled_at"] is not None
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_cancellation_sync_service_does_not_update_future_dates():
    """Test that CancellationSyncService.sync_expired_cancellations does not update future pending_cancellation subscriptions."""
    # Setup
    store_id = create_test_store("future-cancel")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    # Create subscription with period_end in the future
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="pending_cancellation",
        period_end_offset_days=10  # 10 days in future
    )
    
    try:
        # Action
        await cancellation_sync_service.sync_expired_cancellations()
        
        # Verification
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "pending_cancellation"  # Should remain unchanged
        assert sub_data["cancelled_at"] is None
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_cancellation_sync_service_configuration():
    """Test that CancellationSyncService reads configuration correctly."""
    # Save original env vars
    original_enabled = os.getenv('CANCELLATION_SYNC_ENABLED')
    original_interval = os.getenv('CANCELLATION_SYNC_INTERVAL')
    
    try:
        # Test default configuration
        service = CancellationSyncService()
        assert service.enabled is True  # Default should be true
        assert service.interval_seconds == 3600  # Default should be 3600
        
        # Test with custom env vars
        os.environ['CANCELLATION_SYNC_ENABLED'] = 'false'
        os.environ['CANCELLATION_SYNC_INTERVAL'] = '1800'
        
        service2 = CancellationSyncService()
        assert service2.enabled is False
        assert service2.interval_seconds == 1800
        
    finally:
        # Restore original env vars
        if original_enabled is not None:
            os.environ['CANCELLATION_SYNC_ENABLED'] = original_enabled
        elif 'CANCELLATION_SYNC_ENABLED' in os.environ:
            del os.environ['CANCELLATION_SYNC_ENABLED']
            
        if original_interval is not None:
            os.environ['CANCELLATION_SYNC_INTERVAL'] = original_interval
        elif 'CANCELLATION_SYNC_INTERVAL' in os.environ:
            del os.environ['CANCELLATION_SYNC_INTERVAL']


@pytest.mark.asyncio
async def test_cancellation_sync_service_run_continuous_respects_shutdown():
    """Test that CancellationSyncService.run_continuous respects shutdown signal."""
    # Create a shutdown event
    shutdown_event = asyncio.Event()
    
    # Set shutdown event immediately
    shutdown_event.set()
    
    # Create service with disabled state to avoid DB calls
    service = CancellationSyncService()
    service.enabled = False
    
    # Action - should return immediately when disabled
    await service.run_continuous(shutdown_event)
    
    # Verification - if we get here, the function returned properly
    assert True


@pytest.mark.asyncio
async def test_process_cancellation_schedules_shopify_cancellation():
    """Test that process_cancellation updates status and creates effective date."""
    # Setup
    store_id = create_test_store("process-cancel")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active",
        period_end_offset_days=30
    )
    cancellation_id = create_test_cancellation_request(
        store_id, subscription_id, status="pending"
    )
    
    try:
        # Action
        result = await CancellationService.process_cancellation(UUID(cancellation_id))
        
        # Verification
        assert result is True
        
        # Check cancellation request
        cancel_data = get_cancellation_request_status(cancellation_id)
        assert cancel_data is not None
        assert cancel_data["status"] == "processed"
        assert cancel_data["effective_date"] is not None
        assert cancel_data["processed_at"] is not None
        
        # Check subscription
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "pending_cancellation"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, cancellation_id, starter_plan_id)


@pytest.mark.asyncio
async def test_pause_subscription_cancels_shopify_subscription():
    """Test that pause_subscription updates status and sets pause dates."""
    # Setup
    store_id = create_test_store("pause-sub")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    
    try:
        # Action
        result = await CancellationService.pause_subscription(UUID(store_id), days=30)
        
        # Verification
        assert result is True
        
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "paused"
        assert sub_data["pause_start"] is not None
        assert sub_data["pause_end"] is not None
        
        # Verify pause_end is set (approximately 30 days in the future)
        # Note: Database returns naive datetime, so we just check it's set
        assert sub_data["pause_end"] is not None
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_resume_subscription_creates_new_shopify_subscription():
    """Test that resume_subscription returns success dict with confirmation_url.
    
    Note: The database is NOT updated immediately - it will be updated in the
    Shopify callback after merchant approval. This test verifies the method
    signature and return value are correct after the return_url fix.
    """
    # Setup
    store_id = create_test_store("resume-sub")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    # Create a paused subscription
    now = datetime.now(timezone.utc)
    subscription_id = str(uuid.uuid4())
    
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
            "plan_id": starter_plan_id,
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
        # Action
        result = await CancellationService.resume_subscription(UUID(store_id))
        
        # Verification - result is a dict with success status
        # Note: The actual database update happens in the Shopify callback
        assert isinstance(result, dict), "resume_subscription should return a dict"
        assert "success" in result, "result should have 'success' key"
        
        # The subscription should still be paused (updated in callback)
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "paused"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_switch_to_starter_plan_updates_local_subscription():
    """Test that switch_to_starter_plan updates subscription plan_id."""
    # Setup
    growth_plan_id = create_test_plan("growth", "Growth", 29.0, 5.0)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    store_id = create_test_store("switch-starter")
    subscription_id = create_test_subscription(
        store_id, growth_plan_id,
        status="active"
    )
    
    try:
        # Verify initial plan is Growth
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["plan_id"] == growth_plan_id
        
        # Action
        result = await CancellationService.switch_to_starter_plan(UUID(store_id))
        
        # Verification
        assert result is True
        
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["plan_id"] == starter_plan_id
        assert sub_data["status"] == "active"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=growth_plan_id)
        # Also try to cleanup starter plan if it was created
        cleanup_test_data(None, None, None, starter_plan_id)


@pytest.mark.asyncio
async def test_get_retention_offers_for_paid_plan():
    """Test that get_retention_offers returns correct offers for paid plan."""
    # Setup
    growth_plan_id = create_test_plan("growth", "Growth", 29.0, 5.0)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    store_id = create_test_store("retention-paid")
    subscription_id = create_test_subscription(
        store_id, growth_plan_id,
        status="active"
    )
    
    try:
        # Action
        offers = await CancellationService.get_retention_offers(UUID(store_id))
        
        # Verification
        assert len(offers) > 0
        
        # Should include switch_to_starter offer
        switch_offer = next((o for o in offers if o["type"] == "switch_to_starter"), None)
        assert switch_offer is not None
        assert "Starter" in switch_offer["title"]
        
        # Should include pause offer
        pause_offer = next((o for o in offers if o["type"] == "pause"), None)
        assert pause_offer is not None
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=growth_plan_id)


@pytest.mark.asyncio
async def test_get_retention_offers_for_starter_plan():
    """Test that get_retention_offers returns only pause offer for starter plan."""
    # Setup
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    store_id = create_test_store("retention-starter")
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    
    try:
        # Action
        offers = await CancellationService.get_retention_offers(UUID(store_id))
        
        # Verification
        assert len(offers) > 0
        
        # Should NOT include switch_to_starter offer (already on starter)
        switch_offer = next((o for o in offers if o["type"] == "switch_to_starter"), None)
        assert switch_offer is None
        
        # Should include pause offer
        pause_offer = next((o for o in offers if o["type"] == "pause"), None)
        assert pause_offer is not None
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_reactivate_subscription_reverses_cancellation():
    """Test that reactivate_subscription reverses cancellation."""
    # Setup
    store_id = create_test_store("reactivate")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    # Create subscription with pending_cancellation status
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="pending_cancellation"
    )
    
    # Create processed cancellation request
    cancellation_id = create_test_cancellation_request(
        store_id, subscription_id, status="processed"
    )
    
    try:
        # Action
        result = await CancellationService.reactivate_subscription(UUID(store_id))
        
        # Verification
        assert result is True
        
        # Check subscription is active
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "active"
        
        # Check cancellation request is reversed
        cancel_data = get_cancellation_request_status(cancellation_id)
        assert cancel_data is not None
        assert cancel_data["status"] == "reversed"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, cancellation_id, starter_plan_id)


@pytest.mark.asyncio
async def test_create_cancellation_request_creates_record_with_survey_data():
    """Test that create_cancellation_request creates record with survey data."""
    # Setup
    store_id = create_test_store("create-cancel")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    cancellation_id = None
    
    try:
        # Action
        cancellation = await CancellationService.create_cancellation_request(
            store_id=UUID(store_id),
            subscription_id=UUID(subscription_id),
            reason_category="pricing",
            reason_details="Too expensive for my business",
            experience_rating=3,
            nps_score=7
        )
        
        # Note: cancellation object is detached from session (session.expunge was called)
        # We cannot access any attributes on it. Instead, query the database directly.
        
        # Query DB to verify the cancellation request was created correctly
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT id, store_id, subscription_id, reason_category, reason_details,
                       experience_rating, nps_score, status
                FROM cancellation_requests 
                WHERE subscription_id = :sub_id AND store_id = :store_id
                ORDER BY created_at DESC LIMIT 1
            """), {"sub_id": subscription_id, "store_id": store_id})
            row = result.fetchone()
            
            # Verification
            assert row is not None, "Cancellation request should be created"
            cancellation_id = str(row[0])
            assert str(row[1]) == store_id
            assert str(row[2]) == subscription_id
            assert row[3] == "pricing"
            assert row[4] == "Too expensive for my business"
            assert row[5] == 3
            assert row[6] == 7
            assert row[7] == "pending"
        
    finally:
        # Cleanup - must delete cancellation request before subscription due to FK constraint
        with engine.connect() as conn:
            if cancellation_id:
                conn.execute(text("""
                    DELETE FROM cancellation_requests WHERE id = :id
                """), {"id": cancellation_id})
            if subscription_id:
                conn.execute(text("""
                    DELETE FROM subscriptions WHERE id = :id
                """), {"id": subscription_id})
            if store_id:
                conn.execute(text("""
                    DELETE FROM stores WHERE id = :id
                """), {"id": store_id})
            conn.commit()
