#!/usr/bin/env python3
"""Backfill missing daily metrics for billing_events where metrics_updated = false."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
from app.services.metrics_aggregation_service import MetricsAggregationService
from datetime import date
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def backfill_missing_daily_metrics():
    """Backfill store_metrics_daily for billing_events with metrics_updated = false."""

    try:
        logger.info(f"Connecting to database: {engine.url.host}")

        with engine.connect() as conn:
            # Find all billing_events where metrics_updated is false
            result = conn.execute(text("""
                SELECT
                    be.id,
                    be.store_id,
                    be.revenue_amount,
                    be.calculated_fee,
                    be.billable_revenue,
                    be.free_tier_used,
                    DATE(COALESCE(be.ordered_at, be.created_at)) as target_date
                FROM billing_events be
                WHERE be.metrics_updated = false
                OR be.metrics_updated IS NULL
                ORDER BY target_date DESC
            """))

            rows = result.fetchall()
            if not rows:
                logger.info("No billing_events with metrics_updated=false found. Nothing to backfill.")
                return True

            logger.info(f"Found {len(rows)} billing_events needing metrics backfill")

            processed = 0
            failed = 0

            for row in rows:
                billing_event_id, store_id, revenue_amount, calculated_fee, billable_revenue, free_tier_used, target_date = row

                try:
                    # Use synchronous version for backfill
                    MetricsAggregationService.add_revenue_sync(
                        store_id=store_id,
                        target_date=target_date,
                        revenue_amount=revenue_amount,
                        billable_amount=billable_revenue,
                        fee_amount=calculated_fee
                    )

                    # Mark as updated
                    conn.execute(text("""
                        UPDATE billing_events
                        SET metrics_updated = true
                        WHERE id = :billing_event_id
                    """), {"billing_event_id": billing_event_id})
                    conn.commit()

                    processed += 1
                    logger.info(f"Backfilled metrics for billing_event {billing_event_id} on {target_date}: revenue={revenue_amount}")

                except Exception as e:
                    failed += 1
                    logger.error(f"Failed to backfill billing_event {billing_event_id}: {e}")

            logger.info(f"✅ Backfill complete: {processed} processed, {failed} failed")
            return True

    except Exception as e:
        logger.error(f"❌ Backfill failed: {e}")
        return False


if __name__ == "__main__":
    success = backfill_missing_daily_metrics()
    sys.exit(0 if success else 1)
