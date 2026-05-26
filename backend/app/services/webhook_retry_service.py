"""
Webhook Retry Service

Handles retry of failed Shopify billing webhooks with exponential backoff.
Replaces the in-memory _pending_webhooks list with a persistent, database-backed queue.

Retry schedule:
- Attempt 1: 30 seconds
- Attempt 2: 2 minutes
- Attempt 3: 10 minutes
- Attempt 4: 30 minutes
- Attempt 5: 1 hour

After max retries (5), webhooks are marked as "permanently_failed"
and require manual intervention.
"""
import logging
import asyncio
import os
import json
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine

logger = logging.getLogger(__name__)


class WebhookRetryService:
    MAX_RETRIES = 5
    RETRY_DELAYS = [30, 120, 600, 1800, 3600]

    def __init__(self):
        self.enabled = os.getenv('WEBHOOK_RETRY_ENABLED', 'true').lower() == 'true'
        self.interval_seconds = int(os.getenv('WEBHOOK_RETRY_INTERVAL', '60'))
        self.running = False

    async def run_continuous(self, shutdown_event: asyncio.Event):
        if not self.enabled:
            logger.info("Webhook retry service is disabled")
            return

        logger.info(f"Webhook retry service started (interval: {self.interval_seconds}s)")
        self.running = True

        while not shutdown_event.is_set():
            try:
                await self._process_pending_webhooks()
            except Exception as e:
                logger.error(f"Error in webhook retry service: {e}", exc_info=True)

            try:
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.interval_seconds
                )
            except asyncio.TimeoutError:
                continue

        self.running = False
        logger.info("Webhook retry service stopped")

    async def _process_pending_webhooks(self):
        with Session(engine) as session:
            try:
                now = datetime.now(timezone.utc)
                result = session.execute(
                    text("""
                        SELECT id, shop_domain, webhook_topic, payload, attempts, max_attempts
                        FROM pending_webhooks
                        WHERE status = 'pending' AND retry_after <= :now
                        ORDER BY created_at ASC
                        LIMIT 50
                        FOR UPDATE SKIP LOCKED
                    """),
                    {"now": now}
                )

                rows = result.fetchall()
                if not rows:
                    return

                logger.info(f"Processing {len(rows)} pending webhooks")

                for row in rows:
                    op_id, shop_domain, webhook_topic, payload, attempts, max_attempts = row

                    try:
                        from app.api.v1.endpoints.shopify_webhooks import handle_subscription_update

                        if isinstance(payload, str):
                            payload = json.loads(payload)

                        if webhook_topic == 'app_subscriptions/update':
                            await handle_subscription_update(payload, shop_domain)
                        else:
                            logger.warning(f"Unknown webhook topic for retry: {webhook_topic}")

                        session.execute(
                            text("""
                                UPDATE pending_webhooks
                                SET status = 'completed', updated_at = :now
                                WHERE id = :id
                            """),
                            {"id": str(op_id), "now": now}
                        )
                        session.commit()

                        logger.info(
                            f"Webhook {op_id} processed successfully "
                            f"(topic={webhook_topic}, shop={shop_domain})"
                        )

                    except Exception as e:
                        new_attempts = attempts + 1
                        if new_attempts >= max_attempts:
                            session.execute(
                                text("""
                                    UPDATE pending_webhooks
                                    SET status = 'permanently_failed',
                                        attempts = :attempts,
                                        last_error = :error,
                                        updated_at = :now
                                    WHERE id = :id
                                """),
                                {
                                    "id": str(op_id),
                                    "attempts": new_attempts,
                                    "error": str(e)[:1000],
                                    "now": now
                                }
                            )
                            session.commit()
                            logger.error(
                                f"Webhook {op_id} permanently failed after "
                                f"{max_attempts} attempts: {e}"
                            )
                        else:
                            delay = self.RETRY_DELAYS[min(new_attempts - 1, len(self.RETRY_DELAYS) - 1)]
                            retry_after = now + timedelta(seconds=delay)
                            session.execute(
                                text("""
                                    UPDATE pending_webhooks
                                    SET attempts = :attempts,
                                        retry_after = :retry_after,
                                        last_error = :error,
                                        updated_at = :now
                                    WHERE id = :id
                                """),
                                {
                                    "id": str(op_id),
                                    "attempts": new_attempts,
                                    "retry_after": retry_after,
                                    "error": str(e)[:1000],
                                    "now": now
                                }
                            )
                            session.commit()
                            logger.warning(
                                f"Webhook {op_id} failed (attempt {new_attempts}/{max_attempts}), "
                                f"retry after {delay}s: {e}"
                            )

            except Exception as e:
                session.rollback()
                logger.error(f"Error processing pending webhooks: {e}", exc_info=True)

    def stop(self):
        self.running = False


webhook_retry_service = WebhookRetryService()
