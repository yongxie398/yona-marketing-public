"""
Comprehensive Cancellation Flow Integration Tests

Tests all implemented fixes for the cancel subscription flow using the
local development database (intelligent_sales_marketing). No database mocking.

Only mocks: Shopify API calls (we don't have a real Shopify store for tests).

Fixes verified:
  Fix 1: shopify_status not syncing despite webhook arrival
  Fix 2: retention_offer_shown always false
  Fix 3: Misleading success page message (unified toast pattern)
  Fix 4: Remove reactivate subscription (dead code)
  Fix 5: Billing summary not closing after cancellation
  Fix 6: NPS score conversion being simplistic
  Fix 7: Invoice handling after cancellation

Run with: pytest tests/test_cancellation_flow_comprehensive.py -v
"""

import pytest
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from uuid import UUID
from unittest.mock import patch, AsyncMock

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.services.cancellation_service import CancellationService
from app.services.subscription_sync_service import SubscriptionSyncService
from app.models.billing import Subscription, CancellationRequest, StoreBillingSummary

GROWTH_PLAN_ID = "cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b"
STARTER_PLAN_ID = "4961ace7-8048-49ee-96ef-5255e721e69c"


def _create_test_store(suffix: str) -> str:
    store_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())
    domain = f"test-cancel-{suffix}-{store_id[:8]}.myshopify.com"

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
    shopify_status: str = None,
    period_end_offset_days: int = 30,
    pending_cancellation: bool = False,
    pending_downgrade: bool = False,
    pending_downgrade_plan_id: str = None,
) -> str:
    subscription_id = str(uuid.uuid4())
    shopify_sub_id = f"test-shopify-sub-{subscription_id[:8]}"
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=period_end_offset_days)

    if shopify_status is None:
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
                :pc, :pcc,
                :pd, :pdp, :pdc,
                NOW(), NOW()
            )
        """), {
            "id": subscription_id, "store_id": store_id, "plan_id": plan_id,
            "ssid": shopify_sub_id, "liid": f"li-{subscription_id[:8]}",
            "status": status, "shopify_status": shopify_status,
            "ps": now, "pe": period_end,
            "cancelled_at": datetime.now(timezone.utc) if status == "cancelled" else None,
            "pc": pending_cancellation,
            "pcc": datetime.now(timezone.utc) if pending_cancellation else None,
            "pd": pending_downgrade,
            "pdp": pending_downgrade_plan_id,
            "pdc": datetime.now(timezone.utc) if pending_downgrade else None,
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


def _create_test_cancellation_request(
    store_id: str,
    subscription_id: str,
    status: str = "pending",
    retention_offer_shown: bool = False,
    nps_score: int = 7,
) -> str:
    cancellation_id = str(uuid.uuid4())
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO cancellation_requests (
                id, store_id, subscription_id, reason_category, reason_details,
                experience_rating, nps_score, status, effective_date,
                retention_offer_shown, retention_offer_accepted, retention_offer_type,
                created_at, processed_at, processed_by
            ) VALUES (
                :id, :store_id, :sub_id, 'pricing', 'Test reason',
                3, :nps, :status, :eff_date,
                :ros, false, NULL,
                NOW(), :proc_at, NULL
            )
        """), {
            "id": cancellation_id, "store_id": store_id, "sub_id": subscription_id,
            "nps": nps_score, "status": status,
            "eff_date": datetime.now(timezone.utc) if status == "processed" else None,
            "proc_at": datetime.now(timezone.utc) if status == "processed" else None,
            "ros": retention_offer_shown,
        })
        conn.commit()
    return cancellation_id


def _cleanup(store_id: str, *extra_ids):
    with engine.connect() as conn:
        for table, eid in extra_ids:
            if eid:
                conn.execute(text(f"DELETE FROM {table} WHERE id = :id"), {"id": eid})
        conn.execute(text("DELETE FROM cancellation_requests WHERE store_id = :id"), {"id": store_id})
        conn.execute(text("DELETE FROM store_billing_summaries WHERE store_id = :id"), {"id": store_id})
        conn.execute(text("DELETE FROM subscriptions WHERE store_id = :id"), {"id": store_id})
        conn.execute(text("DELETE FROM stores WHERE id = :id"), {"id": store_id})
        conn.commit()


