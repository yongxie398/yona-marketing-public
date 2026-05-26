"""
Cancelled Store Billing Guard Tests

Tests that cancelled/paused stores do not get phantom billing summaries
created after cancellation. Verifies all the fixes for the calendar month
fallback bug and related issues.

Run with: pytest tests/test_cancelled_store_billing_guard.py -v
"""

import pytest
import uuid
from datetime import datetime, timezone, timedelta
from uuid import UUID
from unittest.mock import patch, AsyncMock

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.services.billing_cycle_manager import BillingCycleManager
from app.services.cost_control_service import CostControlService
from app.services.cancellation_service import CancellationService
from app.services.attribution_service import AttributionService
from app.models.billing import Subscription, StoreBillingSummary

GROWTH_PLAN_ID = "cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b"
STARTER_PLAN_ID = "4961ace7-8048-49ee-96ef-5255e721e69c"


def _create_test_store(suffix: str) -> str:
    store_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())
    domain = f"test-guard-{suffix}-{store_id[:8]}.myshopify.com"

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
                :id, :tenant_id, 'shopify', :psid, :domain,
                'USD', 'active', NOW(), false, NOW(),
                :name, :token, true, 'test@example.com',
                :domain, 'Growth'
            )
        """), {
            "id": store_id, "tenant_id": tenant_id,
            "psid": f"ps_{suffix}", "domain": domain,
            "name": f"Test Store {suffix}", "token": f"tok_{suffix}",
        })
        conn.commit()
    return store_id


def _create_test_subscription(
    store_id: str,
    plan_id: str = GROWTH_PLAN_ID,
    status: str = "active",
    period_end_offset_days: int = 30,
) -> str:
    subscription_id = str(uuid.uuid4())
    shopify_sub_id = f"test-shopify-sub-{subscription_id[:8]}"
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=period_end_offset_days)
    shopify_status = status.upper() if status in ("active", "cancelled", "paused") else "ACTIVE"

    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO subscriptions (
                id, store_id, plan_id, shopify_subscription_id, shopify_recurring_charge_id,
                shopify_line_item_id, status, shopify_status, billing_cycle,
                current_period_start, current_period_end, cancelled_at,
                pending_cancellation, pending_cancellation_created_at,
                pending_downgrade, pending_downgrade_plan_id, pending_downgrade_created_at,
                created_at, updated_at
            ) VALUES (
                :id, :store_id, :plan_id, :ssid, :ssid,
                :liid, :status, :shopify_status, 'monthly',
                :ps, :pe, :cancelled_at,
                false, NULL,
                false, NULL, NULL,
                NOW(), NOW()
            )
        """), {
            "id": subscription_id, "store_id": store_id, "plan_id": plan_id,
            "ssid": shopify_sub_id, "liid": f"li-{subscription_id[:8]}",
            "status": status, "shopify_status": shopify_status,
            "ps": now, "pe": period_end,
            "cancelled_at": datetime.now(timezone.utc) if status == "cancelled" else None,
        })
        conn.commit()
    return subscription_id


def _create_test_billing_summary(
    store_id: str,
    status: str = "open",
    period_start_offset_days: int = -15,
    period_end_offset_days: int = 15,
) -> str:
    summary_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO store_billing_summaries (
                id, store_id, billing_period_start, billing_period_end,
                total_recovered_revenue, free_tier_remaining, billable_revenue,
                calculated_fee, ai_messages_sent, ai_cost_incurred, emails_sent,
                status, fee_percentage, created_at, updated_at
            ) VALUES (
                :id, :store_id, :ps, :pe,
                0, 200, 0, 0, 0, 0, 0,
                :status, 5.00, NOW(), NOW()
            )
        """), {
            "id": summary_id, "store_id": store_id,
            "ps": now + timedelta(days=period_start_offset_days),
            "pe": now + timedelta(days=period_end_offset_days),
            "status": status,
        })
        conn.commit()
    return summary_id


def _get_open_summaries(store_id: str):
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id, billing_period_start, billing_period_end, status, fee_percentage
            FROM store_billing_summaries
            WHERE store_id = :store_id AND status = 'open'
            ORDER BY created_at DESC
        """), {"store_id": store_id})
        return [dict(row._mapping) for row in result.fetchall()]


def _cleanup(store_id: str):
    with engine.connect() as conn:
        conn.execute(text("DELETE FROM store_billing_summaries WHERE store_id = :id"), {"id": store_id})
        conn.execute(text("DELETE FROM cancellation_requests WHERE store_id = :id"), {"id": store_id})
        conn.execute(text("DELETE FROM subscriptions WHERE store_id = :id"), {"id": store_id})
        conn.execute(text("DELETE FROM store_billing_quotas WHERE store_id = :id"), {"id": store_id})
        conn.execute(text("DELETE FROM stores WHERE id = :id"), {"id": store_id})
        conn.execute(text("DELETE FROM tenants WHERE id = (SELECT tenant_id FROM stores WHERE id = :id)"), {"id": store_id})
        conn.commit()


def _mock_shopify_cancel():
    return patch(
        "app.services.shopify_billing_service.ShopifyBillingService.cancel_app_subscription",
        new_callable=AsyncMock,
        return_value={"success": True, "shopify_subscription_id": "test-sub-id"}
    )


# =========================================================================
# Test: ensure_fresh_billing_period returns None for cancelled stores
# =========================================================================

