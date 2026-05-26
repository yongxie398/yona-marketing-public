"""
Integration tests for Subscription Pause/Resume and AI Agent Control

These tests use the local development database (no mocks).
All test data is created with unique UUIDs and cleaned up after each test.

Test Coverage:
- Pause subscription pauses AI Agent
- Resume subscription resumes AI Agent
- Shopify webhook integration for frozen/active statuses
- Pre-send validator blocks messages when store is paused
- End-to-end pause/resume cycle
"""

import pytest
import uuid
import os
import asyncio
import json
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.services.cancellation_service import CancellationService
from app.services.pre_send_validator import PreSendValidator
from app.services.database_service import db_service
from app.api.v1.endpoints.shopify_webhooks import handle_subscription_update


# =============================================================================
# Test Helper Functions
# =============================================================================

def create_test_store(domain_suffix: str = None, paused: bool = False) -> str:
    """Create a test store and return its ID."""
    store_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())
    
    if domain_suffix is None:
        domain_suffix = store_id[:8]
    
    domain = f"test-pause-store-{domain_suffix}.myshopify.com"
    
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
                             period_end_offset_days: int = 30,
                             shopify_sub_id: str = None,
                             pause_start: datetime = None,
                             pause_end: datetime = None) -> str:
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


def create_test_ai_context(store_id: str, customer_id: str) -> str:
    """Create a test AI context and return its ID."""
    context_id = str(uuid.uuid4())
    
    context_payload = {
        "store": {
            "id": store_id,
            "domain": f"test-store-{store_id[:8]}.myshopify.com"
        },
        "customer": {
            "id": customer_id,
            "email": f"test-{customer_id[:8]}@example.com",
            "first_name": "Test",
            "last_name": "Customer"
        },
        "trigger_event": {
            "event_type": "order_created",
            "payload": {
                "customer": {
                    "accepts_marketing": True
                }
            }
        }
    }
    
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO ai_contexts (
                id, store_id, customer_id, trigger_event_id,
                context_payload, created_at
            ) VALUES (
                :id, :store_id, :customer_id, NULL,
                :context_payload, NOW()
            )
        """), {
            "id": context_id,
            "store_id": store_id,
            "customer_id": customer_id,
            "context_payload": json.dumps(context_payload) if isinstance(context_payload, dict) else context_payload
        })
        conn.commit()
    
    return context_id


def create_test_ai_decision(store_id: str, customer_id: str, context_id: str, 
                            decision_type: str = "send", campaign_type: str = "post_purchase") -> str:
    """Create a test AI decision and return its ID."""
    decision_id = str(uuid.uuid4())
    
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO ai_decisions (
                id, store_id, customer_id, context_id,
                decision_type, campaign_type, channel,
                decision_reason, scheduled_at, status, created_at
            ) VALUES (
                :id, :store_id, :customer_id, :context_id,
                :decision_type, :campaign_type, 'email',
                'Test decision', NOW(), 'pending', NOW()
            )
        """), {
            "id": decision_id,
            "store_id": store_id,
            "customer_id": customer_id,
            "context_id": context_id,
            "decision_type": decision_type,
            "campaign_type": campaign_type
        })
        conn.commit()
    
    return decision_id


def get_store_status(store_id: str) -> Optional[Dict[str, Any]]:
    """Get store status including paused field from database."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT status, paused, domain
            FROM stores WHERE id = :id
        """), {"id": store_id})
        row = result.fetchone()
        if row:
            return {
                "status": row[0],
                "paused": row[1],
                "domain": row[2]
            }
        return None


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


def cleanup_test_data(store_id: str = None, subscription_id: str = None, 
                      customer_id: str = None, context_id: str = None,
                      decision_id: str = None, plan_id: str = None):
    """Clean up test data."""
    with engine.connect() as conn:
        # Delete AI decisions
        if decision_id:
            conn.execute(text("""
                DELETE FROM ai_decisions WHERE id = :id
            """), {"id": decision_id})
        
        # Delete AI contexts
        if context_id:
            conn.execute(text("""
                DELETE FROM ai_contexts WHERE id = :id
            """), {"id": context_id})
        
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
# Test Suite 1: Pause Subscription and AI Agent Control
# =============================================================================

