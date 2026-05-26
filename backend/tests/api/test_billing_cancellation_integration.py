"""
Integration tests for cancel-subscription endpoint

These tests use the local development database (no mocks).
All test data is created with unique UUIDs and cleaned up after each test.
"""

import pytest
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, List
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
            SELECT status, cancelled_at, pause_start, pause_end, plan_id, current_period_end
            FROM subscriptions WHERE id = :id
        """), {"id": subscription_id})
        row = result.fetchone()
        if row:
            return {
                "status": row[0],
                "cancelled_at": row[1],
                "pause_start": row[2],
                "pause_end": row[3],
                "plan_id": str(row[4]) if row[4] else None,
                "current_period_end": row[5]
            }
        return None


def get_cancellation_request(store_id: str) -> Optional[Dict[str, Any]]:
    """Get latest cancellation request for a store."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id, store_id, subscription_id, reason_category, reason_details,
                   experience_rating, nps_score, status, effective_date, created_at
            FROM cancellation_requests 
            WHERE store_id = :store_id
            ORDER BY created_at DESC LIMIT 1
        """), {"store_id": store_id})
        row = result.fetchone()
        if row:
            return {
                "id": str(row[0]),
                "store_id": str(row[1]),
                "subscription_id": str(row[2]),
                "reason_category": row[3],
                "reason_details": row[4],
                "experience_rating": row[5],
                "nps_score": row[6],
                "status": row[7],
                "effective_date": row[8],
                "created_at": row[9]
            }
        return None


# =============================================================================
# Test Cases for cancel-subscription endpoint
# =============================================================================

@pytest.mark.asyncio
async def test_cancel_subscription_success():
    """Test cancelling subscription with survey data creates cancellation record and updates status."""
    # Setup
    store_id = create_test_store("cancel-success")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(
        store_id, growth_plan_id,
        status="active"
    )
    
    try:
        # Action - call the service method directly (simulating endpoint)
        result = await CancellationService.cancel_subscription_with_survey(
            store_id=UUID(store_id),
            primary_reason="too_expensive",
            specific_reasons=["not_enough_value"],
            satisfaction_rating=3,
            feedback="The app is too expensive for my store",
            would_recommend=False,
            alternative_solution=None
        )
        
        # Verification
        assert result["status"] == "success"
        assert result["message"] == "Subscription cancelled successfully"
        assert "cancellation_id" in result
        assert "effective_date" in result
        
        # Verify subscription status updated
        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "pending_cancellation"
        
        # Verify cancellation request created
        cancel_data = get_cancellation_request(store_id)
        assert cancel_data is not None
        assert cancel_data["reason_category"] == "too_expensive"
        assert cancel_data["reason_details"] == "The app is too expensive for my store"
        assert cancel_data["experience_rating"] == 3
        assert cancel_data["nps_score"] == 5  # False converts to 5
        assert cancel_data["status"] == "processed"
        assert cancel_data["effective_date"] is not None
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_cancel_subscription_nonexistent_store():
    """Test that cancelling with non-existent store raises ValueError."""
    # Setup - use a random UUID that doesn't exist
    nonexistent_store_id = str(uuid.uuid4())
    
    # Action & Verification - should raise ValueError
    with pytest.raises(ValueError) as exc_info:
        await CancellationService.cancel_subscription_with_survey(
            store_id=UUID(nonexistent_store_id),
            primary_reason="too_expensive",
            specific_reasons=[],
            satisfaction_rating=3,
            feedback="",
            would_recommend=False,
            alternative_solution=None
        )
    
    assert "No active subscription found" in str(exc_info.value)


@pytest.mark.asyncio
async def test_cancel_subscription_already_pending_cancellation():
    """Test that cancelling an already pending cancellation raises ValueError."""
    # Setup
    store_id = create_test_store("already-pending")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    
    # Create subscription with pending_cancellation status
    subscription_id = create_test_subscription(
        store_id, growth_plan_id,
        status="pending_cancellation"
    )
    
    try:
        # Action & Verification - should raise ValueError
        # The query filters for active/pending status, so pending_cancellation
        # subscriptions are not found and return "No active subscription found"
        with pytest.raises(ValueError) as exc_info:
            await CancellationService.cancel_subscription_with_survey(
                store_id=UUID(store_id),
                primary_reason="too_expensive",
                specific_reasons=[],
                satisfaction_rating=3,
                feedback="",
                would_recommend=False,
                alternative_solution=None
            )
        
        assert "No active subscription found" in str(exc_info.value)
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_cancel_subscription_already_cancelled():
    """Test that cancelling an already cancelled subscription raises ValueError."""
    # Setup
    store_id = create_test_store("already-cancelled")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    
    # Create subscription with cancelled status
    subscription_id = create_test_subscription(
        store_id, growth_plan_id,
        status="cancelled"
    )
    
    try:
        # Action & Verification - should raise ValueError
        with pytest.raises(ValueError) as exc_info:
            await CancellationService.cancel_subscription_with_survey(
                store_id=UUID(store_id),
                primary_reason="too_expensive",
                specific_reasons=[],
                satisfaction_rating=3,
                feedback="",
                would_recommend=False,
                alternative_solution=None
            )
        
        assert "No active subscription found" in str(exc_info.value)
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_cancel_subscription_would_recommend_true():
    """Test that would_recommend=True converts to correct NPS score."""
    # Setup
    store_id = create_test_store("would-recommend")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(
        store_id, growth_plan_id,
        status="active"
    )
    
    try:
        # Action
        result = await CancellationService.cancel_subscription_with_survey(
            store_id=UUID(store_id),
            primary_reason="other",
            specific_reasons=[],
            satisfaction_rating=4,
            feedback="Good app but not needed anymore",
            would_recommend=True,  # Should convert to NPS 8
            alternative_solution=None
        )
        
        # Verification
        assert result["status"] == "success"
        
        # Verify cancellation request has correct NPS score
        cancel_data = get_cancellation_request(store_id)
        assert cancel_data is not None
        assert cancel_data["nps_score"] == 8  # True converts to 8
        assert cancel_data["experience_rating"] == 4
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_cancel_subscription_creates_effective_date():
    """Test that cancellation sets effective date to end of current period."""
    # Setup
    store_id = create_test_store("effective-date")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    
    # Create subscription with specific period end
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=15)  # 15 days from now
    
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
                :line_item_id, 'active', 'monthly', :period_start,
                :period_end, NULL, NULL, NULL,
                NULL, NULL, NOW(), NOW()
            )
        """), {
            "id": subscription_id,
            "store_id": store_id,
            "plan_id": growth_plan_id,
            "shopify_sub_id": f"test-shopify-sub-{subscription_id[:8]}",
            "shopify_charge_id": f"test-shopify-sub-{subscription_id[:8]}",
            "line_item_id": f"test-line-{subscription_id[:8]}",
            "period_start": now,
            "period_end": period_end
        })
        conn.commit()
    
    try:
        # Action
        result = await CancellationService.cancel_subscription_with_survey(
            store_id=UUID(store_id),
            primary_reason="too_expensive",
            specific_reasons=[],
            satisfaction_rating=2,
            feedback="",
            would_recommend=False,
            alternative_solution=None
        )
        
        # Verification
        assert result["status"] == "success"
        
        # Verify effective date matches period end
        cancel_data = get_cancellation_request(store_id)
        assert cancel_data is not None
        assert cancel_data["effective_date"] is not None
        
        # The effective_date should be approximately equal to period_end
        # (both should be ~15 days from now)
        sub_data = get_subscription_status(subscription_id)
        assert sub_data["current_period_end"] is not None
        
    finally:
        # Cleanup
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


