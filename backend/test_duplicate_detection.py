import sys
import asyncio
import json
from datetime import datetime, timezone
from uuid import uuid4

sys.path.insert(0, '.')

from app.db import engine
from sqlalchemy import text

STORE_ID = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
CUSTOMER_ID = '0c0aaf31-57ac-4e71-bca8-05820a31ec1c'

TEST_ORDER_IDS = [1111111111, 2222222222, 3333333333]
TEST_EXT_ORDER_ID = '9999999999'

passed = 0
failed = 0

def report(test_name, condition, details=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  ✅ PASS: {test_name}")
    else:
        failed += 1
        print(f"  ❌ FAIL: {test_name}")
    if details:
        print(f"     {details}")


def cleanup_test_data():
    with engine.connect() as conn:
        conn.execute(text("DELETE FROM campaign_execution WHERE store_id = :sid AND campaign_type = 'test_dedup'"), {"sid": STORE_ID})
        conn.execute(text("DELETE FROM campaign_execution WHERE store_id = :sid AND error_message = 'test_db_constraint'"), {"sid": STORE_ID})
        for order_id in TEST_ORDER_IDS:
            conn.execute(text("DELETE FROM billing_events WHERE store_id = :sid AND order_id IN (SELECT id FROM orders WHERE store_id = :sid AND external_order_id = :oid)"), {"sid": STORE_ID, "oid": str(order_id)})
            conn.execute(text("DELETE FROM orders WHERE store_id = :sid AND external_order_id = :oid"), {"sid": STORE_ID, "oid": str(order_id)})
            conn.execute(text("DELETE FROM events WHERE store_id = :sid AND payload->>'id' = :oid"), {"sid": STORE_ID, "oid": str(order_id)})
        conn.execute(text("DELETE FROM ai_decisions WHERE store_id = :sid AND decision_reason = 'test dedup constraint'"), {"sid": STORE_ID})
        conn.commit()
    print("🧹 Test data cleaned up")


async def test_2a_duplicate_event_same_type():
    print("\n" + "="*60)
    print("Test 2a: Same event type for same order is deduplicated")
    print("="*60)

    from app.services.event_processor import EventProcessor
    from app.services.database_service import DatabaseService

    ep = EventProcessor(DatabaseService)

    event_data_1 = {
        "id": str(uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "verb": "orders/create",
        "payload": {
            "id": TEST_ORDER_IDS[0],
            "order_number": 1111,
            "email": "test-dedup@example.com",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "total_price": "99.99",
            "currency": "USD",
            "customer": {"id": 12345, "email": "test-dedup@example.com", "first_name": "Dedup", "last_name": "Test"},
            "line_items": [{"title": "Test", "price": "99.99", "quantity": 1}]
        }
    }

    result1 = await ep.process_event(event_data_1, STORE_ID)
    report("First orders/create stored", result1.get("event_id") is not None, f"event_id={result1.get('event_id')}")

    event_data_2 = {
        "id": str(uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "verb": "orders/create",
        "payload": {
            "id": TEST_ORDER_IDS[0],
            "order_number": 1111,
            "email": "test-dedup@example.com",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "total_price": "99.99",
            "currency": "USD",
            "customer": {"id": 12345, "email": "test-dedup@example.com", "first_name": "Dedup", "last_name": "Test"},
            "line_items": [{"title": "Test", "price": "99.99", "quantity": 1}]
        }
    }

    result2 = await ep.process_event(event_data_2, STORE_ID)
    report("Second orders/create skipped as duplicate", result2.get("event_id") is None, f"message={result2.get('message', 'N/A')}")

    with engine.connect() as conn:
        r = conn.execute(text("SELECT COUNT(*) FROM events WHERE store_id = :sid AND payload->>'id' = :oid AND event_type = 'purchase_completed'"), {"sid": STORE_ID, "oid": str(TEST_ORDER_IDS[0])})
        count = r.fetchone()[0]
    report("Only 1 purchase_completed event in DB", count == 1, f"count={count}")


async def test_2b_different_event_types_stored_separately():
    print("\n" + "="*60)
    print("Test 2b: Different event types for same order stored separately")
    print("="*60)

    from app.services.event_processor import EventProcessor
    from app.services.database_service import DatabaseService

    ep = EventProcessor(DatabaseService)

    event_create = {
        "id": str(uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "verb": "orders/create",
        "payload": {
            "id": TEST_ORDER_IDS[1],
            "order_number": 2222,
            "email": "test-separate@example.com",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "total_price": "199.99",
            "currency": "USD",
            "customer": {"id": 22222, "email": "test-separate@example.com", "first_name": "Separate", "last_name": "Test"},
            "line_items": [{"title": "Test", "price": "199.99", "quantity": 1}]
        }
    }

    result1 = await ep.process_event(event_create, STORE_ID)
    report("orders/create stored as purchase_completed", result1.get("event_id") is not None, f"event_id={result1.get('event_id')}")

    event_update = {
        "id": str(uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "verb": "orders/updated",
        "payload": {
            "id": TEST_ORDER_IDS[1],
            "order_number": 2222,
            "email": "test-separate@example.com",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "total_price": "199.99",
            "currency": "USD",
            "customer": {"id": 22222, "email": "test-separate@example.com", "first_name": "Separate", "last_name": "Test"},
            "line_items": [{"title": "Test", "price": "199.99", "quantity": 1}]
        }
    }

    result2 = await ep.process_event(event_update, STORE_ID)
    report("orders/updated stored as order_updated", result2.get("event_id") is not None, f"event_id={result2.get('event_id')}")

    with engine.connect() as conn:
        r = conn.execute(text("SELECT event_type, COUNT(*) FROM events WHERE store_id = :sid AND payload->>'id' = :oid GROUP BY event_type ORDER BY event_type"), {"sid": STORE_ID, "oid": str(TEST_ORDER_IDS[1])})
        rows = [dict(row._mapping) for row in r]
    types = {row['event_type']: row['count'] for row in rows}
    report("Both event types exist in DB", types.get('purchase_completed') == 1 and types.get('order_updated') == 1, f"types={types}")


async def test_3a_order_creation_idempotency():
    print("\n" + "="*60)
    print("Test 3a: Order creation idempotency with ON CONFLICT DO NOTHING")
    print("="*60)

    from app.services.database_service import DatabaseService
    from app.models.catalog import OrderCreateInternal

    order_data = OrderCreateInternal(
        store_id=STORE_ID,
        customer_id=CUSTOMER_ID,
        external_order_id=str(TEST_ORDER_IDS[2]),
        total_amount=299.99,
        currency="USD",
        ordered_at=datetime.now(timezone.utc)
    )

    order1 = await DatabaseService.create_order(order_data)
    report("First order creation succeeds", order1 is not None, f"order_id={order1.id if order1 else None}")

    order2 = await DatabaseService.create_order(order_data)
    report("Second order creation returns existing (no crash)", order2 is not None, f"order_id={order2.id if order2 else None}")

    if order1 and order2:
        report("Both orders have same ID (same record)", str(order1.id) == str(order2.id), f"id1={order1.id}, id2={order2.id}")

    with engine.connect() as conn:
        r = conn.execute(text("SELECT COUNT(*) FROM orders WHERE store_id = :sid AND external_order_id = :oid"), {"sid": STORE_ID, "oid": str(TEST_ORDER_IDS[2])})
        count = r.fetchone()[0]
    report("Only 1 order in DB", count == 1, f"count={count}")


async def test_4a_campaign_dedup_application_level():
    print("\n" + "="*60)
    print("Test 4a: Application-level campaign dedup check")
    print("="*60)

    from app.services.campaign_scheduler import campaign_scheduler

    with engine.connect() as conn:
        conn.execute(text("""
            UPDATE campaign_execution SET status = 'cancelled', updated_at = NOW()
            WHERE store_id = :sid AND customer_id = :cid AND campaign_type = 'post_purchase' AND status IN ('pending', 'processing')
        """), {"sid": STORE_ID, "cid": CUSTOMER_ID})
        conn.commit()

    context = {
        "customer": {"id": CUSTOMER_ID, "email": "test@example.com", "first_name": "Test"},
        "trigger_event": {"event_type": "purchase_completed", "payload": {"id": "test-order"}},
        "store": {"id": STORE_ID}
    }

    result1 = await campaign_scheduler.schedule_campaign(
        store_id=STORE_ID,
        customer_id=CUSTOMER_ID,
        campaign_type="post_purchase",
        context=context
    )
    report("First campaign scheduled", result1 is not None, f"result={result1}")

    result2 = await campaign_scheduler.schedule_campaign(
        store_id=STORE_ID,
        customer_id=CUSTOMER_ID,
        campaign_type="post_purchase",
        context=context
    )
    report("Second campaign skipped by app-level check", result2 is None, f"result={result2}")


async def test_4b_campaign_dedup_db_constraint():
    print("\n" + "="*60)
    print("Test 4b: Database-level campaign dedup constraint")
    print("="*60)

    with engine.connect() as conn:
        decision_result = conn.execute(text("""
            INSERT INTO ai_decisions (store_id, decision_type, campaign_type, channel, decision_reason, created_at)
            VALUES (:store_id, 'test', 'test_dedup', 'email', 'test dedup constraint', NOW())
            RETURNING id
        """), {"store_id": STORE_ID})
        test_decision_id = str(decision_result.fetchone()[0])
        conn.commit()
        report("Created test ai_decisions record", True, f"decision_id={test_decision_id}")

        conn.execute(text("""
            INSERT INTO campaign_execution (id, decision_id, store_id, customer_id, campaign_type, status, scheduled_at, created_at)
            VALUES (:id, :did, :sid, :cid, 'test_dedup', 'pending', NOW(), NOW())
        """), {"id": str(uuid4()), "did": test_decision_id, "sid": STORE_ID, "cid": CUSTOMER_ID})
        conn.commit()
        report("First campaign_execution row inserted", True)

        try:
            conn.execute(text("""
                INSERT INTO campaign_execution (id, decision_id, store_id, customer_id, campaign_type, status, scheduled_at, created_at)
                VALUES (:id, :did, :sid, :cid, 'test_dedup', 'pending', NOW(), NOW())
            """), {"id": str(uuid4()), "did": test_decision_id, "sid": STORE_ID, "cid": CUSTOMER_ID})
            conn.commit()
            report("Duplicate insert blocked by constraint", False, "Second insert should have failed but succeeded!")
        except Exception as e:
            report("Duplicate insert blocked by constraint", "uq_campaign_execution_pending" in str(e), f"error contains constraint name: {'uq_campaign_execution_pending' in str(e)}")
            conn.rollback()

        conn.execute(text("DELETE FROM campaign_execution WHERE store_id = :sid AND campaign_type = 'test_dedup'"), {"sid": STORE_ID})
        conn.execute(text("DELETE FROM ai_decisions WHERE id = :did"), {"did": test_decision_id})
        conn.commit()
        print("     Cleaned up test rows")


async def main():
    print("\n" + "#"*60)
    print("# Migration 040 & Duplicate Detection Fix Tests")
    print("#"*60)

    print("\n🧹 Pre-cleanup: removing stale test data from previous runs...")
    cleanup_test_data()

    await test_2a_duplicate_event_same_type()
    await test_2b_different_event_types_stored_separately()
    await test_3a_order_creation_idempotency()
    await test_4a_campaign_dedup_application_level()
    await test_4b_campaign_dedup_db_constraint()

    cleanup_test_data()

    print("\n" + "#"*60)
    print(f"# Results: {passed} passed, {failed} failed")
    print("#"*60)

    if failed > 0:
        sys.exit(1)

asyncio.run(main())
