import httpx
import logging
import asyncio
from uuid import UUID
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.db import engine
from app.core.config import settings
from app.models.store_sqlalchemy import Store
from app.core.exceptions import TokenExpiredError

logger = logging.getLogger(__name__)


class ShopifyTokenService:

    TOKEN_EXPIRY_BUFFER_MINUTES = 5
    REFRESH_TOKEN_EXPIRY_WARNING_DAYS = 7
    _refresh_locks: Dict[str, asyncio.Lock] = {}

    @classmethod
    def _get_lock(cls, store_id: UUID) -> asyncio.Lock:
        key = str(store_id)
        if key not in cls._refresh_locks:
            cls._refresh_locks[key] = asyncio.Lock()
        return cls._refresh_locks[key]

    @staticmethod
    def _set_token_needs_reauth(store_id: UUID, value: bool = True) -> None:
        try:
            if value:
                with Session(engine) as session:
                    result = session.execute(
                        text("SELECT status, config_updated_at FROM stores WHERE id = :store_id"),
                        {"store_id": str(store_id)},
                    )
                    row = result.fetchone()
                    if row and row[0] == "uninstalled":
                        logger.info(f"Skipping token_needs_reauth=True for uninstalled store {store_id}")
                        return
                    if row and row[1]:
                        from datetime import datetime, timezone
                        seconds_since_update = (datetime.now(timezone.utc) - row[1].replace(tzinfo=timezone.utc)).total_seconds()
                        if seconds_since_update < 60:
                            logger.info(f"Skipping token_needs_reauth=True for recently updated store {store_id} (updated {seconds_since_update:.0f}s ago)")
                            return
            with Session(engine) as session:
                session.execute(
                    text("UPDATE stores SET token_needs_reauth = :value WHERE id = :store_id"),
                    {"value": value, "store_id": str(store_id)},
                )
                session.commit()
            if value:
                logger.warning(f"Set token_needs_reauth=True for store {store_id}")
            else:
                logger.info(f"Cleared token_needs_reauth for store {store_id}")
        except Exception as e:
            logger.error(f"Failed to set token_needs_reauth for store {store_id}: {e}")

    @staticmethod
    def _update_config_updated_at(store_id: UUID) -> None:
        try:
            with Session(engine) as session:
                session.execute(
                    text("UPDATE stores SET config_updated_at = NOW() WHERE id = :store_id"),
                    {"store_id": str(store_id)},
                )
                session.commit()
            logger.info(f"Updated config_updated_at for store {store_id}")
        except Exception as e:
            logger.error(f"Failed to update config_updated_at for store {store_id}: {e}")

    @staticmethod
    def _get_client_id() -> str:
        client_id = settings.SHOPIFY_API_KEY or settings.SHOPIFY_APP_CLIENT_ID
        if not client_id:
            raise ValueError("SHOPIFY_API_KEY or SHOPIFY_APP_CLIENT_ID must be configured")
        source = "SHOPIFY_API_KEY" if settings.SHOPIFY_API_KEY else "SHOPIFY_APP_CLIENT_ID"
        logger.info(f"Using client_id from {source}: {client_id[:8]}...")
        return client_id

    @staticmethod
    def _get_client_secret() -> str:
        client_secret = settings.SHOPIFY_API_SECRET or settings.SHOPIFY_APP_SECRET
        if not client_secret:
            raise ValueError("SHOPIFY_API_SECRET or SHOPIFY_APP_SECRET must be configured")
        source = "SHOPIFY_API_SECRET" if settings.SHOPIFY_API_SECRET else "SHOPIFY_APP_SECRET"
        logger.info(f"Using client_secret from {source}: {client_secret[:8]}...")
        return client_secret

    @staticmethod
    def check_credential_consistency() -> Dict[str, Any]:
        result = {
            "api_key_set": bool(settings.SHOPIFY_API_KEY),
            "api_secret_set": bool(settings.SHOPIFY_API_SECRET),
            "app_client_id_set": bool(settings.SHOPIFY_APP_CLIENT_ID),
            "app_secret_set": bool(settings.SHOPIFY_APP_SECRET),
            "keys_match": None,
            "secrets_match": None,
        }
        if settings.SHOPIFY_API_KEY and settings.SHOPIFY_APP_CLIENT_ID:
            result["keys_match"] = settings.SHOPIFY_API_KEY == settings.SHOPIFY_APP_CLIENT_ID
        if settings.SHOPIFY_API_SECRET and settings.SHOPIFY_APP_SECRET:
            result["secrets_match"] = settings.SHOPIFY_API_SECRET == settings.SHOPIFY_APP_SECRET
        if result["keys_match"] is False or result["secrets_match"] is False:
            logger.warning(
                f"Credential mismatch detected! "
                f"SHOPIFY_API_KEY == SHOPIFY_APP_CLIENT_ID: {result['keys_match']}, "
                f"SHOPIFY_API_SECRET == SHOPIFY_APP_SECRET: {result['secrets_match']}. "
                f"Token refresh will fail if credentials don't match the OAuth install."
            )
        return result

    @staticmethod
    async def get_valid_access_token(store_id: UUID) -> str:
        lock = ShopifyTokenService._get_lock(store_id)
        async with lock:
            store = ShopifyTokenService._get_store(store_id)
            if not store:
                raise ValueError(f"Store {store_id} not found")

            if store.status == "uninstalled":
                raise TokenExpiredError(
                    store_id=store_id,
                    shop_domain=store.myshopify_domain or store.domain or "unknown",
                    reason="Store is uninstalled, re-installation required",
                )

            if store.shopify_refresh_token and not ShopifyTokenService.is_token_expired(store.shopify_access_token_expires_at):
                return store.access_token

            if store.shopify_refresh_token and not ShopifyTokenService.is_refresh_token_expired(store.shopify_refresh_token_expires_at):
                await ShopifyTokenService._refresh_and_update(store)
                refreshed_store = ShopifyTokenService._get_store(store_id)
                return refreshed_store.access_token

            if store.access_token and not store.shopify_refresh_token:
                try:
                    await ShopifyTokenService._migrate_and_update(store)
                    migrated_store = ShopifyTokenService._get_store(store_id)
                    return migrated_store.access_token
                except Exception as e:
                    logger.error(f"Token migration failed for store {store_id}: {e}")
                    ShopifyTokenService._set_token_needs_reauth(store_id, True)
                    raise TokenExpiredError(
                        store_id=store_id,
                        shop_domain=store.myshopify_domain or store.domain or "unknown",
                        reason="Non-expiring token migration failed - re-authorization required",
                    )

        ShopifyTokenService._set_token_needs_reauth(store_id, True)
        raise TokenExpiredError(
            store_id=store_id,
            shop_domain=store.myshopify_domain or store.domain or "unknown",
            reason="Both access token and refresh token expired",
        )

    @staticmethod
    async def ensure_token_for_scheduling_window(store_id: UUID, window_hours: int = 2) -> str:
        store = ShopifyTokenService._get_store(store_id)
        if not store:
            raise ValueError(f"Store {store_id} not found")

        if not store.shopify_access_token_expires_at:
            return store.access_token

        expires_at = store.shopify_access_token_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        threshold = expires_at - timedelta(hours=window_hours)

        if datetime.now(timezone.utc) >= threshold:
            logger.info(f"Token for store {store_id} expires within {window_hours}h, proactively refreshing")
            return await ShopifyTokenService.get_valid_access_token(store_id)

        return store.access_token

    @staticmethod
    async def refresh_access_token(shop_domain: str, refresh_token: str) -> Dict[str, Any]:
        client_id = ShopifyTokenService._get_client_id()
        client_secret = ShopifyTokenService._get_client_secret()

        url = f"https://{shop_domain}/admin/oauth/access_token"
        payload = {
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }

        logger.info(f"Refreshing access token for {shop_domain}")
        logger.info(f"  URL: {url}")
        logger.info(f"  client_id: {client_id[:8]}...")
        logger.info(f"  client_secret: {client_secret[:8]}...")
        logger.info(f"  refresh_token: {refresh_token[:8]}...")
        logger.info(f"  grant_type: refresh_token")

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                url,
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            )

            logger.info(f"  Response status: {response.status_code}")
            logger.info(f"  Response headers: {dict(response.headers)}")

            if response.status_code >= 400:
                error_text = response.text
                logger.error(f"Token refresh failed for {shop_domain}: {response.status_code} {error_text}")
                logger.error(f"  Request payload keys: {list(payload.keys())}")
                logger.error(f"  refresh_token length: {len(refresh_token)}")
                raise ValueError(f"Token refresh failed: {response.status_code} {error_text}")

            result = response.json()

            if "errors" in result:
                logger.error(f"Token refresh GraphQL errors for {shop_domain}: {result['errors']}")
                raise ValueError(f"Token refresh error: {result['errors']}")

            logger.info(f"Token refresh successful for {shop_domain}")
            logger.info(f"  Response keys: {list(result.keys())}")
            logger.info(f"  Has access_token: {'access_token' in result}")
            logger.info(f"  Has refresh_token: {'refresh_token' in result}")
            logger.info(f"  expires_in: {result.get('expires_in')}")
            logger.info(f"  refresh_token_expires_in: {result.get('refresh_token_expires_in')}")
            return result

    @staticmethod
    async def migrate_non_expiring_token(shop_domain: str, non_expiring_token: str) -> Dict[str, Any]:
        client_id = ShopifyTokenService._get_client_id()
        client_secret = ShopifyTokenService._get_client_secret()

        url = f"https://{shop_domain}/admin/oauth/access_token"
        payload = {
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
            "subject_token": non_expiring_token,
            "subject_token_type": "urn:shopify:params:oauth:token-type:offline-access-token",
            "requested_token_type": "urn:shopify:params:oauth:token-type:offline-access-token",
            "expiring": "1",
        }

        logger.info(f"Migrating non-expiring token for {shop_domain}")

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                url,
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            )

            if response.status_code >= 400:
                error_text = response.text
                logger.error(f"Token migration failed for {shop_domain}: {response.status_code} {error_text}")
                raise ValueError(f"Token migration failed: {response.status_code} {error_text}")

            result = response.json()

            if "errors" in result:
                logger.error(f"Token migration errors for {shop_domain}: {result['errors']}")
                raise ValueError(f"Token migration error: {result['errors']}")

            logger.info(f"Token migration successful for {shop_domain}")
            return result

    @staticmethod
    async def exchange_code_for_expiring_token(shop_domain: str, code: str) -> Dict[str, Any]:
        client_id = ShopifyTokenService._get_client_id()
        client_secret = ShopifyTokenService._get_client_secret()

        url = f"https://{shop_domain}/admin/oauth/access_token"
        payload = {
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "expiring": "1",
        }

        logger.info(f"Exchanging authorization code for expiring token for {shop_domain}")

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                url,
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            )

            if response.status_code >= 400:
                error_text = response.text
                logger.error(f"Code exchange failed for {shop_domain}: {response.status_code} {error_text}")
                raise ValueError(f"Code exchange failed: {response.status_code} {error_text}")

            result = response.json()

            if "errors" in result:
                logger.error(f"Code exchange errors for {shop_domain}: {result['errors']}")
                raise ValueError(f"Code exchange error: {result['errors']}")

            logger.info(f"Code exchange successful for {shop_domain}")
            return result

    @staticmethod
    def is_token_expired(expires_at: Optional[datetime]) -> bool:
        if not expires_at:
            return True
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        buffer = timedelta(minutes=ShopifyTokenService.TOKEN_EXPIRY_BUFFER_MINUTES)
        return datetime.now(timezone.utc) >= (expires_at - buffer)

    @staticmethod
    def is_refresh_token_expired(expires_at: Optional[datetime]) -> bool:
        if not expires_at:
            return True
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) >= expires_at

    @staticmethod
    def is_refresh_token_expiring_soon(expires_at: Optional[datetime]) -> bool:
        if not expires_at:
            return False
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        warning_threshold = timedelta(days=ShopifyTokenService.REFRESH_TOKEN_EXPIRY_WARNING_DAYS)
        return datetime.now(timezone.utc) >= (expires_at - warning_threshold)

    @staticmethod
    def calculate_expiration(expires_in: int) -> datetime:
        return datetime.now(timezone.utc) + timedelta(seconds=expires_in)

    @staticmethod
    async def update_store_tokens(store_id: UUID, token_data: Dict[str, Any]) -> None:
        access_token = token_data.get("access_token")
        expires_in = token_data.get("expires_in")
        refresh_token = token_data.get("refresh_token")
        refresh_token_expires_in = token_data.get("refresh_token_expires_in")

        access_token_expires_at = ShopifyTokenService.calculate_expiration(expires_in) if expires_in else None
        refresh_token_expires_at = ShopifyTokenService.calculate_expiration(refresh_token_expires_in) if refresh_token_expires_in else None

        max_retries = 3
        for attempt in range(max_retries):
            try:
                with Session(engine) as session:
                    result = session.execute(
                        text("""
                            UPDATE stores
                            SET access_token = COALESCE(:access_token, access_token),
                                shopify_access_token_expires_at = COALESCE(:access_token_expires_at, shopify_access_token_expires_at),
                                shopify_refresh_token = COALESCE(:refresh_token, shopify_refresh_token),
                                shopify_refresh_token_expires_at = COALESCE(:refresh_token_expires_at, shopify_refresh_token_expires_at),
                                updated_at = NOW()
                            WHERE id = :store_id
                        """),
                        {
                            "store_id": str(store_id),
                            "access_token": access_token,
                            "access_token_expires_at": access_token_expires_at,
                            "refresh_token": refresh_token,
                            "refresh_token_expires_at": refresh_token_expires_at,
                        },
                    )
                    session.commit()

                    if result.rowcount == 0:
                        raise ValueError(f"Store {store_id} not found for token update")

                logger.info(f"Updated tokens for store {store_id}")
                logger.info(f"  Access token expires at: {access_token_expires_at}")
                logger.info(f"  Refresh token expires at: {refresh_token_expires_at}")
                break
            except Exception as db_err:
                if attempt < max_retries - 1:
                    logger.warning(f"DB commit failed for store {store_id} token update (attempt {attempt + 1}/{max_retries}): {db_err}")
                    await asyncio.sleep(0.5 * (attempt + 1))
                else:
                    logger.error(f"DB commit failed for store {store_id} token update after {max_retries} attempts: {db_err}")
                    raise

        try:
            from fastapi_cache import FastAPICache
            await FastAPICache.clear()
            logger.info(f"Invalidated FastAPI cache after token update for store {store_id}")
        except Exception as cache_err:
            logger.warning(f"Failed to invalidate cache after token update for store {store_id}: {cache_err}")

        if refresh_token_expires_at and ShopifyTokenService.is_refresh_token_expiring_soon(refresh_token_expires_at):
            logger.warning(
                f"Refresh token for store {store_id} expires within "
                f"{ShopifyTokenService.REFRESH_TOKEN_EXPIRY_WARNING_DAYS} days! "
                f"Expires at: {refresh_token_expires_at}"
            )

    @staticmethod
    def _get_store(store_id: UUID) -> Optional[Store]:
        with Session(engine) as session:
            return session.query(Store).filter(Store.id == store_id).first()

    @staticmethod
    def _clear_revoked_tokens(store_id: UUID) -> None:
        try:
            with Session(engine) as session:
                session.execute(
                    text("""
                        UPDATE stores
                        SET access_token = NULL,
                            shopify_refresh_token = NULL,
                            shopify_access_token_expires_at = NULL,
                            shopify_refresh_token_expires_at = NULL,
                            updated_at = NOW()
                        WHERE id = :store_id
                    """),
                    {"store_id": str(store_id)},
                )
                session.commit()
            logger.info(f"Cleared revoked tokens for store {store_id}")
        except Exception as e:
            logger.error(f"Failed to clear revoked tokens for store {store_id}: {e}")

    @staticmethod
    async def _refresh_and_update(store: Store) -> None:
        shop_domain = store.myshopify_domain or store.domain
        if not shop_domain:
            raise ValueError(f"Store {store.id} has no domain configured")

        if not store.shopify_refresh_token:
            raise ValueError(f"Store {store.id} has no refresh token")

        logger.info(f"Refreshing expired access token for store {store.id} ({shop_domain})")

        try:
            result = await ShopifyTokenService.refresh_access_token(
                shop_domain=shop_domain,
                refresh_token=store.shopify_refresh_token,
            )

            access_token = result.get("access_token")
            expires_in = result.get("expires_in")
            refresh_token = result.get("refresh_token")
            refresh_token_expires_in = result.get("refresh_token_expires_in")

            access_token_expires_at = ShopifyTokenService.calculate_expiration(expires_in) if expires_in else None
            refresh_token_expires_at = ShopifyTokenService.calculate_expiration(refresh_token_expires_in) if refresh_token_expires_in else None

            max_retries = 3
            for attempt in range(max_retries):
                try:
                    with Session(engine) as session:
                        session.execute(
                            text("""
                                UPDATE stores
                                SET access_token = COALESCE(:access_token, access_token),
                                    shopify_access_token_expires_at = COALESCE(:access_token_expires_at, shopify_access_token_expires_at),
                                    shopify_refresh_token = COALESCE(:refresh_token, shopify_refresh_token),
                                    shopify_refresh_token_expires_at = COALESCE(:refresh_token_expires_at, shopify_refresh_token_expires_at),
                                    token_needs_reauth = FALSE,
                                    config_updated_at = NOW(),
                                    updated_at = NOW()
                                WHERE id = :store_id
                            """),
                            {
                                "store_id": str(store.id),
                                "access_token": access_token,
                                "access_token_expires_at": access_token_expires_at,
                                "refresh_token": refresh_token,
                                "refresh_token_expires_at": refresh_token_expires_at,
                            },
                        )
                        session.commit()
                    break
                except Exception as db_err:
                    if attempt < max_retries - 1:
                        logger.warning(f"DB commit failed for store {store.id} token update (attempt {attempt + 1}/{max_retries}): {db_err}")
                        await asyncio.sleep(0.5 * (attempt + 1))
                    else:
                        logger.error(f"DB commit failed for store {store.id} token update after {max_retries} attempts: {db_err}")
                        raise

            logger.info(f"Updated tokens and cleared reauth flag for store {store.id}")

            try:
                from fastapi_cache import FastAPICache
                await FastAPICache.clear()
            except Exception as cache_err:
                logger.warning(f"Failed to invalidate cache after token update for store {store.id}: {cache_err}")

            if refresh_token_expires_at and ShopifyTokenService.is_refresh_token_expiring_soon(refresh_token_expires_at):
                logger.warning(
                    f"Refresh token for store {store.id} expires within "
                    f"{ShopifyTokenService.REFRESH_TOKEN_EXPIRY_WARNING_DAYS} days! "
                    f"Expires at: {refresh_token_expires_at}"
                )
        except ValueError as e:
            error_msg = str(e)
            is_revoked = "active refresh_token" in error_msg or "revoked" in error_msg.lower()
            is_invalid = "401" in error_msg or "403" in error_msg or "invalid" in error_msg.lower()

            if is_revoked:
                logger.error(f"Refresh token REVOKED for store {store.id} ({shop_domain}) - full OAuth re-authorization required")
                if store.status != "uninstalled":
                    ShopifyTokenService._set_token_needs_reauth(store.id, True)
                ShopifyTokenService._clear_revoked_tokens(store.id)
                raise TokenExpiredError(
                    store_id=store.id,
                    shop_domain=shop_domain,
                    reason=f"Refresh token revoked by Shopify (likely due to app uninstall): {error_msg}",
                )
            elif is_invalid:
                logger.error(f"Refresh token rejected for store {store.id} ({shop_domain}): {error_msg}")
                if store.status != "uninstalled":
                    ShopifyTokenService._set_token_needs_reauth(store.id, True)
                raise TokenExpiredError(
                    store_id=store.id,
                    shop_domain=shop_domain,
                    reason=f"Refresh token rejected by Shopify: {error_msg}",
                )
            raise

    @staticmethod
    async def _migrate_and_update(store: Store) -> None:
        shop_domain = store.myshopify_domain or store.domain
        if not shop_domain:
            raise ValueError(f"Store {store.id} has no domain configured")

        if not store.access_token:
            raise ValueError(f"Store {store.id} has no access token to migrate")

        logger.info(f"Migrating non-expiring token for store {store.id} ({shop_domain})")

        result = await ShopifyTokenService.migrate_non_expiring_token(
            shop_domain=shop_domain,
            non_expiring_token=store.access_token,
        )

        access_token = result.get("access_token")
        expires_in = result.get("expires_in")
        refresh_token = result.get("refresh_token")
        refresh_token_expires_in = result.get("refresh_token_expires_in")

        access_token_expires_at = ShopifyTokenService.calculate_expiration(expires_in) if expires_in else None
        refresh_token_expires_at = ShopifyTokenService.calculate_expiration(refresh_token_expires_in) if refresh_token_expires_in else None

        max_retries = 3
        for attempt in range(max_retries):
            try:
                with Session(engine) as session:
                    session.execute(
                        text("""
                            UPDATE stores
                            SET access_token = COALESCE(:access_token, access_token),
                                shopify_access_token_expires_at = COALESCE(:access_token_expires_at, shopify_access_token_expires_at),
                                shopify_refresh_token = COALESCE(:refresh_token, shopify_refresh_token),
                                shopify_refresh_token_expires_at = COALESCE(:refresh_token_expires_at, shopify_refresh_token_expires_at),
                                token_needs_reauth = FALSE,
                                config_updated_at = NOW(),
                                updated_at = NOW()
                            WHERE id = :store_id
                        """),
                        {
                            "store_id": str(store.id),
                            "access_token": access_token,
                            "access_token_expires_at": access_token_expires_at,
                            "refresh_token": refresh_token,
                            "refresh_token_expires_at": refresh_token_expires_at,
                        },
                    )
                    session.commit()
                break
            except Exception as db_err:
                if attempt < max_retries - 1:
                    logger.warning(f"DB commit failed for store {store.id} migration update (attempt {attempt + 1}/{max_retries}): {db_err}")
                    await asyncio.sleep(0.5 * (attempt + 1))
                else:
                    logger.error(f"DB commit failed for store {store.id} migration update after {max_retries} attempts: {db_err}")
                    raise

        logger.info(f"Migrated tokens and cleared reauth flag for store {store.id}")

        try:
            from fastapi_cache import FastAPICache
            await FastAPICache.clear()
        except Exception as cache_err:
            logger.warning(f"Failed to invalidate cache after migration for store {store.id}: {cache_err}")