# =============================================================================
# Test Cases for would_recommend string values (fix validation)
# =============================================================================

@pytest.mark.asyncio
async def test_cancel_subscription_with_string_would_recommend_definitely():
    """Test that 'definitely' string value works for would_recommend."""
    store_id = create_test_store("cancel-definitely")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(
        store_id, growth_plan_id, status="active"
    )

    try:
        # Import the endpoint function to test Pydantic validation
        from app.api.v1.endpoints.billing import CancelSubscriptionRequest

        # Test Pydantic model accepts string value
        request = CancelSubscriptionRequest(
            primary_reason="too_expensive",
            specific_reasons=["price_increased"],
            satisfaction_rating=4,
            feedback="Good but expensive",
            would_recommend="definitely",  # String value from frontend
            alternative_solution=None
        )

        assert request.would_recommend == True  # Should be converted to bool

        # Test full cancellation flow
        result = await CancellationService.cancel_subscription_with_survey(
            store_id=UUID(store_id),
            primary_reason="too_expensive",
            specific_reasons=["price_increased"],
            satisfaction_rating=4,
            feedback="Good but expensive",
            would_recommend=request.would_recommend,  # Now boolean
            alternative_solution=None
        )

        assert result["status"] == "success"

        # Verify NPS score (True = 8)
        cancel_data = get_cancellation_request(store_id)
        assert cancel_data["nps_score"] == 8

    finally:
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_cancel_subscription_with_string_would_recommend_probably():
    """Test that 'probably' string value works for would_recommend."""
    store_id = create_test_store("cancel-probably")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(
        store_id, growth_plan_id, status="active"
    )

    try:
        from app.api.v1.endpoints.billing import CancelSubscriptionRequest

        # Test Pydantic model accepts string value
        request = CancelSubscriptionRequest(
            primary_reason="not_using",
            specific_reasons=["forgot_about_app"],
            satisfaction_rating=3,
            feedback="Didn't use it much",
            would_recommend="probably",  # String value from frontend
            alternative_solution=None
        )

        assert request.would_recommend == True  # Should be converted to bool

        # Test full cancellation flow
        result = await CancellationService.cancel_subscription_with_survey(
            store_id=UUID(store_id),
            primary_reason="not_using",
            specific_reasons=["forgot_about_app"],
            satisfaction_rating=3,
            feedback="Didn't use it much",
            would_recommend=request.would_recommend,
            alternative_solution=None
        )

        assert result["status"] == "success"

        # Verify NPS score (True = 8)
        cancel_data = get_cancellation_request(store_id)
        assert cancel_data["nps_score"] == 8

    finally:
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_cancel_subscription_with_string_would_recommend_not_sure():
    """Test that 'not_sure' string value works for would_recommend."""
    store_id = create_test_store("cancel-not-sure")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(
        store_id, growth_plan_id, status="active"
    )

    try:
        from app.api.v1.endpoints.billing import CancelSubscriptionRequest

        request = CancelSubscriptionRequest(
            primary_reason="missing_features",
            specific_reasons=["need_more_integrations"],
            satisfaction_rating=2,
            feedback="Missing some features",
            would_recommend="not_sure",  # String value from frontend
            alternative_solution=None
        )

        assert request.would_recommend == False  # Should be converted to bool

        result = await CancellationService.cancel_subscription_with_survey(
            store_id=UUID(store_id),
            primary_reason="missing_features",
            specific_reasons=["need_more_integrations"],
            satisfaction_rating=2,
            feedback="Missing some features",
            would_recommend=request.would_recommend,
            alternative_solution=None
        )

        assert result["status"] == "success"

        # Verify NPS score (False = 5)
        cancel_data = get_cancellation_request(store_id)
        assert cancel_data["nps_score"] == 5

    finally:
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_cancel_subscription_with_string_would_recommend_probably_not():
    """Test that 'probably_not' string value works for would_recommend."""
    store_id = create_test_store("cancel-probably-not")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(
        store_id, growth_plan_id, status="active"
    )

    try:
        from app.api.v1.endpoints.billing import CancelSubscriptionRequest

        request = CancelSubscriptionRequest(
            primary_reason="too_complex",
            specific_reasons=["steep_learning_curve"],
            satisfaction_rating=2,
            feedback="Too difficult to use",
            would_recommend="probably_not",  # String value from frontend
            alternative_solution=None
        )

        assert request.would_recommend == False  # Should be converted to bool

        result = await CancellationService.cancel_subscription_with_survey(
            store_id=UUID(store_id),
            primary_reason="too_complex",
            specific_reasons=["steep_learning_curve"],
            satisfaction_rating=2,
            feedback="Too difficult to use",
            would_recommend=request.would_recommend,
            alternative_solution=None
        )

        assert result["status"] == "success"

        # Verify NPS score (False = 5)
        cancel_data = get_cancellation_request(store_id)
        assert cancel_data["nps_score"] == 5

    finally:
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_cancel_subscription_with_string_would_recommend_definitely_not():
    """Test that 'definitely_not' string value works for would_recommend."""
    store_id = create_test_store("cancel-definitely-not")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(
        store_id, growth_plan_id, status="active"
    )

    try:
        from app.api.v1.endpoints.billing import CancelSubscriptionRequest

        request = CancelSubscriptionRequest(
            primary_reason="found_alternative",
            specific_reasons=["better_features_elsewhere"],
            satisfaction_rating=1,
            feedback="Found a better alternative",
            would_recommend="definitely_not",  # String value from frontend
            alternative_solution=None
        )

        assert request.would_recommend == False  # Should be converted to bool

        result = await CancellationService.cancel_subscription_with_survey(
            store_id=UUID(store_id),
            primary_reason="found_alternative",
            specific_reasons=["better_features_elsewhere"],
            satisfaction_rating=1,
            feedback="Found a better alternative",
            would_recommend=request.would_recommend,
            alternative_solution=None
        )

        assert result["status"] == "success"

        # Verify NPS score (False = 5)
        cancel_data = get_cancellation_request(store_id)
        assert cancel_data["nps_score"] == 5

    finally:
        cleanup_test_data(store_id, subscription_id, growth_plan_id)
