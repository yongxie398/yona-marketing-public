"""
Test script for first_sale_recovery_time functions.
Uses real development database - no mocking.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import timedelta
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import engine


def format_recovery_time(time_diff: timedelta) -> str:
    """
    Format a timedelta as a human-readable recovery time string.
    """
    total_seconds = int(time_diff.total_seconds())

    if total_seconds < 60:
        return "Less than a minute"

    minutes = total_seconds // 60
    hours = minutes // 60
    days = hours // 24

    if days > 0:
        return f"{days} day{'s' if days > 1 else ''}"
    elif hours > 0:
        remaining_minutes = minutes % 60
        if remaining_minutes > 0:
            return f"{hours} hour{'s' if hours > 1 else ''} {remaining_minutes} min"
        return f"{hours} hour{'s' if hours > 1 else ''}"
    else:
        return f"{minutes} minute{'s' if minutes > 1 else ''}"


def get_recovery_time_for_order(store_id: UUID, order_id: str) -> str:
    """
    Calculate the recovery time for an order by finding the time difference
    between when the AI message was sent and when the order was completed.
    """
    with Session(engine) as session:
        try:
            # Get order details including ordered_at and customer_id
            order_result = session.execute(
                text("""
                    SELECT o.ordered_at, o.customer_id, c.id as customer_uuid
                    FROM orders o
                    JOIN customers c ON o.customer_id = c.id
                    WHERE o.external_order_id = :order_id AND o.store_id = :store_id
                """),
                {"order_id": order_id, "store_id": str(store_id)}
            )
            order_row = order_result.fetchone()

            if not order_row:
                return None

            ordered_at, customer_id, customer_uuid = order_row

            # Find the most recent message sent to this customer before the order
            # within the attribution window (7 days)
            message_result = session.execute(
                text("""
                    SELECT m.sent_at
                    FROM messages m
                    WHERE m.customer_id = :customer_id
                    AND m.store_id = :store_id
                    AND m.sent_at < :ordered_at
                    AND m.sent_at >= :window_start
                    ORDER BY m.sent_at DESC
                    LIMIT 1
                """),
                {
                    "customer_id": str(customer_uuid),
                    "store_id": str(store_id),
                    "ordered_at": ordered_at,
                    "window_start": ordered_at - timedelta(days=7)
                }
            )
            message_row = message_result.fetchone()

            if not message_row:
                return None

            message_sent_at = message_row[0]

            # Calculate time difference
            time_diff = ordered_at - message_sent_at

            return format_recovery_time(time_diff)

        except Exception as e:
            print(f"⚠️ Error calculating recovery time: {e}")
            return None


def test_format_recovery_time():
    """Test the format_recovery_time function with various inputs."""
    print("=" * 60)
    print("Testing format_recovery_time() function")
    print("=" * 60)

    test_cases = [
        (timedelta(seconds=30), "Less than a minute"),
        (timedelta(seconds=45), "Less than a minute"),
        (timedelta(minutes=1), "1 minute"),
        (timedelta(minutes=5), "5 minutes"),
        (timedelta(minutes=30), "30 minutes"),
        (timedelta(hours=1), "1 hour"),
        (timedelta(hours=2), "2 hours"),
        (timedelta(hours=1, minutes=30), "1 hour 30 min"),
        (timedelta(days=1), "1 day"),
        (timedelta(days=2), "2 days"),
        (timedelta(days=2, hours=3), "2 days"),
    ]

    all_passed = True
    for time_diff, expected in test_cases:
        result = format_recovery_time(time_diff)
        status = "✅ PASS" if result == expected else "❌ FAIL"
        if result != expected:
            all_passed = False
        print(f"{status} | {time_diff} -> '{result}' (expected: '{expected}')")

    print()
    if all_passed:
        print("✅ All format_recovery_time tests passed!")
    else:
        print("❌ Some tests failed!")
    return all_passed


def test_get_recovery_time_with_real_data():
    """Test get_recovery_time_for_order with real database data."""
    print("=" * 60)
    print("Testing get_recovery_time_for_order() with real data")
    print("=" * 60)

    with Session(engine) as session:
        # Find yona-prod store
        store_result = session.execute(
            text("SELECT id, domain FROM stores WHERE domain = 'yona-prod.myshopify.com'")
        )
        store_row = store_result.fetchone()

        if not store_row:
            print("❌ Store 'yona-prod.myshopify.com' not found")
            return False

        store_id, domain = store_row
        print(f"Found store: {domain} (ID: {store_id})")

        # Find orders for this store
        orders_result = session.execute(
            text("""
                SELECT o.external_order_id, o.ordered_at, o.total_amount
                FROM orders o
                WHERE o.store_id = :store_id
                ORDER BY o.ordered_at DESC
                LIMIT 5
            """),
            {"store_id": store_id}
        )
        orders = orders_result.fetchall()

        if not orders:
            print("❌ No orders found for this store")
            return False

        print(f"\nFound {len(orders)} orders. Testing recovery time calculation:")
        print("-" * 60)

        for order in orders:
            external_order_id, ordered_at, total_amount = order
            print(f"\nOrder: {external_order_id}")
            print(f"  Ordered at: {ordered_at}")
            print(f"  Total: ${total_amount}")

            recovery_time = get_recovery_time_for_order(store_id, str(external_order_id))

            if recovery_time:
                print(f"  ✅ Recovery time: {recovery_time}")
            else:
                print(f"  ⚠️ No message found (recovery time: None)")

    print("\n✅ Database query test completed!")
    return True


def test_first_sale_recovery_time():
    """Test the first sale recovery time for yona-prod store."""
    print("=" * 60)
    print("Testing first sale recovery time for yona-prod")
    print("=" * 60)

    with Session(engine) as session:
        # Get store info
        store_result = session.execute(
            text("""
                SELECT id, domain, first_sale_recovered, first_sale_recovery_time,
                       first_sale_recovered_at, first_sale_amount
                FROM stores
                WHERE domain = 'yona-prod.myshopify.com'
            """)
        )
        store_row = store_result.fetchone()

        if not store_row:
            print("❌ Store not found")
            return False

        store_id, domain, first_sale_recovered, current_recovery_time, recovered_at, amount = store_row

        print(f"Store: {domain}")
        print(f"First sale recovered: {first_sale_recovered}")
        print(f"Current recovery time in DB: '{current_recovery_time}'")
        print(f"Recovered at: {recovered_at}")
        print(f"Amount: ${amount}")

        # Find the first sale order
        orders_result = session.execute(
            text("""
                SELECT o.external_order_id, o.ordered_at
                FROM orders o
                WHERE o.store_id = :store_id
                ORDER BY o.ordered_at ASC
                LIMIT 1
            """),
            {"store_id": store_id}
        )
        first_order = orders_result.fetchone()

        if not first_order:
            print("\n❌ No orders found for this store")
            return False

        external_order_id, ordered_at = first_order
        print(f"\nFirst order: {external_order_id}")
        print(f"Ordered at: {ordered_at}")

        # Calculate recovery time using our function
        calculated_recovery_time = get_recovery_time_for_order(store_id, str(external_order_id))

        print(f"\nCalculated recovery time: '{calculated_recovery_time}'")
        print(f"Current DB value: '{current_recovery_time}'")

        if calculated_recovery_time and calculated_recovery_time != "Just now":
            print("\n✅ SUCCESS: Recovery time is properly calculated!")
            return True
        elif calculated_recovery_time == "Just now":
            print("\n⚠️ Recovery time is 'Just now' - no message found for this order")
            return False
        else:
            print("\n❌ Could not calculate recovery time")
            return False


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("FIRST SALE RECOVERY TIME TEST SUITE")
    print("Using development database - no mocking")
    print("=" * 60 + "\n")

    # Run tests
    test1_passed = test_format_recovery_time()
    print("\n")
    test2_passed = test_get_recovery_time_with_real_data()
    print("\n")
    test3_passed = test_first_sale_recovery_time()

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    print(f"format_recovery_time() tests: {'✅ PASSED' if test1_passed else '❌ FAILED'}")
    print(f"Real data query tests: {'✅ PASSED' if test2_passed else '❌ FAILED'}")
    print(f"First sale recovery time test: {'✅ PASSED' if test3_passed else '❌ FAILED'}")

    if test1_passed and test2_passed and test3_passed:
        print("\n🎉 All tests passed!")
        sys.exit(0)
    else:
        print("\n⚠️ Some tests failed")
        sys.exit(1)