def _get_subscription(subscription_id: str) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT status, shopify_status, cancelled_at, pause_start, pause_end,
                   plan_id, current_period_end, pending_cancellation,
                   pending_downgrade, pending_downgrade_plan_id
            FROM subscriptions WHERE id = :id
        """), {"id": subscription_id})
        row = result.fetchone()
        if not row:
            return None
        return {
            "status": row[0], "shopify_status": row[1], "cancelled_at": row[2],
            "pause_start": row[3], "pause_end": row[4],
            "plan_id": str(row[5]) if row[5] else None,
            "current_period_end": row[6], "pending_cancellation": row[7],
            "pending_downgrade": row[8],
            "pending_downgrade_plan_id": str(row[9]) if row[9] else None,
        }


def _get_cancellation_request(store_id: str) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id, store_id, subscription_id, reason_category, reason_details,
                   experience_rating, nps_score, status, effective_date,
                   retention_offer_shown, retention_offer_accepted, retention_offer_type,
                   processed_at
            FROM cancellation_requests
            WHERE store_id = :store_id
            ORDER BY created_at DESC LIMIT 1
        """), {"store_id": store_id})
        row = result.fetchone()
        if not row:
            return None
        return {
            "id": str(row[0]), "store_id": str(row[1]), "subscription_id": str(row[2]),
            "reason_category": row[3], "reason_details": row[4],
            "experience_rating": row[5], "nps_score": row[6],
            "status": row[7], "effective_date": row[8],
            "retention_offer_shown": row[9], "retention_offer_accepted": row[10],
            "retention_offer_type": row[11], "processed_at": row[12],
        }


def _get_billing_summary(store_id: str) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id, store_id, status, billing_period_end, updated_at
            FROM store_billing_summaries
            WHERE store_id = :store_id
            ORDER BY created_at DESC LIMIT 1
        """), {"store_id": store_id})
        row = result.fetchone()
        if not row:
            return None
        return {
            "id": str(row[0]), "store_id": str(row[1]),
            "status": row[2], "billing_period_end": row[3], "updated_at": row[4],
        }


def _get_store(store_id: str) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id, paused, status FROM stores WHERE id = :id
        """), {"id": store_id})
        row = result.fetchone()
        if not row:
            return None
        return {"id": str(row[0]), "paused": row[1], "status": row[2]}


def _mock_shopify_cancel():
    return patch(
        "app.services.cancellation_service.ShopifyBillingService.cancel_app_subscription",
        new_callable=AsyncMock,
        return_value={"success": True},
    )


# =========================================================================
# Fix 1: shopify_status not syncing despite webhook arrival
# =========================================================================

class TestFix1ShopifyStatusSync:

    @pytest.mark.asyncio
    async def test_shopify_status_synced_before_idempotency_check(self):
        store_id = _create_test_store("fix1-idempotency")
        subscription_id = _create_test_subscription(
            store_id, status="active", shopify_status="ACTIVE"
        )
        try:
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == UUID(subscription_id)
                ).first()

                old_updated_at = subscription.updated_at
                shopify_data = {
                    "status": "CANCELLED",
                    "updated_at": (old_updated_at - timedelta(hours=1)).isoformat(),
                }

                result = await SubscriptionSyncService.sync_from_shopify(
                    subscription=subscription,
                    shopify_data=shopify_data,
                    source="webhook",
                    session=session,
                )

                assert subscription.shopify_status == "CANCELLED", \
                    "shopify_status should be synced to CANCELLED even when idempotency check skips"
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_shopify_status_synced_on_fresh_data(self):
        store_id = _create_test_store("fix1-fresh")
        subscription_id = _create_test_subscription(
            store_id, status="active", shopify_status="ACTIVE"
        )
        try:
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == UUID(subscription_id)
                ).first()

                old_updated_at = subscription.updated_at
                shopify_data = {
                    "status": "cancelled",
                    "updated_at": (old_updated_at + timedelta(hours=1)).isoformat(),
                }

                result = await SubscriptionSyncService.sync_from_shopify(
                    subscription=subscription,
                    shopify_data=shopify_data,
                    source="webhook",
                    session=session,
                )

                assert subscription.shopify_status == "CANCELLED"
                assert result is True
                assert subscription.status == "cancelled"
        finally:
            _cleanup(store_id)