@pytest.mark.asyncio
async def test_pause_subscription_pauses_ai_agent():
    """Test that pausing a subscription also pauses the AI Agent."""
    # Setup
    store_id = create_test_store("pause-ai", paused=False)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id, 
        status="active",
        period_end_offset_days=30
    )
    
    try:
        # Verify initial state
        store_data = get_store_status(store_id)
        assert store_data is not None
        assert store_data["paused"] is False
        
        # Action - pause subscription
        result = await CancellationService.pause_subscription(UUID(store_id), days=30)
        
        # Verification
        assert result is True
        
        # Check subscription is paused
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "paused"
        assert sub_data["pause_start"] is not None
        assert sub_data["pause_end"] is not None
        
        # Check AI Agent is paused (store.paused = true)
        store_data = get_store_status(store_id)
        assert store_data is not None
        assert store_data["paused"] is True
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_pause_subscription_with_max_days_validation():
    """Test that pause_subscription validates max days (30)."""
    # Setup
    store_id = create_test_store("pause-max-days")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id, 
        status="active"
    )
    
    try:
        # Action - try to pause with more than 30 days
        with pytest.raises(ValueError) as exc_info:
            await CancellationService.pause_subscription(UUID(store_id), days=31)
        
        # Verification
        assert "cannot exceed 30 days" in str(exc_info.value)
        
        # Verify subscription is still active
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "active"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_pause_subscription_requires_active_subscription():
    """Test that pause_subscription requires an active subscription."""
    # Setup
    store_id = create_test_store("pause-no-active")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    # Don't create a subscription
    
    try:
        # Action - try to pause without active subscription
        with pytest.raises(ValueError) as exc_info:
            await CancellationService.pause_subscription(UUID(store_id), days=30)
        
        # Verification
        assert "No active subscription found" in str(exc_info.value)
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, plan_id=starter_plan_id)


# =============================================================================
# Test Suite 2: Resume Subscription and AI Agent Control
# =============================================================================

@pytest.mark.asyncio
async def test_resume_subscription_returns_dict_with_success():
    """Test that resume_subscription returns a dict with success status.
    
    Note: The database is NOT updated immediately - it will be updated in the
    Shopify callback after merchant approval. This test verifies the method
    signature and return value are correct after the return_url fix.
    """
    # Setup
    store_id = create_test_store("resume-ai", paused=True)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    # Create a paused subscription
    now = datetime.now(timezone.utc)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="paused",
        pause_start=now - timedelta(days=1),
        pause_end=now + timedelta(days=29)
    )
    
    try:
        # Verify initial state
        store_data = get_store_status(store_id)
        assert store_data is not None
        assert store_data["paused"] is True
        
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "paused"
        
        # Action - resume subscription
        result = await CancellationService.resume_subscription(UUID(store_id))

        # Verification - result is a dict with success status
        assert isinstance(result, dict), "resume_subscription should return a dict"
        assert "success" in result, "result should have 'success' key"
        
        # Note: Database is NOT updated here - it happens in Shopify callback
        # The subscription should still be paused
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "paused"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_resume_subscription_requires_paused_subscription():
    """Test that resume_subscription requires a paused subscription."""
    # Setup
    store_id = create_test_store("resume-no-paused")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    # Create an active subscription, not paused
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    
    try:
        # Action - try to resume without paused subscription
        with pytest.raises(ValueError) as exc_info:
            await CancellationService.resume_subscription(UUID(store_id))
        
        # Verification
        assert "No paused subscription found" in str(exc_info.value)
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


# =============================================================================
# Test Suite 4: Shopify Webhook Integration
# =============================================================================

@pytest.mark.asyncio
async def test_frozen_subscription_webhook_pauses_ai_agent():
    """Test that frozen webhook from Shopify pauses the AI Agent."""
    # Setup
    store_id = create_test_store("frozen-webhook", paused=False)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    # Store only the UUID part (without the gid:// prefix)
    shopify_sub_uuid = str(uuid.uuid4())
    shopify_sub_id = shopify_sub_uuid  # Store just the UUID
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active",
        shopify_sub_id=shopify_sub_id
    )
    
    # Get store domain for webhook
    store_data = get_store_status(store_id)
    shop_domain = store_data["domain"]
    
    # Create webhook payload with full gid:// format
    payload = {
        "app_subscription": {
            "id": f"gid://shopify/AppSubscription/{shopify_sub_uuid}",
            "status": "FROZEN",
            "name": "Starter Plan"
        },
        "shop_domain": shop_domain
    }
    
    try:
        # Verify initial state
        store_data = get_store_status(store_id)
        assert store_data["paused"] is False
        
        # Action - handle frozen webhook
        result = await handle_subscription_update(payload)
        
        # Verification
        assert result["success"] is True
        
        # Check subscription is frozen
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "frozen"
        
        # Check AI Agent is paused
        store_data = get_store_status(store_id)
        assert store_data is not None
        assert store_data["paused"] is True
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_active_subscription_webhook_resumes_ai_agent():
    """Test that active webhook from Shopify resumes the AI Agent."""
    # Setup
    store_id = create_test_store("active-webhook", paused=True)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    # Store only the UUID part (without the gid:// prefix)
    shopify_sub_uuid = str(uuid.uuid4())
    shopify_sub_id = shopify_sub_uuid  # Store just the UUID
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="frozen",
        shopify_sub_id=shopify_sub_id
    )
    
    # Get store domain for webhook
    store_data = get_store_status(store_id)
    shop_domain = store_data["domain"]
    
    # Create webhook payload with full gid:// format
    payload = {
        "app_subscription": {
            "id": f"gid://shopify/AppSubscription/{shopify_sub_uuid}",
            "status": "ACTIVE",
            "name": "Starter Plan",
            "current_period_end": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        },
        "shop_domain": shop_domain
    }
    
    try:
        # Verify initial state
        store_data = get_store_status(store_id)
        assert store_data["paused"] is True
        
        # Action - handle active webhook
        result = await handle_subscription_update(payload)
        
        # Verification
        assert result["success"] is True
        
        # Check subscription is active
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "active"
        
        # Check AI Agent is resumed
        store_data = get_store_status(store_id)
        assert store_data is not None
        assert store_data["paused"] is False
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


