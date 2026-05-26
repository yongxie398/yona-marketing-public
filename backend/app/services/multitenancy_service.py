# Multi-tenancy Service
# Handles tenant and store operations for the PRD schema

import asyncio
import json
import logging
from typing import Optional
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.multitenancy import Tenant, TenantCreate, Store, StoreCreate
from app.db import engine

# Configure logging at module level
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Add a console handler if not already present
if not logger.handlers:
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

class TenantService:
    @staticmethod
    async def create_tenant(tenant_data: TenantCreate) -> Tenant:
        """Create a new tenant"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    INSERT INTO tenants (name, plan, status, created_at)
                    VALUES (:name, :plan, :status, NOW())
                    RETURNING id, name, plan, status, created_at
                """),
                {
                    "name": tenant_data.name,
                    "plan": tenant_data.plan,
                    "status": tenant_data.status
                }
            )
            # Fetch results BEFORE committing (cursor will be closed after commit)
            row = result.fetchone()
            session.commit()
            return Tenant(
                id=row[0],
                name=row[1],
                plan=row[2],
                status=row[3],
                created_at=row[4]
            )

    @staticmethod
    async def get_tenant(tenant_id: UUID) -> Optional[Tenant]:
        """Get tenant by ID"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, name, plan, status, created_at
                    FROM tenants
                    WHERE id = :tenant_id
                """),
                {"tenant_id": str(tenant_id)}
            )
            row = result.fetchone()
            if row:
                return Tenant(
                    id=row[0],
                    name=row[1],
                    plan=row[2],
                    status=row[3],
                    created_at=row[4]
                )
            return None