# =========================================================================
# Fix 2: retention_offer_shown always false
# =========================================================================

class TestFix2RetentionOfferShown:

    @pytest.mark.asyncio
    async def test_retention_offer_shown_true(self):
        store_id = _create_test_store("fix2-shown")
        subscription_id = _create_test_subscription(store_id, status="active")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="too_expensive",
                    specific_reasons=["not_enough_value"],
                    satisfaction_rating=3,
                    feedback="Too expensive",
                    would_recommend=False,
                    retention_offer_shown=True,
                )
                assert result["status"] == "success"
                cancel_data = _get_cancellation_request(store_id)
                assert cancel_data is not None
                assert cancel_data["retention_offer_shown"] is True
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_retention_offer_shown_false(self):
        store_id = _create_test_store("fix2-not-shown")
        subscription_id = _create_test_subscription(store_id, status="active")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="too_expensive",
                    specific_reasons=[],
                    satisfaction_rating=2,
                    feedback="",
                    would_recommend=False,
                    retention_offer_shown=False,
                )
                assert result["status"] == "success"
                cancel_data = _get_cancellation_request(store_id)
                assert cancel_data is not None
                assert cancel_data["retention_offer_shown"] is False
        finally:
            _cleanup(store_id)


# =========================================================================
# Fix 3: Misleading success page message (unified toast pattern)
# =========================================================================

class TestFix3UnifiedResultDisplay:

    @pytest.mark.asyncio
    async def test_cancel_returns_success_dict_with_required_fields(self):
        store_id = _create_test_store("fix3-toast")
        subscription_id = _create_test_subscription(store_id, status="active")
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
                assert "message" in result
                assert "cancellation_id" in result
                assert "effective_date" in result
                assert "cancelled" in result["message"].lower()
        finally:
            _cleanup(store_id)


# =========================================================================
# Fix 4: Remove reactivate subscription (dead code)
# =========================================================================

class TestFix4NoReactivateMethod:

    def test_reactivate_method_does_not_exist(self):
        assert not hasattr(CancellationService, "reactivate_subscription"), \
            "reactivate_subscription should have been removed from CancellationService"

    @pytest.mark.asyncio
    async def test_cancellation_sets_immediate_status(self):
        store_id = _create_test_store("fix4-immediate")
        subscription_id = _create_test_subscription(store_id, status="active")
        try:
            with _mock_shopify_cancel():
                await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="too_expensive",
                    specific_reasons=[],
                    satisfaction_rating=3,
                    feedback="",
                    would_recommend=False,
                )
                sub_data = _get_subscription(subscription_id)
                assert sub_data["status"] == "cancelled"
                assert sub_data["cancelled_at"] is not None
        finally:
            _cleanup(store_id)


# =========================================================================
# Fix 5: Billing summary not closing after cancellation
# =========================================================================

class TestFix5BillingSummaryClosing:

    @pytest.mark.asyncio
    async def test_cancel_closes_open_billing_summary(self):
        store_id = _create_test_store("fix5-close")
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
                summary = _get_billing_summary(store_id)
                assert summary is not None
                assert summary["status"] == "closed"
                assert summary["billing_period_end"] is not None
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_cancel_no_open_summary_no_error(self):
        store_id = _create_test_store("fix5-no-summary")
        subscription_id = _create_test_subscription(store_id, status="active")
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
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_process_cancellation_closes_open_billing_summary(self):
        store_id = _create_test_store("fix5-process")
        subscription_id = _create_test_subscription(store_id, status="active")
        cancellation_id = _create_test_cancellation_request(
            store_id, subscription_id, status="pending"
        )
        summary_id = _create_test_billing_summary(store_id, status="open")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.process_cancellation(
                    UUID(cancellation_id)
                )
                assert result is True
                summary = _get_billing_summary(store_id)
                assert summary is not None
                assert summary["status"] == "closed"
        finally:
            _cleanup(store_id)