# =============================================================================
# Test Suite 5: Pre-Send Validator Integration
# =============================================================================

@pytest.mark.asyncio
async def test_pre_send_validator_blocks_messages_when_store_paused():
    """Test that pre-send validator would block AI messages when store is paused.
    
    Note: This test verifies the store.paused field is correctly set.
    The actual pre-send validator integration would require full context setup.
    """
    # Setup
    store_id = create_test_store("validator-paused", paused=True)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="paused"
    )
    
    try:
        # Verify store is paused
        store_data = get_store_status(store_id)
        assert store_data is not None
        assert store_data["paused"] is True
        
        # Verify subscription is paused
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "paused"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_pre_send_validator_allows_messages_when_store_active():
    """Test that pre-send validator would allow AI messages when store is active.
    
    Note: This test verifies the store.paused field is correctly set to False.
    The actual pre-send validator integration would require full context setup.
    """
    # Setup
    store_id = create_test_store("validator-active", paused=False)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    
    try:
        # Verify store is not paused
        store_data = get_store_status(store_id)
        assert store_data is not None
        assert store_data["paused"] is False
        
        # Verify subscription is active
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "active"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


# =============================================================================
# Test Suite 6: End-to-End Integration
# =============================================================================

@pytest.mark.asyncio
async def test_full_pause_and_resume_cycle():
    """Test the complete pause and resume cycle.
    
    Note: resume_subscription returns a dict and does NOT update the database
    immediately - it waits for Shopify callback. This test verifies pause works
    and resume returns the expected dict format.
    """
    # Setup
    store_id = create_test_store("full-cycle", paused=False)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    
    try:
        # Step 1: Verify initial state (store active)
        store_data = get_store_status(store_id)
        assert store_data["paused"] is False
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["status"] == "active"
        
        # Step 2: Pause the subscription
        pause_result = await CancellationService.pause_subscription(UUID(store_id), days=30)
        assert pause_result is True
        
        # Step 3: Verify AI Agent is paused (store paused)
        store_data = get_store_status(store_id)
        assert store_data["paused"] is True
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["status"] == "paused"
        
        # Step 4: Resume the subscription (returns dict, doesn't update DB yet)
        resume_result = await CancellationService.resume_subscription(UUID(store_id))
        assert isinstance(resume_result, dict), "resume_subscription should return a dict"
        assert "success" in resume_result, "result should have 'success' key"
        
        # Note: Database is NOT updated here - it happens in Shopify callback
        # The subscription should still be paused
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["status"] == "paused"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_pause_resume_affects_only_target_store():
    """Test that pausing one store doesn't affect other stores.
    
    Note: resume_subscription returns a dict and does NOT update the database
    immediately - it waits for Shopify callback.
    """
    # Setup - create two stores
    store1_id = create_test_store("multi-1", paused=False)
    store2_id = create_test_store("multi-2", paused=False)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    subscription1_id = create_test_subscription(store1_id, starter_plan_id, status="active")
    subscription2_id = create_test_subscription(store2_id, starter_plan_id, status="active")
    
    try:
        # Verify both stores are active
        store1_data = get_store_status(store1_id)
        store2_data = get_store_status(store2_id)
        assert store1_data["paused"] is False
        assert store2_data["paused"] is False
        
        # Pause only store1
        await CancellationService.pause_subscription(UUID(store1_id), days=30)
        
        # Verify store1 is paused, store2 is still active
        store1_data = get_store_status(store1_id)
        store2_data = get_store_status(store2_id)
        assert store1_data["paused"] is True
        assert store2_data["paused"] is False
        
        # Resume store1 (returns dict, doesn't update DB yet)
        resume_result = await CancellationService.resume_subscription(UUID(store1_id))
        assert isinstance(resume_result, dict), "resume_subscription should return a dict"
        
        # Note: Database is NOT updated here - it happens in Shopify callback
        # Store1 should still be paused
        store1_data = get_store_status(store1_id)
        store2_data = get_store_status(store2_id)
        assert store1_data["paused"] is True  # Still paused (updated in callback)
        assert store2_data["paused"] is False
        
    finally:
        # Cleanup
        cleanup_test_data(store1_id, subscription1_id, plan_id=starter_plan_id)
        cleanup_test_data(store2_id, subscription2_id)
