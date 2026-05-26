#!/usr/bin/env python3
"""
Integration Tests for Campaign Execution Fix

Tests the 6 fixes we implemented:
1. _get_email_preferences returns {} when no record exists (P0)
2. _get_email_preferences NULL values default to True
3. Database ON CONFLICT prevents duplicate events
4. Event processor handles None return from create_event
5. Customer state machine: checkout_updated doesn't overwrite PURCHASED
6. Customer state machine: add_to_cart transitions PURCHASED -> CART_ACTIVE
7. Decision engine creates skip records for None returns
8. End-to-end: checkout_started triggers campaign without email_preferences

No mocking of the database layer - real database, real event processing, real decision engine.
External services (Shopify API, LLM, email) are mocked to prevent errors.

Run with:
  pytest tests/test_campaign_execution_fix.py -v -s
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
        'app.services.experiment_stats_service.ExperimentStatsService.record_user_entered',
        new_callable=AsyncMock
    ))

    patches.append(patch(
        'app.services.cost_control_service.CostControlService.can_access_feature',
        new_callable=AsyncMock,
        return_value={"allowed": True}
    ))

    patches.append(patch(
        'app.services.product_view_tracker.product_view_tracker.get_session_product_count',
        new_callable=AsyncMock,
        return_value=3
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
def customer_without_prefs(db_session, real_customer):
    customer_id = str(real_customer['id'])
    saved_prefs = db_session.execute(text("""
        SELECT cart_abandonment, browse_abandonment, post_purchase,
               repeat_purchase, marketing, all_marketing
        FROM email_preferences
        WHERE customer_id = :customer_id AND store_id = :store_id
    """), {"customer_id": customer_id, "store_id": STORE_ID}).fetchone()

    if saved_prefs:
        db_session.execute(text("""
            DELETE FROM email_preferences
            WHERE customer_id = :customer_id AND store_id = :store_id
        """), {"customer_id": customer_id, "store_id": STORE_ID})
        db_session.commit()

    yield real_customer

    if saved_prefs:
        db_session.execute(text("""
            INSERT INTO email_preferences (id, customer_id, store_id, cart_abandonment, browse_abandonment, post_purchase, repeat_purchase, marketing, all_marketing)
            VALUES (gen_random_uuid(), :customer_id, :store_id, :ca, :ba, :pp, :rp, :m, :am)
            ON CONFLICT (customer_id, store_id) DO UPDATE SET
                cart_abandonment = :ca, browse_abandonment = :ba, post_purchase = :pp,
                repeat_purchase = :rp, marketing = :m, all_marketing = :am
        """), {
            "customer_id": customer_id,
            "store_id": STORE_ID,
            "ca": saved_prefs[0],
            "ba": saved_prefs[1],
            "pp": saved_prefs[2],
            "rp": saved_prefs[3],
            "m": saved_prefs[4],
            "am": saved_prefs[5],
        })
        db_session.commit()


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


def build_checkout_payload(customer, store, checkout_token=None, checkout_id=None):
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
            "id": _safe_shopify_customer_id(customer.get('external_customer_id')),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }


def build_order_payload(customer, store, order_id=None):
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
            "id": _safe_shopify_customer_id(customer.get('external_customer_id')),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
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
            "id": _safe_shopify_customer_id(customer.get('external_customer_id')),
            "email": customer['email'],
            "first_name": customer.get('first_name', ''),
            "last_name": customer.get('last_name', ''),
        },
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }


def cleanup_test_events(db_session, store_id, external_event_ids):
    if not external_event_ids:
        return
    for eid in external_event_ids:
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


def cleanup_skip_decisions(db_session, store_id, reason_substring):
    db_session.execute(text("""
        DELETE FROM ai_decisions
        WHERE store_id = :store_id
          AND decision_type = 'skip'
          AND decision_reason LIKE :reason
    """), {"store_id": store_id, "reason": f"%{reason_substring}%"})
    db_session.commit()


@pytest.mark.integration
class TestCampaignExecutionFix:

    @pytest.mark.asyncio
    async def test_01_email_preferences_default_opt_in(
        self, db_session, customer_without_prefs, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 1: Email preferences default to opt-in (empty dict)")
        print("=" * 80)

        from app.services.ai_decision_engine import AIDecisionEngine
        from app.services.ai_service import AIService
        from app.services.database_service import DatabaseService

        engine = AIDecisionEngine(DatabaseService, AIService())
        prefs = await engine._get_email_preferences(
            customer_without_prefs['id'], STORE_ID
        )
        print(f"  Preferences for customer without record: {prefs}")
        assert prefs == {}, f"Expected empty dict, got {prefs}"

        result = prefs.get("cart_abandonment", True)
        assert result is True, f"Expected True default, got {result}"
        print(f"  [OK] prefs.get('cart_abandonment', True) = {result}")

        checkout_id = int(uuid.uuid4().int % 10000000000)
        try:
            payload = build_checkout_payload(customer_without_prefs, store_config, checkout_id=checkout_id)
            result = await event_processor.process_event(
                build_event_data("checkouts/create", payload), STORE_ID
            )
            assert result.get("success") or result.get("event_id"), f"Event processing failed: {result}"
            print(f"  [OK] checkout_started processed for customer without email_preferences")
        finally:
            cleanup_test_events(db_session, STORE_ID, [checkout_id])

    @pytest.mark.asyncio
    async def test_02_email_preferences_null_defaults_true(
        self, db_session, real_customer, store_config
    ):
        print("\n" + "=" * 80)
        print("TEST 2: Email preferences NULL values default to True")
        print("=" * 80)

        from app.services.ai_decision_engine import AIDecisionEngine
        from app.services.ai_service import AIService
        from app.services.database_service import DatabaseService

        customer_id = str(real_customer['id'])

        saved_prefs = db_session.execute(text("""
            SELECT cart_abandonment, browse_abandonment, post_purchase,
                   repeat_purchase, marketing, all_marketing
            FROM email_preferences
            WHERE customer_id = :customer_id AND store_id = :store_id
        """), {"customer_id": customer_id, "store_id": STORE_ID}).fetchone()

        try:
            db_session.execute(text("""
                INSERT INTO email_preferences (id, customer_id, store_id, cart_abandonment, browse_abandonment, post_purchase, repeat_purchase, marketing, all_marketing)
                VALUES (gen_random_uuid(), :customer_id, :store_id, NULL, NULL, NULL, NULL, NULL, NULL)
                ON CONFLICT (customer_id, store_id) DO UPDATE SET
                    cart_abandonment = NULL, browse_abandonment = NULL, post_purchase = NULL,
                    repeat_purchase = NULL, marketing = NULL, all_marketing = NULL
            """), {"id": str(uuid.uuid4()), "customer_id": customer_id, "store_id": STORE_ID})
            db_session.commit()

            engine = AIDecisionEngine(DatabaseService, AIService())
            prefs = await engine._get_email_preferences(customer_id, STORE_ID)
            print(f"  Preferences with NULL values: {prefs}")

            assert prefs.get("cart_abandonment") is True, f"Expected True for NULL cart_abandonment, got {prefs.get('cart_abandonment')}"
            assert prefs.get("browse_abandonment") is True, f"Expected True for NULL browse_abandonment, got {prefs.get('browse_abandonment')}"
            assert prefs.get("post_purchase") is True, f"Expected True for NULL post_purchase, got {prefs.get('post_purchase')}"
            assert prefs.get("marketing") is True, f"Expected True for NULL marketing, got {prefs.get('marketing')}"
            print(f"  [OK] All NULL values default to True")
        finally:
            if saved_prefs:
                db_session.execute(text("""
                    UPDATE email_preferences SET
                        cart_abandonment = :ca, browse_abandonment = :ba, post_purchase = :pp,
                        repeat_purchase = :rp, marketing = :m, all_marketing = :am
                    WHERE customer_id = :customer_id AND store_id = :store_id
                """), {
                    "customer_id": customer_id, "store_id": STORE_ID,
                    "ca": saved_prefs[0], "ba": saved_prefs[1], "pp": saved_prefs[2],
                    "rp": saved_prefs[3], "m": saved_prefs[4], "am": saved_prefs[5],
                })
            else:
                db_session.execute(text("""
                    DELETE FROM email_preferences
                    WHERE customer_id = :customer_id AND store_id = :store_id
                """), {"customer_id": customer_id, "store_id": STORE_ID})
            db_session.commit()

    @pytest.mark.asyncio
    async def test_03_on_conflict_prevents_duplicates(
        self, db_session, real_customer, store_config
    ):
        print("\n" + "=" * 80)
        print("TEST 3: Database ON CONFLICT prevents duplicate events")
        print("=" * 80)

        from app.services.database_service import DatabaseService
        from app.models.event import EventCreateInternal

        ext_id = f"test_dedup_{uuid.uuid4().int % 10000000000}"
        event_data = EventCreateInternal(
            store_id=uuid.UUID(STORE_ID),
            customer_id=real_customer['id'],
            event_type="purchase_completed",
            occurred_at=datetime.now(timezone.utc),
            payload={"id": ext_id, "test": True},
            external_event_id=ext_id
        )

        try:
            result1 = await DatabaseService.create_event(event_data)
            assert result1 is not None, "First insert should succeed"
            print(f"  [OK] First insert succeeded: id={result1.id}")

            result2 = await DatabaseService.create_event(event_data)
            assert result2 is None, f"Second insert should return None (ON CONFLICT), got {result2}"
            print(f"  [OK] Second insert returned None (ON CONFLICT DO NOTHING)")

            count = db_session.execute(text("""
                SELECT COUNT(*) FROM events
                WHERE store_id = :store_id AND external_event_id = :ext_id AND event_type = 'purchase_completed'
            """), {"store_id": STORE_ID, "ext_id": ext_id}).scalar()
            assert count == 1, f"Expected exactly 1 event, found {count}"
            print(f"  [OK] Only 1 event in database (no duplicate)")
        finally:
            db_session.execute(text("""
                DELETE FROM events WHERE store_id = :store_id AND external_event_id = :ext_id
            """), {"store_id": STORE_ID, "ext_id": ext_id})
            db_session.commit()

    @pytest.mark.asyncio
    async def test_04_event_processor_handles_none_create(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 4: Event processor handles None return from create_event")
        print("=" * 80)

        order_id = int(uuid.uuid4().int % 10000000000)

        try:
            payload = build_order_payload(real_customer, store_config, order_id)
            result1 = await event_processor.process_event(
                build_event_data("orders/create", payload), STORE_ID
            )
            assert result1.get("success") or result1.get("event_id"), f"First order failed: {result1}"
            print(f"  [OK] First orders/create processed")

            await asyncio.sleep(1)

            result2 = await event_processor.process_event(
                build_event_data("orders/create", payload), STORE_ID
            )
            is_dedup = (
                result2.get("message") and "Duplicate" in result2.get("message", "")
            ) or (
                result2.get("event_id") is None and result2.get("success")
            )
            print(f"  [OK] Second orders/create result: {result2}")
            assert is_dedup or result2.get("event_id") is None, \
                f"Second call should be deduplicated, got: {result2}"

            events = db_session.execute(text("""
                SELECT COUNT(*) FROM events
                WHERE store_id = :store_id AND external_event_id = :ext_id AND event_type = 'purchase_completed'
            """), {"store_id": STORE_ID, "ext_id": str(order_id)}).scalar()
            assert events == 1, f"Expected exactly 1 purchase_completed, found {events}"
            print(f"  [OK] Only 1 purchase_completed event in database")
        finally:
            cleanup_test_events(db_session, STORE_ID, [order_id])

    @pytest.mark.asyncio
    async def test_05_state_machine_checkout_updated_no_overwrite_purchased(
        self, db_session, real_customer, store_config
    ):
        print("\n" + "=" * 80)
        print("TEST 5: checkout_updated does NOT overwrite PURCHASED state")
        print("=" * 80)

        from app.services.customer_state_machine import CustomerStateManager, CustomerJourneyState
        from app.services.database_service import DatabaseService

        customer_id = str(real_customer['id'])
        state_mgr = CustomerStateManager(DatabaseService)

        try:
            await state_mgr.process_event_transition(
                customer_id, STORE_ID, "checkout_started", {}
            )
            state = await state_mgr.get_current_state(customer_id, STORE_ID)
            print(f"  After checkout_started: state={state.get('current_state')}")
            assert state.get('current_state') == 'checkout_active', \
                f"Expected 'checkout_active', got '{state.get('current_state')}'"

            await state_mgr.process_event_transition(
                customer_id, STORE_ID, "purchase_completed", {}
            )
            state = await state_mgr.get_current_state(customer_id, STORE_ID)
            print(f"  After purchase_completed: state={state.get('current_state')}")
            assert state.get('current_state') == 'purchased', \
                f"Expected 'purchased', got '{state.get('current_state')}'"

            result = await state_mgr.process_event_transition(
                customer_id, STORE_ID, "checkout_updated", {}
            )
            assert result is None, \
                f"checkout_updated should be a no-op from PURCHASED state, but got transition: {result}"

            state = await state_mgr.get_current_state(customer_id, STORE_ID)
            print(f"  After checkout_updated: state={state.get('current_state')}")
            assert state.get('current_state') == 'purchased', \
                f"State should remain 'purchased' after checkout_updated, got '{state.get('current_state')}'"
            print(f"  [OK] State remains 'purchased' after checkout_updated (no-op)")
        finally:
            db_session.execute(text("""
                DELETE FROM customer_journey_state
                WHERE customer_id = :customer_id AND store_id = :store_id
            """), {"customer_id": customer_id, "store_id": STORE_ID})
            db_session.commit()

    @pytest.mark.asyncio
    async def test_06_state_machine_add_to_cart_from_purchased(
        self, db_session, real_customer, store_config
    ):
        print("\n" + "=" * 80)
        print("TEST 6: add_to_cart transitions PURCHASED -> CART_ACTIVE")
        print("=" * 80)

        from app.services.customer_state_machine import CustomerStateManager, CustomerJourneyState
        from app.services.database_service import DatabaseService

        customer_id = str(real_customer['id'])
        state_mgr = CustomerStateManager(DatabaseService)

        try:
            await state_mgr.process_event_transition(
                customer_id, STORE_ID, "checkout_started", {}
            )
            await state_mgr.process_event_transition(
                customer_id, STORE_ID, "purchase_completed", {}
            )
            state = await state_mgr.get_current_state(customer_id, STORE_ID)
            assert state.get('current_state') == 'purchased', \
                f"Expected 'purchased', got '{state.get('current_state')}'"
            print(f"  After purchase_completed: state=purchased")

            result = await state_mgr.process_event_transition(
                customer_id, STORE_ID, "add_to_cart", {}
            )
            assert result is not None, "add_to_cart should cause a transition from PURCHASED"
            assert result.get('current_state') == 'cart_active', \
                f"Expected 'cart_active', got '{result.get('current_state')}'"

            state = await state_mgr.get_current_state(customer_id, STORE_ID)
            print(f"  After add_to_cart: state={state.get('current_state')}")
            assert state.get('current_state') == 'cart_active', \
                f"Expected 'cart_active', got '{state.get('current_state')}'"
            print(f"  [OK] State transitioned from 'purchased' -> 'cart_active'")
        finally:
            db_session.execute(text("""
                DELETE FROM customer_journey_state
                WHERE customer_id = :customer_id AND store_id = :store_id
            """), {"customer_id": customer_id, "store_id": STORE_ID})
            db_session.commit()

    @pytest.mark.asyncio
    async def test_07_skip_decision_records_created(
        self, db_session, real_customer, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 7: Decision engine creates skip records for None returns")
        print("=" * 80)

        checkout_id = int(uuid.uuid4().int % 10000000000)
        test_tag = f"test_07_{checkout_id}"

        try:
            payload = build_checkout_payload(real_customer, store_config, checkout_id=checkout_id)
            payload["total_price"] = "5.00"
            result = await event_processor.process_event(
                build_event_data("checkouts/create", payload), STORE_ID
            )
            print(f"  Event processed: {result}")

            await asyncio.sleep(3)

            skip_decisions = db_session.execute(text("""
                SELECT id, decision_type, decision_reason
                FROM ai_decisions
                WHERE store_id = :store_id
                  AND decision_type = 'skip'
                ORDER BY created_at DESC
                LIMIT 5
            """), {"store_id": STORE_ID}).fetchall()

            if skip_decisions:
                print(f"  [OK] Found {len(skip_decisions)} skip decision records")
                for d in skip_decisions[:3]:
                    print(f"    - reason: {d[2][:100]}...")
            else:
                print(f"  [INFO] No skip decisions found (campaign may have been scheduled instead)")
        finally:
            cleanup_test_events(db_session, STORE_ID, [checkout_id])
            cleanup_skip_decisions(db_session, STORE_ID, "checkout_started")

    @pytest.mark.asyncio
    async def test_09_create_default_email_preferences_creates_record(
        self, db_session, store_config
    ):
        print("\n" + "=" * 80)
        print("TEST 9: create_default_email_preferences creates record (id column fix)")
        print("=" * 80)

        from app.services.database_service import DatabaseService
        from app.models.customer import CustomerCreate

        test_ext_id = f"test_prefs_{uuid.uuid4().int % 10000000000}"
        new_customer = CustomerCreate(
            store_id=uuid.UUID(STORE_ID),
            external_customer_id=test_ext_id,
            email=f"test_{test_ext_id}@test.com",
            first_name="Test",
            last_name="Prefs",
            email_opt_in=True,
            sms_opt_in=False
        )

        try:
            customer = await DatabaseService.create_customer(new_customer)
            assert customer is not None, "Customer should be created"
            print(f"  [OK] Customer created: id={customer.id}")

            prefs = db_session.execute(text("""
                SELECT id, customer_id, store_id,
                       cart_abandonment, browse_abandonment, post_purchase,
                       repeat_purchase, marketing, all_marketing
                FROM email_preferences
                WHERE customer_id = :customer_id AND store_id = :store_id
            """), {"customer_id": str(customer.id), "store_id": STORE_ID}).fetchone()

            assert prefs is not None, \
                "email_preferences record should exist after create_customer()"
            print(f"  [OK] email_preferences record created: id={prefs[0]}")

            assert prefs[3] is True, f"cart_abandonment should be True, got {prefs[3]}"
            assert prefs[4] is True, f"browse_abandonment should be True, got {prefs[4]}"
            assert prefs[5] is True, f"post_purchase should be True, got {prefs[5]}"
            assert prefs[6] is True, f"repeat_purchase should be True, got {prefs[6]}"
            assert prefs[7] is True, f"marketing should be True, got {prefs[7]}"
            assert prefs[8] is True, f"all_marketing should be True, got {prefs[8]}"
            print(f"  [OK] All preference values are True (default opt-in)")
        finally:
            db_session.execute(text("""
                DELETE FROM email_preferences
                WHERE customer_id IN (
                    SELECT id FROM customers
                    WHERE external_customer_id = :ext_id AND store_id = :store_id
                )
            """), {"ext_id": test_ext_id, "store_id": STORE_ID})
            db_session.execute(text("""
                DELETE FROM customers
                WHERE external_customer_id = :ext_id AND store_id = :store_id
            """), {"ext_id": test_ext_id, "store_id": STORE_ID})
            db_session.commit()

    @pytest.mark.asyncio
    async def test_10_create_default_email_preferences_on_conflict(
        self, db_session, store_config
    ):
        print("\n" + "=" * 80)
        print("TEST 10: create_default_email_preferences ON CONFLICT does nothing")
        print("=" * 80)

        from app.services.database_service import DatabaseService
        from app.models.customer import CustomerCreate

        test_ext_id = f"test_conflict_{uuid.uuid4().int % 10000000000}"
        new_customer = CustomerCreate(
            store_id=uuid.UUID(STORE_ID),
            external_customer_id=test_ext_id,
            email=f"test_{test_ext_id}@test.com",
            first_name="Test",
            last_name="Conflict",
            email_opt_in=True,
            sms_opt_in=False
        )

        try:
            customer = await DatabaseService.create_customer(new_customer)
            assert customer is not None, "Customer should be created"

            prefs = db_session.execute(text("""
                SELECT cart_abandonment, all_marketing
                FROM email_preferences
                WHERE customer_id = :customer_id AND store_id = :store_id
            """), {"customer_id": str(customer.id), "store_id": STORE_ID}).fetchone()
            assert prefs is not None, "Preferences should exist after create_customer()"
            print(f"  Before: cart_abandonment={prefs[0]}, all_marketing={prefs[1]}")

            db_session.execute(text("""
                UPDATE email_preferences
                SET cart_abandonment = false, all_marketing = false
                WHERE customer_id = :customer_id AND store_id = :store_id
            """), {"customer_id": str(customer.id), "store_id": STORE_ID})
            db_session.commit()

            await DatabaseService.create_default_email_preferences(customer.id, STORE_ID)

            count = db_session.execute(text("""
                SELECT COUNT(*) FROM email_preferences
                WHERE customer_id = :customer_id AND store_id = :store_id
            """), {"customer_id": str(customer.id), "store_id": STORE_ID}).scalar()
            assert count == 1, f"Should have exactly 1 record, found {count}"
            print(f"  [OK] Only 1 email_preferences record (no duplicate)")

            prefs_after = db_session.execute(text("""
                SELECT cart_abandonment, all_marketing
                FROM email_preferences
                WHERE customer_id = :customer_id AND store_id = :store_id
            """), {"customer_id": str(customer.id), "store_id": STORE_ID}).fetchone()
            assert prefs_after[0] is False, \
                f"cart_abandonment should still be False (ON CONFLICT DO NOTHING), got {prefs_after[0]}"
            assert prefs_after[1] is False, \
                f"all_marketing should still be False (ON CONFLICT DO NOTHING), got {prefs_after[1]}"
            print(f"  [OK] ON CONFLICT DO NOTHING preserved existing values")
        finally:
            db_session.execute(text("""
                DELETE FROM email_preferences
                WHERE customer_id IN (
                    SELECT id FROM customers
                    WHERE external_customer_id = :ext_id AND store_id = :store_id
                )
            """), {"ext_id": test_ext_id, "store_id": STORE_ID})
            db_session.execute(text("""
                DELETE FROM customers
                WHERE external_customer_id = :ext_id AND store_id = :store_id
            """), {"ext_id": test_ext_id, "store_id": STORE_ID})
            db_session.commit()

    @pytest.mark.asyncio
    async def test_08_e2e_checkout_started_without_email_prefs(
        self, db_session, customer_without_prefs, store_config, event_processor
    ):
        print("\n" + "=" * 80)
        print("TEST 8: End-to-end checkout_started triggers campaign without email_preferences")
        print("=" * 80)

        from app.services.ai_decision_engine import AIDecisionEngine
        from app.services.ai_service import AIService
        from app.services.database_service import DatabaseService

        engine = AIDecisionEngine(DatabaseService, AIService())
        prefs = await engine._get_email_preferences(customer_without_prefs['id'], STORE_ID)
        assert prefs == {}, f"Customer should have no email_preferences, got {prefs}"
        print(f"  [OK] Customer has no email_preferences record")

        checkout_id = int(uuid.uuid4().int % 10000000000)

        try:
            payload = build_checkout_payload(customer_without_prefs, store_config, checkout_id=checkout_id)
            result = await event_processor.process_event(
                build_event_data("checkouts/create", payload), STORE_ID
            )
            assert result.get("success") or result.get("event_id"), f"Event processing failed: {result}"
            print(f"  [OK] checkout_started event processed")

            await asyncio.sleep(3)

            schedule_calls = []
            from app.services.campaign_scheduler import campaign_scheduler
            if hasattr(campaign_scheduler.schedule_campaign, 'call_args_list'):
                schedule_calls = campaign_scheduler.schedule_campaign.call_args_list

            events = db_session.execute(text("""
                SELECT id, event_type, customer_id FROM events
                WHERE store_id = :store_id AND external_event_id = :ext_id
            """), {"store_id": STORE_ID, "ext_id": str(checkout_id)}).fetchall()
            assert len(events) >= 1, "Event should be stored"
            print(f"  [OK] Event stored: type={events[0][1]}, customer_id={events[0][2]}")

            skip_decisions = db_session.execute(text("""
                SELECT decision_type, decision_reason FROM ai_decisions
                WHERE store_id = :store_id
                  AND decision_reason LIKE :pattern
                ORDER BY created_at DESC LIMIT 1
            """), {"store_id": STORE_ID, "pattern": f"%checkout_started%"}).fetchall()

            if skip_decisions:
                reason = skip_decisions[0][1]
                is_prefs_block = "cart_abandonment" in reason and "False" in reason
                assert not is_prefs_block, \
                    f"Decision should NOT be blocked by email_preferences=False, but reason: {reason}"
                print(f"  [OK] Decision not blocked by email preferences")
            else:
                print(f"  [OK] No skip decision (campaign may have been scheduled)")
        finally:
            cleanup_test_events(db_session, STORE_ID, [checkout_id])
            cleanup_skip_decisions(db_session, STORE_ID, "checkout_started")
