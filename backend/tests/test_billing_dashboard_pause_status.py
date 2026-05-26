"""
Billing Dashboard Pause Status - Integration Tests (No Mock, Local DB)

Tests that the billing dashboard API returns the correct subscription_status
after a pause or downgrade retention offer is accepted. Validates the backend
side of the bug fix where the billing page showed stale "active" status after
pausing a subscription.

Bug: After pausing a subscription via the retention offer, the billing page
still showed "Want to cancel?" section and "Downgrade to Starter" button
instead of the "Resume Subscription" section.

Root cause (frontend): The cancellation page redirected without
billing=success params, so the billing page didn't bust its cache.

Root cause (backend): The dashboard endpoint didn't return
subscription_status_details for the "pausing" intermediate status.

Fix:
1. Frontend: Added billing=success&message=subscription_paused to redirect URL
2. Backend: Added subscription_status_details for "pausing" status in dashboard

Uses the standalone script pattern with direct engine.connect(), real commits,
and manual cleanup (Pattern B). This avoids the StaticPool/transaction-rollback
issue where the dashboard endpoint's internal services create their own sessions.

Run with: pytest tests/test_billing_dashboard_pause_status.py -v
"""

import pytest
import uuid
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from uuid import UUID
from unittest.mock import patch, AsyncMock

from sqlalchemy import text

from app.db import engine
from app.services.billing_service import BillingService
from app.services.cancellation_service import CancellationService
from app.api.v1.endpoints.billing import get_billing_dashboard


def _create_test_store(domain_suffix: str = None, paused: bool = False) -> str:
    store_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())

    if domain_suffix is None:
        domain_suffix = store_id[:8]

    domain = f"test-pause-dash-{domain_suffix}.myshopify.com"

    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO tenants (id, name, created_at)
            VALUES (:id, 'Test Tenant', NOW())
            ON CONFLICT (id) DO NOTHING
        """), {"id": tenant_id})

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


def _create_test_plan(slug: str, name: str, price_monthly: float = 0.0,
                      revenue_share: float = 0.0) -> str:
    plan_id = str(uuid.uuid4())

    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id FROM plans WHERE slug = :slug LIMIT 1
        """), {"slug": slug})
        existing = result.fetchone()

        if existing:
            return str(existing[0])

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


def _create_test_subscription(store_id: str, plan_id: str,
                              status: str = "active",
                              period_end_offset_days: int = 30,
                              shopify_sub_id: str = None,
                              pause_start: datetime = None,
                              pause_end: datetime = None) -> str:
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


def _get_subscription_status(subscription_id: str) -> Optional[Dict[str, Any]]:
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


def _update_subscription_status(subscription_id: str, status: str,
                                pause_start: datetime = None,
                                pause_end: datetime = None):
    with engine.connect() as conn:
        conn.execute(text("""
            UPDATE subscriptions
            SET status = :status,
                pause_start = :pause_start,
                pause_end = :pause_end,
                updated_at = NOW()
            WHERE id = :id
        """), {
            "id": subscription_id,
            "status": status,
            "pause_start": pause_start,
            "pause_end": pause_end
        })
        conn.commit()


def _update_store_paused(store_id: str, paused: bool):
    with engine.connect() as conn:
        conn.execute(text("""
            UPDATE stores SET paused = :paused WHERE id = :id
        """), {"id": store_id, "paused": paused})
        conn.commit()


def _cleanup_test_data(store_id: str = None, subscription_id: str = None,
                       plan_id: str = None):
    with engine.connect() as conn:
        if subscription_id:
            conn.execute(text("""
                DELETE FROM store_billing_summaries WHERE store_id = :store_id
            """), {"store_id": store_id})
            conn.execute(text("""
                DELETE FROM store_billing_quotas WHERE store_id = :store_id
            """), {"store_id": store_id})
            conn.execute(text("""
                DELETE FROM subscriptions WHERE id = :id
            """), {"id": subscription_id})

        if store_id:
            conn.execute(text("""
                DELETE FROM stores WHERE id = :id
            """), {"id": store_id})
            tenant_result = conn.execute(text("""
                SELECT tenant_id FROM stores WHERE id = :id
            """), {"id": store_id})
            tenant_row = tenant_result.fetchone()
            if tenant_row:
                conn.execute(text("""
                    DELETE FROM tenants WHERE id = :id
                """), {"id": str(tenant_row[0])})

        if plan_id:
            conn.execute(text("""
                DELETE FROM plans WHERE id = :id AND slug LIKE 'test-%'
            """), {"id": plan_id})

        conn.commit()


def _get_dashboard_data(store_id: str) -> Dict[str, Any]:
    BillingService.invalidate_store_cache(UUID(store_id))
    result = asyncio.get_event_loop().run_until_complete(
        get_billing_dashboard(UUID(store_id))
    )
    return result


# =============================================================================
# Test Suite: Dashboard Status After Pause
# =============================================================================

