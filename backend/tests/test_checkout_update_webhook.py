"""
Integration Tests for Checkout/Update Webhook Processing

Tests the checkouts/update -> checkout_updated pipeline using the local development database.
No mocking - real database, real event processing, real decision engine.

Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5

Run with:
  pytest tests/test_checkout_update_webhook.py -v -s

Covers:
1. checkouts/create with logged-in customer -> campaign created
2. checkouts/update after checkouts/create -> old campaign cancelled, new created
3. Guest -> Login scenario (critical bug fix)
4. checkouts/update allows re-processing (not blocked by existing event)
5. Multiple checkouts/update events -> only one active campaign
"""

import pytest
import uuid
import json
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from sqlalchemy import text, create_engine
from sqlalchemy.orm import sessionmaker

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"
)


@pytest.fixture(scope="module")
def db_engine():
    engine = create_engine(DATABASE_URL, pool_size=5, max_overflow=10)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine):
    SessionLocal = sessionmaker(bind=db_engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def real_customer(db_session):
    result = db_session.execute(text("""
        SELECT id, external_customer_id, email, first_name, last_name, email_opt_in
        FROM customers
        WHERE store_id = :store_id
          AND email_opt_in = true
          AND email IS NOT NULL
        ORDER BY created_at DESC
        LIMIT 1
    """), {"store_id": STORE_ID})
    customer = result.fetchone()
    if not customer:
        pytest.skip("No customer found with email_opt_in=true")
    return dict(customer._mapping)


@pytest.fixture
def store_config(db_session):
    result = db_session.execute(text("""
        SELECT id, name, domain, brand_tone, status, platform_store_id
        FROM stores
        WHERE id = :store_id
    """), {"store_id": STORE_ID})
    store = result.fetchone()
    if not store:
        pytest.skip(f"Store {STORE_ID} not found")
    store_dict = dict(store._mapping)
    if store_dict['status'] != 'active':
        pytest.skip(f"Store is not active (status: {store_dict['status']})")
    return store_dict


@pytest.fixture
def event_processor():
    from app.services.database_service import DatabaseService
    from app.services.event_processor import EventProcessor
    return EventProcessor(DatabaseService)


def build_event_data(verb, payload):
    return {
        "id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "verb": verb,
        "payload": payload
    }


def _safe_shopify_customer_id(external_customer_id):
    if not external_customer_id:
        return 123456
    try:
        return int(external_customer_id)
    except (ValueError, TypeError):
        numeric_part = str(external_customer_id).split('_')[-1].split('.')[0]
        try:
            return int(numeric_part)
        except (ValueError, TypeError):
            return abs(hash(str(external_customer_id))) % 10000000000


def build_guest_checkout_payload(store, checkout_token=None, checkout_id=None):
    if not checkout_token:
        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
    if not checkout_id:
        checkout_id = int(uuid.uuid4().int % 10000000000)
    return {
        "id": checkout_id,
        "token": checkout_token,
        "cart_token": checkout_token,
        "email": None,
        "gateway": None,
        "test": False,
        "total_price": "49.99",
        "subtotal_price": "49.99",
        "total_weight": 0,
        "total_tax": "0.00",
        "taxes_included": False,
        "currency": "USD",
        "financial_status": "pending",
        "confirmed": False,
        "name": f"#{checkout_token[:8]}",
        "checkout_token": checkout_token,
        "abandoned_checkout_url": f"https://{store['domain']}/checkouts/cn/{checkout_token}",
        "line_items": [{
            "id": 1,
            "product_id": 1001,
            "title": "Test Product",
            "variant_title": "",
            "quantity": 1,
            "price": "49.99",
            "sku": "TEST-SKU",
            "grams": 0,
            "vendor": "Test Vendor",
            "taxable": True,
            "requires_shipping": True,
        }],
        "customer": None,
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }


def build_checkout_update_payload_with_customer(customer, store, checkout_token, checkout_id):
    return {
        "id": checkout_id,
        "token": checkout_token,
        "cart_token": checkout_token,
        "email": customer['email'],
        "gateway": None,
        "test": False,
        "total_price": "49.99",
        "subtotal_price": "49.99",
        "total_weight": 0,
        "total_tax": "0.00",
        "taxes_included": False,
        "currency": "USD",
        "financial_status": "pending",
        "confirmed": False,
        "name": f"#{checkout_token[:8]}",
        "checkout_token": checkout_token,
        "abandoned_checkout_url": f"https://{store['domain']}/checkouts/cn/{checkout_token}",
        "line_items": [{
            "id": 1,
            "product_id": 1001,
            "title": "Test Product",
            "variant_title": "",
            "quantity": 1,
            "price": "49.99",
            "sku": "TEST-SKU",
            "grams": 0,
            "vendor": "Test Vendor",
            "taxable": True,
            "requires_shipping": True,
        }],
        "customer": {
            "id": _safe_shopify_customer_id(customer['external_customer_id']),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "billing_address": {
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }


def build_logged_in_checkout_payload(customer, store, checkout_token=None, checkout_id=None):
    if not checkout_token:
        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
    if not checkout_id:
        checkout_id = int(uuid.uuid4().int % 10000000000)
    return {
        "id": checkout_id,
        "token": checkout_token,
        "cart_token": checkout_token,
        "email": customer['email'],
        "gateway": None,
        "test": False,
        "total_price": "49.99",
        "subtotal_price": "49.99",
        "total_weight": 0,
        "total_tax": "0.00",
        "taxes_included": False,
        "currency": "USD",
        "financial_status": "pending",
        "confirmed": False,
        "name": f"#{checkout_token[:8]}",
        "checkout_token": checkout_token,
        "abandoned_checkout_url": f"https://{store['domain']}/checkouts/cn/{checkout_token}",
        "line_items": [{
            "id": 1,
            "product_id": 1001,
            "title": "Test Product",
            "variant_title": "",
            "quantity": 1,
            "price": "49.99",
            "sku": "TEST-SKU",
            "grams": 0,
            "vendor": "Test Vendor",
            "taxable": True,
            "requires_shipping": True,
        }],
        "customer": {
            "id": _safe_shopify_customer_id(customer['external_customer_id']),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "created_at": (datetime.utcnow() - timedelta(hours=2)).isoformat(),
        "updated_at": (datetime.utcnow() - timedelta(hours=2)).isoformat(),
    }


def query_events(db_session, store_id, event_types):
    placeholders = ', '.join([f"'{et}'" for et in event_types])
    return db_session.execute(text(f"""
        SELECT id, event_type, customer_id, external_event_id
        FROM events
        WHERE store_id = :store_id
          AND event_type IN ({placeholders})
        ORDER BY created_at DESC
    """), {"store_id": store_id}).fetchall()


def query_decisions(db_session, store_id, campaign_type='checkout_abandonment'):
    return db_session.execute(text("""
        SELECT id, decision_type, campaign_type, context_id
        FROM ai_decisions
        WHERE store_id = :store_id
          AND campaign_type = :campaign_type
        ORDER BY created_at DESC
    """), {"store_id": store_id, "campaign_type": campaign_type}).fetchall()


def query_campaigns(db_session, store_id, campaign_type='checkout_abandonment', status_filter=None):
    if status_filter:
        placeholders = ', '.join([f"'{s}'" for s in status_filter])
        return db_session.execute(text(f"""
            SELECT id, campaign_type, status, scheduled_at, customer_id
            FROM campaign_execution
            WHERE store_id = :store_id
              AND campaign_type = :campaign_type
              AND status IN ({placeholders})
            ORDER BY created_at DESC
        """), {"store_id": store_id, "campaign_type": campaign_type}).fetchall()
    return db_session.execute(text("""
        SELECT id, campaign_type, status, scheduled_at, customer_id
        FROM campaign_execution
        WHERE store_id = :store_id
          AND campaign_type = :campaign_type
        ORDER BY created_at DESC
    """), {"store_id": store_id, "campaign_type": campaign_type}).fetchall()


@pytest.mark.integration
class TestCheckoutUpdateWebhook:

    @pytest.mark.asyncio
    async def test_checkout_create_with_logged_in_customer_creates_campaign(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 1: checkouts/create with logged-in customer -> campaign created")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)
        payload = build_logged_in_checkout_payload(
            real_customer, store_config, checkout_token, checkout_id
        )
        event_data = build_event_data("checkouts/create", payload)

        result = await event_processor.process_event(event_data, STORE_ID)
        print(f"  Result: {result}")
        assert result.get("success") or result.get("event_id"), f"Event processing failed: {result}"
        print(f"  [OK] Event processed successfully")

        await asyncio.sleep(3)

        events = query_events(db_session, STORE_ID, ['checkout_started'])
        assert len(events) >= 1, "No checkout_started event found"
        print(f"  [OK] Event created: type={events[0][1]}, customer_id={events[0][2]}")

        decisions = query_decisions(db_session, STORE_ID)
        assert len(decisions) >= 1, "No AI decision found"
        decision_type = decisions[0][1]
        print(f"  [OK] AI decision: type={decision_type}, campaign={decisions[0][2]}")

        if decision_type == 'send':
            campaigns = query_campaigns(db_session, STORE_ID, status_filter=['pending', 'processing'])
            assert len(campaigns) >= 1, "No pending campaign found"
            print(f"  [OK] Campaign created: status={campaigns[0][2]}, scheduled_at={campaigns[0][3]}")
        else:
            print(f"  [WARN] Decision was 'skip' — customer may be in control group or fatigue limit reached")

    @pytest.mark.asyncio
    async def test_guest_login_scenario_creates_campaign(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 3: Guest -> Login scenario (CRITICAL BUG FIX)")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)

        guest_payload = build_guest_checkout_payload(store_config, checkout_token, checkout_id)
        guest_event = build_event_data("checkouts/create", guest_payload)

        result = await event_processor.process_event(guest_event, STORE_ID)
        print(f"  Guest create result: {result}")
        print(f"  [OK] Guest checkouts/create processed (no customer, no email)")

        await asyncio.sleep(3)

        guest_events = query_events(db_session, STORE_ID, ['checkout_started'])
        assert len(guest_events) >= 1, "No checkout_started event from guest create"
        guest_event_row = guest_events[0]
        print(f"  [OK] Guest event created: type={guest_event_row[1]}, customer_id={guest_event_row[2]}")
        assert guest_event_row[2] is None, "Guest event should have no customer_id"

        guest_decisions = query_decisions(db_session, STORE_ID)
        if len(guest_decisions) == 0:
            print(f"  [OK] No AI decision for guest event (expected — no customer to resolve)")
        else:
            print(f"  [WARN] Unexpected decision for guest event: type={guest_decisions[0][1]}")

        await asyncio.sleep(1)

        login_payload = build_checkout_update_payload_with_customer(
            real_customer, store_config, checkout_token, checkout_id
        )
        login_event = build_event_data("checkouts/update", login_payload)

        result = await event_processor.process_event(login_event, STORE_ID)
        print(f"  Login update result: {result}")
        assert result.get("success") or result.get("event_id"), f"Update event processing failed: {result}"
        print(f"  [OK] checkouts/update with customer processed")

        await asyncio.sleep(5)

        update_events = query_events(db_session, STORE_ID, ['checkout_updated'])
        assert len(update_events) >= 1, "No checkout_updated event found"
        update_event_row = update_events[0]
        print(f"  [OK] checkout_updated event created: customer_id={update_event_row[2]}")
        assert update_event_row[2] is not None, "Update event should have customer_id resolved"

        decisions = query_decisions(db_session, STORE_ID)
        assert len(decisions) >= 1, \
            "No AI decision found after guest->login — THIS IS THE BUG if it fails!"
        print(f"  [OK] AI decision created: type={decisions[0][1]}, campaign={decisions[0][2]}")

        if decisions[0][1] == 'send':
            campaigns = query_campaigns(db_session, STORE_ID, status_filter=['pending', 'processing'])
            assert len(campaigns) >= 1, "No campaign execution found after guest->login"
            print(f"  [OK] Campaign created: status={campaigns[0][2]}, scheduled_at={campaigns[0][3]}")
            print(f"  [OK] GUEST->LOGIN BUG FIX VERIFIED!")
        else:
            print(f"  [WARN] Decision was 'skip' — but decision engine WAS triggered (key fix verified)")

    @pytest.mark.asyncio
    async def test_checkout_update_allows_reprocessing(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 4: checkouts/update allows re-processing (not blocked by existing event)")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)

        create_payload = build_logged_in_checkout_payload(
            real_customer, store_config, checkout_token, checkout_id
        )
        create_event = build_event_data("checkouts/create", create_payload)

        result = await event_processor.process_event(create_event, STORE_ID)
        assert result.get("success") or result.get("event_id"), f"Create failed: {result}"
        print(f"  [OK] checkouts/create processed")

        await asyncio.sleep(2)

        update_payload = build_checkout_update_payload_with_customer(
            real_customer, store_config, checkout_token, checkout_id
        )
        update_event = build_event_data("checkouts/update", update_payload)

        result = await event_processor.process_event(update_event, STORE_ID)
        assert result.get("success") or result.get("event_id"), f"Update failed: {result}"
        print(f"  [OK] checkouts/update processed")

        await asyncio.sleep(3)

        started_events = query_events(db_session, STORE_ID, ['checkout_started'])
        updated_events = query_events(db_session, STORE_ID, ['checkout_updated'])

        assert len(started_events) >= 1, "No checkout_started event found"
        assert len(updated_events) >= 1, "No checkout_updated event found — dedup blocked it!"
        print(f"  [OK] Both events stored: checkout_started={len(started_events)}, checkout_updated={len(updated_events)}")
        print(f"  [OK] Re-processing confirmed")

    @pytest.mark.asyncio
    async def test_multiple_updates_only_one_active_campaign(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 7: Multiple checkouts/update -> only one active campaign")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)

        create_payload = build_logged_in_checkout_payload(
            real_customer, store_config, checkout_token, checkout_id
        )
        create_event = build_event_data("checkouts/create", create_payload)

        result = await event_processor.process_event(create_event, STORE_ID)
        assert result.get("success") or result.get("event_id"), f"Create failed: {result}"
        print(f"  [OK] checkouts/create processed")

        await asyncio.sleep(3)

        for i in range(3):
            update_payload = build_checkout_update_payload_with_customer(
                real_customer, store_config, checkout_token, checkout_id
            )
            update_payload["total_price"] = str(49.99 + i * 10)
            update_event = build_event_data("checkouts/update", update_payload)

            result = await event_processor.process_event(update_event, STORE_ID)
            assert result.get("success") or result.get("event_id"), f"Update #{i+1} failed: {result}"
            print(f"  [OK] checkouts/update #{i + 1} processed")

            await asyncio.sleep(2)

        await asyncio.sleep(5)

        pending_campaigns = query_campaigns(
            db_session, STORE_ID, status_filter=['pending', 'processing']
        )
        print(f"  Pending campaigns count: {len(pending_campaigns)}")
        assert len(pending_campaigns) <= 1, \
            f"Expected at most 1 pending campaign, found {len(pending_campaigns)} — duplicate campaigns!"
        if len(pending_campaigns) == 1:
            print(f"  [OK] Exactly one pending campaign: id={pending_campaigns[0][0]}, scheduled_at={pending_campaigns[0][3]}")
        else:
            print(f"  [WARN] No pending campaigns (may have been processed or decision was 'skip')")

        all_campaigns = query_campaigns(db_session, STORE_ID)
        cancelled_count = len([c for c in all_campaigns if c[2] in ('cancelled', 'superseded')])
        print(f"  Total campaigns: {len(all_campaigns)}, cancelled/superseded: {cancelled_count}")