# =========================================================================
# Fix 6: NPS score conversion being simplistic
# =========================================================================

class TestFix6NPSScore:

    @pytest.mark.asyncio
    async def test_nps_score_passed_directly(self):
        store_id = _create_test_store("fix6-direct")
        subscription_id = _create_test_subscription(store_id, status="active")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="too_expensive",
                    specific_reasons=[],
                    satisfaction_rating=3,
                    feedback="",
                    would_recommend=False,
                    nps_score=2,
                )
                assert result["status"] == "success"
                cancel_data = _get_cancellation_request(store_id)
                assert cancel_data is not None
                assert cancel_data["nps_score"] == 2
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_nps_score_high_value(self):
        store_id = _create_test_store("fix6-high")
        subscription_id = _create_test_subscription(store_id, status="active")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="other",
                    specific_reasons=[],
                    satisfaction_rating=4,
                    feedback="",
                    would_recommend=True,
                    nps_score=9,
                )
                assert result["status"] == "success"
                cancel_data = _get_cancellation_request(store_id)
                assert cancel_data is not None
                assert cancel_data["nps_score"] == 9
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_nps_score_fallback_when_not_provided(self):
        store_id = _create_test_store("fix6-fallback")
        subscription_id = _create_test_subscription(store_id, status="active")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="too_expensive",
                    specific_reasons=[],
                    satisfaction_rating=3,
                    feedback="",
                    would_recommend=True,
                )
                assert result["status"] == "success"
                cancel_data = _get_cancellation_request(store_id)
                assert cancel_data is not None
                assert cancel_data["nps_score"] == 8, \
                    "nps_score should fall back to 8 when would_recommend=True and nps_score not provided"
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_nps_score_fallback_false(self):
        store_id = _create_test_store("fix6-fallback-f")
        subscription_id = _create_test_subscription(store_id, status="active")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="too_expensive",
                    specific_reasons=[],
                    satisfaction_rating=2,
                    feedback="",
                    would_recommend=False,
                )
                assert result["status"] == "success"
                cancel_data = _get_cancellation_request(store_id)
                assert cancel_data is not None
                assert cancel_data["nps_score"] == 5, \
                    "nps_score should fall back to 5 when would_recommend=False and nps_score not provided"
        finally:
            _cleanup(store_id)


# =========================================================================
# Fix 7: Invoice handling after cancellation
# =========================================================================

class TestFix7InvoiceHandling:

    @pytest.mark.asyncio
    async def test_cancel_clears_pending_cancellation_flags(self):
        store_id = _create_test_store("fix7-flags")
        subscription_id = _create_test_subscription(
            store_id, status="active", pending_cancellation=True
        )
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
                sub_data = _get_subscription(subscription_id)
                assert sub_data["pending_cancellation"] is False
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_cancel_sets_shopify_status_to_cancelled(self):
        store_id = _create_test_store("fix7-shopify")
        subscription_id = _create_test_subscription(
            store_id, status="active", shopify_status="ACTIVE"
        )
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
                sub_data = _get_subscription(subscription_id)
                assert sub_data["shopify_status"] == "CANCELLED"
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_cancel_pauses_store(self):
        store_id = _create_test_store("fix7-pause")
        subscription_id = _create_test_subscription(store_id, status="active")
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
                store_data = _get_store(store_id)
                assert store_data["paused"] is True
        finally:
            _cleanup(store_id)


# =========================================================================
# Comprehensive Flow Tests
# =========================================================================

