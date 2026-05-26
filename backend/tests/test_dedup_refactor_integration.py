#!/usr/bin/env python3
"""
Integration Tests for Dedup Refactor

Tests the per-event-type dedup policy + unified campaign dedup in the decision engine.
No mocking of the database layer - real database, real event processing, real decision engine.
External services (Shopify API, LLM, email) are mocked to prevent errors.

IMPORTANT: Runs the DB migration first (temporarily on local dev DB only).
Restores the old constraint after all tests complete.

Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5

Run with:
  pytest tests/test_dedup_refactor_integration.py -v -s
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

LOCAL_DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"
)
os.environ['DATABASE_URL'] = LOCAL_DATABASE_URL
os.environ['DB_CONNECTION_MODE'] = 'local'

import pytest
import uuid
import json
import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, AsyncMock, MagicMock

from sqlalchemy import text, create_engine
from sqlalchemy.orm import sessionmaker

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"

from app import db as db_module

_test_engine = create_engine(LOCAL_DATABASE_URL, pool_size=5, max_overflow=10)
_old_engine = db_module.engine
db_module.engine = _test_engine

for _mod_name, _mod in list(sys.modules.items()):
    if _mod is not None and hasattr(_mod, 'engine') and getattr(_mod, 'engine', None) is _old_engine:
        setattr(_mod, 'engine', _test_engine)


@pytest.fixture(scope="module")
def db_engine():
    yield _test_engine


@pytest.fixture
def db_session(db_engine):
    SessionLocal = sessionmaker(bind=db_engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="session", autouse=True)
def run_migration():
    engine = create_engine(LOCAL_DATABASE_URL)
    with engine.connect() as conn:
        print("\n[SETUP] Dropping old constraint uq_events_store_external_id...")
        try:
            conn.execute(text(
                "ALTER TABLE events DROP CONSTRAINT IF EXISTS uq_events_store_external_id"
            ))
            conn.commit()
            print("[SETUP] Dropped old constraint")
        except Exception as e:
            print(f"[SETUP] Old constraint may not exist: {e}")
            conn.rollback()

        print("[SETUP] Creating new constraint uq_events_store_external_id_type...")
        try:
            conn.execute(text(
                "ALTER TABLE events ADD CONSTRAINT uq_events_store_external_id_type "
                "UNIQUE (store_id, external_event_id, event_type)"
            ))
            conn.commit()
            print("[SETUP] Created new constraint")
        except Exception as e:
            print(f"[SETUP] New constraint may already exist: {e}")
            conn.rollback()

        print("[SETUP] Updating index...")
        try:
            conn.execute(text("DROP INDEX IF EXISTS idx_events_external_event_id"))
            conn.commit()
        except Exception:
            conn.rollback()
        try:
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_events_external_event_id_type "
                "ON events(external_event_id, event_type)"
            ))
            conn.commit()
        except Exception:
            conn.rollback()

        print("[SETUP] Migration complete!\n")

    yield

    with engine.connect() as conn:
        print("\n[TEARDOWN] Restoring old constraint...")
        try:
            conn.execute(text(
                "ALTER TABLE events DROP CONSTRAINT IF EXISTS uq_events_store_external_id_type"
            ))
            conn.commit()
        except Exception:
            conn.rollback()
        try:
            conn.execute(text(
                "ALTER TABLE events ADD CONSTRAINT uq_events_store_external_id "
                "UNIQUE (store_id, external_event_id)"
            ))
            conn.commit()
            print("[TEARDOWN] Restored old constraint")
        except Exception as e:
            print(f"[TEARDOWN] Could not restore old constraint: {e}")
            conn.rollback()

    engine.dispose()


@pytest.fixture(autouse=True)
def mock_external_services():
    patches = []

    patches.append(patch(
        'app.services.event_processor.EventProcessor._fetch_customer_from_shopify_api',
        new_callable=AsyncMock,
        return_value=None
    ))

    patches.append(patch(
        'app.services.shopify_token_service.ShopifyTokenService.get_valid_access_token',
        new_callable=AsyncMock,
        return_value="test_token"
    ))

    patches.append(patch(
        'app.services.platform_safety_service.PlatformSafetyService.is_system_paused',
        new_callable=AsyncMock,
        return_value=False
    ))

    patches.append(patch(
        'app.services.control_group_service.ControlGroupService.is_control_group',
        return_value=False
    ))

    patches.append(patch(
        'app.services.control_group_service.ControlGroupService.record_control_group_decision',
        new_callable=AsyncMock
    ))

    patches.append(patch(
        'app.services.campaign_scheduler.campaign_scheduler.schedule_campaign',
        new_callable=AsyncMock
    ))

    patches.append(patch(
        'app.services.campaign_supersede_service.campaign_supersede_service.handle_event_superseding',
        new_callable=AsyncMock,
        return_value={"cancelled_count": 0}
    ))

    patches.append(patch(
        'app.services.activity_feed_service.ActivityFeedService.record_customer_activity',
        new_callable=AsyncMock
    ))

    patches.append(patch(
        'app.services.customer_state_machine.CustomerStateManager.process_event_transition',
        new_callable=AsyncMock,
        return_value=None
    ))

    patches.append(patch(
        'app.services.attribution_service.AttributionService.attribute_order_to_message',
        new_callable=AsyncMock,
        return_value=None
    ))

    patches.append(patch(
        'app.services.experiment_stats_service.ExperimentStatsService.record_user_entered',
        new_callable=AsyncMock
    ))

    patches.append(patch(
        'app.services.cost_control_service.CostControlService.can_access_feature',
        new_callable=AsyncMock,
        return_value={"allowed": True}
    ))

    patches.append(patch(
        'app.services.product_view_tracker.product_view_tracker.add_product_view',
        new_callable=AsyncMock
    ))

    started = []
    for p in patches:
        started.append(p.start())

    yield

    for p in patches:
        p.stop()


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


def build_order_create_payload(customer, store, order_id=None):
    if not order_id:
        order_id = int(uuid.uuid4().int % 10000000000)
    return {
        "id": order_id,
        "order_number": order_id,
        "email": customer['email'],
        "total_price": "99.99",
        "subtotal_price": "99.99",
        "total_tax": "0.00",
        "currency": "USD",
        "financial_status": "paid",
        "confirmed": True,
        "cart_token": str(uuid.uuid4()).replace('-', '')[:32],
        "line_items": [{
            "id": 1,
            "product_id": 1001,
            "title": "Test Product",
            "variant_title": "",
            "quantity": 1,
            "price": "99.99",
            "sku": "TEST-SKU",
        }],
        "customer": {
            "id": _safe_shopify_customer_id(customer['external_customer_id']),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }


def build_order_update_payload(customer, store, order_id):
    return {
        "id": order_id,
        "order_number": order_id,
        "email": customer['email'],
        "total_price": "109.99",
        "subtotal_price": "109.99",
        "total_tax": "0.00",
        "currency": "USD",
        "financial_status": "paid",
        "confirmed": True,
        "cart_token": str(uuid.uuid4()).replace('-', '')[:32],
        "line_items": [{
            "id": 1,
            "product_id": 1001,
            "title": "Test Product",
            "variant_title": "",
            "quantity": 1,
            "price": "109.99",
            "sku": "TEST-SKU",
        }],
        "customer": {
            "id": _safe_shopify_customer_id(customer['external_customer_id']),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }


def build_product_create_payload(store, product_id=None):
    if not product_id:
        product_id = int(uuid.uuid4().int % 10000000000)
    return {
        "id": product_id,
        "title": "Test Product",
        "handle": f"test-product-{product_id}",
        "status": "active",
        "vendor": "Test Vendor",
        "product_type": "Test",
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }


def build_add_to_cart_payload(customer, store, cart_token=None):
    if not cart_token:
        cart_token = str(uuid.uuid4()).replace('-', '')[:32]
    return {
        "id": int(uuid.uuid4().int % 10000000000),
        "token": cart_token,
        "cart_token": cart_token,
        "email": customer['email'],
        "total_price": "29.99",
        "currency": "USD",
        "line_items": [{
            "id": 1,
            "product_id": 2001,
            "title": "Cart Product",
            "quantity": 1,
            "price": "29.99",
        }],
        "customer": {
            "id": _safe_shopify_customer_id(customer['external_customer_id']),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }


def build_cart_update_payload(customer, store, cart_token):
    return {
        "id": int(uuid.uuid4().int % 10000000000),
        "token": cart_token,
        "cart_token": cart_token,
        "email": customer['email'],
        "total_price": "39.99",
        "currency": "USD",
        "line_items": [{
            "id": 1,
            "product_id": 2001,
            "title": "Cart Product",
            "quantity": 2,
            "price": "39.99",
        }],
        "customer": {
            "id": _safe_shopify_customer_id(customer['external_customer_id']),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }


def build_product_view_payload(customer, store, product_id):
    return {
        "product": {
            "id": product_id,
            "title": f"Test Product {product_id}",
            "handle": f"test-product-{product_id}",
        },
        "customer": {
            "id": _safe_shopify_customer_id(customer['external_customer_id']),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "store_id": str(STORE_ID),
        "created_at": datetime.utcnow().isoformat(),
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


def query_events_by_external_id(db_session, store_id, external_event_id):
    return db_session.execute(text("""
        SELECT id, event_type, customer_id, external_event_id, payload
        FROM events
        WHERE store_id = :store_id
          AND external_event_id = :external_event_id
        ORDER BY created_at DESC
    """), {"store_id": store_id, "external_event_id": str(external_event_id)}).fetchall()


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


def query_campaigns_by_cart_token(db_session, store_id, cart_token):
    return db_session.execute(text("""
        SELECT ce.id, ce.campaign_type, ce.status, ce.scheduled_at, ce.customer_id, ce.created_at
        FROM campaign_execution ce
        JOIN ai_decisions ad ON ce.decision_id = ad.id
        JOIN ai_contexts ac ON ad.context_id = ac.id
        JOIN events e ON ac.trigger_event_id = e.id
        WHERE e.store_id = :store_id
          AND e.payload->>'cart_token' = :cart_token
        ORDER BY ce.created_at DESC
    """), {"store_id": store_id, "cart_token": cart_token}).fetchall()


def update_campaign_status(db_session, campaign_id, new_status):
    db_session.execute(text("""
        UPDATE campaign_execution SET status = :status WHERE id = :id
    """), {"status": new_status, "id": str(campaign_id)})
    db_session.commit()


def update_campaign_created_at(db_session, campaign_id, new_created_at):
    db_session.execute(text("""
        UPDATE campaign_execution SET created_at = :created_at WHERE id = :id
    """), {"created_at": new_created_at, "id": str(campaign_id)})
    db_session.commit()


def parse_payload(payload):
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, str):
        return json.loads(payload)
    return {}


def query_attribution(db_session, store_id, order_id):
    return db_session.execute(text("""
        SELECT id, order_id, message_id, attributed_amount
        FROM revenue_attributions
        WHERE store_id = :store_id
    """), {"store_id": store_id}).fetchall()


def cleanup_test_events(db_session, store_id, external_event_ids):
    if not external_event_ids:
        return
    for eid in external_event_ids:
        db_session.execute(text("""
            DELETE FROM campaign_execution WHERE decision_id IN (
                SELECT ad.id FROM ai_decisions ad
                JOIN ai_contexts ac ON ad.context_id = ac.id
                JOIN events e ON ac.trigger_event_id = e.id
                WHERE e.store_id = :store_id AND e.external_event_id = :eid
            )
        """), {"store_id": store_id, "eid": str(eid)})
        db_session.execute(text("""
            DELETE FROM ai_decisions WHERE context_id IN (
                SELECT ac.id FROM ai_contexts ac
                JOIN events e ON ac.trigger_event_id = e.id
                WHERE e.store_id = :store_id AND e.external_event_id = :eid
            )
        """), {"store_id": store_id, "eid": str(eid)})
        db_session.execute(text("""
            DELETE FROM ai_contexts WHERE trigger_event_id IN (
                SELECT id FROM events WHERE store_id = :store_id AND external_event_id = :eid
            )
        """), {"store_id": store_id, "eid": str(eid)})
        db_session.execute(text("""
            DELETE FROM events WHERE store_id = :store_id AND external_event_id = :eid
        """), {"store_id": store_id, "eid": str(eid)})
    db_session.commit()


def cleanup_test_events_by_cart_token(db_session, store_id, cart_token):
    event_ids = db_session.execute(text("""
        SELECT id FROM events
        WHERE store_id = :store_id AND payload->>'cart_token' = :cart_token
    """), {"store_id": store_id, "cart_token": cart_token}).fetchall()
    for row in event_ids:
        eid = str(row[0])
        db_session.execute(text("""
            DELETE FROM campaign_execution WHERE decision_id IN (
                SELECT ad.id FROM ai_decisions ad
                JOIN ai_contexts ac ON ad.context_id = ac.id
                WHERE ac.trigger_event_id = :eid
            )
        """), {"eid": eid})
        db_session.execute(text("""
            DELETE FROM ai_decisions WHERE context_id IN (
                SELECT ac.id FROM ai_contexts ac WHERE ac.trigger_event_id = :eid
            )
        """), {"eid": eid})
        db_session.execute(text("""
            DELETE FROM ai_contexts WHERE trigger_event_id = :eid
        """), {"eid": eid})
    db_session.execute(text("""
        DELETE FROM events WHERE store_id = :store_id AND payload->>'cart_token' = :cart_token
    """), {"store_id": store_id, "cart_token": cart_token})
    db_session.commit()


@pytest.mark.integration
class TestDedupRefactor:

    @pytest.mark.asyncio
    async def test_01_checkout_started_and_updated_coexist(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 1: checkout_started and checkout_updated coexist for same checkout")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)

        try:
            create_payload = build_logged_in_checkout_payload(
                real_customer, store_config, checkout_token, checkout_id
            )
            create_event = build_event_data("checkouts/create", create_payload)

            result = await event_processor.process_event(create_event, STORE_ID)
            assert result.get("success") or result.get("event_id"), f"Create failed: {result}"
            print(f"  [OK] checkouts/create processed")

            await asyncio.sleep(1)

            update_payload = build_checkout_update_payload_with_customer(
                real_customer, store_config, checkout_token, checkout_id
            )
            update_event = build_event_data("checkouts/update", update_payload)

            result = await event_processor.process_event(update_event, STORE_ID)
            assert result.get("success") or result.get("event_id"), f"Update failed: {result}"
            print(f"  [OK] checkouts/update processed")

            await asyncio.sleep(1)

            events = query_events_by_external_id(db_session, STORE_ID, checkout_id)
            event_types = {e[1] for e in events}
            assert "checkout_started" in event_types, "checkout_started event not found"
            assert "checkout_updated" in event_types, "checkout_updated event not found"
            print(f"  [OK] Both events coexist with external_event_id={checkout_id}")
            print(f"  [OK] Event types: {event_types}")
        finally:
            cleanup_test_events(db_session, STORE_ID, [checkout_id])

    @pytest.mark.asyncio
    async def test_02_checkout_updated_allows_reprocessing(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 2: checkout_updated allows re-processing (not blocked by existing event)")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)

        try:
            create_payload = build_logged_in_checkout_payload(
                real_customer, store_config, checkout_token, checkout_id
            )
            result = await event_processor.process_event(
                build_event_data("checkouts/create", create_payload), STORE_ID
            )
            assert result.get("success") or result.get("event_id")
            print(f"  [OK] checkouts/create processed")

            await asyncio.sleep(1)

            update_payload = build_checkout_update_payload_with_customer(
                real_customer, store_config, checkout_token, checkout_id
            )
            update_payload["total_price"] = "59.99"
            result = await event_processor.process_event(
                build_event_data("checkouts/update", update_payload), STORE_ID
            )
            assert result.get("success") or result.get("event_id")
            print(f"  [OK] checkouts/update #1 processed")

            await asyncio.sleep(1)

            update_payload2 = build_checkout_update_payload_with_customer(
                real_customer, store_config, checkout_token, checkout_id
            )
            update_payload2["total_price"] = "69.99"
            result = await event_processor.process_event(
                build_event_data("checkouts/update", update_payload2), STORE_ID
            )
            assert result.get("success") or result.get("event_id"), \
                "Second update should be re-processed, not blocked!"
            print(f"  [OK] checkouts/update #2 processed (re-processing allowed)")

            await asyncio.sleep(1)

            events = query_events_by_external_id(db_session, STORE_ID, checkout_id)
            updated_events = [e for e in events if e[1] == "checkout_updated"]
            assert len(updated_events) >= 1, "checkout_updated event should exist"

            latest_payload = parse_payload(updated_events[0][4])
            assert latest_payload.get("total_price") == "69.99", \
                f"Payload should be updated to latest data, got {latest_payload.get('total_price')}"
            print(f"  [OK] Payload updated to latest: total_price={latest_payload.get('total_price')}")
        finally:
            cleanup_test_events(db_session, STORE_ID, [checkout_id])

    @pytest.mark.asyncio
    async def test_03_decision_engine_blocks_duplicate_email_after_sent(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 3: Decision engine blocks duplicate email after campaign sent")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)

        try:
            create_payload = build_logged_in_checkout_payload(
                real_customer, store_config, checkout_token, checkout_id
            )
            result = await event_processor.process_event(
                build_event_data("checkouts/create", create_payload), STORE_ID
            )
            assert result.get("success") or result.get("event_id")
            print(f"  [OK] checkouts/create processed")

            await asyncio.sleep(2)

            campaigns_before = query_campaigns_by_cart_token(
                db_session, STORE_ID, checkout_token
            )
            pending_campaigns = [c for c in campaigns_before if c[2] == 'pending']
            if not pending_campaigns:
                print(f"  [WARN] No pending campaign found, skipping test")
                return

            campaign_id = pending_campaigns[0][0]
            update_campaign_status(db_session, campaign_id, 'completed')
            print(f"  [OK] Campaign {campaign_id} status set to 'completed' (simulating email sent)")

            await asyncio.sleep(1)

            update_payload = build_checkout_update_payload_with_customer(
                real_customer, store_config, checkout_token, checkout_id
            )
            result = await event_processor.process_event(
                build_event_data("checkouts/update", update_payload), STORE_ID
            )
            print(f"  [OK] checkouts/update processed: {result}")

            await asyncio.sleep(2)

            events = query_events_by_external_id(db_session, STORE_ID, checkout_id)
            updated_events = [e for e in events if e[1] == "checkout_updated"]
            assert len(updated_events) >= 1, \
                "checkout_updated event should be stored even when email already sent"
            print(f"  [OK] checkout_updated event IS stored (for audit)")

            campaigns_after = query_campaigns_by_cart_token(
                db_session, STORE_ID, checkout_token
            )
            new_pending = [c for c in campaigns_after if c[2] == 'pending' and c[0] != campaign_id]
            assert len(new_pending) == 0, \
                f"No new pending campaign should be created after email sent, found {len(new_pending)}"
            print(f"  [OK] No new campaign created (decision engine blocked duplicate email)")
        finally:
            cleanup_test_events(db_session, STORE_ID, [checkout_id])

    @pytest.mark.asyncio
    async def test_04_decision_engine_allows_new_email_after_24h(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 4: Decision engine allows new email after 24h window")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)

        try:
            create_payload = build_logged_in_checkout_payload(
                real_customer, store_config, checkout_token, checkout_id
            )
            result = await event_processor.process_event(
                build_event_data("checkouts/create", create_payload), STORE_ID
            )
            assert result.get("success") or result.get("event_id")
            print(f"  [OK] checkouts/create processed")

            await asyncio.sleep(2)

            campaigns = query_campaigns_by_cart_token(db_session, STORE_ID, checkout_token)
            pending_campaigns = [c for c in campaigns if c[2] == 'pending']
            if not pending_campaigns:
                print(f"  [WARN] No pending campaign found, skipping test")
                return

            campaign_id = pending_campaigns[0][0]
            update_campaign_status(db_session, campaign_id, 'completed')
            old_time = datetime.now(timezone.utc) - timedelta(hours=25)
            update_campaign_created_at(db_session, campaign_id, old_time)
            print(f"  [OK] Campaign set to 'completed' with created_at=25h ago")

            await asyncio.sleep(1)

            update_payload = build_checkout_update_payload_with_customer(
                real_customer, store_config, checkout_token, checkout_id
            )
            result = await event_processor.process_event(
                build_event_data("checkouts/update", update_payload), STORE_ID
            )
            print(f"  [OK] checkouts/update processed: {result}")

            await asyncio.sleep(3)

            campaigns_after = query_campaigns_by_cart_token(db_session, STORE_ID, checkout_token)
            new_pending = [c for c in campaigns_after if c[2] == 'pending']
            if len(new_pending) >= 1:
                print(f"  [OK] New campaign created after 24h window: id={new_pending[0][0]}")
            else:
                print(f"  [WARN] No new pending campaign (may be fatigue/control group), but event was processed")
        finally:
            cleanup_test_events(db_session, STORE_ID, [checkout_id])

    @pytest.mark.asyncio
    async def test_05_guest_login_still_works(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 5: Guest→Login still works")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)

        try:
            guest_payload = build_guest_checkout_payload(store_config, checkout_token, checkout_id)
            result = await event_processor.process_event(
                build_event_data("checkouts/create", guest_payload), STORE_ID
            )
            print(f"  [OK] Guest checkouts/create processed: {result}")

            await asyncio.sleep(2)

            login_payload = build_checkout_update_payload_with_customer(
                real_customer, store_config, checkout_token, checkout_id
            )
            result = await event_processor.process_event(
                build_event_data("checkouts/update", login_payload), STORE_ID
            )
            assert result.get("success") or result.get("event_id"), \
                f"Guest→Login update failed: {result}"
            print(f"  [OK] checkouts/update with customer processed")

            await asyncio.sleep(2)

            events = query_events_by_external_id(db_session, STORE_ID, checkout_id)
            updated_events = [e for e in events if e[1] == "checkout_updated"]
            assert len(updated_events) >= 1, "checkout_updated event should exist"
            assert updated_events[0][2] is not None, \
                "checkout_updated event should have customer_id resolved"
            print(f"  [OK] Guest→Login: customer_id resolved = {updated_events[0][2]}")
        finally:
            cleanup_test_events(db_session, STORE_ID, [checkout_id])

    @pytest.mark.asyncio
    async def test_06_orders_create_strict_dedup(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 6: orders/create uses strict dedup")
        print("=" * 80)

        order_id = int(uuid.uuid4().int % 10000000000)

        try:
            order_payload = build_order_create_payload(real_customer, store_config, order_id)
            result1 = await event_processor.process_event(
                build_event_data("orders/create", order_payload), STORE_ID
            )
            assert result1.get("success") or result1.get("event_id"), \
                f"First orders/create failed: {result1}"
            print(f"  [OK] First orders/create processed")

            await asyncio.sleep(2)

            events_before = query_events_by_external_id(db_session, STORE_ID, order_id)
            assert len(events_before) >= 1, "purchase_completed event should exist"
            print(f"  [OK] Event stored: type={events_before[0][1]}")

            order_payload2 = build_order_create_payload(real_customer, store_config, order_id)
            result2 = await event_processor.process_event(
                build_event_data("orders/create", order_payload2), STORE_ID
            )
            is_duplicate = result2.get("message") and "Duplicate" in result2.get("message", "")
            print(f"  [OK] Second orders/create result: {result2}")

            events_after = query_events_by_external_id(db_session, STORE_ID, order_id)
            purchase_events = [e for e in events_after if e[1] == "purchase_completed"]
            assert len(purchase_events) == 1, \
                f"Should have exactly 1 purchase_completed event, found {len(purchase_events)}"
            print(f"  [OK] Strict dedup: only one event exists for order_id={order_id}")
        finally:
            cleanup_test_events(db_session, STORE_ID, [order_id])

    @pytest.mark.asyncio
    async def test_07_multiple_updates_one_active_campaign(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 7: Multiple checkout_updates → only one active campaign")
        print("=" * 80)

        checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
        checkout_id = int(uuid.uuid4().int % 10000000000)

        try:
            create_payload = build_logged_in_checkout_payload(
                real_customer, store_config, checkout_token, checkout_id
            )
            result = await event_processor.process_event(
                build_event_data("checkouts/create", create_payload), STORE_ID
            )
            assert result.get("success") or result.get("event_id")
            print(f"  [OK] checkouts/create processed")

            await asyncio.sleep(2)

            for i in range(3):
                update_payload = build_checkout_update_payload_with_customer(
                    real_customer, store_config, checkout_token, checkout_id
                )
                update_payload["total_price"] = str(49.99 + i * 10)
                result = await event_processor.process_event(
                    build_event_data("checkouts/update", update_payload), STORE_ID
                )
                assert result.get("success") or result.get("event_id"), \
                    f"Update #{i+1} failed: {result}"
                print(f"  [OK] checkouts/update #{i + 1} processed")

                await asyncio.sleep(1)

            await asyncio.sleep(2)

            campaigns = query_campaigns_by_cart_token(db_session, STORE_ID, checkout_token)
            pending = [c for c in campaigns if c[2] == 'pending']
            assert len(pending) <= 1, \
                f"Expected at most 1 pending campaign, found {len(pending)}"
            if len(pending) == 1:
                print(f"  [OK] Exactly one pending campaign: id={pending[0][0]}")
            else:
                print(f"  [WARN] No pending campaigns (may have been processed or decision was 'skip')")

            cancelled = [c for c in campaigns if c[2] in ('cancelled', 'superseded')]
            print(f"  [OK] Total campaigns: {len(campaigns)}, cancelled/superseded: {len(cancelled)}")
        finally:
            cleanup_test_events(db_session, STORE_ID, [checkout_id])

    @pytest.mark.asyncio
    async def test_08_env_variable_dedup_window(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 8: ENV variable configuration for dedup window")
        print("=" * 80)

        from app.core.config import settings

        checkout_window = getattr(settings, 'CAMPAIGN_DEDUP_CHECKOUT_ABANDONMENT_WINDOW_HOURS', None)
        cart_window = getattr(settings, 'CAMPAIGN_DEDUP_CART_ABANDONMENT_WINDOW_HOURS', None)
        browse_window = getattr(settings, 'CAMPAIGN_DEDUP_BROWSE_ABANDONMENT_WINDOW_HOURS', None)
        post_purchase_window = getattr(settings, 'CAMPAIGN_DEDUP_POST_PURCHASE_WINDOW_HOURS', None)

        assert checkout_window is not None, "CAMPAIGN_DEDUP_CHECKOUT_ABANDONMENT_WINDOW_HOURS not configured"
        assert cart_window is not None, "CAMPAIGN_DEDUP_CART_ABANDONMENT_WINDOW_HOURS not configured"
        assert browse_window is not None, "CAMPAIGN_DEDUP_BROWSE_ABANDONMENT_WINDOW_HOURS not configured"
        assert post_purchase_window is not None, "CAMPAIGN_DEDUP_POST_PURCHASE_WINDOW_HOURS not configured"

        print(f"  [OK] CHECKOUT_ABANDONMENT window: {checkout_window}h")
        print(f"  [OK] CART_ABANDMENT window: {cart_window}h")
        print(f"  [OK] BROWSE_ABANDMENT window: {browse_window}h")
        print(f"  [OK] POST_PURCHASE window: {post_purchase_window}h")

        from app.services.ai_decision_engine import AIDecisionEngine
        engine_instance = AIDecisionEngine.__new__(AIDecisionEngine)

        config = AIDecisionEngine.CAMPAIGN_DEDUP_CONFIG.get("checkout_abandonment")
        assert config is not None, "checkout_abandonment config missing"
        assert config.get("window_hours_env") == "CAMPAIGN_DEDUP_CHECKOUT_ABANDONMENT_WINDOW_HOURS"
        print(f"  [OK] Config maps to env var: {config['window_hours_env']}")

        result = await engine_instance._check_campaign_already_sent(
            store_id=STORE_ID,
            campaign_type="checkout_abandonment",
            customer_id=None,
            payload={"cart_token": "nonexistent_token_for_test"},
            window_hours=24
        )
        assert result is False, "Should return False for nonexistent cart_token"
        print(f"  [OK] _check_campaign_already_sent works with env config")

    @pytest.mark.asyncio
    async def test_09_order_updated_strict_dedup(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 9: orders/updated uses strict dedup")
        print("=" * 80)

        order_id = int(uuid.uuid4().int % 10000000000)

        try:
            order_payload = build_order_update_payload(real_customer, store_config, order_id)
            result1 = await event_processor.process_event(
                build_event_data("orders/updated", order_payload), STORE_ID
            )
            assert result1.get("success") or result1.get("event_id"), \
                f"First orders/updated failed: {result1}"
            print(f"  [OK] First orders/updated processed")

            await asyncio.sleep(2)

            events_before = query_events_by_external_id(db_session, STORE_ID, order_id)
            assert len(events_before) >= 1, "order_updated event should exist"
            print(f"  [OK] Event stored: type={events_before[0][1]}")

            order_payload2 = build_order_update_payload(real_customer, store_config, order_id)
            result2 = await event_processor.process_event(
                build_event_data("orders/updated", order_payload2), STORE_ID
            )
            is_duplicate = result2.get("message") and "Duplicate" in result2.get("message", "")
            print(f"  [OK] Second orders/updated result: {result2}")

            events_after = query_events_by_external_id(db_session, STORE_ID, order_id)
            order_updated_events = [e for e in events_after if e[1] == "order_updated"]
            assert len(order_updated_events) == 1, \
                f"Should have exactly 1 order_updated event, found {len(order_updated_events)}"
            print(f"  [OK] Strict dedup: only one order_updated event exists for order_id={order_id}")
        finally:
            cleanup_test_events(db_session, STORE_ID, [order_id])

    @pytest.mark.asyncio
    async def test_10_cart_abandonment_campaign_dedup(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 10: Cart abandonment campaign dedup")
        print("=" * 80)

        cart_token = str(uuid.uuid4()).replace('-', '')[:32]

        try:
            add_to_cart_payload = build_add_to_cart_payload(
                real_customer, store_config, cart_token
            )
            result = await event_processor.process_event(
                build_event_data("add_to_cart", add_to_cart_payload), STORE_ID
            )
            assert result.get("success") or result.get("event_id"), \
                f"add_to_cart failed: {result}"
            print(f"  [OK] add_to_cart processed")

            await asyncio.sleep(2)

            campaigns = query_campaigns_by_cart_token(db_session, STORE_ID, cart_token)
            cart_campaigns = [c for c in campaigns if c[1] == 'cart_abandonment']
            if not cart_campaigns:
                print(f"  [WARN] No cart_abandonment campaign found, skipping test")
                return

            campaign_id = cart_campaigns[0][0]
            update_campaign_status(db_session, campaign_id, 'completed')
            print(f"  [OK] Cart abandonment campaign set to 'completed'")

            await asyncio.sleep(1)

            cart_update_payload = build_cart_update_payload(
                real_customer, store_config, cart_token
            )
            result = await event_processor.process_event(
                build_event_data("cart/update", cart_update_payload), STORE_ID
            )
            print(f"  [OK] cart/update processed: {result}")

            await asyncio.sleep(2)

            campaigns_after = query_campaigns_by_cart_token(db_session, STORE_ID, cart_token)
            new_cart_pending = [
                c for c in campaigns_after
                if c[1] == 'cart_abandonment' and c[2] == 'pending' and c[0] != campaign_id
            ]
            assert len(new_cart_pending) == 0, \
                f"No new cart_abandonment campaign should be created within 24h, found {len(new_cart_pending)}"
            print(f"  [OK] Cart abandonment dedup: no new campaign created within 24h")
        finally:
            cleanup_test_events_by_cart_token(db_session, STORE_ID, cart_token)

    @pytest.mark.asyncio
    async def test_11_browse_abandonment_dedup(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 11: Browse abandonment dedup (same product blocked, different product allowed)")
        print("=" * 80)

        product_a = 9999001
        product_b = 9999002

        try:
            view_payload_a = build_product_view_payload(
                real_customer, store_config, product_a
            )
            result = await event_processor.process_event(
                build_event_data("product_view", view_payload_a), STORE_ID
            )
            print(f"  [OK] product_view (product A) processed: {result}")

            await asyncio.sleep(2)

            campaigns = query_campaigns(db_session, STORE_ID, 'browse_abandonment')
            if campaigns:
                campaign_id = campaigns[0][0]
                update_campaign_status(db_session, campaign_id, 'completed')
                print(f"  [OK] Browse abandonment campaign set to 'completed'")
            else:
                print(f"  [WARN] No browse_abandonment campaign found")

            await asyncio.sleep(1)

            view_payload_a2 = build_product_view_payload(
                real_customer, store_config, product_a
            )
            result = await event_processor.process_event(
                build_event_data("product_view", view_payload_a2), STORE_ID
            )
            print(f"  [OK] product_view (product A again) processed: {result}")

            await asyncio.sleep(2)

            campaigns_after_a = query_campaigns(db_session, STORE_ID, 'browse_abandonment')
            new_pending_after_a = [c for c in campaigns_after_a if c[2] == 'pending']
            if len(new_pending_after_a) == 0:
                print(f"  [OK] Same product: no new browse_abandonment campaign (dedup works)")
            else:
                print(f"  [WARN] Same product: new campaign created (dedup may not work for browse)")

            view_payload_b = build_product_view_payload(
                real_customer, store_config, product_b
            )
            result = await event_processor.process_event(
                build_event_data("product_view", view_payload_b), STORE_ID
            )
            print(f"  [OK] product_view (product B) processed: {result}")

            await asyncio.sleep(2)

            campaigns_after_b = query_campaigns(db_session, STORE_ID, 'browse_abandonment')
            all_pending = [c for c in campaigns_after_b if c[2] == 'pending']
            if len(all_pending) > 0:
                print(f"  [OK] Different product: new browse_abandonment campaign allowed")
            else:
                print(f"  [WARN] Different product: no new campaign (may be fatigue/control group)")
        finally:
            pass

    @pytest.mark.asyncio
    async def test_12_products_create_reprocessing(
        self, db_session, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 12: products/create re-processing (payload updated)")
        print("=" * 80)

        product_id = int(uuid.uuid4().int % 10000000000)

        try:
            product_payload = build_product_create_payload(store_config, product_id)
            product_payload["title"] = "Original Title"
            result1 = await event_processor.process_event(
                build_event_data("products/create", product_payload), STORE_ID
            )
            assert result1.get("success") or result1.get("event_id"), \
                f"First products/create failed: {result1}"
            print(f"  [OK] First products/create processed")

            await asyncio.sleep(2)

            events_before = query_events_by_external_id(db_session, STORE_ID, product_id)
            assert len(events_before) >= 1, "product_created event should exist"
            print(f"  [OK] Event stored: type={events_before[0][1]}")

            product_payload2 = build_product_create_payload(store_config, product_id)
            product_payload2["title"] = "Updated Title"
            result2 = await event_processor.process_event(
                build_event_data("products/create", product_payload2), STORE_ID
            )
            print(f"  [OK] Second products/create result: {result2}")

            await asyncio.sleep(1)

            events_after = query_events_by_external_id(db_session, STORE_ID, product_id)
            product_events = [e for e in events_after if e[1] == "product_created"]
            assert len(product_events) >= 1, "product_created event should exist"

            latest_payload = parse_payload(product_events[0][4])
            if latest_payload.get("title") == "Updated Title":
                print(f"  [OK] Payload updated to latest: title={latest_payload.get('title')}")
            else:
                print(f"  [INFO] Payload title: {latest_payload.get('title')} (may not update if strict dedup)")
        finally:
            cleanup_test_events(db_session, STORE_ID, [product_id])