class TestDashboardPausedStatus:
    """Test billing dashboard returns correct status after pause."""

    def test_dashboard_returns_paused_status_after_pause(self):
        store_id = _create_test_store("dash-paused")
        plan_id = _create_test_plan("growth", "Growth", 29.0, 1.5)
        subscription_id = _create_test_subscription(
            store_id, plan_id, status="active"
        )

        try:
            _update_subscription_status(
                subscription_id, "paused",
                pause_start=datetime.now(timezone.utc),
                pause_end=datetime.now(timezone.utc) + timedelta(days=30)
            )
            _update_store_paused(store_id, True)

            result = _get_dashboard_data(store_id)

            assert result is not None, "Dashboard result should not be None"
            assert result.subscription_status == "paused", \
                f"Expected subscription_status 'paused', got '{result.subscription_status}'"
            assert result.subscription_status_details is not None, \
                "subscription_status_details should not be null for paused status"
            assert result.subscription_status_details.get("pause_start") is not None, \
                "pause_start should not be null"
            assert result.subscription_status_details.get("pause_end") is not None, \
                "pause_end should not be null"
            assert "paused" in result.subscription_status_details.get("message", "").lower(), \
                f"Expected message to contain 'paused', got '{result.subscription_status_details.get('message')}'"
        finally:
            _cleanup_test_data(store_id, subscription_id, plan_id)

    def test_dashboard_paused_status_plan_data_preserved(self):
        store_id = _create_test_store("dash-paused-plan")
        plan_id = _create_test_plan("growth", "Growth", 29.0, 1.5)
        subscription_id = _create_test_subscription(
            store_id, plan_id, status="active"
        )

        try:
            _update_subscription_status(
                subscription_id, "paused",
                pause_start=datetime.now(timezone.utc),
                pause_end=datetime.now(timezone.utc) + timedelta(days=30)
            )
            _update_store_paused(store_id, True)

            result = _get_dashboard_data(store_id)

            assert result is not None
            assert result.subscription_status == "paused"
            assert result.plan is not None
            assert result.plan.get("name") == "Growth"
            assert float(result.plan.get("price_monthly", 0)) == 29.0
        finally:
            _cleanup_test_data(store_id, subscription_id, plan_id)


class TestDashboardPausingStatus:
    """Test billing dashboard returns correct status during pausing transition."""

    def test_dashboard_returns_pausing_status_during_transition(self):
        store_id = _create_test_store("dash-pausing")
        plan_id = _create_test_plan("growth", "Growth", 29.0, 1.5)
        subscription_id = _create_test_subscription(
            store_id, plan_id, status="active"
        )

        try:
            _update_subscription_status(
                subscription_id, "pausing",
                pause_start=datetime.now(timezone.utc),
                pause_end=datetime.now(timezone.utc) + timedelta(days=30)
            )

            result = _get_dashboard_data(store_id)

            assert result is not None, "Dashboard result should not be None"
            assert result.subscription_status == "pausing", \
                f"Expected subscription_status 'pausing', got '{result.subscription_status}'"
            assert result.subscription_status_details is not None, \
                "subscription_status_details should not be null for pausing status"
            assert result.subscription_status_details.get("pause_start") is not None, \
                "pause_start should not be null"
            assert result.subscription_status_details.get("pause_end") is not None, \
                "pause_end should not be null"
            assert "being paused" in result.subscription_status_details.get("message", "").lower(), \
                f"Expected message to contain 'being paused', got '{result.subscription_status_details.get('message')}'"
        finally:
            _cleanup_test_data(store_id, subscription_id, plan_id)

    def test_dashboard_pausing_status_plan_data_preserved(self):
        store_id = _create_test_store("dash-pausing-plan")
        plan_id = _create_test_plan("growth", "Growth", 29.0, 1.5)
        subscription_id = _create_test_subscription(
            store_id, plan_id, status="active"
        )

        try:
            _update_subscription_status(
                subscription_id, "pausing",
                pause_start=datetime.now(timezone.utc),
                pause_end=datetime.now(timezone.utc) + timedelta(days=30)
            )

            result = _get_dashboard_data(store_id)

            assert result is not None
            assert result.subscription_status == "pausing"
            assert result.plan is not None
            assert result.plan.get("name") == "Growth"
            assert float(result.plan.get("price_monthly", 0)) == 29.0
        finally:
            _cleanup_test_data(store_id, subscription_id, plan_id)


class TestDashboardActiveStatusBaseline:
    """Test billing dashboard returns active status before any pause."""

    def test_dashboard_returns_active_status_before_pause(self):
        store_id = _create_test_store("dash-active")
        plan_id = _create_test_plan("growth", "Growth", 29.0, 1.5)
        subscription_id = _create_test_subscription(
            store_id, plan_id, status="active"
        )

        try:
            result = _get_dashboard_data(store_id)

            assert result is not None, "Dashboard result should not be None"
            assert result.subscription_status == "active", \
                f"Expected subscription_status 'active', got '{result.subscription_status}'"
            assert result.subscription_status_details is None, \
                f"subscription_status_details should be null for active status, got {result.subscription_status_details}"
        finally:
            _cleanup_test_data(store_id, subscription_id, plan_id)