class StoreService:
    @staticmethod
    async def get_store_by_platform(platform: str, platform_store_id: str) -> Optional[Store]:
        """Get store by platform and platform-specific store ID"""
        import json
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at
                FROM stores
                WHERE platform = :platform 
                AND platform_store_id = :platform_store_id
                """),
                {
                    "platform": platform,
                    "platform_store_id": platform_store_id
                }
            )
            row = result.fetchone()
            if row:
                return Store(
                    id=row[0],
                    tenant_id=row[1],
                    platform=row[2],
                    platform_store_id=row[3],
                    domain=row[4],
                    currency=row[5],
                    brand_tone=row[6],
                    status=row[7],
                    installed_at=row[8],
                    created_at=row[9],
                    name=row[10],
                    access_token=row[11],
                    hmac_secret=row[12],
                    frequency_caps=json.loads(row[13]) if row[13] and isinstance(row[13], str) else row[13] if row[13] else {},
                    paused=row[14],
                    config_updated_at=row[15]
                )
            return None

    @staticmethod
    async def reactivate_store_full(store_id: UUID, store_data=None) -> Store:
        """Reactivate an uninstalled store with full state reset.

        Sets status to active, keeps paused=TRUE until subscription is activated
        during onboarding, resets onboarding/token flags, updates credentials
        if store_data is provided, and resets billing quota.
        """
        import json
        with Session(engine) as session:
            if store_data:
                result = session.execute(
                    text("""
                        UPDATE stores
                        SET status = 'active',
                            paused = TRUE,
                            uninstalled_at = NULL,
                            installed_at = NOW(),
                            onboarding_complete = FALSE,
                            onboarding_step = NULL,
                            checkout_settings_verified_at = NULL,
                            token_needs_reauth = FALSE,
                            first_sale_recovered = FALSE,
                            first_sale_celebration_shown = FALSE,
                            first_sale_recovered_at = NULL,
                            first_sale_amount = NULL,
                            first_sale_customer_name = NULL,
                            first_sale_recovery_time = NULL,
                            first_sale_campaign = NULL,
                            first_sale_celebration_shown_at = NULL,
                            access_token = :access_token,
                            shopify_access_token_expires_at = COALESCE(:shopify_access_token_expires_at, shopify_access_token_expires_at),
                            shopify_refresh_token = COALESCE(:shopify_refresh_token, shopify_refresh_token),
                            shopify_refresh_token_expires_at = COALESCE(:shopify_refresh_token_expires_at, shopify_refresh_token_expires_at),
                            hmac_secret = :hmac_secret,
                            config_updated_at = NOW(),
                            email = COALESCE(:email, email),
                            customer_email = COALESCE(:customer_email, customer_email),
                            timezone = COALESCE(:timezone, timezone),
                            myshopify_domain = COALESCE(:myshopify_domain, myshopify_domain),
                            shop_owner = COALESCE(:shop_owner, shop_owner),
                            money_format = COALESCE(:money_format, money_format),
                            plan_display_name = COALESCE(:plan_display_name, plan_display_name),
                            platform_store_id = COALESCE(:platform_store_id, platform_store_id),
                            name = COALESCE(:name, name),
                            currency = COALESCE(:currency, currency)
                        WHERE id = :store_id
                        RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at, onboarding_complete, onboarding_step, email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name
                    """),
                    {
                        "store_id": str(store_id),
                        "access_token": store_data.access_token,
                        "shopify_access_token_expires_at": getattr(store_data, 'shopify_access_token_expires_at', None),
                        "shopify_refresh_token": getattr(store_data, 'shopify_refresh_token', None),
                        "shopify_refresh_token_expires_at": getattr(store_data, 'shopify_refresh_token_expires_at', None),
                        "hmac_secret": store_data.hmac_secret,
                        "email": store_data.email,
                        "customer_email": store_data.customer_email,
                        "timezone": store_data.timezone,
                        "myshopify_domain": store_data.myshopify_domain,
                        "shop_owner": store_data.shop_owner,
                        "money_format": store_data.money_format,
                        "plan_display_name": store_data.plan_display_name,
                        "platform_store_id": store_data.platform_store_id,
                        "name": store_data.name,
                        "currency": store_data.currency
                    }
                )
            else:
                result = session.execute(
                    text("""
                        UPDATE stores
                        SET status = 'active',
                            paused = TRUE,
                            uninstalled_at = NULL,
                            installed_at = NOW(),
                            onboarding_complete = FALSE,
                            onboarding_step = NULL,
                            checkout_settings_verified_at = NULL,
                            token_needs_reauth = FALSE,
                            first_sale_recovered = FALSE,
                            first_sale_celebration_shown = FALSE,
                            first_sale_recovered_at = NULL,
                            first_sale_amount = NULL,
                            first_sale_customer_name = NULL,
                            first_sale_recovery_time = NULL,
                            first_sale_campaign = NULL,
                            first_sale_celebration_shown_at = NULL,
                            config_updated_at = NOW()
                        WHERE id = :store_id
                        RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at, onboarding_complete, onboarding_step, email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name
                    """),
                    {"store_id": str(store_id)}
                )
            row = result.fetchone()
            if not row:
                raise ValueError(f"Store with ID {store_id} does not exist")

            if row[1]:
                session.execute(
                    text("UPDATE tenants SET status = 'active' WHERE id = :tenant_id AND status = 'suspended'"),
                    {"tenant_id": str(row[1])}
                )
                logger.info(f"Tenant {row[1]} status restored to active on reactivation for store {store_id}")

            session.commit()

            try:
                from app.models.store_billing_quota import StoreBillingQuota
                from datetime import datetime, timezone
                with Session(engine) as quota_session:
                    quota = quota_session.query(StoreBillingQuota).filter(
                        StoreBillingQuota.store_id == store_id
                    ).first()
                    if quota:
                        quota_session.delete(quota)
                        quota_session.commit()
            except Exception as e:
                logger.warning(f"Failed to delete billing quota for store {store_id} on reactivation: {e}")

            try:
                from app.services.cost_control_service import invalidate_feature_cache
                invalidate_feature_cache(store_id)
            except Exception as e:
                logger.warning(f"Failed to invalidate feature cache for store {store_id} on reactivation: {e}")

            return Store(
                id=row[0],
                tenant_id=row[1],
                platform=row[2],
                platform_store_id=row[3],
                domain=row[4],
                currency=row[5],
                brand_tone=row[6],
                status=row[7],
                installed_at=row[8],
                created_at=row[9],
                name=row[10],
                access_token=row[11],
                hmac_secret=row[12],
                frequency_caps=json.loads(row[13]) if row[13] and isinstance(row[13], str) else row[13] if row[13] else {},
                paused=row[14],
                config_updated_at=row[15],
                onboarding_complete=row[16],
                onboarding_step=row[17],
                email=row[18] if len(row) > 18 else None,
                customer_email=row[19] if len(row) > 19 else None,
                timezone=row[20] if len(row) > 20 else None,
                myshopify_domain=row[21] if len(row) > 21 else None,
                shop_owner=row[22] if len(row) > 22 else None,
                money_format=row[23] if len(row) > 23 else None,
                plan_display_name=row[24] if len(row) > 24 else None
            )

    @staticmethod
    async def create_store(store_data: StoreCreate) -> Store:
        """Create a new store or update existing if domain matches"""
        import json
        with Session(engine) as session:
            # Check if tenant exists
            tenant_result = session.execute(
                text("SELECT id FROM tenants WHERE id = :tenant_id"),
                {"tenant_id": str(store_data.tenant_id)}
            )
            if not tenant_result.fetchone():
                raise ValueError(f"Tenant with ID {store_data.tenant_id} does not exist")
            
            # Check if a store already exists with the same domain
            existing_result = session.execute(
                text("SELECT id, name, access_token, hmac_secret FROM stores WHERE domain = :domain LIMIT 1"),
                {"domain": store_data.domain}
            )
            existing_store = existing_result.fetchone()
            
            if existing_store:
                # Update existing store with multitenancy fields
                result = session.execute(
                    text("""
                        UPDATE stores SET 
                            tenant_id = :tenant_id,
                            platform = :platform,
                            platform_store_id = :platform_store_id,
                            currency = :currency,
                            brand_tone = :brand_tone,
                            status = :status,
                            frequency_caps = :frequency_caps,
                            paused = :paused,
                            name = :name,
                            access_token = :access_token,
                            hmac_secret = :hmac_secret,
                            config_updated_at = NOW()
                        WHERE id = :store_id
                        RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at
                    """),
                    {
                        "store_id": existing_store[0],  # Use existing store ID
                        "tenant_id": str(store_data.tenant_id),
                        "platform": store_data.platform,
                        "platform_store_id": store_data.platform_store_id,
                        "domain": store_data.domain,
                        "currency": store_data.currency,
                        "brand_tone": store_data.brand_tone,
                        "status": store_data.status,
                        "frequency_caps": json.dumps(store_data.frequency_caps) if store_data.frequency_caps else json.dumps({"daily": settings.DEFAULT_FREQUENCY_CAPS_DAILY, "weekly": settings.DEFAULT_FREQUENCY_CAPS_WEEKLY}),
                        "paused": store_data.paused,
                        "name": store_data.name,
                        "access_token": store_data.access_token,
                        "hmac_secret": store_data.hmac_secret
                    }
                )
            else:
                # Create new store record
                result = session.execute(
                    text("""
                        INSERT INTO stores (tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at, name, access_token, hmac_secret, config_updated_at)
                        VALUES (:tenant_id, :platform, :platform_store_id, :domain, :currency, :brand_tone, :status, :frequency_caps, :paused, NOW(), NOW(), :name, :access_token, :hmac_secret, :config_updated_at)
                        RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at
                    """),
                    {
                        "tenant_id": str(store_data.tenant_id),
                        "platform": store_data.platform,
                        "platform_store_id": store_data.platform_store_id,
                        "domain": store_data.domain,
                        "currency": store_data.currency,
                        "brand_tone": store_data.brand_tone,
                        "status": store_data.status,
                        "frequency_caps": json.dumps(store_data.frequency_caps) if store_data.frequency_caps else json.dumps({"daily": settings.DEFAULT_FREQUENCY_CAPS_DAILY, "weekly": settings.DEFAULT_FREQUENCY_CAPS_WEEKLY}),
                        "paused": store_data.paused,
                        "name": store_data.name,
                        "access_token": store_data.access_token,
                        "hmac_secret": store_data.hmac_secret,
                        "config_updated_at": store_data.config_updated_at
                    }
                )
            
            # Fetch results BEFORE committing (cursor will be closed after commit)
            row = result.fetchone()
            session.commit()
            return Store(
                id=row[0],
                tenant_id=row[1],
                platform=row[2],
                platform_store_id=row[3],
                domain=row[4],
                currency=row[5],
                brand_tone=row[6],
                status=row[7],
                installed_at=row[8],
                created_at=row[9],
                name=row[10],
                access_token=row[11],
                hmac_secret=row[12],
                frequency_caps=json.loads(row[13]) if row[13] and isinstance(row[13], str) else row[13] if row[13] else {},
                paused=row[14],
                config_updated_at=row[15]
            )

    @staticmethod
    async def get_store(store_id: UUID) -> Optional[Store]:
        """Get store by ID"""
        import json
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at,
                           onboarding_complete, onboarding_step,
                           first_sale_recovered, first_sale_celebration_shown, first_sale_amount, first_sale_customer_name, first_sale_recovery_time, first_sale_campaign, first_sale_recovered_at, first_sale_celebration_shown_at
                FROM stores
                WHERE id = :store_id
                """),
                {"store_id": str(store_id)}
            )
            row = result.fetchone()
            if row:
                return Store(
                    id=row[0],
                    tenant_id=row[1],
                    platform=row[2],
                    platform_store_id=row[3],
                    domain=row[4],
                    currency=row[5],
                    brand_tone=row[6],
                    status=row[7],
                    installed_at=row[8],
                    created_at=row[9],
                    name=row[10],
                    access_token=row[11],
                    hmac_secret=row[12],
                    frequency_caps=json.loads(row[13]) if row[13] and isinstance(row[13], str) else row[13] if row[13] else {},
                    paused=row[14],
                    config_updated_at=row[15],
                    onboarding_complete=row[16],
                    onboarding_step=row[17],
                    first_sale_recovered=row[18],
                    first_sale_celebration_shown=row[19],
                    first_sale_amount=float(row[20]) if row[20] else 0,
                    first_sale_customer_name=row[21],
                    first_sale_recovery_time=row[22],
                    first_sale_campaign=row[23],
                    first_sale_recovered_at=row[24],
                    first_sale_celebration_shown_at=row[25]
                )
            return None
    
    @staticmethod
    async def get_store_by_domain(domain: str) -> Optional[Store]:
        """Get store by domain"""
        from app.services.database_service import DatabaseService
        return await DatabaseService.get_store_by_domain(domain)
    
    @staticmethod
    async def update_store(store_id: UUID, store_data) -> Store:
        """Update store with provided fields"""
        from app.services.database_service import DatabaseService
        updated_store = await DatabaseService.update_store(store_id, store_data)
        if not updated_store:
            raise ValueError(f"Store with ID {store_id} does not exist")
        return updated_store

    @staticmethod
    async def uninstall_store(store_id: UUID) -> Store:
        """Uninstall a store by updating status to 'uninstalled' and pausing AI Agent.

        Uses a single atomic transaction for both store and subscription updates
        to prevent inconsistent state if either operation fails.
        """
        import json
        from datetime import datetime, timezone
        from app.models.billing import Subscription
        from app.services.billing_service import BillingService

        with Session(engine) as session:
            current_store = session.execute(
                text("SELECT status FROM stores WHERE id = :store_id"),
                {"store_id": str(store_id)}
            ).fetchone()

            if not current_store:
                raise ValueError(f"Store with ID {store_id} does not exist")

            if current_store[0] == 'uninstalled':
                logger.warning(f"Store {store_id} is already uninstalled, skipping duplicate uninstall")
                existing = session.execute(
                    text("SELECT id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at, uninstalled_at FROM stores WHERE id = :store_id"),
                    {"store_id": str(store_id)}
                ).fetchone()
                return Store(
                    id=existing[0], tenant_id=existing[1], platform=existing[2],
                    platform_store_id=existing[3], domain=existing[4], currency=existing[5],
                    brand_tone=existing[6], status=existing[7], installed_at=existing[8],
                    created_at=existing[9], name=existing[10], access_token=existing[11],
                    hmac_secret=existing[12],
                    frequency_caps=json.loads(existing[13]) if existing[13] and isinstance(existing[13], str) else existing[13] if existing[13] else {},
                    paused=existing[14], config_updated_at=existing[15],
                    uninstalled_at=existing[16] if len(existing) > 16 else None
                )

            tenant_id_row = session.execute(
                text("SELECT tenant_id FROM stores WHERE id = :store_id"),
                {"store_id": str(store_id)}
            ).fetchone()

            result = session.execute(
                text("""
                    UPDATE stores
                    SET status = 'uninstalled',
                        paused = TRUE,
                        uninstalled_at = NOW(),
                        access_token = NULL,
                        shopify_access_token_expires_at = NULL,
                        shopify_refresh_token = NULL,
                        shopify_refresh_token_expires_at = NULL,
                        token_needs_reauth = TRUE,
                        onboarding_complete = FALSE,
                        onboarding_step = NULL,
                        checkout_settings_verified_at = NULL,
                        frequency_caps = :frequency_caps
                    WHERE id = :store_id
                    RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at, uninstalled_at
                """),
                {"store_id": str(store_id), "frequency_caps": json.dumps({"daily": settings.DEFAULT_FREQUENCY_CAPS_DAILY, "weekly": settings.DEFAULT_FREQUENCY_CAPS_WEEKLY})}
            )
            row = result.fetchone()
            if not row:
                raise ValueError(f"Store with ID {store_id} does not exist")

            if tenant_id_row and tenant_id_row[0]:
                session.execute(
                    text("UPDATE tenants SET status = 'suspended' WHERE id = :tenant_id AND status != 'suspended'"),
                    {"tenant_id": str(tenant_id_row[0])}
                )
                logger.info(f"Tenant {tenant_id_row[0]} status set to suspended on uninstall for store {store_id}")

            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pending", "trialing", "paused", "pending_cancellation", "pausing", "frozen"])
            ).order_by(Subscription.created_at.desc()).first()

            if subscription:
                subscription.status = "cancelled"
                subscription.shopify_status = "CANCELLED"
                subscription.cancelled_at = datetime.now(timezone.utc)
                subscription.pending_cancellation = False
                if hasattr(subscription, 'pending_cancellation_created_at'):
                    subscription.pending_cancellation_created_at = None
                logger.info(f"Subscription {subscription.id} marked as cancelled on uninstall for store {store_id}")
            else:
                logger.info(f"No active subscription found to cancel on uninstall for store {store_id}")

            session.execute(
                text("UPDATE store_billing_summaries SET status = 'closed' WHERE store_id = :store_id AND status = 'open'"),
                {"store_id": str(store_id)}
            )

            session.execute(
                text("UPDATE experiments SET status = 'paused' WHERE store_id = :store_id AND status = 'running'"),
                {"store_id": str(store_id)}
            )

            session.commit()
            logger.info(f"Store {store_id} uninstalled successfully - AI Agent paused")

            try:
                from app.models.store_billing_quota import StoreBillingQuota
                with Session(engine) as quota_session:
                    quota = quota_session.query(StoreBillingQuota).filter(
                        StoreBillingQuota.store_id == store_id
                    ).first()
                    if quota:
                        quota_session.delete(quota)
                        quota_session.commit()
            except Exception as e:
                logger.warning(f"Failed to delete billing quota for store {store_id} on uninstall: {e}")

            try:
                BillingService.invalidate_store_cache(store_id)
            except Exception as cache_err:
                logger.warning(f"Failed to invalidate billing cache for store {store_id}: {cache_err}")

            try:
                from app.services.shopify_billing_service import ShopifyBillingService
                shopify_sub_id = subscription.shopify_subscription_id if subscription else None
                if shopify_sub_id:
                    asyncio.create_task(
                        StoreService._verify_shopify_subscription_cancelled(store_id, shopify_sub_id)
                    )
            except Exception as verify_err:
                logger.debug(f"Could not schedule Shopify verification for store {store_id}: {verify_err}")

            return Store(
                id=row[0],
                tenant_id=row[1],
                platform=row[2],
                platform_store_id=row[3],
                domain=row[4],
                currency=row[5],
                brand_tone=row[6],
                status=row[7],
                installed_at=row[8],
                created_at=row[9],
                name=row[10],
                access_token=row[11],
                hmac_secret=row[12],
                frequency_caps=json.loads(row[13]) if row[13] and isinstance(row[13], str) else row[13] if row[13] else {},
                paused=row[14],
                config_updated_at=row[15],
                uninstalled_at=row[16] if len(row) > 16 else None
            )

    @staticmethod
    async def _verify_shopify_subscription_cancelled(store_id: UUID, shopify_subscription_id: str):
        try:
            from app.services.shopify_token_service import ShopifyTokenService
            from app.services.shopify_client import ShopifyClient

            try:
                valid_token = await ShopifyTokenService.get_valid_access_token(store_id)
            except Exception:
                logger.debug(f"[UNINSTALL VERIFY] No valid token for store {store_id}, skipping Shopify verification (expected for uninstalled stores)")
                return

            if not valid_token:
                logger.debug(f"[UNINSTALL VERIFY] No access token for store {store_id}, skipping Shopify verification")
                return

            with Session(engine) as session:
                from app.models.store_sqlalchemy import Store
                store = session.query(Store).filter(Store.id == store_id).first()
                if not store:
                    return

            client = ShopifyClient(store.myshopify_domain or store.domain, store_id=store_id)
            gid = f"gid://shopify/AppSubscription/{shopify_subscription_id}"
            query = """
            query GetSubscription($id: ID!) {
                node(id: $id) {
                    ... on AppSubscription {
                        id
                        status
                    }
                }
            }
            """
            response = await client.graphql(query, {"id": gid})

            node = response.get("data", {}).get("node", {})
            shopify_status = node.get("status", "UNKNOWN") if node else "NOT_FOUND"

            if shopify_status == "CANCELLED":
                logger.info(f"[UNINSTALL VERIFY] Shopify confirms subscription {shopify_subscription_id} is CANCELLED for store {store_id}")
            else:
                logger.warning(f"[UNINSTALL VERIFY] Shopify subscription {shopify_subscription_id} status is {shopify_status} for store {store_id}, expected CANCELLED")
        except Exception as e:
            logger.debug(f"[UNINSTALL VERIFY] Could not verify Shopify subscription for store {store_id}: {e}")

    @staticmethod
    async def update_store_credentials(store_id: UUID, access_token: str, hmac_secret: str) -> Store:
        """Update store credentials (access_token and hmac_secret)"""
        import json
        with Session(engine) as session:
            result = session.execute(
                text("""
                    UPDATE stores
                    SET access_token = :access_token,
                        hmac_secret = :hmac_secret,
                        config_updated_at = NOW()
                    WHERE id = :store_id
                    RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at, onboarding_complete, onboarding_step
                """),
                {
                    "store_id": str(store_id),
                    "access_token": access_token,
                    "hmac_secret": hmac_secret
                }
            )
            # Fetch results BEFORE committing (cursor will be closed after commit)
            row = result.fetchone()
            if not row:
                raise ValueError(f"Store with ID {store_id} does not exist")

            if row[1] and row[7] == 'active':
                session.execute(
                    text("UPDATE tenants SET status = 'active' WHERE id = :tenant_id AND status = 'suspended'"),
                    {"tenant_id": str(row[1])}
                )

            session.commit()
            return Store(
                id=row[0],
                tenant_id=row[1],
                platform=row[2],
                platform_store_id=row[3],
                domain=row[4],
                currency=row[5],
                brand_tone=row[6],
                status=row[7],
                installed_at=row[8],
                created_at=row[9],
                name=row[10],
                access_token=row[11],
                hmac_secret=row[12],
                frequency_caps=json.loads(row[13]) if row[13] and isinstance(row[13], str) else row[13] if row[13] else {},
                paused=row[14],
                config_updated_at=row[15],
                onboarding_complete=row[16],
                onboarding_step=row[17]
            )

    @staticmethod
    async def reactivate_and_update_credentials(store_id: UUID, access_token: str, hmac_secret: str) -> Store:
        """Reactivate store and update credentials in a single operation"""
        import json
        with Session(engine) as session:
            result = session.execute(
                text("""
                    UPDATE stores
                    SET status = 'active',
                        access_token = :access_token,
                        hmac_secret = :hmac_secret,
                        config_updated_at = NOW()
                    WHERE id = :store_id
                    RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at, onboarding_complete, onboarding_step
                """),
                {
                    "store_id": str(store_id),
                    "access_token": access_token,
                    "hmac_secret": hmac_secret
                }
            )
            # Fetch results BEFORE committing (cursor will be closed after commit)
            row = result.fetchone()
            if not row:
                raise ValueError(f"Store with ID {store_id} does not exist")

            if row[1] and row[7] == 'active':
                session.execute(
                    text("UPDATE tenants SET status = 'active' WHERE id = :tenant_id AND status = 'suspended'"),
                    {"tenant_id": str(row[1])}
                )

            session.commit()

            return Store(
                id=row[0],
                tenant_id=row[1],
                platform=row[2],
                platform_store_id=row[3],
                domain=row[4],
                currency=row[5],
                brand_tone=row[6],
                status=row[7],
                installed_at=row[8],
                created_at=row[9],
                name=row[10],
                access_token=row[11],
                hmac_secret=row[12],
                frequency_caps=json.loads(row[13]) if row[13] and isinstance(row[13], str) else row[13] if row[13] else {},
                paused=row[14],
                config_updated_at=row[15],
                onboarding_complete=row[16],
                onboarding_step=row[17]
            )

    @staticmethod
    async def update_store_with_metadata(store_id: UUID, store_data) -> Store:
        """Update store credentials and metadata (for reinstallation)

        If the store has uninstalled_at set (race condition where webhook
        hasn't been processed yet), also resets onboarding state and
        clears uninstalled_at to properly handle the reinstall.
        """
        import json
        with Session(engine) as session:
            result = session.execute(
                text("""
                    UPDATE stores
                    SET access_token = :access_token,
                        shopify_access_token_expires_at = COALESCE(:shopify_access_token_expires_at, shopify_access_token_expires_at),
                        shopify_refresh_token = COALESCE(:shopify_refresh_token, shopify_refresh_token),
                        shopify_refresh_token_expires_at = COALESCE(:shopify_refresh_token_expires_at, shopify_refresh_token_expires_at),
                        token_needs_reauth = FALSE,
                        hmac_secret = :hmac_secret,
                        config_updated_at = NOW(),
                        email = COALESCE(:email, email),
                        customer_email = COALESCE(:customer_email, customer_email),
                        timezone = COALESCE(:timezone, timezone),
                        myshopify_domain = COALESCE(:myshopify_domain, myshopify_domain),
                        shop_owner = COALESCE(:shop_owner, shop_owner),
                        money_format = COALESCE(:money_format, money_format),
                        plan_display_name = COALESCE(:plan_display_name, plan_display_name),
                        platform_store_id = COALESCE(:platform_store_id, platform_store_id),
                        name = COALESCE(:name, name),
                        currency = COALESCE(:currency, currency),
                        onboarding_complete = CASE WHEN uninstalled_at IS NOT NULL THEN FALSE WHEN onboarding_complete IS NULL THEN FALSE ELSE onboarding_complete END,
                        onboarding_step = CASE WHEN uninstalled_at IS NOT NULL OR onboarding_complete IS NOT TRUE THEN NULL ELSE onboarding_step END,
                        uninstalled_at = CASE WHEN uninstalled_at IS NOT NULL THEN NULL ELSE uninstalled_at END,
                        paused = CASE WHEN uninstalled_at IS NOT NULL THEN TRUE ELSE paused END,
                        status = CASE WHEN uninstalled_at IS NOT NULL THEN 'active' ELSE status END,
                        installed_at = CASE WHEN uninstalled_at IS NOT NULL THEN NOW() ELSE installed_at END
                    WHERE id = :store_id
                    RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, installed_at, created_at, name, access_token, hmac_secret, frequency_caps, paused, config_updated_at, onboarding_complete, onboarding_step, email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name, uninstalled_at
                """),
                {
                    "store_id": str(store_id),
                    "access_token": store_data.access_token,
                    "shopify_access_token_expires_at": getattr(store_data, 'shopify_access_token_expires_at', None),
                    "shopify_refresh_token": getattr(store_data, 'shopify_refresh_token', None),
                    "shopify_refresh_token_expires_at": getattr(store_data, 'shopify_refresh_token_expires_at', None),
                    "hmac_secret": store_data.hmac_secret,
                    "email": store_data.email,
                    "customer_email": store_data.customer_email,
                    "timezone": store_data.timezone,
                    "myshopify_domain": store_data.myshopify_domain,
                    "shop_owner": store_data.shop_owner,
                    "money_format": store_data.money_format,
                    "plan_display_name": store_data.plan_display_name,
                    "platform_store_id": store_data.platform_store_id,
                    "name": store_data.name,
                    "currency": store_data.currency
                }
            )
            # Fetch results BEFORE committing (cursor will be closed after commit)
            row = result.fetchone()
            if not row:
                raise ValueError(f"Store with ID {store_id} does not exist")

            if row[1] and row[7] == 'active':
                session.execute(
                    text("UPDATE tenants SET status = 'active' WHERE id = :tenant_id AND status = 'suspended'"),
                    {"tenant_id": str(row[1])}
                )

            session.commit()
            
            return Store(
                id=row[0],
                tenant_id=row[1],
                platform=row[2],
                platform_store_id=row[3],
                domain=row[4],
                currency=row[5],
                brand_tone=row[6],
                status=row[7],
                installed_at=row[8],
                created_at=row[9],
                name=row[10],
                access_token=row[11],
                hmac_secret=row[12],
                frequency_caps=json.loads(row[13]) if row[13] and isinstance(row[13], str) else row[13] if row[13] else {},
                paused=row[14],
                config_updated_at=row[15],
                onboarding_complete=row[16],
                onboarding_step=row[17],
                email=row[18],
                customer_email=row[19],
                timezone=row[20],
                myshopify_domain=row[21],
                shop_owner=row[22],
                money_format=row[23],
                plan_display_name=row[24],
                uninstalled_at=row[25] if len(row) > 25 else None
            )

    @staticmethod
    async def get_checkout_readiness(store_id: UUID) -> dict:
        """Check for email availability and marketing consent capabilities.
        
        Relies on checkout_settings_verified_at which is set during onboarding
        when the merchant confirms both email collection and marketing consent
        settings are configured correctly in Shopify.
        """
        logger.info(f"[CheckoutReadiness] Starting check for store: {store_id}")
        
        store = await StoreService.get_store(store_id)
        if not store:
            logger.error(f"[CheckoutReadiness] Store not found: {store_id}")
            raise ValueError(f"Store with ID {store_id} does not exist")
        
        logger.info(f"[CheckoutReadiness] Store found: {store.domain}, platform: {store.platform}")
        
        if store.platform != 'shopify':
            logger.info(f"[CheckoutReadiness] Non-Shopify store, returning default ready state")
            return {
                "email_collection": True,
                "marketing_consent": True,
                "is_ready": True
            }
        
        try:
            from app.services.database_service import DatabaseService
            db_store = await DatabaseService.get_store(store_id)
            
            checkout_settings_verified_at = None
            if db_store:
                checkout_settings_verified_at = getattr(db_store, 'checkout_settings_verified_at', None)
            
            logger.info(f"[CheckoutReadiness] checkout_settings_verified_at: {checkout_settings_verified_at}")
            
            is_verified = checkout_settings_verified_at is not None
            
            result = {
                "email_collection": is_verified,
                "marketing_consent": is_verified,
                "is_ready": is_verified,
                "checkout_settings_verified": is_verified
            }
            
            logger.info(f"[CheckoutReadiness] Returning result: {result}")
            
            return result
            
        except Exception as e:
            logger.error(f"[CheckoutReadiness] Exception occurred: {str(e)}", exc_info=True)
            return {
                "email_collection": False,
                "marketing_consent": False,
                "is_ready": False,
                "error": str(e)
            }