class TestEnsureFreshBillingPeriodCancelledStore:

    def test_returns_none_for_cancelled_subscription(self):
        store_id = _create_test_store("efbp-cancelled")
        _create_test_subscription(store_id, status="cancelled")
        try:
            with Session(engine) as session:
                result = BillingCycleManager.ensure_fresh_billing_period(session, UUID(store_id))
                assert result is None
        finally:
            _cleanup(store_id)

    def test_returns_none_for_paused_subscription(self):
        store_id = _create_test_store("efbp-paused")
        _create_test_subscription(store_id, status="paused")
        try:
            with Session(engine) as session:
                result = BillingCycleManager.ensure_fresh_billing_period(session, UUID(store_id))
                assert result is None
        finally:
            _cleanup(store_id)

    def test_returns_summary_for_active_subscription(self):
        store_id = _create_test_store("efbp-active")
        _create_test_subscription(store_id, status="active")
        try:
            with Session(engine) as session:
                result = BillingCycleManager.ensure_fresh_billing_period(session, UUID(store_id))
                assert result is not None
                assert isinstance(result, StoreBillingSummary)
        finally:
            _cleanup(store_id)

    def test_no_calendar_month_summary_created_after_cancellation(self):
        store_id = _create_test_store("efbp-no-calendar")
        _create_test_subscription(store_id, status="cancelled")
        try:
            with Session(engine) as session:
                BillingCycleManager.ensure_fresh_billing_period(session, UUID(store_id))
                session.commit()

            open_summaries = _get_open_summaries(store_id)
            assert len(open_summaries) == 0, f"Expected 0 open summaries for cancelled store, got {len(open_summaries)}"
        finally:
            _cleanup(store_id)


# =========================================================================
# Test: Cancellation does not create phantom billing summaries
# =========================================================================

class TestCancellationNoPhantomSummary:

    @pytest.mark.asyncio
    async def test_cancel_then_ensure_fresh_no_phantom(self):
        store_id = _create_test_store("phantom-test")
        subscription_id = _create_test_subscription(store_id, status="active")
        _create_test_billing_summary(store_id, status="open")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="too_expensive",
                    specific_reasons=[],
                    satisfaction_rating=3,
                    feedback="",
                    would_recommend=False,
                )
                assert result["status"] == "success"

            with Session(engine) as session:
                summary = BillingCycleManager.ensure_fresh_billing_period(session, UUID(store_id))
                assert summary is None, f"Expected None for cancelled store, got {summary}"

            open_summaries = _get_open_summaries(store_id)
            assert len(open_summaries) == 0, f"Expected 0 open summaries after cancellation + ensure_fresh, got {len(open_summaries)}"
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_cancel_closes_summary_and_no_new_one_created(self):
        store_id = _create_test_store("close-no-new")
        subscription_id = _create_test_subscription(store_id, status="active")
        summary_id = _create_test_billing_summary(store_id, status="open")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="too_expensive",
                    specific_reasons=[],
                    satisfaction_rating=3,
                    feedback="",
                    would_recommend=False,
                )
                assert result["status"] == "success"

            with engine.connect() as conn:
                row = conn.execute(text("""
                    SELECT status FROM store_billing_summaries WHERE id = :id
                """), {"id": summary_id}).fetchone()
                assert row[0] == "closed"

            open_summaries = _get_open_summaries(store_id)
            assert len(open_summaries) == 0
        finally:
            _cleanup(store_id)


# =========================================================================
# Test: CostControlService._get_or_create_summary returns None for cancelled
# =========================================================================

class TestCostControlGetOrCreateSummaryCancelled:

    @pytest.mark.asyncio
    async def test_returns_none_for_cancelled_store(self):
        store_id = _create_test_store("ccos-cancelled")
        _create_test_subscription(store_id, status="cancelled")
        try:
            with Session(engine) as session:
                result = await CostControlService._get_or_create_summary(session, UUID(store_id))
                assert result is None
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_returns_none_for_paused_store(self):
        store_id = _create_test_store("ccos-paused")
        _create_test_subscription(store_id, status="paused")
        try:
            with Session(engine) as session:
                result = await CostControlService._get_or_create_summary(session, UUID(store_id))
                assert result is None
        finally:
            _cleanup(store_id)


# =========================================================================
# Test: AttributionService.get_remaining_free_tier returns 0 for cancelled
# =========================================================================

class TestAttributionFreeTierCancelled:

    @pytest.mark.asyncio
    async def test_free_tier_zero_for_cancelled_store(self):
        store_id = _create_test_store("free-tier-cancel")
        _create_test_subscription(store_id, status="cancelled")
        try:
            result = await AttributionService.get_remaining_free_tier(UUID(store_id))
            assert result == 0.0, f"Expected 0.0 free tier for cancelled store, got {result}"
        finally:
            _cleanup(store_id)


# =========================================================================
# Test: record_ai_message skips for cancelled stores
# =========================================================================

class TestRecordAIMessageCancelled:

    @pytest.mark.asyncio
    async def test_record_ai_message_skips_cancelled_store(self):
        store_id = _create_test_store("ai-msg-cancel")
        _create_test_subscription(store_id, status="cancelled")
        try:
            result = await CostControlService.record_ai_message(
                store_id=UUID(store_id),
                customer_id=str(uuid.uuid4()),
                cost=0.01,
                model="gpt-4"
            )
            assert result.get("success") is False or result.get("error") is not None

            open_summaries = _get_open_summaries(store_id)
            assert len(open_summaries) == 0, "No billing summary should be created for cancelled store"
        finally:
            _cleanup(store_id)
