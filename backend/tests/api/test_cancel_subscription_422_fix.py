"""
Integration tests for cancel-subscription 422 fix

Tests that the cancel-subscription endpoint correctly handles:
- Skip survey path with snake_case payload (the bug fix)
- Normal survey path with full data
- Missing required fields returning 422
- would_recommend string values via HTTP endpoint
- survey_skipped defaulting to False when omitted

No mocking except Shopify API calls. Uses the local development database.
All test data is created with unique UUIDs and cleaned up after each test.

Run locally:
  pytest tests/api/test_cancel_subscription_422_fix.py -v
"""

import pytest
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from unittest.mock import patch, AsyncMock
from uuid import UUID

from sqlalchemy import text

from app.db import engine
from app.core.config import settings
from fastapi.testclient import TestClient
from app.main import app


pytestmark = pytest.mark.local_db

API_HEADERS = {
    "X-API-Key": settings.AI_SERVICE_API_KEY,
    "Content-Type": "application/json",
}


def _mock_shopify_cancel():
    return patch(
        "app.services.cancellation_service.ShopifyBillingService.cancel_app_subscription",
        new_callable=AsyncMock,
        return_value={"success": True},
    )


def create_test_store(domain_suffix: str = None) -> str:
    store_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())

    if domain_suffix is None:
        domain_suffix = store_id[:8]

    domain = f"test-422-store-{domain_suffix}.myshopify.com"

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


def create_test_subscription(store_id: str, plan_id: str,
                             status: str = "active",
                             period_end_offset_days: int = 30) -> str:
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
    with engine.connect() as conn:
        conn.execute(text("""
            DELETE FROM cancellation_requests WHERE store_id = :store_id
        """), {"store_id": store_id})

        if subscription_id:
            conn.execute(text("""
                DELETE FROM subscriptions WHERE id = :id
            """), {"id": subscription_id})

        if store_id:
            conn.execute(text("""
                DELETE FROM stores WHERE id = :id
            """), {"id": store_id})

        if plan_id:
            conn.execute(text("""
                DELETE FROM plans WHERE id = :id AND slug LIKE 'test-%'
            """), {"id": plan_id})

        conn.commit()


def get_subscription_status(subscription_id: str) -> Optional[Dict[str, Any]]:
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
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id, store_id, subscription_id, reason_category, reason_details,
                   experience_rating, nps_score, status, effective_date,
                   retention_offer_shown, survey_skipped, created_at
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
                "retention_offer_shown": row[9],
                "survey_skipped": row[10],
                "created_at": row[11]
            }
        return None


@pytest.mark.asyncio
async def test_skip_survey_path_returns_200():
    store_id = create_test_store("skip-422")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, growth_plan_id, status="active")

    try:
        with _mock_shopify_cancel():
            with TestClient(app) as client:
                response = client.post(
                    f"/api/v1/billing/stores/{store_id}/cancel-subscription",
                    json={
                        "primary_reason": "skipped_survey",
                        "satisfaction_rating": 0,
                        "would_recommend": False,
                        "retention_offer_shown": True,
                        "survey_skipped": True,
                    },
                    headers=API_HEADERS,
                )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["message"] == "Subscription cancelled successfully"
        assert "cancellation_id" in data
        assert "effective_date" in data

        sub_data = get_subscription_status(subscription_id)
        assert sub_data is not None
        assert sub_data["status"] == "cancelled"

        cancel_data = get_cancellation_request(store_id)
        assert cancel_data is not None
        assert cancel_data["reason_category"] == "skipped_survey"
        assert cancel_data["experience_rating"] == 0
        assert cancel_data["nps_score"] == 5
        assert cancel_data["status"] == "processed"
        assert cancel_data["effective_date"] is not None
        assert cancel_data["survey_skipped"] is True
        assert cancel_data["retention_offer_shown"] is True

    finally:
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_normal_survey_path_with_full_data():
    store_id = create_test_store("normal-422")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, growth_plan_id, status="active")

    try:
        with _mock_shopify_cancel():
            with TestClient(app) as client:
                response = client.post(
                    f"/api/v1/billing/stores/{store_id}/cancel-subscription",
                    json={
                        "primary_reason": "too_expensive",
                        "specific_reasons": ["not_enough_value"],
                        "satisfaction_rating": 3,
                        "feedback": "Too expensive for my store",
                        "would_recommend": "definitely",
                        "alternative_solution": None,
                        "retention_offer_shown": True,
                        "nps_score": 9,
                        "survey_skipped": False,
                    },
                    headers=API_HEADERS,
                )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"

        cancel_data = get_cancellation_request(store_id)
        assert cancel_data is not None
        assert cancel_data["reason_category"] == "too_expensive"
        assert cancel_data["reason_details"] == "Too expensive for my store"
        assert cancel_data["experience_rating"] == 3
        assert cancel_data["nps_score"] == 9
        assert cancel_data["survey_skipped"] is False
        assert cancel_data["retention_offer_shown"] is True

    finally:
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_missing_required_fields_returns_422():
    store_id = create_test_store("missing-fields-422")

    try:
        with TestClient(app) as client:
            response = client.post(
                f"/api/v1/billing/stores/{store_id}/cancel-subscription",
                json={
                    "retention_offer_shown": True,
                    "nps_score": None,
                },
                headers=API_HEADERS,
            )

        assert response.status_code == 422
        data = response.json()

        missing_fields = [
            error["loc"][-1]
            for error in data.get("errors", [])
            if error.get("type") == "missing"
        ]
        assert "primary_reason" in missing_fields
        assert "satisfaction_rating" in missing_fields
        assert "would_recommend" in missing_fields

    finally:
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_would_recommend_string_value_via_http():
    store_id = create_test_store("str-recommend-422")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, growth_plan_id, status="active")

    try:
        with _mock_shopify_cancel():
            with TestClient(app) as client:
                response = client.post(
                    f"/api/v1/billing/stores/{store_id}/cancel-subscription",
                    json={
                        "primary_reason": "too_complex",
                        "satisfaction_rating": 2,
                        "would_recommend": "probably_not",
                        "retention_offer_shown": True,
                    },
                    headers=API_HEADERS,
                )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"

        cancel_data = get_cancellation_request(store_id)
        assert cancel_data is not None
        assert cancel_data["nps_score"] == 5
        assert cancel_data["experience_rating"] == 2

    finally:
        cleanup_test_data(store_id, subscription_id, growth_plan_id)


@pytest.mark.asyncio
async def test_survey_skipped_defaults_to_false():
    store_id = create_test_store("default-skip-422")
    growth_plan_id = create_test_plan("growth", "Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, growth_plan_id, status="active")

    try:
        with _mock_shopify_cancel():
            with TestClient(app) as client:
                response = client.post(
                    f"/api/v1/billing/stores/{store_id}/cancel-subscription",
                    json={
                        "primary_reason": "not_using",
                        "satisfaction_rating": 2,
                        "would_recommend": False,
                    },
                    headers=API_HEADERS,
                )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"

        cancel_data = get_cancellation_request(store_id)
        assert cancel_data is not None
        assert cancel_data["survey_skipped"] is False

    finally:
        cleanup_test_data(store_id, subscription_id, growth_plan_id)
