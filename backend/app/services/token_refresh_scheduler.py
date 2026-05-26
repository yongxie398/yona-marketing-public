import logging
import asyncio
from datetime import datetime, timezone, timedelta
from typing import List

from app.services.shopify_token_service import ShopifyTokenService
from app.models.store_sqlalchemy import Store
from app.db import engine
from sqlalchemy.orm import Session as DBSession

logger = logging.getLogger(__name__)

REFRESH_INTERVAL_SECONDS = 3600
ACCESS_TOKEN_REFRESH_AHEAD_MINUTES = 120


class TokenRefreshScheduler:
    def __init__(self):
        self._running = False
        self._task = None
        self.interval_seconds = REFRESH_INTERVAL_SECONDS

    async def start(self):
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("Token refresh scheduler started")

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Token refresh scheduler stopped")

    async def run_continuous(self, shutdown_event: asyncio.Event):
        logger.info("Token refresh scheduler continuous mode started")

        while not shutdown_event.is_set():
            try:
                await self._refresh_expiring_tokens()
            except Exception as e:
                logger.error(f"Error in token refresh loop: {e}", exc_info=True)

            try:
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.interval_seconds
                )
                break
            except asyncio.TimeoutError:
                continue

        logger.info("Token refresh scheduler continuous mode stopped")

    async def _run_loop(self):
        while self._running:
            try:
                await self._refresh_expiring_tokens()
            except Exception as e:
                logger.error(f"Token refresh scheduler error: {e}")
            await asyncio.sleep(REFRESH_INTERVAL_SECONDS)

    async def _refresh_expiring_tokens(self):
        stores = self._get_active_stores()
        refreshed = 0
        failed = 0
        warned = 0

        for store in stores:
            try:
                needs_refresh = False

                if store.shopify_access_token_expires_at:
                    ahead_threshold = store.shopify_access_token_expires_at - timedelta(
                        minutes=ACCESS_TOKEN_REFRESH_AHEAD_MINUTES - ShopifyTokenService.TOKEN_EXPIRY_BUFFER_MINUTES
                    )
                    if ShopifyTokenService.is_token_expired(ahead_threshold):
                        needs_refresh = True

                if store.shopify_refresh_token_expires_at:
                    if ShopifyTokenService.is_refresh_token_expiring_soon(store.shopify_refresh_token_expires_at):
                        logger.warning(
                            f"Refresh token for store {store.id} expires within "
                            f"{ShopifyTokenService.REFRESH_TOKEN_EXPIRY_WARNING_DAYS} days "
                            f"at {store.shopify_refresh_token_expires_at}"
                        )
                        warned += 1

                if needs_refresh:
                    try:
                        await ShopifyTokenService.get_valid_access_token(store.id)
                        refreshed += 1
                        logger.info(f"Proactively refreshed token for store {store.id}")
                    except Exception as e:
                        logger.warning(f"Failed to proactively refresh token for store {store.id}: {e}, retrying in 5s...")
                        await asyncio.sleep(5)
                        try:
                            await ShopifyTokenService.get_valid_access_token(store.id)
                            refreshed += 1
                            logger.info(f"Retry succeeded for proactive token refresh for store {store.id}")
                        except Exception as retry_e:
                            failed += 1
                            logger.error(f"Retry also failed for proactive token refresh for store {store.id}: {retry_e}")
                            ShopifyTokenService._set_token_needs_reauth(store.id, True)

            except Exception as e:
                logger.error(f"Error processing store {store.id} in token refresh scheduler: {e}")

        logger.info(
            f"Token refresh scheduler completed: "
            f"{len(stores)} stores checked, {refreshed} refreshed, "
            f"{failed} failed, {warned} refresh tokens expiring soon"
        )

    @staticmethod
    def _get_active_stores() -> List[Store]:
        with DBSession(engine) as session:
            return (
                session.query(Store)
                .filter(Store.status == "active")
                .filter(Store.shopify_refresh_token.isnot(None))
                .all()
            )


token_refresh_scheduler = TokenRefreshScheduler()