class TestCancellationFullFlow:

    @pytest.mark.asyncio
    async def test_full_cancellation_flow_with_survey(self):
        store_id = _create_test_store("full-flow")
        subscription_id = _create_test_subscription(
            store_id, status="active", shopify_status="ACTIVE"
        )
        summary_id = _create_test_billing_summary(store_id, status="open")
        try:
            with _mock_shopify_cancel():
                result = await CancellationService.cancel_subscription_with_survey(
                    store_id=UUID(store_id),
                    primary_reason="too_expensive",
                    specific_reasons=["not_enough_value", "price_increased"],
                    satisfaction_rating=2,
                    feedback="The app is too expensive for my small store",
                    would_recommend=False,
                    retention_offer_shown=True,
                    nps_score=3,
                )

                assert result["status"] == "success"
                assert "cancellation_id" in result
                assert "effective_date" in result

                sub_data = _get_subscription(subscription_id)
                assert sub_data["status"] == "cancelled"
                assert sub_data["shopify_status"] == "CANCELLED"
                assert sub_data["cancelled_at"] is not None
                assert sub_data["pending_cancellation"] is False

                cancel_data = _get_cancellation_request(store_id)
                assert cancel_data is not None
                assert cancel_data["status"] == "processed"
                assert cancel_data["reason_category"] == "too_expensive"
                assert cancel_data["reason_details"] == "The app is too expensive for my small store"
                assert cancel_data["experience_rating"] == 2
                assert cancel_data["nps_score"] == 3
                assert cancel_data["retention_offer_shown"] is True
                assert cancel_data["effective_date"] is not None
                assert cancel_data["processed_at"] is not None

                summary = _get_billing_summary(store_id)
                assert summary is not None
                assert summary["status"] == "closed"

                store_data = _get_store(store_id)
                assert store_data["paused"] is True
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_cancel_already_cancelled_returns_success_without_db_changes(self):
        store_id = _create_test_store("already-cancelled")
        subscription_id = _create_test_subscription(
            store_id, status="cancelled", shopify_status="CANCELLED"
        )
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
                assert "database already updated" in result["message"] or "not found" in result["message"]

                sub_data = _get_subscription(subscription_id)
                assert sub_data["status"] == "cancelled"
                assert sub_data["cancelled_at"] is not None
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_cancel_nonexistent_store_raises_error(self):
        with pytest.raises(ValueError):
            await CancellationService.cancel_subscription_with_survey(
                store_id=UUID(str(uuid.uuid4())),
                primary_reason="too_expensive",
                specific_reasons=[],
                satisfaction_rating=3,
                feedback="",
                would_recommend=False,
            )


# =========================================================================
# Subscription Sync Service Tests
# =========================================================================

