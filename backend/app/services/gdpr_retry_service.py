"""
GDPR Retry Service

Handles retry of failed GDPR compliance operations with exponential backoff.
Ensures GDPR compliance deadlines are met even when initial processing fails.

Retry schedule:
- Attempt 1: 30 seconds
- Attempt 2: 2 minutes
- Attempt 3: 10 minutes
- Attempt 4: 30 minutes
- Attempt 5: 1 hour

After max retries (5), operations are marked as "permanently_failed"
and require manual intervention.
"""
import logging
import asyncio
import os
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.services.database_service import DatabaseService

logger = logging.getLogger(__name__)


class GDPRRetryService:
    MAX_RETRIES = 5
    RETRY_DELAYS = [30, 120, 600, 1800, 3600]

    def __init__(self):
        self.enabled = os.getenv('GDPR_RETRY_ENABLED', 'true').lower() == 'true'
        self.interval_seconds = int(os.getenv('GDPR_RETRY_INTERVAL', '60'))
        self.running = False

    async def run_continuous(self, shutdown_event: asyncio.Event):
        if not self.enabled:
            logger.info("GDPR retry service is disabled")
            return

        logger.info(f"GDPR retry service started (interval: {self.interval_seconds}s)")
        self.running = True

        while not shutdown_event.is_set():
            try:
                await self._process_pending_operations()
            except Exception as e:
                logger.error(f"Error in GDPR retry service: {e}", exc_info=True)

            try:
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.interval_seconds
                )
            except asyncio.TimeoutError:
                continue

        self.running = False
        logger.info("GDPR retry service stopped")

    async def _process_pending_operations(self):
        with Session(engine) as session:
            try:
                now = datetime.now(timezone.utc)
                result = session.execute(
                    text("""
                        SELECT id, shop_domain, action_type, customer_id, customer_email,
                               webhook_id, payload, attempts, max_attempts
                        FROM pending_gdpr_operations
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

                logger.info(f"Processing {len(rows)} pending GDPR operations")

                for row in rows:
                    op_id, shop_domain, action_type, customer_id, customer_email, \
                        webhook_id, payload, attempts, max_attempts = row

                    try:
                        await self._retry_operation(
                            action_type, shop_domain, customer_id, customer_email
                        )

                        session.execute(
                            text("""
                                UPDATE pending_gdpr_operations
                                SET status = 'completed', updated_at = :now
                                WHERE id = :id
                            """),
                            {"id": str(op_id), "now": now}
                        )
                        session.commit()

                        logger.info(
                            f"GDPR operation {op_id} completed successfully "
                            f"(action={action_type}, shop={shop_domain})"
                        )

                    except Exception as e:
                        new_attempts = attempts + 1
                        if new_attempts >= max_attempts:
                            session.execute(
                                text("""
                                    UPDATE pending_gdpr_operations
                                    SET status = 'permanently_failed',
                                        attempts = :attempts,
                                        last_error = :error,
                                        customer_email = CASE
                                            WHEN customer_email IS NOT NULL AND customer_email != ''
                                            THEN 'redacted@deleted.local'
                                            ELSE customer_email
                                        END,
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
                                f"GDPR operation {op_id} permanently failed after "
                                f"{max_attempts} attempts: {e}"
                            )
                        else:
                            delay = self.RETRY_DELAYS[min(new_attempts - 1, len(self.RETRY_DELAYS) - 1)]
                            retry_after = now + timedelta(seconds=delay)
                            session.execute(
                                text("""
                                    UPDATE pending_gdpr_operations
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
                                f"GDPR operation {op_id} failed (attempt {new_attempts}/{max_attempts}), "
                                f"retry after {delay}s: {e}"
                            )

            except Exception as e:
                session.rollback()
                logger.error(f"Error processing pending GDPR operations: {e}", exc_info=True)

    async def _retry_operation(self, action_type: str, shop_domain: str,
                               customer_id: Optional[str], customer_email: Optional[str]):
        if action_type == 'data_request':
            await DatabaseService.get_customer_data_for_export(
                shop_domain, customer_id, customer_email
            )
        elif action_type == 'customer_redact':
            await DatabaseService.redact_customer_data(
                shop_domain, customer_id, customer_email
            )
        elif action_type == 'shop_redact':
            await DatabaseService.delete_store_data(shop_domain)
        else:
            raise ValueError(f"Unknown GDPR action type: {action_type}")

    def stop(self):
        self.running = False


gdpr_retry_service = GDPRRetryService()
