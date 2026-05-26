#!/usr/bin/env python3
"""Integration test for learning loop fix (Issue 2).

Tests that:
1. analyze_campaign_performance() returns correct conversions from revenue_attributions
2. get_best_performing_content() uses revenue_attributions
3. get_optimal_send_times() uses revenue_attributions
4. Cross-check learning loop results against direct revenue_attributions queries

Uses local development database — no mocking.
"""

import asyncio
import sys
import os
from uuid import UUID

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.learning_loop_service import LearningLoopService

STORE_ID = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")

passed = 0
failed = 0


def assert_test(condition, test_name, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  ✓ {test_name}")
    else:
        failed += 1
        print(f"  ✗ {test_name}" + (f" — {detail}" if detail else ""))


async def test_browse_abandonment_conversions():
    print("\n" + "=" * 60)
    print("Test 4.1: browse_abandonment conversions from revenue_attributions")
    print("=" * 60)

    result = await LearningLoopService.analyze_campaign_performance(
        STORE_ID, "browse_abandonment", days=60
    )

    if "error" in result:
        assert_test(False, "analyze_campaign_performance succeeded", f"Error: {result['error']}")
        return

    print(f"  Result: {result}")

    assert_test(
        result["converted"] >= 1,
        "browse_abandonment has >= 1 conversion (was 0 before fix)",
        f"converted={result['converted']}",
    )
    assert_test(
        result["avg_revenue_per_message"] > 0,
        "avg_revenue_per_message > 0 (was 0 before fix)",
        f"avg_revenue={result['avg_revenue_per_message']}",
    )
    assert_test(
        result["total_messages"] >= 11,
        "total_messages matches expected count",
        f"total={result['total_messages']}",
    )


async def test_all_campaign_types_vs_revenue_attributions():
    print("\n" + "=" * 60)
    print("Test 4.2: Cross-check all campaign types against revenue_attributions")
    print("=" * 60)

    with Session(engine) as session:
        ra_result = session.execute(
            text("""
                SELECT m.campaign_type,
                       COUNT(CASE WHEN ra.id IS NOT NULL THEN 1 END) as ra_conversions
                FROM messages m
                LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                WHERE m.store_id = :store_id AND m.sent_at >= NOW() - INTERVAL '60 days'
                GROUP BY m.campaign_type
            """),
            {"store_id": str(STORE_ID)},
        ).fetchall()

        ra_map = {row[0]: row[1] for row in ra_result}

    campaign_types = ["browse_abandonment", "cart_abandonment", "checkout_abandonment", "re_engagement", "post_purchase"]

    for ct in campaign_types:
        result = await LearningLoopService.analyze_campaign_performance(
            STORE_ID, ct, days=60
        )

        if "error" in result:
            print(f"  ⚠ {ct}: error — {result['error']}")
            continue

        ra_count = ra_map.get(ct, 0)
        ll_count = result["converted"]

        assert_test(
            ll_count == ra_count,
            f"{ct}: learning_loop converted ({ll_count}) == revenue_attributions ({ra_count})",
        )


async def test_best_performing_content():
    print("\n" + "=" * 60)
    print("Test 4.3: get_best_performing_content() uses revenue_attributions")
    print("=" * 60)

    result = await LearningLoopService.get_best_performing_content(
        STORE_ID, "checkout_abandonment", days=60
    )

    print(f"  Found {len(result)} templates")

    if result:
        top = result[0]
        print(f"  Top template: {top['template_name']}, conversions={top['conversions']}, revenue={top['total_revenue']}")

        with Session(engine) as session:
            ra_check = session.execute(
                text("""
                    SELECT COUNT(CASE WHEN ra.id IS NOT NULL THEN 1 END) as conversions,
                           COALESCE(SUM(ra.attributed_amount), 0) as total_revenue
                    FROM messages m
                    LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                    WHERE m.store_id = :store_id
                    AND m.campaign_type = 'checkout_abandonment'
                    AND m.content_template_id = :tid
                    AND m.sent_at >= NOW() - INTERVAL '60 days'
                """),
                {"store_id": str(STORE_ID), "tid": top["template_id"]},
            ).fetchone()

            if ra_check:
                ra_conversions, ra_revenue = ra_check
                assert_test(
                    top["conversions"] == ra_conversions,
                    f"Template conversions match revenue_attributions ({top['conversions']} vs {ra_conversions})",
                )
                assert_test(
                    abs(top["total_revenue"] - float(ra_revenue)) < 0.01,
                    f"Template revenue matches revenue_attributions ({top['total_revenue']} vs {float(ra_revenue)})",
                )
    else:
        print("  No templates with >= 10 sends found (sample size threshold)")


async def test_optimal_send_times():
    print("\n" + "=" * 60)
    print("Test 4.4: get_optimal_send_times() uses revenue_attributions")
    print("=" * 60)

    result = await LearningLoopService.get_optimal_send_times(STORE_ID, days=60)

    if "error" in result:
        assert_test(False, "get_optimal_send_times succeeded", f"Error: {result['error']}")
        return

    print(f"  Recommended hours: {result.get('recommended_hours', [])}")

    assert_test(
        "recommended_hours" in result,
        "recommended_hours key present",
    )

    if result.get("all_hours"):
        top_hour = result["all_hours"][0]
        hour = top_hour["hour"]

        with Session(engine) as session:
            ra_check = session.execute(
                text("""
                    SELECT COUNT(CASE WHEN ra.id IS NOT NULL THEN 1 END) as conversions
                    FROM messages m
                    LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                    WHERE m.store_id = :store_id
                    AND EXTRACT(HOUR FROM m.sent_at) = :hour
                    AND m.sent_at >= NOW() - INTERVAL '60 days'
                """),
                {"store_id": str(STORE_ID), "hour": hour},
            ).fetchone()

            if ra_check:
                ra_conversions = ra_check[0]
                assert_test(
                    top_hour["conversions"] == ra_conversions,
                    f"Hour {hour}: learning_loop conversions ({top_hour['conversions']}) == revenue_attributions ({ra_conversions})",
                )


async def main():
    print("=" * 60)
    print("Learning Loop Fix Integration Tests")
    print("Using local development database — no mocking")
    print("=" * 60)

    await test_browse_abandonment_conversions()
    await test_all_campaign_types_vs_revenue_attributions()
    await test_best_performing_content()
    await test_optimal_send_times()

    print("\n" + "=" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 60)

    return failed == 0


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