class TestSubscriptionSyncService:

    @pytest.mark.asyncio
    async def test_pausing_to_cancelled_converts_to_paused(self):
        store_id = _create_test_store("sync-pausing-cancelled")
        subscription_id = _create_test_subscription(
            store_id, status="pausing", shopify_status="ACTIVE"
        )
        try:
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == UUID(subscription_id)
                ).first()
                old_updated_at = subscription.updated_at
                shopify_data = {
                    "status": "cancelled",
                    "updated_at": (old_updated_at + timedelta(hours=1)).isoformat(),
                }
                await SubscriptionSyncService.sync_from_shopify(
                    subscription=subscription,
                    shopify_data=shopify_data,
                    source="webhook",
                    session=session,
                )
                assert subscription.status == "paused"
                assert subscription.shopify_status == "CANCELLED"
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_pausing_to_cancelled_with_pending_downgrade_preserves_pausing(self):
        store_id = _create_test_store("sync-pausing-downgrade")
        subscription_id = _create_test_subscription(
            store_id, status="pausing", shopify_status="ACTIVE",
            pending_downgrade=True, pending_downgrade_plan_id=STARTER_PLAN_ID,
        )
        try:
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == UUID(subscription_id)
                ).first()
                old_updated_at = subscription.updated_at
                shopify_data = {
                    "status": "cancelled",
                    "updated_at": (old_updated_at + timedelta(hours=1)).isoformat(),
                }
                await SubscriptionSyncService.sync_from_shopify(
                    subscription=subscription,
                    shopify_data=shopify_data,
                    source="webhook",
                    session=session,
                )
                assert subscription.status == "pausing"
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_paused_ignores_cancelled_webhook(self):
        store_id = _create_test_store("sync-paused-cancelled")
        subscription_id = _create_test_subscription(
            store_id, status="paused", shopify_status="ACTIVE"
        )
        try:
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == UUID(subscription_id)
                ).first()
                old_updated_at = subscription.updated_at
                shopify_data = {
                    "status": "cancelled",
                    "updated_at": (old_updated_at + timedelta(hours=1)).isoformat(),
                }
                await SubscriptionSyncService.sync_from_shopify(
                    subscription=subscription,
                    shopify_data=shopify_data,
                    source="webhook",
                    session=session,
                )
                assert subscription.status == "paused"
                assert subscription.shopify_status == "CANCELLED"
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_cancelled_at_cleared_on_reactivation(self):
        store_id = _create_test_store("sync-reactivate")
        subscription_id = _create_test_subscription(
            store_id, status="cancelled", shopify_status="CANCELLED"
        )
        try:
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == UUID(subscription_id)
                ).first()
                assert subscription.cancelled_at is not None

                old_updated_at = subscription.updated_at
                shopify_data = {
                    "status": "active",
                    "updated_at": (old_updated_at + timedelta(hours=1)).isoformat(),
                    "current_period_start": datetime.now(timezone.utc).isoformat(),
                    "current_period_end": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
                }
                await SubscriptionSyncService.sync_from_shopify(
                    subscription=subscription,
                    shopify_data=shopify_data,
                    source="callback",
                    session=session,
                )
                assert subscription.cancelled_at is None
                assert subscription.status == "active"
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_cancelled_with_pending_cancellation_keeps_active(self):
        store_id = _create_test_store("sync-cancel-downgrade")
        subscription_id = _create_test_subscription(
            store_id, status="active", shopify_status="ACTIVE",
            pending_cancellation=True,
        )
        try:
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == UUID(subscription_id)
                ).first()
                old_updated_at = subscription.updated_at
                shopify_data = {
                    "status": "cancelled",
                    "updated_at": (old_updated_at + timedelta(hours=1)).isoformat(),
                }
                await SubscriptionSyncService.sync_from_shopify(
                    subscription=subscription,
                    shopify_data=shopify_data,
                    source="webhook",
                    session=session,
                )
                assert subscription.status == "active"
                assert subscription.pending_cancellation is False
                assert subscription.pending_downgrade is False
        finally:
            _cleanup(store_id)


# =========================================================================
# Uninstall Handler Tests
# =========================================================================

class TestUninstallHandler:

    @pytest.mark.asyncio
    async def test_mark_cancelled_on_uninstall(self):
        store_id = _create_test_store("uninstall")
        subscription_id = _create_test_subscription(
            store_id, status="active", shopify_status="ACTIVE"
        )
        try:
            result = await CancellationService.mark_subscription_cancelled_on_uninstall(
                UUID(store_id)
            )
            assert result is True
            sub_data = _get_subscription(subscription_id)
            assert sub_data["status"] == "cancelled"
            assert sub_data["shopify_status"] == "CANCELLED"
            assert sub_data["cancelled_at"] is not None
            assert sub_data["pending_cancellation"] is False
        finally:
            _cleanup(store_id)

    @pytest.mark.asyncio
    async def test_mark_cancelled_on_uninstall_pausing_status(self):
        store_id = _create_test_store("uninstall-pausing")
        subscription_id = _create_test_subscription(
            store_id, status="pausing", shopify_status="ACTIVE"
        )
        try:
            result = await CancellationService.mark_subscription_cancelled_on_uninstall(
                UUID(store_id)
            )
            assert result is True
            sub_data = _get_subscription(subscription_id)
            assert sub_data["status"] == "cancelled"
            assert sub_data["shopify_status"] == "CANCELLED"
        finally:
            _cleanup(store_id)