class TestPauseFlowEndToEnd:
    """Test the full pause flow: active -> paused."""

    @pytest.mark.asyncio
    async def test_accept_retention_offer_pause_updates_dashboard_status(self):
        store_id = _create_test_store("dash-e2e-pause", paused=False)
        plan_id = _create_test_plan("growth", "Growth", 29.0, 1.5)
        subscription_id = _create_test_subscription(
            store_id, plan_id, status="active"
        )

        try:
            BillingService.invalidate_store_cache(UUID(store_id))
            result_before = await get_billing_dashboard(UUID(store_id))
            assert result_before.subscription_status == "active", \
                f"Before pause: expected 'active', got '{result_before.subscription_status}'"

            with patch('app.services.shopify_billing_service.ShopifyBillingService.cancel_app_subscription',
                       new_callable=AsyncMock) as mock_cancel:
                mock_cancel.return_value = {"success": True}
                pause_result = await CancellationService.pause_subscription(
                    store_id=UUID(store_id), days=30
                )

            assert pause_result is True, "pause_subscription should return True"

            BillingService.invalidate_store_cache(UUID(store_id))
            result_after = await get_billing_dashboard(UUID(store_id))
            assert result_after.subscription_status == "paused", \
                f"After pause: expected 'paused', got '{result_after.subscription_status}'"
            assert result_after.subscription_status_details is not None, \
                "subscription_status_details should not be null after pause"
            assert result_after.subscription_status_details.get("pause_start") is not None
            assert result_after.subscription_status_details.get("pause_end") is not None
        finally:
            _cleanup_test_data(store_id, subscription_id, plan_id)

    @pytest.mark.asyncio
    async def test_pause_then_resume_dashboard_status_cycle(self):
        store_id = _create_test_store("dash-e2e-cycle", paused=False)
        plan_id = _create_test_plan("growth", "Growth", 29.0, 1.5)
        subscription_id = _create_test_subscription(
            store_id, plan_id, status="active"
        )

        try:
            with patch('app.services.shopify_billing_service.ShopifyBillingService.cancel_app_subscription',
                       new_callable=AsyncMock) as mock_cancel:
                mock_cancel.return_value = {"success": True}
                await CancellationService.pause_subscription(
                    store_id=UUID(store_id), days=30
                )

            BillingService.invalidate_store_cache(UUID(store_id))
            result_paused = await get_billing_dashboard(UUID(store_id))
            assert result_paused.subscription_status == "paused"

            _update_subscription_status(
                subscription_id, "active",
                pause_start=None, pause_end=None
            )
            _update_store_paused(store_id, False)

            BillingService.invalidate_store_cache(UUID(store_id))
            result_resumed = await get_billing_dashboard(UUID(store_id))
            assert result_resumed.subscription_status == "active", \
                f"After resume: expected 'active', got '{result_resumed.subscription_status}'"
            assert result_resumed.subscription_status_details is None, \
                f"After resume: subscription_status_details should be null, got {result_resumed.subscription_status_details}"
        finally:
            _cleanup_test_data(store_id, subscription_id, plan_id)


class TestDashboardStatusNotActive:
    """Test that paused/pausing statuses are NOT reported as 'active'."""

    def test_paused_not_reported_as_active(self):
        store_id = _create_test_store("dash-not-active-paused")
        plan_id = _create_test_plan("growth", "Growth", 29.0, 1.5)
        subscription_id = _create_test_subscription(
            store_id, plan_id, status="active"
        )

        try:
            _update_subscription_status(
                subscription_id, "paused",
                pause_start=datetime.now(timezone.utc),
                pause_end=datetime.now(timezone.utc) + timedelta(days=30)
            )
            _update_store_paused(store_id, True)

            result = _get_dashboard_data(store_id)

            assert result is not None
            assert result.subscription_status != "active", \
                f"Paused subscription should NOT be reported as 'active', got '{result.subscription_status}'"
            assert result.subscription_status == "paused"
        finally:
            _cleanup_test_data(store_id, subscription_id, plan_id)

    def test_pausing_not_reported_as_active(self):
        store_id = _create_test_store("dash-not-active-pausing")
        plan_id = _create_test_plan("growth", "Growth", 29.0, 1.5)
        subscription_id = _create_test_subscription(
            store_id, plan_id, status="active"
        )

        try:
            _update_subscription_status(
                subscription_id, "pausing",
                pause_start=datetime.now(timezone.utc),
                pause_end=datetime.now(timezone.utc) + timedelta(days=30)
            )

            result = _get_dashboard_data(store_id)

            assert result is not None
            assert result.subscription_status != "active", \
                f"Pausing subscription should NOT be reported as 'active', got '{result.subscription_status}'"
            assert result.subscription_status == "pausing"
        finally:
            _cleanup_test_data(store_id, subscription_id, plan_id)
