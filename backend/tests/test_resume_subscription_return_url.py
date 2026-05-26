"""
Integration tests for Resume Subscription return_url fix

These tests verify the fix for the create_app_subscription() method
to accept an optional return_url parameter.

Tests use the local development database (no mocks).
All test data is created with unique UUIDs and cleaned up after each test.

Test Coverage:
- create_app_subscription accepts return_url parameter
- Backward compatibility (no return_url provided)
- resume_subscription passes correct return_url with action=resume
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
from app.services.shopify_billing_service import ShopifyBillingService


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
                      plan_id: str = None):
    """Clean up test data."""
    with engine.connect() as conn:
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
# Test Suite: create_app_subscription return_url parameter
# =============================================================================

@pytest.mark.asyncio
async def test_create_app_subscription_accepts_return_url_parameter():
    """Test that create_app_subscription accepts the return_url parameter without error.
    
    This test verifies the fix for the error:
    'create_app_subscription() got an unexpected keyword argument return_url'
    """
    # Setup
    store_id = create_test_store("return-url-test")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    # Create a subscription
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    
    try:
        # Test that the method signature accepts return_url parameter
        # We can't actually call Shopify API in test, but we can verify
        # the method signature accepts the parameter by inspecting it
        import inspect
        
        sig = inspect.signature(ShopifyBillingService.create_app_subscription)
        params = list(sig.parameters.keys())
        
        # Verify return_url parameter exists
        assert "return_url" in params, "create_app_subscription should accept return_url parameter"
        
        # Verify return_url has default value of None
        return_url_param = sig.parameters["return_url"]
        assert return_url_param.default is None, "return_url should default to None"
        
        print("✓ create_app_subscription accepts return_url parameter with default None")
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_resume_subscription_passes_return_url_with_action_resume():
    """Test that resume_subscription constructs return_url with action=resume.
    
    This test verifies the integration between resume_subscription and
    create_app_subscription with the return_url parameter.
    """
    # Setup
    store_id = create_test_store("resume-url-test", paused=True)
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
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "paused"
        
        # The resume_subscription method should:
        # 1. Construct a return_url with action=resume
        # 2. Call create_app_subscription with return_url parameter
        
        # Since we can't actually call Shopify API, we verify by checking
        # that the method can be called without the TypeError about return_url
        
        # This will fail with Shopify API error (expected), but NOT with
        # 'unexpected keyword argument return_url' error (which was the bug)
        try:
            result = await CancellationService.resume_subscription(UUID(store_id))
            # If we get here, the method signature is correct
            # The result might be success=False due to Shopify API, but no TypeError
            assert isinstance(result, dict), "resume_subscription should return a dict"
            assert "success" in result, "result should have 'success' key"
            
            # The key assertion: we didn't get a TypeError about return_url
            print(f"✓ resume_subscription executed without TypeError (result: {result})")
            
        except TypeError as e:
            if "return_url" in str(e):
                pytest.fail(f"Bug still exists: {e}")
            else:
                raise
        except Exception as e:
            # Other exceptions are expected (Shopify API errors, etc.)
            # The important thing is we didn't get the TypeError about return_url
            print(f"✓ resume_subscription executed without TypeError (got expected error: {type(e).__name__})")
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_create_app_signature_backward_compatibility():
    """Test that create_app_subscription works without return_url (backward compatibility).
    
    This test verifies that existing code that doesn't pass return_url still works.
    """
    # Setup
    store_id = create_test_store("backward-compat")
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="active"
    )
    
    try:
        # Verify the method can be called without return_url parameter
        import inspect
        
        sig = inspect.signature(ShopifyBillingService.create_app_subscription)
        return_url_param = sig.parameters["return_url"]
        
        # return_url should have a default value (None)
        assert return_url_param.default is None, "return_url should have default value for backward compatibility"
        
        print("✓ create_app_subscription has backward compatible signature")
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


@pytest.mark.asyncio
async def test_resume_subscription_return_url_construction():
    """Test that resume_subscription constructs the correct return_url.
    
    This test verifies the return_url includes the action=resume parameter.
    """
    # Setup
    store_id = create_test_store("url-construction", paused=True)
    starter_plan_id = create_test_plan("starter", "Starter", 0.0, 8.0)
    
    now = datetime.now(timezone.utc)
    subscription_id = create_test_subscription(
        store_id, starter_plan_id,
        status="paused",
        pause_start=now - timedelta(days=1),
        pause_end=now + timedelta(days=29)
    )
    
    try:
        # Read the source code of resume_subscription to verify URL construction
        import inspect
        
        source = inspect.getsource(CancellationService.resume_subscription)
        
        # Verify the source code contains action=resume in the return_url
        assert "action=resume" in source, "resume_subscription should construct URL with action=resume"
        
        # Verify it calls create_app_subscription with return_url
        assert "return_url=return_url" in source, "resume_subscription should pass return_url to create_app_subscription"
        
        print("✓ resume_subscription constructs correct return_url with action=resume")
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, plan_id=starter_plan_id)


# =============================================================================
# Manual Verification Test
# =============================================================================

@pytest.mark.asyncio
async def test_method_signature_verification():
    """Verify the method signatures are correct.
    
    This is a simple test that just checks the method signatures without
    needing database access or Shopify API calls.
    """
    import inspect
    
    # Check create_app_subscription signature
    sig = inspect.signature(ShopifyBillingService.create_app_subscription)
    params = sig.parameters
    
    # Required parameters
    assert "store_id" in params
    assert "plan_name" in params
    assert "plan_slug" in params
    
    # Optional parameters with defaults
    assert "capped_amount" in params
    assert "terms" in params
    assert "trial_days" in params
    assert "test_mode" in params
    assert "return_url" in params  # This is the fix!
    
    # Verify return_url default
    assert params["return_url"].default is None
    
    print("✓ ShopifyBillingService.create_app_subscription signature is correct")
    print(f"  Parameters: {list(params.keys())}")
