from typing import List, Optional, Dict, Any, Union
from uuid import UUID
from datetime import datetime, timezone
import logging
import time
import json
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import TextClause
from fastapi.concurrency import run_in_threadpool
import asyncio

from app.models import *
from app.db import engine
from app.core.query_cache import invalidate_cache

logger = logging.getLogger(__name__)

_prepared_statements: Dict[str, TextClause] = {}


def _get_prepared(key: str, sql: str) -> TextClause:
    stmt = _prepared_statements.get(key)
    if stmt is None:
        stmt = text(sql)
        _prepared_statements[key] = stmt
    return stmt

class DatabaseService:
    """Complete database service covering all PRD models"""

    _analytics_cache: Dict[str, tuple] = {}
    _ANALYTICS_CACHE_TTL = 300
    _REDIS_CACHE_PREFIX = "analytics"

    @staticmethod
    def _get_cached(key: str) -> Optional[Any]:
        try:
            from app.core.redis import get_sync_redis
            r = get_sync_redis()
            if r:
                cached = r.get(f"{DatabaseService._REDIS_CACHE_PREFIX}:{key}")
                if cached is not None:
                    return json.loads(cached)
        except Exception:
            pass
        entry = DatabaseService._analytics_cache.get(key)
        if entry is None:
            return None
        result, ts = entry
        if time.time() - ts > DatabaseService._ANALYTICS_CACHE_TTL:
            del DatabaseService._analytics_cache[key]
            return None
        return result

    @staticmethod
    def _set_cached(key: str, value: Any):
        try:
            from app.core.redis import get_sync_redis
            r = get_sync_redis()
            if r:
                r.setex(
                    f"{DatabaseService._REDIS_CACHE_PREFIX}:{key}",
                    DatabaseService._ANALYTICS_CACHE_TTL,
                    json.dumps(value, default=str),
                )
                return
        except Exception:
            pass
        DatabaseService._analytics_cache[key] = (value, time.time())
        if len(DatabaseService._analytics_cache) > 200:
            oldest_key = min(DatabaseService._analytics_cache, key=lambda k: DatabaseService._analytics_cache[k][1])
            del DatabaseService._analytics_cache[oldest_key]

    @staticmethod
    def get_engine():
        """Get the database engine"""
        return engine
    
    # ==================== MULTI-TENANCY OPERATIONS ====================
    
    @staticmethod
    async def create_tenant(tenant_data: TenantCreate) -> Tenant:
        """Create a new tenant"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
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
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_tenant(tenant_id: UUID)-> Optional[Tenant]:
        """Get tenant by ID"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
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
        return await run_in_threadpool(_sync)

    @staticmethod
    async def list_tenants(skip: int = 0, limit: int = 100)-> List[Tenant]:
        """List all tenants with pagination"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, name, plan, status, created_at
                        FROM tenants
                        ORDER BY created_at DESC
                        LIMIT :limit OFFSET :skip
                    """),
                    {"limit": limit, "skip": skip}
                )
                tenants = []
                for row in result.fetchall():
                    tenants.append(Tenant(
                        id=row[0],
                        name=row[1],
                        plan=row[2],
                        status=row[3],
                        created_at=row[4]
                    ))
                return tenants
        return await run_in_threadpool(_sync)

    @staticmethod
    async def create_store(store_data: StoreCreate)-> Store:
        """Create a new store"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Check if tenant exists
                tenant_result = session.execute(
                    text("SELECT id FROM tenants WHERE id = :tenant_id"),
                    {"tenant_id": str(store_data.tenant_id)}
                )
                if not tenant_result.fetchone():
                    raise ValueError(f"Tenant with ID {store_data.tenant_id} does not exist")
            
                import json
                result = session.execute(
                    text("""
                        INSERT INTO stores (tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                                            name, access_token, hmac_secret, config_updated_at,
                                            email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name)
                        VALUES (:tenant_id, :platform, :platform_store_id, :domain, :currency, :brand_tone, :status, :frequency_caps, :paused, NOW(), NOW(),
                                 :name, :access_token, :hmac_secret, :config_updated_at,
                                 :email, :customer_email, :timezone, :myshopify_domain, :shop_owner, :money_format, :plan_display_name)
                        RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                                  name, access_token, hmac_secret, config_updated_at,
                                  email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name
                    """),
                    {
                        "tenant_id": str(store_data.tenant_id),
                        "platform": store_data.platform,
                        "platform_store_id": store_data.platform_store_id,
                        "domain": store_data.domain,
                        "currency": store_data.currency,
                        "brand_tone": store_data.brand_tone,
                        "status": store_data.status,
                        "frequency_caps": json.dumps(store_data.frequency_caps),
                        "paused": store_data.paused,
                        "name": store_data.name,
                        "access_token": store_data.access_token,
                        "hmac_secret": store_data.hmac_secret,
                        "config_updated_at": store_data.config_updated_at,
                        "email": store_data.email,
                        "customer_email": store_data.customer_email,
                        "timezone": store_data.timezone,
                        "myshopify_domain": store_data.myshopify_domain,
                        "shop_owner": store_data.shop_owner,
                        "money_format": store_data.money_format,
                        "plan_display_name": store_data.plan_display_name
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
                    frequency_caps=json.loads(row[8]) if row[8] and isinstance(row[8], str) else row[8] if row[8] else {},
                    paused=row[9],
                    installed_at=row[10],
                    created_at=row[11],
                    name=row[12],
                    access_token=row[13],
                    hmac_secret=row[14],
                    config_updated_at=row[15],
                    email=row[16],
                    customer_email=row[17],
                    timezone=row[18],
                    myshopify_domain=row[19],
                    shop_owner=row[20],
                    money_format=row[21],
                    plan_display_name=row[22]
                )
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_store(store_id: UUID)-> Optional[Store]:
        """Get store by ID"""
        def _sync():
            import json
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                               name, access_token, hmac_secret, config_updated_at, onboarding_complete, onboarding_step,
                               email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name,
                               first_sale_recovered, first_sale_celebration_shown, first_sale_amount, first_sale_customer_name,
                               first_sale_recovery_time, first_sale_campaign, first_sale_recovered_at, first_sale_celebration_shown_at,
                               checkout_settings_verified_at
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
                        frequency_caps=json.loads(row[8]) if row[8] and isinstance(row[8], str) else row[8] if row[8] else {},
                        paused=row[9],
                        installed_at=row[10],
                        created_at=row[11],
                        name=row[12],
                        access_token=row[13],
                        hmac_secret=row[14],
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
                        first_sale_recovered=row[25],
                        first_sale_celebration_shown=row[26],
                        first_sale_amount=row[27],
                        first_sale_customer_name=row[28],
                        first_sale_recovery_time=row[29],
                        first_sale_campaign=row[30],
                        first_sale_recovered_at=row[31],
                        first_sale_celebration_shown_at=row[32],
                        checkout_settings_verified_at=row[33]
                    )
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_store_by_domain(domain: str) -> Optional[Store]:
        """Get store by domain"""
        def _sync():
            import json
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                               name, access_token, hmac_secret, config_updated_at, onboarding_complete, onboarding_step,
                               email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name,
                               first_sale_recovered, first_sale_celebration_shown, first_sale_amount, first_sale_customer_name,
                               first_sale_recovery_time, first_sale_campaign, first_sale_recovered_at, first_sale_celebration_shown_at,
                               checkout_settings_verified_at,
                               shopify_access_token_expires_at, shopify_refresh_token, shopify_refresh_token_expires_at, token_needs_reauth
                        FROM stores
                        WHERE domain = :domain OR myshopify_domain = :domain
                    """),
                    {"domain": domain}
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
                        frequency_caps=json.loads(row[8]) if row[8] and isinstance(row[8], str) else row[8] if row[8] else {},
                        paused=row[9],
                        installed_at=row[10],
                        created_at=row[11],
                        name=row[12],
                        access_token=row[13],
                        hmac_secret=row[14],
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
                        first_sale_recovered=row[25],
                        first_sale_celebration_shown=row[26],
                        first_sale_amount=float(row[27]) if row[27] else 0,
                        first_sale_customer_name=row[28],
                        first_sale_recovery_time=row[29],
                        first_sale_campaign=row[30],
                        first_sale_recovered_at=row[31],
                        first_sale_celebration_shown_at=row[32],
                        checkout_settings_verified_at=row[33],
                        shopify_access_token_expires_at=row[34],
                        shopify_refresh_token=row[35],
                        shopify_refresh_token_expires_at=row[36],
                        token_needs_reauth=row[37] if len(row) > 37 else False,
                    )
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def uninstall_store(store_id: UUID)-> Store:
        """Uninstall a store by updating status to 'uninstalled' and pausing AI Agent"""
        def _sync():
            import json
            import logging
            logger = logging.getLogger(__name__)
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        UPDATE stores
                        SET status = 'uninstalled',
                            paused = TRUE,
                            uninstalled_at = NOW()
                        WHERE id = :store_id
                        RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                                  name, access_token, hmac_secret, config_updated_at, uninstalled_at
                    """),
                    {"store_id": str(store_id)}
                )
                # Fetch results BEFORE committing (cursor will be closed after commit)
                row = result.fetchone()
                if not row:
                    raise ValueError(f"Store with ID {store_id} does not exist")
                session.commit()
                logger.info(f"Store {store_id} uninstalled successfully - AI Agent paused")
                return Store(
                    id=row[0],
                    tenant_id=row[1],
                    platform=row[2],
                    platform_store_id=row[3],
                    domain=row[4],
                    currency=row[5],
                    brand_tone=row[6],
                    status=row[7],
                    frequency_caps=json.loads(row[8]) if row[8] and isinstance(row[8], str) else row[8] if row[8] else {},
                    paused=row[9],
                    installed_at=row[11],
                    created_at=row[12],
                    name=row[13],
                    access_token=row[14],
                    hmac_secret=row[15],
                    config_updated_at=row[16],
                    uninstalled_at=row[17] if len(row) > 17 else None
                )
        return await run_in_threadpool(_sync)

    @staticmethod
    async def update_store(store_id: UUID, store_data: StoreUpdate) -> Optional[Store]:
        """Update store information"""
        def _sync():
            import json
            with Session(DatabaseService.get_engine()) as session:
                updates = []
                params = {"store_id": str(store_id)}
            
                if store_data.platform is not None:
                    updates.append("platform = :platform")
                    params["platform"] = store_data.platform
                if store_data.domain is not None:
                    updates.append("domain = :domain")
                    params["domain"] = store_data.domain
                if store_data.currency is not None:
                    updates.append("currency = :currency")
                    params["currency"] = store_data.currency
                if store_data.brand_tone is not None:
                    updates.append("brand_tone = :brand_tone")
                    params["brand_tone"] = store_data.brand_tone
                if store_data.status is not None:
                    updates.append("status = :status")
                    params["status"] = store_data.status
                if store_data.onboarding_complete is not None:
                    updates.append("onboarding_complete = :onboarding_complete")
                    params["onboarding_complete"] = store_data.onboarding_complete
                if store_data.onboarding_step is not None:
                    updates.append("onboarding_step = :onboarding_step")
                    params["onboarding_step"] = store_data.onboarding_step

                if store_data.frequency_caps is not None:
                    updates.append("frequency_caps = :frequency_caps")
                    params["frequency_caps"] = json.dumps(store_data.frequency_caps)
                if store_data.paused is not None:
                    updates.append("paused = :paused")
                    params["paused"] = store_data.paused
                if hasattr(store_data, 'uninstalled_at') and store_data.uninstalled_at is not None:
                    updates.append("uninstalled_at = :uninstalled_at")
                    params["uninstalled_at"] = store_data.uninstalled_at
                elif hasattr(store_data, 'uninstalled_at') and store_data.uninstalled_at is None and 'uninstalled_at' in store_data.model_fields_set:
                    updates.append("uninstalled_at = NULL")
            
                # Add new fields from the unified schema
                if hasattr(store_data, 'name') and store_data.name is not None:
                    updates.append("name = :name")
                    params["name"] = store_data.name
                if hasattr(store_data, 'access_token') and store_data.access_token is not None:
                    updates.append("access_token = :access_token")
                    params["access_token"] = store_data.access_token
                if hasattr(store_data, 'hmac_secret') and store_data.hmac_secret is not None:
                    updates.append("hmac_secret = :hmac_secret")
                    params["hmac_secret"] = store_data.hmac_secret
                if hasattr(store_data, 'config_updated_at') and store_data.config_updated_at is not None:
                    updates.append("config_updated_at = :config_updated_at")
                    params["config_updated_at"] = store_data.config_updated_at
            
                # First sale celebration fields
                if hasattr(store_data, 'first_sale_recovered') and store_data.first_sale_recovered is not None:
                    updates.append("first_sale_recovered = :first_sale_recovered")
                    params["first_sale_recovered"] = store_data.first_sale_recovered
                    if store_data.first_sale_recovered is True:
                        if store_data.first_sale_amount is None:
                            updates.append("first_sale_amount = 0")
                        if store_data.first_sale_customer_name is None:
                            updates.append("first_sale_customer_name = 'Customer'")
                        if store_data.first_sale_recovery_time is None:
                            updates.append("first_sale_recovery_time = 'Just now'")
                        if store_data.first_sale_campaign is None:
                            updates.append("first_sale_campaign = 'Cart Recovery'")
                        if store_data.first_sale_recovered_at is None:
                            from datetime import datetime, timezone
                            updates.append("first_sale_recovered_at = :fs_recovered_at")
                            params["fs_recovered_at"] = datetime.now(timezone.utc)
                        if not hasattr(store_data, 'first_sale_celebration_shown') or store_data.first_sale_celebration_shown is None:
                            updates.append("first_sale_celebration_shown = FALSE")
                if hasattr(store_data, 'first_sale_celebration_shown') and store_data.first_sale_celebration_shown is not None:
                    updates.append("first_sale_celebration_shown = :first_sale_celebration_shown")
                    params["first_sale_celebration_shown"] = store_data.first_sale_celebration_shown
                if hasattr(store_data, 'first_sale_celebration_shown_at') and store_data.first_sale_celebration_shown_at is not None:
                    updates.append("first_sale_celebration_shown_at = :first_sale_celebration_shown_at")
                    params["first_sale_celebration_shown_at"] = store_data.first_sale_celebration_shown_at
                if hasattr(store_data, 'first_sale_amount') and store_data.first_sale_amount is not None:
                    updates.append("first_sale_amount = :first_sale_amount")
                    params["first_sale_amount"] = store_data.first_sale_amount
                if hasattr(store_data, 'first_sale_customer_name') and store_data.first_sale_customer_name is not None:
                    updates.append("first_sale_customer_name = :first_sale_customer_name")
                    params["first_sale_customer_name"] = store_data.first_sale_customer_name
                if hasattr(store_data, 'first_sale_recovery_time') and store_data.first_sale_recovery_time is not None:
                    updates.append("first_sale_recovery_time = :first_sale_recovery_time")
                    params["first_sale_recovery_time"] = store_data.first_sale_recovery_time
                if hasattr(store_data, 'first_sale_campaign') and store_data.first_sale_campaign is not None:
                    updates.append("first_sale_campaign = :first_sale_campaign")
                    params["first_sale_campaign"] = store_data.first_sale_campaign
                if hasattr(store_data, 'first_sale_recovered_at') and store_data.first_sale_recovered_at is not None:
                    updates.append("first_sale_recovered_at = :first_sale_recovered_at")
                    params["first_sale_recovered_at"] = store_data.first_sale_recovered_at
            
                # Checkout settings verification (self-certification)
                if hasattr(store_data, 'checkout_settings_verified_at') and store_data.checkout_settings_verified_at is not None:
                    updates.append("checkout_settings_verified_at = :checkout_settings_verified_at")
                    params["checkout_settings_verified_at"] = store_data.checkout_settings_verified_at
            
                # Store contact and settings from Shopify
                if hasattr(store_data, 'email') and store_data.email is not None:
                    updates.append("email = :email")
                    params["email"] = store_data.email
                if hasattr(store_data, 'customer_email') and store_data.customer_email is not None:
                    updates.append("customer_email = :customer_email")
                    params["customer_email"] = store_data.customer_email
                if hasattr(store_data, 'timezone') and store_data.timezone is not None:
                    updates.append("timezone = :timezone")
                    params["timezone"] = store_data.timezone
                if hasattr(store_data, 'myshopify_domain') and store_data.myshopify_domain is not None:
                    updates.append("myshopify_domain = :myshopify_domain")
                    params["myshopify_domain"] = store_data.myshopify_domain
                if hasattr(store_data, 'shop_owner') and store_data.shop_owner is not None:
                    updates.append("shop_owner = :shop_owner")
                    params["shop_owner"] = store_data.shop_owner
                if hasattr(store_data, 'money_format') and store_data.money_format is not None:
                    updates.append("money_format = :money_format")
                    params["money_format"] = store_data.money_format
                if hasattr(store_data, 'plan_display_name') and store_data.plan_display_name is not None:
                    updates.append("plan_display_name = :plan_display_name")
                    params["plan_display_name"] = store_data.plan_display_name
            
                if not updates:
                    result = session.execute(
                        text("SELECT * FROM stores WHERE id = :store_id"),
                        {"store_id": str(store_id)}
                    )
                    row = result.fetchone()
                    if row:
                        columns = result.keys()
                        row_dict = dict(zip(columns, row))
                        return Store(
                            id=row_dict.get('id'),
                            tenant_id=row_dict.get('tenant_id'),
                            platform=row_dict.get('platform'),
                            platform_store_id=row_dict.get('platform_store_id'),
                            domain=row_dict.get('domain'),
                            currency=row_dict.get('currency'),
                            brand_tone=row_dict.get('brand_tone'),
                            status=row_dict.get('status'),
                            frequency_caps=json.loads(row_dict['frequency_caps']) if row_dict.get('frequency_caps') and isinstance(row_dict['frequency_caps'], str) else row_dict.get('frequency_caps', {}),
                            paused=row_dict.get('paused'),
                            installed_at=row_dict.get('installed_at'),
                            created_at=row_dict.get('created_at'),
                            name=row_dict.get('name'),
                            access_token=row_dict.get('access_token'),
                            hmac_secret=row_dict.get('hmac_secret'),
                            config_updated_at=row_dict.get('config_updated_at'),
                            onboarding_complete=row_dict.get('onboarding_complete'),
                            onboarding_step=row_dict.get('onboarding_step'),
                            uninstalled_at=row_dict.get('uninstalled_at'),
                        )
                    return None
            
                updates.append("config_updated_at = NOW()") # Track when store config was last updated
                update_sql = f"""
                    UPDATE stores 
                    SET {', '.join(updates)}
                    WHERE id = :store_id
                    RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                              name, access_token, hmac_secret, config_updated_at, onboarding_complete, onboarding_step,
                              email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name,
                              first_sale_recovered, first_sale_celebration_shown, first_sale_amount, first_sale_customer_name,
                              first_sale_recovery_time, first_sale_campaign, first_sale_recovered_at, first_sale_celebration_shown_at,
                              checkout_settings_verified_at, token_needs_reauth, uninstalled_at
                """
            
                result = session.execute(text(update_sql), params)
                # Fetch results BEFORE committing (cursor will be closed after commit)
                row = result.fetchone()
                if row:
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
                        frequency_caps=json.loads(row[8]) if row[8] and isinstance(row[8], str) else row[8] if row[8] else {},
                        paused=row[9],
                        installed_at=row[10],
                        created_at=row[11],
                        name=row[12],
                        access_token=row[13],
                        hmac_secret=row[14],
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
                        first_sale_recovered=row[25],
                        first_sale_celebration_shown=row[26],
                        first_sale_amount=row[27],
                        first_sale_customer_name=row[28],
                        first_sale_recovery_time=row[29],
                        first_sale_campaign=row[30],
                        first_sale_recovered_at=row[31],
                        first_sale_celebration_shown_at=row[32],
                        checkout_settings_verified_at=row[33],
                        token_needs_reauth=row[34] if len(row) > 34 else False,
                        uninstalled_at=row[35] if len(row) > 35 else None
                    )
                session.commit()
                return None
        return await run_in_threadpool(_sync)

    # ==================== CUSTOMER OPERATIONS ====================
    
    @staticmethod
    async def create_customer(customer_data: CustomerCreate) -> Customer:
        """Create a new customer"""
        def _sync():
            from app.models.customer import Customer
            
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO customers (store_id, external_customer_id, email, first_name, last_name, phone, email_opt_in, sms_opt_in, created_at, updated_at)
                        VALUES (:store_id, :external_customer_id, :email, :first_name, :last_name, :phone, :email_opt_in, :sms_opt_in, NOW(), NOW())
                        RETURNING id, store_id, external_customer_id, email, first_name, last_name, phone, email_opt_in, sms_opt_in, created_at, updated_at, redacted_at
                    """),
                    {
                        "store_id": str(customer_data.store_id),
                        "external_customer_id": customer_data.external_customer_id,
                        "email": customer_data.email,
                        "first_name": customer_data.first_name,
                        "last_name": customer_data.last_name,
                        "phone": customer_data.phone,
                        "email_opt_in": customer_data.email_opt_in,
                        "sms_opt_in": customer_data.sms_opt_in
                    }
                )
                # Fetch results BEFORE committing (cursor will be closed after commit)
                row = result.fetchone()
                session.commit()
                return Customer(
                    id=row[0],
                    store_id=row[1],
                    external_customer_id=row[2],
                    email=row[3],
                    first_name=row[4],
                    last_name=row[5],
                    phone=row[6],
                    email_opt_in=row[7],
                    sms_opt_in=row[8],
                    created_at=row[9],
                    updated_at=row[10],
                    redacted_at=row[11]
                )
        customer = await run_in_threadpool(_sync)

        try:
            await DatabaseService.create_default_email_preferences(customer.id, customer.store_id)
        except Exception as e:
            logger.error(f"Failed to create default email preferences for customer {customer.id}: {e}", exc_info=True)

        return customer

    @staticmethod
    async def create_default_email_preferences(customer_id: UUID, store_id: UUID) -> None:
        """Create default email preferences for a new customer (all enabled)"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                session.execute(
                    text("""
                        INSERT INTO email_preferences (id, customer_id, store_id, cart_abandonment, browse_abandonment, post_purchase, repeat_purchase, marketing, all_marketing, created_at, updated_at)
                        VALUES (gen_random_uuid(), :customer_id, :store_id, true, true, true, true, true, true, NOW(), NOW())
                        ON CONFLICT (customer_id, store_id) DO NOTHING
                    """),
                    {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id),
                    }
                )
                session.commit()
        await run_in_threadpool(_sync)

    @staticmethod
    async def get_customer(customer_id: UUID, include_redacted: bool = True) -> Optional[Customer]:
        """Get customer by ID
        
        Args:
            customer_id: The customer UUID
            include_redacted: If False, returns None for redacted customers
        """
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                query = """
                    SELECT id, store_id, external_customer_id, email, first_name, last_name, phone, email_opt_in, sms_opt_in, created_at, updated_at, redacted_at
                    FROM customers
                    WHERE id = :customer_id
                """
                if not include_redacted:
                    query += " AND (redacted_at IS NULL)"
                result = session.execute(
                    text(query),
                    {"customer_id": str(customer_id)}
                )
                row = result.fetchone()
                if row:
                    return Customer(
                        id=row[0],
                        store_id=row[1],
                        external_customer_id=row[2],
                        email=row[3],
                        first_name=row[4],
                        last_name=row[5],
                        phone=row[6],
                        email_opt_in=row[7],
                        sms_opt_in=row[8],
                        created_at=row[9],
                        updated_at=row[10],
                        redacted_at=row[11]
                    )
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    def get_customer_sync(customer_id: UUID, include_redacted: bool = True) -> Optional[Customer]:
        """Get customer by ID (synchronous version for use in non-async contexts)

        Args:
            customer_id: The customer UUID
            include_redacted: If False, returns None for redacted customers
        """
        from app.models.customer import Customer as CustomerModel

        with Session(DatabaseService.get_engine()) as session:
            query = """
                SELECT id, store_id, external_customer_id, email, first_name, last_name, phone, email_opt_in, sms_opt_in, created_at, updated_at, redacted_at
                FROM customers
                WHERE id = :customer_id
            """
            if not include_redacted:
                query += " AND (redacted_at IS NULL)"
            result = session.execute(
                text(query),
                {"customer_id": str(customer_id)}
            )
            row = result.fetchone()
            if row:
                return CustomerModel(
                    id=row[0],
                    store_id=row[1],
                    external_customer_id=row[2],
                    email=row[3],
                    first_name=row[4],
                    last_name=row[5],
                    phone=row[6],
                    email_opt_in=row[7],
                    sms_opt_in=row[8],
                    created_at=row[9],
                    updated_at=row[10],
                    redacted_at=row[11]
                )
            return None

    @staticmethod
    async def get_customer_orders(customer_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get customer orders"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, external_order_id, total_amount, ordered_at, created_at
                        FROM orders
                        WHERE customer_id = :customer_id
                        ORDER BY ordered_at DESC
                        LIMIT :limit
                    """),
                    {
                        "customer_id": str(customer_id),
                        "limit": limit
                    }
                )
                orders = []
                for row in result.fetchall():
                    orders.append({
                        "id": str(row[0]),
                        "external_order_id": row[1],
                        "total_amount": float(row[2]) if row[2] else 0.0,
                        "ordered_at": row[3],
                        "created_at": row[4]
                    })
                return orders
        return await run_in_threadpool(_sync)

    @staticmethod
    async def update_customer(customer_id: UUID, customer_data: CustomerUpdate) -> Optional[Customer]:
        """Update customer"""
        def _sync():
            from app.models.customer import Customer
            
            with Session(DatabaseService.get_engine()) as session:
                updates = []
                params = {"customer_id": str(customer_id)}
            
                if customer_data.email is not None:
                    updates.append("email = :email")
                    params["email"] = customer_data.email
                if customer_data.first_name is not None:
                    updates.append("first_name = :first_name")
                    params["first_name"] = customer_data.first_name
                if customer_data.last_name is not None:
                    updates.append("last_name = :last_name")
                    params["last_name"] = customer_data.last_name
                if customer_data.phone is not None:
                    updates.append("phone = :phone")
                    params["phone"] = customer_data.phone
                if customer_data.email_opt_in is not None:
                    updates.append("email_opt_in = :email_opt_in")
                    params["email_opt_in"] = customer_data.email_opt_in
                if customer_data.sms_opt_in is not None:
                    updates.append("sms_opt_in = :sms_opt_in")
                    params["sms_opt_in"] = customer_data.sms_opt_in
            
                if not updates:
                    result = session.execute(
                        text("SELECT * FROM customers WHERE id = :customer_id"),
                        {"customer_id": str(customer_id)}
                    )
                    row = result.fetchone()
                    if row:
                        return Customer(
                            id=row[0],
                            store_id=row[1] if len(row) > 1 else None,
                            email=row[2] if len(row) > 2 else None,
                            first_name=row[3] if len(row) > 3 else None,
                            last_name=row[4] if len(row) > 4 else None,
                        )
                    return None
            
                updates.append("updated_at = NOW()")
                update_sql = f"""
                    UPDATE customers 
                    SET {', '.join(updates)}
                    WHERE id = :customer_id
                    RETURNING id, store_id, external_customer_id, email, first_name, last_name, phone, email_opt_in, sms_opt_in, created_at, updated_at, redacted_at
                """
                result = session.execute(
                    text(update_sql),
                    params
                )
                # Fetch results BEFORE committing (cursor will be closed after commit)
                row = result.fetchone()
                session.commit()
                if row:
                    return Customer(
                        id=row[0],
                        store_id=row[1],
                        external_customer_id=row[2],
                        email=row[3],
                        first_name=row[4],
                        last_name=row[5],
                        phone=row[6],
                        email_opt_in=row[7],
                        sms_opt_in=row[8],
                        created_at=row[9],
                        updated_at=row[10],
                        redacted_at=row[11]
                    )
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def update_customer_first_name(customer_id, first_name: str) -> bool:
        """
        Update only the customer's first_name field.
        
        Args:
            customer_id: Customer ID (can be UUID or string)
            first_name: New first name value
            
        Returns:
            True if update successful, False otherwise
        """
        def _sync():
            try:
                with Session(DatabaseService.get_engine()) as session:
                    result = session.execute(
                        text("""
                            UPDATE customers 
                            SET first_name = :first_name, updated_at = NOW()
                            WHERE id = :customer_id
                            RETURNING id
                        """),
                        {
                            "customer_id": str(customer_id),
                            "first_name": first_name
                        }
                    )
                    row = result.fetchone()
                    session.commit()
                    return row is not None
            except Exception as e:
                logger.error(f"Error updating customer first_name: {e}")
                return False
        return await run_in_threadpool(_sync)

    @staticmethod
    async def create_order(order_data: OrderCreate)-> Order:
        """Create a new order, or return existing if duplicate (store_id, external_order_id)"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO orders (store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at)
                        VALUES (:store_id, :customer_id, :external_order_id, :total_amount, :currency, :ordered_at, NOW())
                        ON CONFLICT (store_id, external_order_id) DO NOTHING
                        RETURNING id, store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at
                    """),
                    {
                        "store_id": str(order_data.store_id),
                        "customer_id": str(order_data.customer_id) if order_data.customer_id else None,
                        "external_order_id": order_data.external_order_id,
                        "total_amount": order_data.total_amount,
                        "currency": order_data.currency,
                        "ordered_at": order_data.ordered_at
                    }
                )
                row = result.fetchone()
                if row:
                    session.commit()
                    return Order(
                        id=row[0],
                        store_id=row[1],
                        customer_id=row[2],
                        external_order_id=row[3],
                        total_amount=row[4],
                        currency=row[5],
                        ordered_at=row[6],
                        created_at=row[7]
                    )
                session.commit()
                existing = session.execute(
                    text("""
                        SELECT id, store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at
                        FROM orders
                        WHERE store_id = :store_id AND external_order_id = :external_order_id
                    """),
                    {
                        "store_id": str(order_data.store_id),
                        "external_order_id": order_data.external_order_id
                    }
                ).fetchone()
                if existing:
                    return Order(
                        id=existing[0],
                        store_id=existing[1],
                        customer_id=existing[2],
                        external_order_id=existing[3],
                        total_amount=existing[4],
                        currency=existing[5],
                        ordered_at=existing[6],
                        created_at=existing[7]
                    )
                return None
        order = await run_in_threadpool(_sync)

        if order and order_data.customer_id:
            try:
                from app.services.experiment_stats_service import ExperimentStatsService
                result = await ExperimentStatsService.record_order(
                    store_id=order_data.store_id,
                    customer_id=order_data.customer_id,
                    order_amount=order_data.total_amount or 0,
                    is_conversion=True
                )
                if result:
                    logger.info(f"Experiment stats updated for order {order.id}: {result}")
            except Exception as exp_e:
                logger.warning(
                    f"Failed to update experiment stats for order {order.id}: {exp_e}",
                    exc_info=True
                )

        return order

    @staticmethod
    async def get_order_by_external_id(store_id: str, external_order_id: str) -> Optional[Order]:
        """Get order by store_id and external_order_id"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at
                        FROM orders
                        WHERE store_id = :store_id AND external_order_id = :external_order_id
                    """),
                    {
                        "store_id": str(store_id),
                        "external_order_id": external_order_id
                    }
                )
                row = result.fetchone()
                if row:
                    return Order(
                        id=row[0],
                        store_id=row[1],
                        customer_id=row[2],
                        external_order_id=row[3],
                        total_amount=row[4],
                        currency=row[5],
                        ordered_at=row[6],
                        created_at=row[7]
                    )
                return None
        return await run_in_threadpool(_sync)

    # ==================== EVENT OPERATIONS ====================
    
    @staticmethod
    async def create_event(event_data: EventCreate) -> Event:
        """Create a new event"""
        def _sync():
            import json
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO events (store_id, customer_id, event_type, occurred_at, payload, external_event_id, created_at)
                        VALUES (:store_id, :customer_id, :event_type, :occurred_at, :payload, :external_event_id, NOW())
                        ON CONFLICT (store_id, external_event_id, event_type) DO NOTHING
                        RETURNING id, store_id, customer_id, event_type, occurred_at, payload, external_event_id, created_at
                    """),
                    {
                        "store_id": str(event_data.store_id),
                        "customer_id": str(event_data.customer_id) if event_data.customer_id else None,
                        "event_type": event_data.event_type,
                        "occurred_at": event_data.occurred_at,
                        "payload": json.dumps(event_data.payload) if event_data.payload else None,
                        "external_event_id": event_data.external_event_id if hasattr(event_data, 'external_event_id') else None
                    }
                )
                row = result.fetchone()
                session.commit()
                if row is None:
                    return None
                return Event(
                    id=row[0],
                    store_id=row[1],
                    customer_id=row[2],
                    event_type=row[3],
                    occurred_at=row[4],
                    payload=json.loads(row[5]) if row[5] and isinstance(row[5], str) else row[5] if row[5] else {},
                    external_event_id=row[6],
                    created_at=row[7]
                )
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_event(event_id: str) -> Optional[Event]:
        """Get an event by ID"""
        def _sync():
            import json
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, store_id, customer_id, event_type, occurred_at, payload, external_event_id, created_at
                        FROM events
                        WHERE id = :event_id
                    """),
                    {"event_id": str(event_id)}
                )
                row = result.fetchone()
                if row:
                    return Event(
                        id=row[0],
                        store_id=row[1],
                        customer_id=row[2],
                        event_type=row[3],
                        occurred_at=row[4],
                        payload=json.loads(row[5]) if row[5] and isinstance(row[5], str) else row[5] if row[5] else {},
                        external_event_id=row[6],
                        created_at=row[7]
                    )
                return None
        return await run_in_threadpool(_sync)

    # ==================== AI ENGINE OPERATIONS ====================
    
    @staticmethod
    async def create_ai_context(context_data: AIContextCreate) -> AIContext:
        """Create a new AI context"""
        import json
        from uuid import UUID
        from starlette.concurrency import run_in_threadpool

        def custom_json_encoder(obj):
            from datetime import datetime, timezone
            from decimal import Decimal
            if isinstance(obj, UUID):
                return str(obj)
            elif isinstance(obj, datetime):
                return obj.isoformat()
            elif isinstance(obj, Decimal):
                return float(obj)
            raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")

        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO ai_contexts (store_id, customer_id, trigger_event_id, context_payload, created_at)
                        VALUES (:store_id, :customer_id, :trigger_event_id, :context_payload, NOW())
                        RETURNING id, store_id, customer_id, trigger_event_id, context_payload, created_at
                    """),
                    {
                        "store_id": str(context_data.store_id),
                        "customer_id": str(context_data.customer_id) if context_data.customer_id else None,
                        "trigger_event_id": str(context_data.trigger_event_id) if context_data.trigger_event_id else None,
                        "context_payload": json.dumps(context_data.context_payload, default=custom_json_encoder) if context_data.context_payload else None
                    }
                )
                row = result.fetchone()
                session.commit()
                return AIContext(
                    id=row[0],
                    store_id=row[1],
                    customer_id=row[2],
                    trigger_event_id=row[3],
                    context_payload=json.loads(row[4]) if row[4] and isinstance(row[4], str) else row[4] if row[4] else {},
                    created_at=row[5]
                )

        return await run_in_threadpool(_sync)

    @staticmethod
    async def create_ai_decision(decision_data: AIDecisionCreate)-> AIDecision:
        """Create a new AI decision"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                context_result = session.execute(
                    text("SELECT store_id, customer_id FROM ai_contexts WHERE id = :context_id"),
                    {"context_id": str(decision_data.context_id)}
                )
                context_row = context_result.fetchone()
                store_id = context_row[0] if context_row else None
                context_customer_id = context_row[1] if context_row else None

                customer_id = decision_data.customer_id or context_customer_id
            
                result = session.execute(
                    text("""
                        INSERT INTO ai_decisions (context_id, store_id, customer_id, customer_email, customer_name, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at)
                        VALUES (:context_id, :store_id, :customer_id, :customer_email, :customer_name, :decision_type, :campaign_type, :channel, :scheduled_at, :decision_reason, NOW())
                        RETURNING id, context_id, store_id, customer_id, customer_email, customer_name, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at
                    """),
                    {
                        "context_id": str(decision_data.context_id),
                        "store_id": str(store_id) if store_id else None,
                        "customer_id": str(customer_id) if customer_id else None,
                        "customer_email": decision_data.customer_email,
                        "customer_name": decision_data.customer_name,
                        "decision_type": decision_data.decision_type,
                        "campaign_type": decision_data.campaign_type,
                        "channel": decision_data.channel,
                        "scheduled_at": decision_data.scheduled_at,
                        "decision_reason": decision_data.decision_reason
                    }
                )
                row = result.fetchone()
                session.commit()
                return AIDecision(
                    id=row[0],
                    context_id=row[1],
                    store_id=row[2],
                    customer_id=row[3],
                    customer_email=row[4],
                    customer_name=row[5],
                    decision_type=row[6],
                    campaign_type=row[7],
                    channel=row[8],
                    scheduled_at=row[9],
                    decision_reason=row[10],
                    created_at=row[11]
                )
        return await run_in_threadpool(_sync)

    @staticmethod
    async def create_ai_generation(ai_gen_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Create a new AI generation record"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO ai_generations (decision_id, model, prompt, generated_subject, generated_body, latency_ms, created_at)
                        VALUES (:decision_id, :model, :prompt, :generated_subject, :generated_body, :latency_ms, NOW())
                        RETURNING id, decision_id, model, prompt, generated_subject, generated_body, latency_ms, created_at
                    """),
                    {
                        "decision_id": str(ai_gen_data["decision_id"]) if ai_gen_data.get("decision_id") else None,
                        "model": ai_gen_data.get("model", "unknown"),
                        "prompt": ai_gen_data.get("prompt", ""),
                        "generated_subject": ai_gen_data.get("generated_subject", ""),
                        "generated_body": ai_gen_data.get("generated_body", ""),
                        "latency_ms": ai_gen_data.get("latency_ms", 0)
                    }
                )
                row = result.fetchone()
                session.commit()
                if row:
                    return {
                        "id": str(row[0]),
                        "decision_id": str(row[1]) if row[1] else None,
                        "model": row[2],
                        "prompt": row[3],
                        "generated_subject": row[4],
                        "generated_body": row[5],
                        "latency_ms": row[6],
                        "created_at": row[7]
                    }
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_ai_context(context_id: UUID)-> Optional[Dict[str, Any]]:
        """Get AI context by ID"""
        def _sync():
            import json
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, store_id, customer_id, trigger_event_id, context_payload, created_at
                        FROM ai_contexts
                        WHERE id = :context_id
                    """),
                    {"context_id": str(context_id)}
                )
                row = result.fetchone()
                if row:
                    # Parse JSON payload if it's stored as a string
                    context_payload = row[4]
                    if isinstance(context_payload, str):
                        try:
                            context_payload = json.loads(context_payload)
                        except json.JSONDecodeError:
                            context_payload = {}
                
                    return {
                        "id": str(row[0]),
                        "store_id": str(row[1]),
                        "customer_id": str(row[2]),
                        "trigger_event_id": str(row[3]),
                        "context_payload": context_payload,
                        "created_at": row[5]
                    }
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_ai_decision(decision_id: UUID)-> Optional[Dict[str, Any]]:
        """Get AI decision by ID"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, context_id, store_id, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at
                        FROM ai_decisions
                        WHERE id = :decision_id
                    """),
                    {"decision_id": str(decision_id)}
                )
                row = result.fetchone()
                if row:
                    return {
                        "id": str(row[0]),
                        "context_id": str(row[1]),
                        "store_id": str(row[2]),
                        "decision_type": row[3],
                        "campaign_type": row[4],
                        "channel": row[5],
                        "scheduled_at": row[6],
                        "decision_reason": row[7],
                        "created_at": row[8]
                    }
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_ai_decisions(store_id: str, limit: int = 500) -> List[Dict[str, Any]]:
        """Get all AI decisions for a specific store"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, context_id, store_id, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at
                        FROM ai_decisions
                        WHERE store_id = :store_id
                        ORDER BY created_at DESC
                        LIMIT :limit
                    """),
                    {"store_id": str(store_id), "limit": limit}
                )
                rows = result.fetchall()
            
                decisions = []
                for row in rows:
                    decisions.append({
                        "id": str(row[0]),
                        "context_id": str(row[1]),
                        "store_id": str(row[2]),
                        "decision_type": row[3],
                        "campaign_type": row[4],
                        "channel": row[5],
                        "scheduled_at": row[6],
                        "decision_reason": row[7],
                        "created_at": row[8]
                    })
            
                return decisions
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_customer_comprehensive_data(customer_id: str, store_id: str) -> Dict[str, Any]:
        """Get comprehensive customer data for AI feature engineering"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Get customer info
                customer_result = session.execute(
                    text("""
                        SELECT id, email, first_name, last_name, email_opt_in, created_at, redacted_at
                        FROM customers
                        WHERE id = :customer_id
                    """),
                    {"customer_id": str(customer_id)}
                )
                customer_row = customer_result.fetchone()
            
                # Format customer data as dict
                customer_data = None
                if customer_row:
                    customer_data = {
                        "id": str(customer_row[0]),
                        "email": customer_row[1],
                        "first_name": customer_row[2],
                        "last_name": customer_row[3],
                        "email_opt_in": customer_row[4],
                        "created_at": customer_row[5],
                        "redacted_at": customer_row[6]
                    }
            
                # Get customer orders
                orders_result = session.execute(
                    text("""
                        SELECT id, external_order_id, total_amount, ordered_at, created_at
                        FROM orders
                        WHERE customer_id = :customer_id
                        ORDER BY ordered_at DESC
                    """),
                    {"customer_id": str(customer_id)}
                )
                orders = []
                for row in orders_result.fetchall():
                    orders.append({
                        "id": str(row[0]),
                        "external_order_id": row[1],
                        "total_amount": float(row[2]) if row[2] else 0.0,
                        "ordered_at": row[3],
                        "created_at": row[4]
                    })
            
                # Get customer events
                import json
                events_result = session.execute(
                    text("""
                        SELECT id, event_type, occurred_at, payload, created_at
                        FROM events
                        WHERE customer_id = :customer_id
                        ORDER BY occurred_at DESC
                        LIMIT 50
                    """),
                    {"customer_id": str(customer_id)}
                )
                events = []
                for row in events_result.fetchall():
                    events.append({
                        "id": str(row[0]),
                        "event_type": row[1],
                        "occurred_at": row[2],
                        "payload": json.loads(row[3]) if row[3] and isinstance(row[3], str) else row[3] if row[3] else {},
                        "created_at": row[4]
                    })
            
                return {
                    "customer": customer_data,
                    "orders": orders,
                    "events": events
                }
        return await run_in_threadpool(_sync)

    # ==================== COMMUNICATION OPERATIONS ====================
    
    @staticmethod
    async def create_message(message_data: MessageCreate) -> Message:
        """Create a new message"""
        def _sync():
            from datetime import datetime, timezone
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO messages 
                        (store_id, customer_id, decision_id, channel, status, sent_at, content_template_id, campaign_type, subject, content, is_ai_generated)
                        VALUES (:store_id, :customer_id, :decision_id, :channel, :status, :sent_at, :content_template_id, :campaign_type, :subject, :content, :is_ai_generated)
                        RETURNING id, store_id, customer_id, decision_id, channel, status, sent_at, content_template_id, campaign_type, subject, content, is_ai_generated, created_at
                    """),
                    {
                        "store_id": str(message_data.store_id),
                        "customer_id": str(message_data.customer_id),
                        "decision_id": str(message_data.decision_id),
                        "channel": message_data.channel,
                        "status": message_data.status,
                        "sent_at": message_data.sent_at,
                        "content_template_id": str(message_data.content_template_id) if message_data.content_template_id else None,
                        "campaign_type": message_data.campaign_type,
                        "subject": getattr(message_data, 'subject', None),
                        "content": getattr(message_data, 'content', None),
                        "is_ai_generated": getattr(message_data, 'is_ai_generated', False)
                    }
                )
                row = result.fetchone()
                session.commit()
                return Message(
                    id=row[0],
                    store_id=row[1],
                    customer_id=row[2],
                    decision_id=row[3],
                    channel=row[4],
                    status=row[5],
                    sent_at=row[6],
                    content_template_id=row[7],
                    campaign_type=row[8],
                    subject=row[9],
                    content=row[10],
                    is_ai_generated=row[11],
                    created_at=row[12] if row[12] else datetime.now(timezone.utc)
                )
        return await run_in_threadpool(_sync)

    @staticmethod
    async def update_message_status(
        message_id: str,
        status: str,
        status_timestamp: datetime
    )-> bool:
        """Update message status based on external webhook events"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Map status to the appropriate timestamp field
                timestamp_field = {
                    'delivered': 'delivered_at',
                    'opened': 'opened_at',
                    'clicked': 'clicked_at'
                }.get(status, None)
            
                # Build the update query dynamically based on status
                if timestamp_field:
                    # Update both status and the appropriate timestamp field
                    query = text(f"""
                        UPDATE messages 
                        SET status = :status, 
                            {timestamp_field} = :status_timestamp
                        WHERE message_id = :message_id
                        RETURNING id
                    """)
                else:
                    # Just update status for failed or other statuses
                    query = text("""
                        UPDATE messages 
                        SET status = :status
                        WHERE message_id = :message_id
                        RETURNING id
                    """)
            
                result = session.execute(
                    query,
                    {
                        "message_id": message_id,
                        "status": status,
                        "status_timestamp": status_timestamp
                    }
                )
            
                # Fetch results BEFORE committing (cursor will be closed after commit)
                row = result.fetchone()
                session.commit()
                return row is not None  # Return True if any row was updated
        return await run_in_threadpool(_sync)

    @staticmethod
    async def log_campaign_execution(execution_result: Dict[str, Any]):
        """Log campaign execution for learning feedback"""
        def _sync():
            # In a full implementation, this would store execution results in a dedicated table
            # For now, we'll update the message record with execution details
            with Session(DatabaseService.get_engine()) as session:
                # Update message status based on execution result
                message_id = execution_result.get('message_id')
                if message_id:
                    session.execute(
                        text("""
                            UPDATE messages 
                            SET status = :status, sent_at = :sent_at
                            WHERE id = :message_id
                        """),
                        {
                            "status": execution_result.get('status', 'delivered'),
                            "sent_at": execution_result.get('execution_timestamp'),
                            "message_id": str(message_id)
                        }
                    )
                    session.commit()
        return await run_in_threadpool(_sync)

    @staticmethod
    async def store_decision_context(campaign_id: str, context_data: Dict[str, Any]):
        """Store decision context for future feedback"""
        def _sync():
            # In a full implementation, this would store context data in a dedicated table
            # For now, we'll store it as part of the message record
            with Session(DatabaseService.get_engine()) as session:
                # Associate decision context with campaign (message)
                session.execute(
                    text("""
                        UPDATE messages 
                        SET decision_context = :context_data
                        WHERE id = :campaign_id
                    """),
                    {
                        "context_data": context_data,
                        "campaign_id": str(campaign_id)
                    }
                )
                session.commit()
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_campaign_execution_data(campaign_id: str) -> Optional[Dict[str, Any]]:
        """Get campaign execution data for feedback processing"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Query the messages table for campaign execution data
                result = session.execute(
                    text("""
                        SELECT m.id, m.store_id, m.customer_id, m.decision_id, m.channel, m.status, m.sent_at,
                               c.decision_type, c.campaign_type,
                               cust.email as customer_email
                        FROM messages m
                        LEFT JOIN ai_decisions c ON m.decision_id = c.id
                        LEFT JOIN customers cust ON m.customer_id = cust.id
                        WHERE m.id = :campaign_id
                    """),
                    {"campaign_id": str(campaign_id)}
                )
                row = result.fetchone()
            
                if not row:
                    return None
                
                # Synthesize execution data
                return {
                    "id": str(row[0]),
                    "emails_sent": 1 if row[4] == 'email' else 0,  # channel
                    "conversions": 0,  # Would come from conversion tracking
                    "revenue_generated": 0,  # Would come from attribution
                    "baseline_revenue": 0,  # Would come from historical data
                    "email_opens": 0,  # Would come from tracking
                    "email_clicks": 0,  # Would come from tracking
                    "cost": 0.05,  # Fixed cost assumption
                    "avg_order_value": 0,  # Would come from order data
                    "repeat_purchases": 0,  # Would come from order tracking
                    "repeat_rate": 0,  # Would come from customer analysis
                    "decision_type": row[7],
                    "campaign_type": row[8],
                    "customer_email": row[9]
                }
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_campaigns_executed_since(since_time: datetime, limit: int = 1000)-> List[Dict[str, Any]]:
        """Get campaigns executed since a specific time"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT m.id, m.store_id, m.customer_id, m.decision_id, m.channel, m.status, m.sent_at,
                               c.decision_type, c.campaign_type,
                               cust.email as customer_email
                        FROM messages m
                        LEFT JOIN ai_decisions c ON m.decision_id = c.id
                        LEFT JOIN customers cust ON m.customer_id = cust.id
                        WHERE m.sent_at >= :since_time
                        ORDER BY m.sent_at DESC
                        LIMIT :limit
                    """),
                    {"since_time": since_time, "limit": limit}
                )
                rows = result.fetchall()
            
                campaigns = []
                for row in rows:
                    campaigns.append({
                        "id": str(row[0]),
                        "store_id": str(row[1]) if row[1] else None,
                        "customer_id": str(row[2]) if row[2] else None,
                        "decision_id": str(row[3]) if row[3] else None,
                        "channel": row[4],
                        "status": row[5],
                        "sent_at": row[6],
                        "decision_type": row[7],
                        "campaign_type": row[8],
                        "customer_email": row[9]
                    })
            
                return campaigns
        return await run_in_threadpool(_sync)

    @staticmethod
    async def schedule_campaign(customer_id: str, store_id: str, scheduled_time: datetime, decision: Dict[str, Any], context_id: str = None, customer_email: str = None, customer_name: str = None)-> Optional[Dict[str, Any]]:
        """Schedule a campaign for future execution"""
        def _sync():
            logger.info(f"[DEBUG] DatabaseService.schedule_campaign START: customer_id={customer_id}, store_id={store_id}, scheduled_time={scheduled_time}, context_id={context_id}")
            logger.info(f"[DEBUG] Decision details: decision_type={decision.get('decision_type')}, campaign_type={decision.get('campaign_type')}, channel={decision.get('channel')}")
        
            with Session(DatabaseService.get_engine()) as session:
                try:
                    logger.info(f"[DEBUG] Inserting into ai_decisions table")
                    decision_result = session.execute(
                        text("""
                            INSERT INTO ai_decisions (context_id, store_id, customer_id, customer_email, customer_name, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at)
                            VALUES (:context_id, :store_id, :customer_id, :customer_email, :customer_name, :decision_type, :campaign_type, :channel, :scheduled_at, :decision_reason, NOW())
                            RETURNING id
                        """),
                        {
                            "context_id": str(context_id) if context_id else None,
                            "store_id": str(store_id),
                            "customer_id": str(customer_id) if customer_id else None,
                            "customer_email": customer_email,
                            "customer_name": customer_name,
                            "decision_type": decision.get('decision_type', 'send'),
                            "campaign_type": decision.get('campaign_type', 'generic'),
                            "channel": decision.get('channel', 'email'),
                            "scheduled_at": scheduled_time,
                            "decision_reason": decision.get('decision_reason', 'Scheduled by AI')
                        }
                    )
                    decision_id = decision_result.fetchone()[0]
                    logger.info(f"[DEBUG] ai_decisions record created: decision_id={decision_id}")
                
                    # Create campaign_execution record for the scheduler to pick up
                    logger.info(f"[DEBUG] Inserting into campaign_execution table")
                    session.execute(
                        text("""
                            INSERT INTO campaign_execution (decision_id, store_id, customer_id, campaign_type, status, scheduled_at, context_id, created_at)
                            VALUES (:decision_id, :store_id, :customer_id, :campaign_type, 'pending', :scheduled_at, :context_id, NOW())
                        """),
                        {
                            "decision_id": str(decision_id),
                            "store_id": str(store_id),
                            "customer_id": str(customer_id),
                            "campaign_type": decision.get('campaign_type', 'generic'),
                            "scheduled_at": scheduled_time,
                            "context_id": str(context_id) if context_id else None
                        }
                    )
                    logger.info(f"[DEBUG] campaign_execution record created")
                
                    session.commit()
                    logger.info(f"[DEBUG] Transaction committed successfully")
                
                    return {
                        "decision_id": str(decision_id),
                        "scheduled_time": scheduled_time,
                        "status": "scheduled"
                    }
                except Exception as e:
                    session.rollback()
                    if "uq_campaign_execution_pending" in str(e):
                        logger.warning(f"Duplicate pending campaign detected by DB constraint for store_id={store_id}, customer_id={customer_id}, campaign_type={decision.get('campaign_type')}. Skipping.")
                        return None
                    logger.error(f"[DEBUG] Error in schedule_campaign: {e}", exc_info=True)
                    raise
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_customer_journey_state(customer_id: str, store_id: str)-> Dict[str, Any]:
        """Get customer journey state from customer_journey_state table"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Query the customer_journey_state table for the current state
                result = session.execute(
                    text("""
                        SELECT customer_id, store_id, current_state, previous_state, 
                               transition_reason, entered_at, updated_at
                        FROM customer_journey_state
                        WHERE customer_id = :customer_id
                          AND store_id = :store_id
                        ORDER BY updated_at DESC
                        LIMIT 1
                    """),
                    {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id)
                    }
                )
                row = result.fetchone()
            
                if row:
                    return {
                        "customer_id": row[0],
                        "store_id": row[1],
                        "current_state": row[2],
                        "previous_state": row[3],
                        "transition_reason": row[4],
                        "entered_at": row[5],
                        "updated_at": row[6]
                    }
            
                # Default state if no record found - return BROWSING as default
                return {
                    "customer_id": customer_id,
                    "store_id": store_id,
                    "current_state": "browsing",
                    "previous_state": None,
                    "transition_reason": "initial_state",
                    "entered_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat()
                }
        return await run_in_threadpool(_sync)

    @staticmethod
    async def update_customer_journey_state(update_data: Dict[str, Any]) -> bool:
        """Update or insert customer journey state"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Check if a record already exists for this customer/store
                check_result = session.execute(
                    text("""
                        SELECT 1 FROM customer_journey_state 
                        WHERE customer_id = :customer_id AND store_id = :store_id
                    """),
                    {
                        "customer_id": str(update_data["customer_id"]),
                        "store_id": str(update_data["store_id"])
                    }
                )
                existing = check_result.fetchone()
            
                if existing:
                    # Update existing record
                    session.execute(
                        text("""
                            UPDATE customer_journey_state 
                            SET current_state = :current_state,
                                previous_state = :previous_state,
                                transition_reason = :transition_reason,
                                entered_at = :entered_at,
                                updated_at = :updated_at
                            WHERE customer_id = :customer_id AND store_id = :store_id
                        """),
                        {
                            "customer_id": str(update_data["customer_id"]),
                            "store_id": str(update_data["store_id"]),
                            "current_state": update_data["current_state"],
                            "previous_state": update_data.get("previous_state"),
                            "transition_reason": update_data.get("transition_reason"),
                            "entered_at": update_data["entered_at"],
                            "updated_at": update_data["updated_at"]
                        }
                    )
                else:
                    # Insert new record
                    session.execute(
                        text("""
                            INSERT INTO customer_journey_state 
                            (customer_id, store_id, current_state, previous_state, transition_reason, entered_at, updated_at)
                            VALUES (:customer_id, :store_id, :current_state, :previous_state, :transition_reason, :entered_at, :updated_at)
                        """),
                        {
                            "customer_id": str(update_data["customer_id"]),
                            "store_id": str(update_data["store_id"]),
                            "current_state": update_data["current_state"],
                            "previous_state": update_data.get("previous_state"),
                            "transition_reason": update_data.get("transition_reason"),
                            "entered_at": update_data["entered_at"],
                            "updated_at": update_data["updated_at"]
                        }
                    )
            
                session.commit()
                return True
        return await run_in_threadpool(_sync)

    @staticmethod
    async def create_customer_journey_state(state_data: Dict[str, Any]) -> bool:
        """Create a new customer journey state record, or update if already exists"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                session.execute(
                    text("""
                        INSERT INTO customer_journey_state 
                        (customer_id, store_id, current_state, previous_state, transition_reason, entered_at, updated_at)
                        VALUES (:customer_id, :store_id, :current_state, :previous_state, :transition_reason, :entered_at, :updated_at)
                        ON CONFLICT (store_id, customer_id) DO UPDATE SET
                            current_state = EXCLUDED.current_state,
                            previous_state = EXCLUDED.previous_state,
                            transition_reason = EXCLUDED.transition_reason,
                            entered_at = EXCLUDED.entered_at,
                            updated_at = EXCLUDED.updated_at
                    """),
                    {
                        "customer_id": str(state_data["customer_id"]),
                        "store_id": str(state_data["store_id"]),
                        "current_state": state_data["current_state"],
                        "previous_state": state_data.get("previous_state"),
                        "transition_reason": state_data.get("transition_reason"),
                        "entered_at": state_data["entered_at"],
                        "updated_at": state_data["updated_at"]
                    }
                )
                session.commit()
                return True
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_customer_events(customer_id: str, limit: int = 50, start_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """Get customer events for behavioral analysis"""
        def _sync():
            import json
            with Session(DatabaseService.get_engine()) as session:
                # Build the SQL query with optional start_time filter
                query = """
                    SELECT id, event_type, occurred_at, payload, created_at
                    FROM events
                    WHERE customer_id = :customer_id
                """
                params = {
                    "customer_id": str(customer_id),
                    "limit": limit
                }
            
                # Add start_time filter if provided
                if start_time:
                    query += " AND occurred_at >= :start_time"
                    params["start_time"] = start_time
            
                query += "\n                    ORDER BY occurred_at DESC\n                    LIMIT :limit"
            
                # Query the events table for customer events
                result = session.execute(
                    text(query),
                    params
                )
                rows = result.fetchall()
            
                events = []
                for row in rows:
                    events.append({
                        "id": str(row[0]),
                        "event_type": row[1],
                        "occurred_at": row[2],
                        "payload": json.loads(row[3]) if row[3] and isinstance(row[3], str) else row[3] if row[3] else {},
                        "created_at": row[4]
                    })
            
                return events
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_customer_orders_after_time(customer_id: str, store_id: str, after_time: datetime)-> List[Dict[str, Any]]:
        """Get customer orders after a specific time"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Query the orders table for customer orders after the specified time
                result = session.execute(
                    text("""
                        SELECT id, external_order_id, total_amount, ordered_at, created_at
                        FROM orders
                        WHERE customer_id = :customer_id AND ordered_at >= :after_time
                        ORDER BY ordered_at DESC
                    """),
                    {
                        "customer_id": str(customer_id),
                        "after_time": after_time
                    }
                )
                rows = result.fetchall()
            
                orders = []
                for row in rows:
                    orders.append({
                        "id": str(row[0]),
                        "external_order_id": row[1],
                        "total_amount": float(row[2]) if row[2] else 0.0,
                        "ordered_at": row[3],
                        "created_at": row[4]
                    })
            
                return orders
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_customer_rfm_score(customer_id: str) -> Optional[Dict[str, Any]]:
        """Get customer RFM score"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Calculate RFM scores based on order data
                result = session.execute(
                    text("""
                        SELECT 
                            MAX(ordered_at) as last_order,
                            COUNT(*as order_count,
                            SUM(total_amount) as total_spent
                        FROM orders
                        WHERE customer_id = :customer_id
                    """),
                    {"customer_id": str(customer_id)}
                )
                row = result.fetchone()
            
                if not row or row[0] is None:  # No orders found
                    return {
                        "recency": 0.0,
                        "frequency": 0.0,
                        "monetary": 0.0,
                        "recency_days": 999,
                        "order_count": 0,
                        "total_spent": 0.0
                    }
            
                last_order_date = row[0]
                order_count = row[1] or 0
                total_spent = row[2] or 0.0
            
                # Calculate recency in days
                recency_days = (datetime.now(timezone.utc) - last_order_date).days
            
                # Calculate normalized RFM scores (0-100 scale)
                # Recency: More recent is better
                recency_score = max(0, min(100, 100 - (recency_days / 365 * 100)))
            
                # Frequency: More orders is better (capped at 50 orders = 100 points)
                frequency_score = min(100, (order_count / 50)* 100)
            
                # Monetary: Higher spending is better (capped at $10000 = 100 points)
                monetary_score = min(100, (total_spent / 10000) * 100)
            
                return {
                    "recency": float(recency_score),
                    "frequency": float(frequency_score),
                    "monetary": float(monetary_score),
                    "recency_days": recency_days,
                    "order_count": int(order_count),
                    "total_spent": float(total_spent)
                }
        return await run_in_threadpool(_sync)

    @staticmethod
    async def create_content_template(template_data: ContentTemplateCreate) -> ContentTemplate:
        """Create a new content template"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO content_templates (campaign_type, subject_tpl, body_tpl)
                        VALUES (:campaign_type, :subject_tpl, :body_tpl)
                        RETURNING id, campaign_type, subject_tpl, body_tpl
                    """),
                    {
                        "campaign_type": template_data.campaign_type,
                        "subject_tpl": template_data.subject_tpl,
                        "body_tpl": template_data.body_tpl
                    }
                )
                session.commit()
                row = result.fetchone()
                return ContentTemplate(
                    id=row[0],
                    campaign_type=row[1],
                    subject_tpl=row[2],
                    body_tpl=row[3]
                )
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_prompt_template(campaign_type: str, tenant_id: int, brand_voice: str = "professional") -> Optional[Dict[str, str]]:
        """Get a prompt template by campaign type and brand voice for AI generation"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # First try to get from ai_prompt_templates (new table with brand voice)
                result = session.execute(
                    text("""
                        SELECT system_prompt, user_template
                        FROM ai_prompt_templates
                        WHERE campaign_type = :campaign_type
                        AND brand_voice = :brand_voice
                    """),
                    {
                        "campaign_type": campaign_type,
                        "brand_voice": brand_voice
                    }
                )
                row = result.fetchone()
                if row:
                    return {
                        "system_prompt": row[0] or "",
                        "user_template": row[1] or ""
                    }
            
                # Fallback to content_templates (old table for backward compatibility)
                result = session.execute(
                    text("""
                        SELECT subject_tpl, body_tpl
                        FROM content_templates
                        WHERE campaign_type = :campaign_type
                    """),
                    {
                        "campaign_type": campaign_type
                    }
                )
                row = result.fetchone()
                if row:
                    return {
                        "subject_template": row[0] or "",
                        "body_template": row[1] or ""
                    }
                return None
        return await run_in_threadpool(_sync)

    # ==================== ANALYTICS OPERATIONS ====================
    
    @staticmethod
    async def create_revenue_attribution(attribution_data: RevenueAttributionCreate)-> RevenueAttribution:
        """Create a new revenue attribution"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO revenue_attributions (order_id, message_id, attributed_amount, attribution_model, attributed_at)
                        VALUES (:order_id, :message_id, :attributed_amount, :attribution_model, :attributed_at)
                        RETURNING id, order_id, message_id, attributed_amount, attribution_model, attributed_at
                    """),
                    {
                        "order_id": str(attribution_data.order_id),
                        "message_id": str(attribution_data.message_id) if attribution_data.message_id else None,
                        "attributed_amount": attribution_data.attributed_amount,
                        "attribution_model": attribution_data.attribution_model,
                        "attributed_at": attribution_data.attributed_at
                    }
                )
                session.commit()
                row = result.fetchone()
                return RevenueAttribution(
                    id=row[0],
                    order_id=row[1],
                    message_id=row[2],
                    attributed_amount=row[3],
                    attribution_model=row[4],
                    attributed_at=row[5]
                )
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_revenue_attribution_by_order(order_id: UUID) -> Optional[RevenueAttribution]:
        """Get revenue attribution for a specific order"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, order_id, message_id, attributed_amount, attribution_model, attributed_at
                        FROM revenue_attributions
                        WHERE order_id = :order_id
                    """),
                    {"order_id": str(order_id)}
                )
                row = result.fetchone()
                if row:
                    return RevenueAttribution(
                        id=row[0],
                        order_id=row[1],
                        message_id=row[2],
                        attributed_amount=row[3],
                        attribution_model=row[4],
                        attributed_at=row[5]
                    )
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_revenue_by_message(message_id: UUID)-> float:
        """Get total attributed revenue for a specific message"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT SUM(attributed_amount) as total_revenue
                        FROM revenue_attributions
                        WHERE message_id = :message_id
                    """),
                    {"message_id": str(message_id)}
                )
                row = result.fetchone()
                return float(row[0] or 0.0)
        return await run_in_threadpool(_sync)

    @staticmethod
    async def calculate_revenue_attribution(order_id: UUID, customer_id: str, message_ids: List[str])-> Dict[str, Any]:
        """Calculate revenue attribution for an order based on associated messages"""
        def _sync():
            # Implementation of attribution logic based on timing and customer journey
            # For now, implementing a simple last-touch attribution model
        
            # Get all messages sent to this customer before the order was placed
            with Session(DatabaseService.get_engine()) as session:
                # First, get the order timestamp
                order_result = session.execute(
                    text("""
                        SELECT ordered_at FROM orders WHERE id = :order_id
                    """),
                    {"order_id": str(order_id)}
                )
                order_row = order_result.fetchone()
                if not order_row:
                    return {"error": "Order not found"}
            
                order_time = order_row[0]
            
                # Get all messages sent to this customer before the order
                messages_result = session.execute(
                    text("""
                        SELECT id, created_at, decision_id
                        FROM messages
                        WHERE customer_id = :customer_id
                        AND created_at <= :order_time
                        AND id = ANY(CAST(:message_ids AS uuid[]))
                        ORDER BY created_at DESC
                        LIMIT 1  -- Last touch attribution
                    """),
                    {
                        "customer_id": str(customer_id),
                        "order_time": order_time,
                        "message_ids": message_ids
                    }
                )
            
                message_row = messages_result.fetchone()
                if not message_row:
                    return {"error": "No qualifying messages found for attribution"}
            
                # Calculate attributed amount (for now, using full order amount)
                order_result = session.execute(
                    text("""
                        SELECT total_amount FROM orders WHERE id = :order_id
                    """),
                    {"order_id": str(order_id)}
                )
                order_amount_row = order_result.fetchone()
                if not order_amount_row:
                    return {"error": "Could not retrieve order amount"}
            
                attributed_amount = float(order_amount_row[0])
            
                return {
                    "order_id": str(order_id),
                    "message_id": str(message_row[0]),
                    "attributed_amount": attributed_amount,
                    "attribution_model": "last_touch",
                    "calculated_at": datetime.now(timezone.utc).isoformat()
                }
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_attribution_report(store_id: str, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Generate attribution report for a store within a date range"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Total revenue attributed to AI campaigns
                revenue_result = session.execute(
                    text("""
                        SELECT SUM(ra.attributed_amount) as total_attribution,
                               COUNT(DISTINCT ra.order_id) as attributed_orders,
                               COUNT(DISTINCT ra.message_id) as attributed_messages
                        FROM revenue_attributions ra
                        JOIN messages m ON ra.message_id = m.id
                        WHERE m.store_id = :store_id
                        AND ra.attributed_at BETWEEN :start_date AND :end_date
                    """),
                    {
                        "store_id": str(store_id),
                        "start_date": start_date,
                        "end_date": end_date
                    }
                )
                revenue_row = revenue_result.fetchone()
            
                total_attribution = float(revenue_row[0] or 0.0) if revenue_row else 0.0
                attributed_orders = int(revenue_row[1] or 0) if revenue_row else 0
                attributed_messages = int(revenue_row[2] or 0) if revenue_row else 0
            
                # Total orders in the period for conversion rate
                orders_result = session.execute(
                    text("""
                        SELECT COUNT(*) as total_orders
                        FROM orders o
                        JOIN customers c ON o.customer_id = c.id
                        JOIN messages m ON c.id = m.customer_id
                        WHERE m.store_id = :store_id
                        AND o.ordered_at BETWEEN :start_date AND :end_date
                    """),
                    {
                        "store_id": str(store_id),
                        "start_date": start_date,
                        "end_date": end_date
                    }
                )
                orders_row = orders_result.fetchone()
                total_orders = int(orders_row[0] or 0) if orders_row else 0
            
                conversion_rate = (attributed_orders / total_orders * 100) if total_orders > 0 else 0
            
                return {
                    "period_start": start_date.isoformat(),
                    "period_end": end_date.isoformat(),
                    "total_attribution": total_attribution,
                    "attributed_orders": attributed_orders,
                    "total_orders": total_orders,
                    "conversion_rate_percent": round(conversion_rate, 2),
                    "attributed_messages": attributed_messages,
                    "report_generated_at": datetime.now(timezone.utc).isoformat()
                }
        return await run_in_threadpool(_sync)

    # ==================== SYSTEM OPERATIONS ====================
    
    @staticmethod
    async def health_check() -> Dict[str, Any]:
        """Health check for database connectivity"""
        def _sync():
            try:
                with Session(DatabaseService.get_engine()) as session:
                    result = session.execute(text("SELECT 1"))
                    result.fetchone()
                    return {"status": "healthy", "database": "connected"}
            except Exception as e:
                logger.error(f"Database health check failed: {str(e)}")
                return {"status": "unhealthy", "database": "disconnected", "error": str(e)}
        return await run_in_threadpool(_sync)

    @staticmethod
    async def campaign_execution_health_check(store_id: UUID = None) -> Dict[str, Any]:
        def _sync():
            issues = []
            with Session(DatabaseService.get_engine()) as session:
                store_filter = f"AND ce.store_id = '{store_id}'" if store_id else ""

                result = session.execute(text(f"""
                    SELECT ce.id, ce.store_id, ce.customer_id, ce.status
                    FROM campaign_execution ce
                    WHERE ce.status = 'completed' AND ce.message_id IS NULL
                    {store_filter}
                    LIMIT 100
                """))
                orphaned = [{"id": str(r[0]), "store_id": str(r[1]), "customer_id": str(r[2]), "status": r[3]} for r in result.fetchall()]
                if orphaned:
                    issues.append({
                        "check": "completed_executions_without_message",
                        "severity": "high",
                        "count": len(orphaned),
                        "description": "Completed campaign executions with NULL message_id",
                        "affected_ids": [o["id"] for o in orphaned[:20]]
                    })

                result = session.execute(text(f"""
                    SELECT ce1.id, ce1.store_id, ce1.customer_id, ce1.campaign_type, ce1.status
                    FROM campaign_execution ce1
                    INNER JOIN campaign_execution ce2
                        ON ce1.store_id = ce2.store_id
                        AND ce1.customer_id = ce2.customer_id
                        AND ce1.campaign_type = ce2.campaign_type
                        AND ce1.id < ce2.id
                        AND ce1.status = 'pending' AND ce2.status = 'pending'
                    WHERE 1=1 {store_filter.replace('ce.', 'ce1.')}
                    LIMIT 200
                """))
                duplicates = [{"id": str(r[0]), "store_id": str(r[1]), "customer_id": str(r[2]), "campaign_type": r[3], "status": r[4]} for r in result.fetchall()]
                if duplicates:
                    seen = set()
                    unique_duplicates = []
                    for d in duplicates:
                        if d["id"] not in seen:
                            seen.add(d["id"])
                            unique_duplicates.append(d)
                    issues.append({
                        "check": "duplicate_pending_campaigns",
                        "severity": "medium",
                        "count": len(unique_duplicates),
                        "description": "Duplicate pending campaigns (same type + customer + store)",
                        "affected_ids": [d["id"] for d in unique_duplicates[:20]]
                    })

                stuck_threshold = "INTERVAL '30 minutes'"
                result = session.execute(text(f"""
                    SELECT ce.id, ce.store_id, ce.customer_id, ce.campaign_type, ce.status,
                           ce.executed_at, ce.created_at
                    FROM campaign_execution ce
                    WHERE ce.status = 'processing'
                    AND (ce.executed_at IS NOT NULL AND ce.executed_at < NOW() - {stuck_threshold}
                         OR ce.executed_at IS NULL AND ce.created_at < NOW() - {stuck_threshold})
                    {store_filter}
                    LIMIT 100
                """))
                stuck_processing = [{"id": str(r[0]), "store_id": str(r[1]), "customer_id": str(r[2]), "campaign_type": r[3], "status": r[4]} for r in result.fetchall()]
                if stuck_processing:
                    issues.append({
                        "check": "stuck_processing_campaigns",
                        "severity": "high",
                        "count": len(stuck_processing),
                        "description": "Campaigns stuck in 'processing' status for over 30 minutes (likely crashed during execution)",
                        "affected_ids": [s["id"] for s in stuck_processing[:20]]
                    })

                result = session.execute(text("""
                    SELECT id, store_id FROM ai_contexts WHERE store_id IS NULL
                    LIMIT 100
                """))
                null_store = [{"id": str(r[0]), "store_id": str(r[1])} for r in result.fetchall()]
                if null_store:
                    issues.append({
                        "check": "ai_contexts_null_store_id",
                        "severity": "high",
                        "count": len(null_store),
                        "description": "AI contexts with NULL store_id (should be prevented by NOT NULL constraint)",
                        "affected_ids": [n["id"] for n in null_store[:20]]
                    })

                result = session.execute(text(f"""
                    SELECT m.id, m.store_id, m.customer_id, m.channel, m.status
                    FROM messages m
                    WHERE m.subject IS NULL AND m.content IS NULL AND m.is_ai_generated = FALSE
                    AND m.status = 'sent'
                    {store_filter.replace('ce.', 'm.')}
                    LIMIT 100
                """))
                empty_messages = [{"id": str(r[0]), "store_id": str(r[1]), "customer_id": str(r[2]), "channel": r[3], "status": r[4]} for r in result.fetchall()]
                if empty_messages:
                    issues.append({
                        "check": "sent_messages_without_content",
                        "severity": "medium",
                        "count": len(empty_messages),
                        "description": "Sent messages with no subject, content, or is_ai_generated flag",
                        "affected_ids": [e["id"] for e in empty_messages[:20]]
                    })

            return {
                "status": "issues_found" if issues else "healthy",
                "total_issues": len(issues),
                "issues": issues,
                "checked_at": datetime.now(timezone.utc).isoformat()
            }
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_table_counts() -> Dict[str, int]:
        """Get counts for all major tables"""
        def _sync():
            tables = [
                'tenants', 'stores', 'customers', 'products', 'orders',
                'events', 'ai_contexts', 'ai_decisions',
                'messages', 'revenue_attributions'
            ]
        
            counts = {}
            with Session(DatabaseService.get_engine()) as session:
                for table in tables:
                    try:
                        result = session.execute(text(f"SELECT COUNT(*) FROM {table}"))
                        count = result.fetchone()[0]
                        counts[table] = count
                    except Exception as e:
                        counts[table] = f"Error: {str(e)}"
        
            return counts
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_database_stats() -> Dict[str, Any]:
        """Get comprehensive database statistics"""
        return {
            "health": await DatabaseService.health_check(),
            "table_counts": await DatabaseService.get_table_counts(),
            "schema_version": "PRD-compliant",
            "last_updated": datetime.now(timezone.utc).isoformat()
        }
    
    @staticmethod
    def _get_store_revenue_analytics_sync(store_id: str, time_range: str = "30days") -> Dict[str, Any]:
        _t0 = time.perf_counter()
        cache_key = f"revenue:{store_id}:{time_range}"
        cached = DatabaseService._get_cached(cache_key)
        if cached is not None:
            _total_ms = (time.perf_counter() - _t0) * 1000
            logger.info(f"[PERF-DB] revenue_analytics: cache_hit, total={_total_ms:.1f}ms, store={store_id}")
            return cached
        with Session(DatabaseService.get_engine()) as session:
            from datetime import timedelta
            
            now = datetime.now(timezone.utc)
            today = now.replace(hour=0, minute=0, second=0, microsecond=0)
            if time_range == "today":
                start_date = today
            elif time_range == "7days":
                start_date = today - timedelta(days=7)
            else:  # 30days
                start_date = today - timedelta(days=30)
            
            period_duration = now - start_date
            prev_start_date = start_date - period_duration
            
            _t1 = time.perf_counter()
            result = session.execute(
                _get_prepared("revenue_analytics", """
                    WITH current_period_revenue AS (
                        SELECT 
                            COALESCE(SUM(ra.attributed_amount), 0) as total_attribution,
                            COUNT(DISTINCT ra.order_id) as attributed_orders
                        FROM revenue_attributions ra
                        WHERE ra.store_id = :store_id
                        AND ra.attributed_at >= :start_date
                    ),
                    current_period_messages AS (
                        SELECT COUNT(*) as total_messages
                        FROM messages
                        WHERE store_id = :store_id
                        AND sent_at >= :start_date
                    ),
                    top_campaigns AS (
                        SELECT 
                            ad.campaign_type as campaign_id,
                            SUM(ra.attributed_amount) as revenue,
                            COUNT(ra.order_id) as attributed_orders
                        FROM revenue_attributions ra
                        JOIN messages m ON ra.message_id = m.id
                        JOIN ai_decisions ad ON m.decision_id = ad.id
                        WHERE ra.store_id = :store_id
                        AND ra.attributed_at >= :start_date
                        GROUP BY ad.campaign_type
                        ORDER BY SUM(ra.attributed_amount) DESC
                        LIMIT 5
                    ),
                    current_period_orders AS (
                        SELECT 
                            COUNT(o.id) as total_orders,
                            COALESCE(SUM(o.total_amount), 0) as total_revenue
                        FROM orders o
                        WHERE o.store_id = :store_id
                        AND o.created_at >= :start_date
                    ),
                    previous_period_revenue AS (
                        SELECT COALESCE(SUM(ra.attributed_amount), 0) as prev_revenue
                        FROM revenue_attributions ra
                        WHERE ra.store_id = :store_id
                        AND ra.attributed_at >= :prev_start_date
                        AND ra.attributed_at < :start_date
                    ),
                    previous_period_messages AS (
                        SELECT COUNT(*) as prev_messages
                        FROM messages
                        WHERE store_id = :store_id
                        AND sent_at >= :prev_start_date
                        AND sent_at < :start_date
                    ),
                    previous_period_orders AS (
                        SELECT COUNT(DISTINCT ra.order_id) as prev_orders
                        FROM revenue_attributions ra
                        WHERE ra.store_id = :store_id
                        AND ra.attributed_at >= :prev_start_date
                        AND ra.attributed_at < :start_date
                    )
                    SELECT 
                        cpr.total_attribution,
                        cpr.attributed_orders,
                        cpm.total_messages,
                        cpo.total_orders,
                        cpo.total_revenue,
                        ppr.prev_revenue,
                        ppm.prev_messages,
                        ppo.prev_orders,
                        tc.campaign_id,
                        tc.revenue as campaign_revenue,
                        tc.attributed_orders as campaign_orders
                    FROM current_period_revenue cpr
                    CROSS JOIN current_period_messages cpm
                    CROSS JOIN current_period_orders cpo
                    CROSS JOIN previous_period_revenue ppr
                    CROSS JOIN previous_period_messages ppm
                    CROSS JOIN previous_period_orders ppo
                    LEFT JOIN top_campaigns tc ON true
                """),
                {
                    "store_id": str(store_id),
                    "start_date": start_date,
                    "prev_start_date": prev_start_date
                }
            )
            
            rows = result.fetchall()
            _t2 = time.perf_counter()
            _sql_ms = (_t2 - _t1) * 1000
            
            if rows:
                first_row = rows[0]
                total_attribution = float(first_row[0] or 0.0)
                attributed_orders = int(first_row[1] or 0)
                total_messages = int(first_row[2] or 0)
                total_orders = int(first_row[3] or 0)
                total_revenue = float(first_row[4] or 0.0)
                prev_revenue = float(first_row[5] or 0.0)
                prev_messages = int(first_row[6] or 0)
                prev_orders = int(first_row[7] or 0)
            else:
                total_attribution = attributed_orders = total_messages = 0
                total_orders = total_revenue = prev_revenue = 0
                prev_messages = prev_orders = 0
            
            # Extract top campaigns from all rows
            top_performing_campaigns = []
            for row in rows:
                if row[8]:  # campaign_id is not null
                    top_performing_campaigns.append({
                        "campaign_id": row[8],
                        "revenue": float(row[9] or 0.0),
                        "attributed_orders": int(row[10] or 0)
                    })
            
            # Calculate derived metrics
            baseline_revenue = total_revenue - total_attribution
            revenue_lift = total_attribution
            attribution_rate = (total_attribution / total_revenue * 100) if total_revenue > 0 else 0
            estimated_cost = total_messages * 0.01
            roi = (total_attribution / estimated_cost) if estimated_cost > 0 else 0
            
            # Previous period metrics
            prev_conversion_rate = (prev_orders / prev_messages * 100) if prev_messages > 0 else 0
            prev_revenue_per_recipient = prev_revenue / prev_messages if prev_messages > 0 else 0
            prev_estimated_cost = prev_messages * 0.01
            prev_roi = (prev_revenue / prev_estimated_cost) if prev_estimated_cost > 0 else 0
            
            # Current period metrics
            conversion_rate = (attributed_orders / total_messages * 100) if total_messages > 0 else 0
            revenue_per_recipient = total_attribution / total_messages if total_messages > 0 else 0
            
            # Calculate change percentages
            revenue_change = round(((total_attribution - prev_revenue) / prev_revenue * 100), 1) if prev_revenue > 0 else None
            roi_change = round(((roi - prev_roi) / prev_roi * 100), 1) if prev_roi > 0 else None
            conversion_rate_change = round(((conversion_rate - prev_conversion_rate) / prev_conversion_rate * 100), 1) if prev_conversion_rate > 0 else None
            revenue_per_recipient_change = round(((revenue_per_recipient - prev_revenue_per_recipient) / prev_revenue_per_recipient * 100), 1) if prev_revenue_per_recipient > 0 else None
            
            result = {
                "store_id": store_id,
                "period": time_range,
                "total_revenue": total_revenue,
                "attributed_revenue": total_attribution,
                "revenue_change": revenue_change,
                "baseline_revenue": baseline_revenue,
                "revenue_lift": revenue_lift,
                "attribution_rate": round(attribution_rate, 2),
                "total_messages_sent": total_messages,
                "attributed_orders": attributed_orders,
                "roi": round(roi, 1),
                "roi_change": roi_change,
                "conversion_rate": round(conversion_rate, 1),
                "conversion_rate_change": conversion_rate_change,
                "revenue_per_recipient": round(revenue_per_recipient, 2),
                "revenue_per_recipient_change": revenue_per_recipient_change,
                "top_performing_campaigns": top_performing_campaigns,
                "generated_at": datetime.now(timezone.utc).isoformat()
            }
            _total_ms = (time.perf_counter() - _t0) * 1000
            logger.info(f"[PERF-DB] revenue_analytics: cache_miss, total={_total_ms:.1f}ms, sql={_sql_ms:.1f}ms, processing={_total_ms - _sql_ms:.1f}ms, store={store_id}")
            DatabaseService._set_cached(cache_key, result)
            return result

    @staticmethod
    async def get_store_revenue_analytics(store_id: str, time_range: str = "30days") -> Dict[str, Any]:
        """Get revenue analytics for a specific store

        OPTIMIZED: Uses run_in_threadpool to prevent blocking the event loop.

        Args:
            store_id: The store UUID
            time_range: 'today', '7days', or '30days'
        """
        return await run_in_threadpool(
            DatabaseService._get_store_revenue_analytics_sync,
            store_id,
            time_range
        )

    @staticmethod
    def _get_campaign_performance_sync(store_id: str, time_range: str = "30days")-> List[Dict[str, Any]]:
        _t0 = time.perf_counter()
        cache_key = f"campaign_perf:{store_id}:{time_range}"
        cached = DatabaseService._get_cached(cache_key)
        if cached is not None:
            _total_ms = (time.perf_counter() - _t0) * 1000
            logger.info(f"[PERF-DB] campaign_performance: cache_hit, total={_total_ms:.1f}ms, store={store_id}")
            return cached
        with Session(DatabaseService.get_engine()) as session:
            from datetime import timedelta

            now = datetime.now(timezone.utc)
            today = now.replace(hour=0, minute=0, second=0, microsecond=0)
            if time_range == "today":
                start_date = today
            elif time_range == "7days":
                start_date = today - timedelta(days=7)
            else:  # 30days
                start_date = today - timedelta(days=30)

            try:
                _t1 = time.perf_counter()
                result = session.execute(
                    _get_prepared("campaign_performance", """
                        SELECT
                            COALESCE(ad.campaign_type, 'default') as campaign_type,
                            COUNT(m.id) as emails_sent,
                            COUNT(ra.order_id) as conversions,
                            COALESCE(SUM(ra.attributed_amount), 0) as revenue_generated,
                            COUNT(DISTINCT CASE WHEN m.status = 'opened' THEN m.id END) as email_opens,
                            COUNT(DISTINCT CASE WHEN m.status = 'clicked' THEN m.id END) as email_clicks
                        FROM messages m
                        LEFT JOIN ai_decisions ad ON m.decision_id = ad.id
                        LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                        WHERE m.store_id = :store_id
                        AND m.sent_at >= :start_date
                        GROUP BY COALESCE(ad.campaign_type, 'default')
                        ORDER BY revenue_generated DESC
                    """),
                    {"store_id": str(store_id), "start_date": start_date}
                )
                
                rows = result.fetchall()
                _t2 = time.perf_counter()
                _sql_ms = (_t2 - _t1) * 1000
                
                performance_metrics = []
                for row in rows:
                    emails_sent = int(row[1])
                    revenue_generated = float(row[3])
                    conversions = int(row[2])
                    campaign_performance = {
                        "campaign_type": row[0],
                        "emails_sent": emails_sent,
                        "conversions": conversions,
                        "revenue_generated": revenue_generated,
                        "email_opens": int(row[4] or 0),
                        "email_clicks": int(row[5] or 0),
                        "conversion_rate": round((conversions / emails_sent * 100) if emails_sent > 0 else 0, 2),
                        "roi": round((revenue_generated / (emails_sent * 0.05)) if emails_sent > 0 else 0, 2)
                    }
                    performance_metrics.append(campaign_performance)
                
                if not performance_metrics:
                    performance_metrics = [
                        {
                            "campaign_type": "default",
                            "emails_sent": 0,
                            "conversions": 0,
                            "revenue_generated": 0.0,
                            "email_opens": 0,
                            "email_clicks": 0,
                            "conversion_rate": 0.0,
                            "roi": 0.0
                        }
                    ]
                
                _total_ms = (time.perf_counter() - _t0) * 1000
                logger.info(f"[PERF-DB] campaign_performance: cache_miss, total={_total_ms:.1f}ms, sql={_sql_ms:.1f}ms, processing={_total_ms - _sql_ms:.1f}ms, store={store_id}")
                DatabaseService._set_cached(cache_key, performance_metrics)
                return performance_metrics
            except Exception as e:
                print(f"Error in get_campaign_performance: {e}")
                raise

    @staticmethod
    async def get_campaign_performance(store_id: str, time_range: str = "30days")-> List[Dict[str, Any]]:
        """Get campaign performance metrics for a specific store

        OPTIMIZED: Uses run_in_threadpool to prevent blocking the event loop.
        """
        return await run_in_threadpool(
            DatabaseService._get_campaign_performance_sync,
            store_id,
            time_range
        )

    @staticmethod
    def _get_next_actions_sync(store_id: str)-> List[str]:
        """Get next AI actions for a specific store"""
        with Session(DatabaseService.get_engine()) as session:
            # Query for pending decisions or recommendations
            # This could be based on recent events, customer behavior, etc.
            result = session.execute(
                text("""
                    SELECT DISTINCT ON (ad.decision_type) ad.decision_type
                    FROM ai_decisions ad
                    JOIN messages m ON ad.id = m.decision_id
                    WHERE m.store_id = :store_id
                    AND m.status IN ('pending', 'scheduled')
                    ORDER BY ad.decision_type, ad.created_at DESC
                    LIMIT 5
                """),
                {"store_id": str(store_id)}
            )
            
            rows = result.fetchall()
            
            # Convert decision types to action descriptions
            next_actions = []
            for row in rows:
                decision_type = row[0]
                action_description = f"Execute {decision_type.replace('_', ' ')} action"
                next_actions.append(action_description)
            
            # If no pending actions, suggest some default actions
            if not next_actions:
                next_actions = [
                    "Analyze recent customer events",
                    "Optimize campaign targeting",
                    "Review customer segments",
                    "Update content templates",
                    "Adjust frequency caps"
                ]
            
            return next_actions

    @staticmethod
    async def get_next_actions(store_id: str)-> List[str]:
        """Get next AI actions for a specific store

        OPTIMIZED: Uses run_in_threadpool to prevent blocking the event loop.
        """
        return await run_in_threadpool(
            DatabaseService._get_next_actions_sync,
            store_id
        )

    @staticmethod
    def _get_store_metrics_sync(store_id: str, time_range: str = "30days") -> Dict[str, Any]:
        """Get store metrics for a specific store in dashboard-compatible format

        Uses pre-aggregated data from store_metrics_daily for better performance.
        Falls back to real-time aggregation if daily metrics not available.

        Args:
            store_id: The store UUID
            time_range: 'today', '7days', or '30days'
        """
        from datetime import timedelta
        from app.services.metrics_aggregation_service import MetricsAggregationService, get_store_local_date

        try:
            with Session(DatabaseService.get_engine()) as tz_session:
                from app.services.metrics_aggregation_service import _get_store_timezone
                store_tz_name = _get_store_timezone(UUID(store_id), tz_session)
                store_tz = ZoneInfo(store_tz_name)
                store_today = get_store_local_date(UUID(store_id), tz_session)
                start_of_today = datetime.combine(store_today, datetime.min.time(), tzinfo=store_tz)
        except Exception:
            store_today = datetime.now(timezone.utc).date()
            start_of_today = datetime.combine(store_today, datetime.min.time(), tzinfo=timezone.utc)

        if time_range == "today":
            start_date = store_today
        elif time_range == "7days":
            start_date = store_today - timedelta(days=7)
        else:
            start_date = store_today - timedelta(days=30)

        end_date = store_today
        
        try:
            # Try to use pre-aggregated daily metrics first
            aggregated = MetricsAggregationService.get_aggregated_metrics(
                store_id=UUID(store_id),
                start_date=start_date,
                end_date=end_date
            )
            
            messages_count = aggregated["messages_sent"]
            total_revenue = float(aggregated["revenue_attributed"])
            attributed_orders = messages_count  # Estimate based on messages
            ai_cost = float(aggregated["ai_cost_incurred"])
            
            # Calculate metrics using actual cost data
            conversion_rate = 5.0 if messages_count > 0 else 0  # Default estimate
            revenue_per_recipient = total_revenue / messages_count if messages_count > 0 else 0
            roi = aggregated["roi"] if ai_cost > 0 else 0
            
            use_pre_aggregated = True
            
        except Exception as e:
            # Fall back to real-time aggregation
            logger.warning(f"Failed to get pre-aggregated metrics, falling back: {e}")
            use_pre_aggregated = False
            
            with Session(DatabaseService.get_engine()) as session:
                from app.services.metrics_aggregation_service import _get_store_timezone
                from zoneinfo import ZoneInfo

                store_tz_name = _get_store_timezone(UUID(store_id), session)
                store_tz = ZoneInfo(store_tz_name)
                start_of_today = datetime.combine(store_today, datetime.min.time(), tzinfo=store_tz)

                if time_range == "today":
                    start_datetime = start_of_today
                elif time_range == "7days":
                    start_datetime = start_of_today - timedelta(days=7)
                else:
                    start_datetime = start_of_today - timedelta(days=30)
                
                # Get messages sent in period
                messages_result = session.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM messages
                        WHERE store_id = :store_id
                        AND sent_at >= :start_date
                    """),
                    {"store_id": str(store_id), "start_date": start_datetime}
                )
                messages_count = messages_result.scalar_one_or_none() or 0
                
                # Get attributed revenue for period
                revenue_result = session.execute(
                    text("""
                        SELECT COALESCE(SUM(ra.attributed_amount), 0)
                        FROM revenue_attributions ra
                        JOIN messages m ON ra.message_id = m.id
                        WHERE m.store_id = :store_id
                        AND ra.attributed_at >= :start_date
                    """),
                    {"store_id": str(store_id), "start_date": start_datetime}
                )
                total_revenue = float(revenue_result.scalar_one_or_none() or 0)
                
                # Get attributed orders count
                orders_result = session.execute(
                    text("""
                        SELECT COUNT(DISTINCT ra.order_id)
                        FROM revenue_attributions ra
                        JOIN messages m ON ra.message_id = m.id
                        WHERE m.store_id = :store_id
                        AND ra.attributed_at >= :start_date
                    """),
                    {"store_id": str(store_id), "start_date": start_datetime}
                )
                attributed_orders = orders_result.scalar_one_or_none() or 0
                
                # Calculate metrics
                conversion_rate = (attributed_orders / messages_count * 100) if messages_count > 0 else 0
                revenue_per_recipient = total_revenue / messages_count if messages_count > 0 else 0
                estimated_cost = messages_count * 0.01
                roi = (total_revenue / estimated_cost) if estimated_cost > 0 else 0
        
        # Get previous period data for change calculations
        period_days = 1 if time_range == "today" else (7 if time_range == "7days" else 30)
        prev_start_date = start_date - timedelta(days=period_days)
        prev_end_date = start_date - timedelta(days=1)
        
        try:
            # Try to get previous period from pre-aggregated data
            prev_aggregated = MetricsAggregationService.get_aggregated_metrics(
                store_id=UUID(store_id),
                start_date=prev_start_date,
                end_date=prev_end_date
            )
            
            prev_revenue = float(prev_aggregated["revenue_attributed"])
            prev_messages_count = prev_aggregated["messages_sent"]
            prev_ai_cost = float(prev_aggregated["ai_cost_incurred"])
            
            prev_conversion_rate = 5.0 if prev_messages_count > 0 else 0
            prev_revenue_per_recipient = prev_revenue / prev_messages_count if prev_messages_count > 0 else 0
            prev_roi = prev_aggregated["roi"] if prev_ai_cost > 0 else 0
            
        except Exception:
            # No previous period data available
            prev_revenue = 0
            prev_messages_count = 0
            prev_conversion_rate = 0
            prev_revenue_per_recipient = 0
            prev_roi = 0
        
        # Calculate changes - return None if there's no previous period data
        revenue_change = round(((total_revenue - prev_revenue) / prev_revenue * 100), 1) if prev_revenue > 0 else None
        roi_change = round(((roi - prev_roi) / prev_roi * 100), 1) if prev_roi > 0 else None
        revenue_per_recipient_change = round(((revenue_per_recipient - prev_revenue_per_recipient) / prev_revenue_per_recipient * 100), 1) if prev_revenue_per_recipient > 0 else None
        conversion_rate_change = round(((conversion_rate - prev_conversion_rate) / prev_conversion_rate * 100), 1) if prev_conversion_rate > 0 else None
        
        # Get active campaigns count from real-time data
        with Session(DatabaseService.get_engine()) as session:
            campaigns_result = session.execute(
                text("""
                    SELECT COUNT(DISTINCT campaign_type)
                    FROM ai_decisions
                    WHERE store_id = :store_id
                    AND created_at >= :start_date
                """),
                {"store_id": str(store_id), "start_date": start_of_today - timedelta(days=period_days)}
            )
            active_campaigns = campaigns_result.scalar_one_or_none() or 0
        
        # Format metrics for frontend
        metrics = {
            "revenue": round(total_revenue, 2),
            "revenueChange": revenue_change,
            "roi": round(roi, 1),
            "roiChange": roi_change,
            "revenuePerRecipient": round(revenue_per_recipient, 2),
            "revenuePerRecipientChange": revenue_per_recipient_change,
            "conversionRate": round(conversion_rate, 1),
            "conversionRateChange": conversion_rate_change,
            "messagesSent": int(messages_count),
            "attributedOrders": int(attributed_orders),
            "activeCampaigns": int(active_campaigns),
            "storeId": store_id,
            "timeRange": time_range,
            "dataSource": "pre_aggregated" if use_pre_aggregated else "real_time",
            "generated_at": datetime.now(timezone.utc).isoformat()
        }
        
        return metrics

    @staticmethod
    async def get_store_metrics(store_id: str, time_range: str = "30days") -> Dict[str, Any]:
        """Get store metrics for a specific store in dashboard-compatible format

        OPTIMIZED: Uses run_in_threadpool to prevent blocking the event loop.
        """
        return await run_in_threadpool(
            DatabaseService._get_store_metrics_sync,
            store_id,
            time_range
        )

    @staticmethod
    def _get_performance_chart_sync(store_id: str, time_range: str = "30days") -> List[Dict[str, Any]]:
        _t0 = time.perf_counter()
        cache_key = f"perf_chart:{store_id}:{time_range}"
        cached = DatabaseService._get_cached(cache_key)
        if cached is not None:
            _total_ms = (time.perf_counter() - _t0) * 1000
            logger.info(f"[PERF-DB] performance_chart: cache_hit, total={_total_ms:.1f}ms, store={store_id}")
            return cached
        with Session(DatabaseService.get_engine()) as session:
            from datetime import timedelta
            from app.services.metrics_aggregation_service import _get_store_timezone
            from zoneinfo import ZoneInfo

            store_tz_name = _get_store_timezone(UUID(store_id), session)
            store_tz = ZoneInfo(store_tz_name)

            now = datetime.now(timezone.utc)
            now_store = now.astimezone(store_tz)
            today_store = now_store.replace(hour=0, minute=0, second=0, microsecond=0)

            if time_range == "today":
                start_date = today_store
                
                # Query 1: Get emails sent grouped by 10-minute buckets
                emails_result = session.execute(
                    _get_prepared("perf_chart_today_emails", """
                        SELECT 
                            date_trunc('hour', sent_at AT TIME ZONE :tz) + 
                                interval '10 min' * (extract(minute from sent_at AT TIME ZONE :tz)::int / 10) as time_bucket,
                            COUNT(*) as emails
                        FROM messages
                        WHERE store_id = :store_id
                        AND sent_at >= :start_date
                        AND sent_at < :end_date
                        GROUP BY time_bucket
                        ORDER BY time_bucket
                    """),
                    {"store_id": str(store_id), "start_date": start_date, "end_date": now_store, "tz": store_tz_name}
                )
                emails_by_bucket = {row[0]: row[1] for row in emails_result.fetchall()}
                
                revenue_result = session.execute(
                    _get_prepared("perf_chart_today_revenue", """
                        SELECT 
                            date_trunc('hour', ra.attributed_at AT TIME ZONE :tz) + 
                                interval '10 min' * (extract(minute from ra.attributed_at AT TIME ZONE :tz)::int / 10) as time_bucket,
                            COALESCE(SUM(ra.attributed_amount), 0) as revenue
                        FROM revenue_attributions ra
                        WHERE ra.store_id = :store_id
                        AND ra.attributed_at >= :start_date
                        AND ra.attributed_at < :end_date
                        GROUP BY time_bucket
                        ORDER BY time_bucket
                    """),
                    {"store_id": str(store_id), "start_date": start_date, "end_date": now_store, "tz": store_tz_name}
                )
                revenue_by_bucket = {row[0]: float(row[1]) for row in revenue_result.fetchall()}

                data_points = []
                for minute_offset in range(0, 24 * 60, 10):
                    period_start = start_date + timedelta(minutes=minute_offset)
                    hour = minute_offset // 60
                    minute = minute_offset % 60
                    time_label = f"{hour:02d}:{minute:02d}"

                    emails = emails_by_bucket.get(period_start, 0)
                    revenue = revenue_by_bucket.get(period_start, 0.0)

                    data_points.append({
                        "time": time_label,
                        "revenue": round(revenue, 2),
                        "emails": int(emails)
                    })

            elif time_range == "7days":
                start_date = today_store - timedelta(days=6)
                day_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

                emails_result = session.execute(
                    _get_prepared("perf_chart_7d_emails", """
                        SELECT 
                            date_trunc('day', sent_at AT TIME ZONE :tz) as day_bucket,
                            COUNT(*) as emails
                        FROM messages
                        WHERE store_id = :store_id
                        AND sent_at >= :start_date
                        AND sent_at < :end_date
                        GROUP BY day_bucket
                        ORDER BY day_bucket
                    """),
                    {"store_id": str(store_id), "start_date": start_date, "end_date": now_store, "tz": store_tz_name}
                )
                emails_by_day = {row[0].date() if row[0] else None: row[1] for row in emails_result.fetchall()}

                revenue_result = session.execute(
                    _get_prepared("perf_chart_7d_revenue", """
                        SELECT 
                            date_trunc('day', ra.attributed_at AT TIME ZONE :tz) as day_bucket,
                            COALESCE(SUM(ra.attributed_amount), 0) as revenue
                        FROM revenue_attributions ra
                        WHERE ra.store_id = :store_id
                        AND ra.attributed_at >= :start_date
                        AND ra.attributed_at < :end_date
                        GROUP BY day_bucket
                        ORDER BY day_bucket
                    """),
                    {"store_id": str(store_id), "start_date": start_date, "end_date": now_store, "tz": store_tz_name}
                )
                revenue_by_day = {row[0].date() if row[0] else None: float(row[1]) for row in revenue_result.fetchall()}
                
                # Build data points for each day
                data_points = []
                for i in range(7):
                    day_start = start_date + timedelta(days=i)
                    day_name = day_names[day_start.weekday()]
                    day_date = day_start.date()
                    
                    emails = emails_by_day.get(day_date, 0)
                    revenue = revenue_by_day.get(day_date, 0.0)
                    
                    data_points.append({
                        "time": day_name,
                        "revenue": round(revenue, 2),
                        "emails": int(emails)
                    })
                    
            else:
                start_date = today_store - timedelta(days=28)
                start_date = start_date - timedelta(days=start_date.weekday())

                emails_result = session.execute(
                    _get_prepared("perf_chart_30d_emails", """
                        SELECT 
                            date_trunc('week', sent_at AT TIME ZONE :tz) as week_bucket,
                            COUNT(*) as emails
                        FROM messages
                        WHERE store_id = :store_id
                        AND sent_at >= :start_date
                        AND sent_at < :end_date
                        GROUP BY week_bucket
                        ORDER BY week_bucket
                    """),
                    {"store_id": str(store_id), "start_date": start_date, "end_date": now_store, "tz": store_tz_name}
                )
                emails_by_week = {row[0].date() if row[0] else None: row[1] for row in emails_result.fetchall()}

                revenue_result = session.execute(
                    _get_prepared("perf_chart_30d_revenue", """
                        SELECT 
                            date_trunc('week', ra.attributed_at AT TIME ZONE :tz) as week_bucket,
                            COALESCE(SUM(ra.attributed_amount), 0) as revenue
                        FROM revenue_attributions ra
                        WHERE ra.store_id = :store_id
                        AND ra.attributed_at >= :start_date
                        AND ra.attributed_at < :end_date
                        GROUP BY week_bucket
                        ORDER BY week_bucket
                    """),
                    {"store_id": str(store_id), "start_date": start_date, "end_date": now_store, "tz": store_tz_name}
                )
                revenue_by_week = {row[0].date() if row[0] else None: float(row[1]) for row in revenue_result.fetchall()}

                data_points = []
                weeks_needed = ((today_store - start_date).days // 7) + 1
                for week in range(weeks_needed):
                    week_start = start_date + timedelta(weeks=week)
                    week_label = f"Week {week + 1}"
                    week_date = week_start.date()
                    emails = emails_by_week.get(week_date, 0)
                    revenue = revenue_by_week.get(week_date, 0.0)
                    data_points.append({
                        "time": week_label,
                        "revenue": round(revenue, 2),
                        "emails": int(emails)
                    })
            
            _total_ms = (time.perf_counter() - _t0) * 1000
            logger.info(f"[PERF-DB] performance_chart: cache_miss, total={_total_ms:.1f}ms, store={store_id}, range={time_range}")
            DatabaseService._set_cached(cache_key, data_points)
            return data_points

    @staticmethod
    async def get_performance_chart(store_id: str, time_range: str = "30days") -> List[Dict[str, Any]]:
        """Get performance chart data for a specific store

        OPTIMIZED: Uses run_in_threadpool to prevent blocking the event loop.
        """
        return await run_in_threadpool(
            DatabaseService._get_performance_chart_sync,
            store_id,
            time_range
        )

    @staticmethod
    def _get_ai_insights_sync(store_id: str, time_range: str = "30days") -> List[Dict[str, Any]]:
        """Synchronous version of get_ai_insights to run in threadpool"""
        _t0 = time.perf_counter()
        cache_key = f"ai_insights:{store_id}:{time_range}"
        _t_cache_start = time.perf_counter()
        cached = DatabaseService._get_cached(cache_key)
        _t_cache_ms = (time.perf_counter() - _t_cache_start) * 1000
        if cached is not None:
            _total_ms = (time.perf_counter() - _t0) * 1000
            logger.info(f"[PERF-DB] ai_insights: cache_hit, total={_total_ms:.1f}ms, cache_lookup={_t_cache_ms:.1f}ms, store={store_id}")
            return cached
        with Session(DatabaseService.get_engine()) as session:
            from datetime import timedelta

            _t_session_start = time.perf_counter()
            now = datetime.now(timezone.utc)
            today = now.replace(hour=0, minute=0, second=0, microsecond=0)
            if time_range == "today":
                start_date = today
            elif time_range == "7days":
                start_date = today - timedelta(days=7)
            else:  # 30days
                start_date = today - timedelta(days=30)

            insights = []

            period_duration = today - start_date
            prev_start_date = start_date - period_duration
            
            _t_query_start = time.perf_counter()
            combined_result = session.execute(
                text("""
                    WITH current_period AS (
                        SELECT
                            COUNT(DISTINCT ra.order_id) as orders,
                            COUNT(DISTINCT m.id) as messages,
                            COALESCE(SUM(ra.attributed_amount), 0) as revenue
                        FROM messages m
                        LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                        WHERE m.store_id = :store_id
                        AND m.sent_at >= :start_date
                    ),
                    previous_period AS (
                        SELECT
                            COUNT(DISTINCT ra.order_id) as orders,
                            COUNT(DISTINCT m.id) as messages,
                            COALESCE(SUM(ra.attributed_amount), 0) as revenue
                        FROM messages m
                        LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                        WHERE m.store_id = :store_id
                        AND m.sent_at >= :prev_start_date
                        AND m.sent_at < :start_date
                    ),
                    timing_insight AS (
                        SELECT decision_reason
                        FROM ai_decisions
                        WHERE store_id = :store_id
                        AND created_at >= :start_date
                        AND decision_type = 'send_timing'
                        ORDER BY created_at DESC
                        LIMIT 1
                    ),
                    freq_insight AS (
                        SELECT COUNT(*) as freq_count
                        FROM ai_decisions
                        WHERE store_id = :store_id
                        AND created_at >= :start_date
                        AND decision_type = 'skip'
                        AND decision_reason ILIKE '%fatigue%'
                    )
                    SELECT 
                        cp.orders as curr_orders, cp.messages as curr_messages, cp.revenue as curr_revenue,
                        pp.orders as prev_orders, pp.messages as prev_messages, pp.revenue as prev_revenue,
                        ti.decision_reason as timing_reason,
                        fi.freq_count
                    FROM current_period cp
                    CROSS JOIN previous_period pp
                    CROSS JOIN timing_insight ti
                    CROSS JOIN freq_insight fi
                """),
                {
                    "store_id": str(store_id), 
                    "start_date": start_date,
                    "prev_start_date": prev_start_date
                }
            )
            _t_query_ms = (time.perf_counter() - _t_query_start) * 1000
            
            row = combined_result.fetchone()
            if row:
                curr_orders, curr_messages, curr_revenue = row[0] or 0, row[1] or 0, float(row[2] or 0)
                prev_orders, prev_messages, prev_revenue = row[3] or 0, row[4] or 0, float(row[5] or 0)
                timing_reason, freq_count = row[6], row[7] or 0
                
                curr_conversion_rate = (curr_orders / curr_messages * 100) if curr_messages > 0 else 0
                prev_conversion_rate = (prev_orders / prev_messages * 100) if prev_messages > 0 else 0
                
                if curr_conversion_rate > prev_conversion_rate * 1.1:
                    insights.append({
                        "id": "1",
                        "type": "success",
                        "title": "Conversion Rate Improving",
                        "description": f"Your conversion rate is {curr_conversion_rate:.1f}%, up from {prev_conversion_rate:.1f}% in the previous period. AI optimizations are working."
                    })
                
                if timing_reason:
                    insights.append({
                        "id": "2",
                        "type": "learning",
                        "title": "AI Learning Active",
                        "description": timing_reason
                    })
                
                if curr_revenue > prev_revenue * 1.2:
                    insights.append({
                        "id": "4",
                        "type": "success",
                        "title": f"Strong {time_range.replace('days', '-Day').replace('today', 'Daily')} Performance",
                        "description": f"Revenue recovery increased significantly. AI autonomy is delivering consistent results without manual intervention."
                    })
                
                if freq_count > 0:
                    insights.append({
                        "id": "5",
                        "type": "info",
                        "title": "Frequency Caps Respected",
                        "description": f"AI prevented {freq_count} message(s) that would have exceeded frequency caps, protecting customer relationships."
                    })
            
            if len(insights) == 0:
                insights = [
                    {
                        "id": "1",
                        "type": "learning",
                        "title": "AI Learning Active",
                        "description": "Agent is continuously improving send timing based on your customers' behavior patterns."
                    },
                    {
                        "id": "2",
                        "type": "info",
                        "title": "Optimal Timing Detected",
                        "description": "AI analyzes customer engagement patterns to determine the best time to send messages."
                    }
                ]
            
            _total_ms = (time.perf_counter() - _t0) * 1000
            _session_ms = (_t_query_start - _t_session_start) * 1000
            logger.info(f"[PERF-DB] ai_insights: total={_total_ms:.1f}ms, sql_query={_t_query_ms:.1f}ms, session_setup={_session_ms:.1f}ms, cache_lookup={_t_cache_ms:.1f}ms, store={store_id}, range={time_range}")
            cache_key = f"ai_insights:{store_id}:{time_range}"
            DatabaseService._set_cached(cache_key, insights)
            return insights

    @staticmethod
    async def get_ai_insights(store_id: str, time_range: str = "30days") -> List[Dict[str, Any]]:
        """Get AI insights for a specific store
        
        OPTIMIZED: Uses single query with CTEs and runs in threadpool to avoid blocking event loop.
        
        Args:
            store_id: The store UUID
            time_range: 'today', '7days', or '30days'

        Returns:
            List of insights with type, icon, title, and description
        """
        return await run_in_threadpool(
            DatabaseService._get_ai_insights_sync,
            store_id,
            time_range
        )

    @staticmethod
    # ==================== EXPERIMENT OPERATIONS (A/B Testing) ====================
    
    @staticmethod
    async def create_experiment(experiment_data: 'ExperimentCreate') -> 'Experiment':
        """Create a new A/B testing experiment
        
        Experiments start automatically with status 'running' and start_date set to now.
        
        Args:
            experiment_data: ExperimentCreate model with experiment details
            
        Returns:
            Created Experiment model
        """
        def _sync():
            from datetime import datetime, timezone, timedelta
        
            # Auto-start the experiment with current timestamp
            start_date = datetime.now(timezone.utc)
            # Set end date to 7 days after start (standard A/B test duration)
            end_date = start_date + timedelta(days=7)
            status = "running"  # Auto-start experiments
        
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO experiments 
                        (store_id, name, description, status, target_event, traffic_allocation, 
                         primary_metric, start_date, end_date, created_at, updated_at)
                        VALUES 
                        (:store_id, :name, :description, :status, :target_event, :traffic_allocation,
                         :primary_metric, :start_date, :end_date, NOW(), NOW())
                        RETURNING id, store_id, name, description, status, target_event, traffic_allocation,
                                  primary_metric, start_date, end_date, created_at, updated_at,
                                  control_users, control_conversions, control_revenue,
                                  treatment_users, treatment_conversions, treatment_revenue,
                                  lift_percentage, p_value, confidence_level, is_significant
                    """),
                    {
                        "store_id": str(experiment_data.store_id),
                        "name": experiment_data.name,
                        "description": experiment_data.description,
                        "status": status,
                        "target_event": experiment_data.target_event,
                        "traffic_allocation": experiment_data.traffic_allocation,
                        "primary_metric": experiment_data.primary_metric,
                        "start_date": start_date,
                        "end_date": end_date
                    }
                )
                session.commit()
                row = result.fetchone()
            
                return Experiment(
                    id=row[0],
                    store_id=row[1],
                    name=row[2],
                    description=row[3],
                    status=row[4],
                    target_event=row[5],
                    traffic_allocation=row[6],
                    primary_metric=row[7],
                    start_date=row[8],
                    end_date=row[9],
                    created_at=row[10],
                    updated_at=row[11],
                    control_users=row[12] or 0,
                    control_conversions=row[13] or 0,
                    control_revenue=float(row[14] or 0),
                    treatment_users=row[15] or 0,
                    treatment_conversions=row[16] or 0,
                    treatment_revenue=float(row[17] or 0),
                    lift_percentage=float(row[18] or 0),
                    p_value=float(row[19] or 1.0),
                    confidence_level=float(row[20] or 0),
                    is_significant=row[21] or False
                )
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_experiment(experiment_id: str) -> Optional['Experiment']:
        """Get a single experiment by ID
        
        Args:
            experiment_id: The experiment UUID
            
        Returns:
            Experiment model or None if not found
        """
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, store_id, name, description, status, target_event, traffic_allocation,
                               primary_metric, start_date, end_date, created_at, updated_at,
                               control_users, control_conversions, control_revenue,
                               treatment_users, treatment_conversions, treatment_revenue,
                               lift_percentage, p_value, confidence_level, is_significant
                        FROM experiments
                        WHERE id = :experiment_id
                    """),
                    {"experiment_id": str(experiment_id)}
                )
                row = result.fetchone()
            
                if row:
                    return Experiment(
                        id=row[0],
                        store_id=row[1],
                        name=row[2],
                        description=row[3],
                        status=row[4],
                        target_event=row[5],
                        traffic_allocation=row[6],
                        primary_metric=row[7],
                        start_date=row[8],
                        end_date=row[9],
                        created_at=row[10],
                        updated_at=row[11],
                        control_users=row[12] or 0,
                        control_conversions=row[13] or 0,
                        control_revenue=float(row[14] or 0),
                        treatment_users=row[15] or 0,
                        treatment_conversions=row[16] or 0,
                        treatment_revenue=float(row[17] or 0),
                        lift_percentage=float(row[18] or 0),
                        p_value=float(row[19] or 1.0),
                        confidence_level=float(row[20] or 0),
                        is_significant=row[21] or False
                    )
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_experiments(store_id: str, time_range: str = "30days") -> List['Experiment']:
        """Get A/B testing experiments for a specific store
        
        Args:
            store_id: The store UUID
            time_range: 'today', '7days', or '30days' - filters by created_at
            
        Returns:
            List of Experiment models ordered by creation time (newest first)
        """
        def _sync():
            from datetime import datetime, timezone, timedelta
            
            date_filter = None
            now = datetime.now(timezone.utc)
            if time_range == "today":
                date_filter = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif time_range == "7days":
                date_filter = now - timedelta(days=7)
            elif time_range == "30days":
                date_filter = now - timedelta(days=30)
            
            with Session(DatabaseService.get_engine()) as session:
                if date_filter:
                    result = session.execute(
                        text("""
                            SELECT id, store_id, name, description, status, target_event, traffic_allocation,
                                   primary_metric, start_date, end_date, created_at, updated_at,
                                   control_users, control_conversions, control_revenue,
                                   treatment_users, treatment_conversions, treatment_revenue,
                                   lift_percentage, p_value, confidence_level, is_significant
                            FROM experiments
                            WHERE store_id = :store_id
                            AND created_at >= :date_filter
                            ORDER BY created_at DESC
                            LIMIT 200
                        """),
                        {"store_id": str(store_id), "date_filter": date_filter}
                    )
                else:
                    result = session.execute(
                        text("""
                            SELECT id, store_id, name, description, status, target_event, traffic_allocation,
                                   primary_metric, start_date, end_date, created_at, updated_at,
                                   control_users, control_conversions, control_revenue,
                                   treatment_users, treatment_conversions, treatment_revenue,
                                   lift_percentage, p_value, confidence_level, is_significant
                            FROM experiments
                            WHERE store_id = :store_id
                            ORDER BY created_at DESC
                            LIMIT 200
                        """),
                        {"store_id": str(store_id)}
                    )
            
                experiments = []
                for row in result.fetchall():
                    experiments.append(Experiment(
                        id=row[0],
                        store_id=row[1],
                        name=row[2],
                        description=row[3],
                        status=row[4],
                        target_event=row[5],
                        traffic_allocation=row[6],
                        primary_metric=row[7],
                        start_date=row[8],
                        end_date=row[9],
                        created_at=row[10],
                        updated_at=row[11],
                        control_users=row[12] or 0,
                        control_conversions=row[13] or 0,
                        control_revenue=float(row[14] or 0),
                        treatment_users=row[15] or 0,
                        treatment_conversions=row[16] or 0,
                        treatment_revenue=float(row[17] or 0),
                        lift_percentage=float(row[18] or 0),
                        p_value=float(row[19] or 1.0),
                        confidence_level=float(row[20] or 0),
                        is_significant=row[21] or False
                    ))
            
                return experiments
        return await run_in_threadpool(_sync)

    @staticmethod
    async def update_experiment(experiment_id: str, update_data: 'ExperimentUpdate') -> Optional['Experiment']:
        """Update an existing experiment
        
        Args:
            experiment_id: The experiment UUID
            update_data: ExperimentUpdate model with fields to update
            
        Returns:
            Updated Experiment model or None if not found
        """
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Build dynamic update query
                update_fields = []
                params = {"experiment_id": str(experiment_id)}
            
                if update_data.name is not None:
                    update_fields.append("name = :name")
                    params["name"] = update_data.name
                if update_data.description is not None:
                    update_fields.append("description = :description")
                    params["description"] = update_data.description
                if update_data.status is not None:
                    update_fields.append("status = :status")
                    params["status"] = update_data.status
                    # Auto-set start_date when starting experiment
                    if update_data.status == "running":
                        update_fields.append("start_date = COALESCE(start_date, NOW())")
                    # Auto-set end_date when completing
                    if update_data.status == "completed":
                        update_fields.append("end_date = NOW()")
                if update_data.traffic_allocation is not None:
                    update_fields.append("traffic_allocation = :traffic_allocation")
                    params["traffic_allocation"] = update_data.traffic_allocation
                if update_data.primary_metric is not None:
                    update_fields.append("primary_metric = :primary_metric")
                    params["primary_metric"] = update_data.primary_metric
                if update_data.start_date is not None:
                    update_fields.append("start_date = :start_date")
                    params["start_date"] = update_data.start_date
                if update_data.end_date is not None:
                    update_fields.append("end_date = :end_date")
                    params["end_date"] = update_data.end_date
            
                if not update_fields:
                    result = session.execute(
                        text("SELECT * FROM experiments WHERE id = :experiment_id"),
                        {"experiment_id": str(experiment_id)}
                    )
                    row = result.fetchone()
                    if row:
                        return Experiment(
                            id=row[0],
                            store_id=row[1] if len(row) > 1 else None,
                            name=row[2] if len(row) > 2 else None,
                        )
                    return None
            
                update_fields.append("updated_at = NOW()")
            
                query = f"""
                    UPDATE experiments 
                    SET {', '.join(update_fields)}
                    WHERE id = :experiment_id
                    RETURNING id, store_id, name, description, status, target_event, traffic_allocation,
                              primary_metric, start_date, end_date, created_at, updated_at,
                              control_users, control_conversions, control_revenue,
                              treatment_users, treatment_conversions, treatment_revenue,
                              lift_percentage, p_value, confidence_level, is_significant
                """
            
                result = session.execute(text(query), params)
                session.commit()
                row = result.fetchone()
            
                if row:
                    return Experiment(
                        id=row[0],
                        store_id=row[1],
                        name=row[2],
                        description=row[3],
                        status=row[4],
                        target_event=row[5],
                        traffic_allocation=row[6],
                        primary_metric=row[7],
                        start_date=row[8],
                        end_date=row[9],
                        created_at=row[10],
                        updated_at=row[11],
                        control_users=row[12] or 0,
                        control_conversions=row[13] or 0,
                        control_revenue=float(row[14] or 0),
                        treatment_users=row[15] or 0,
                        treatment_conversions=row[16] or 0,
                        treatment_revenue=float(row[17] or 0),
                        lift_percentage=float(row[18] or 0),
                        p_value=float(row[19] or 1.0),
                        confidence_level=float(row[20] or 0),
                        is_significant=row[21] or False
                    )
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def update_experiment_stats(experiment_id: str, stats_data: 'ExperimentStatsUpdate') -> Optional['Experiment']:
        """Update experiment statistics (from data collection)
        
        Args:
            experiment_id: The experiment UUID
            stats_data: ExperimentStatsUpdate model with statistics
            
        Returns:
            Updated Experiment model or None if not found
        """
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Get current stats first
                current_result = session.execute(
                    text("SELECT * FROM experiments WHERE id = :experiment_id"),
                    {"experiment_id": str(experiment_id)}
                )
                current_row = current_result.fetchone()
                if not current_row:
                    return None
                
                col_names = [c.name for c in current_result.cursor.description]
                current = dict(zip(col_names, current_row))
            
                # Calculate new values
                control_users = stats_data.control_users if stats_data.control_users is not None else current.get('control_users', 0)
                control_conversions = stats_data.control_conversions if stats_data.control_conversions is not None else current.get('control_conversions', 0)
                control_revenue = stats_data.control_revenue if stats_data.control_revenue is not None else current.get('control_revenue', 0)
                treatment_users = stats_data.treatment_users if stats_data.treatment_users is not None else current.get('treatment_users', 0)
                treatment_conversions = stats_data.treatment_conversions if stats_data.treatment_conversions is not None else current.get('treatment_conversions', 0)
                treatment_revenue = stats_data.treatment_revenue if stats_data.treatment_revenue is not None else current.get('treatment_revenue', 0)
            
                # Calculate derived statistics
                control_conversion_rate = (control_conversions / control_users * 100) if control_users > 0 else 0
                treatment_conversion_rate = (treatment_conversions / treatment_users * 100) if treatment_users > 0 else 0
            
                # Calculate lift
                if control_conversion_rate > 0:
                    lift = ((treatment_conversion_rate - control_conversion_rate) / control_conversion_rate) * 100
                else:
                    lift = 0
            
                # Simple p-value calculation (placeholder - real implementation would use proper statistical test)
                # Using a simplified z-test approximation
                if control_users > 0 and treatment_users > 0:
                    p_control = control_conversions / control_users
                    p_treatment = treatment_conversions / treatment_users
                    p_pooled = (control_conversions + treatment_conversions) / (control_users + treatment_users)
                
                    if p_pooled > 0 and p_pooled < 1:
                        se = ((p_pooled * (1 - p_pooled)) * (1/control_users + 1/treatment_users)) ** 0.5
                        if se > 0:
                            z = (p_treatment - p_control) / se
                            # Approximate p-value from z-score (two-tailed)
                            import math
                            p_value = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
                            confidence_level = (1 - p_value) * 100
                            is_significant = p_value < 0.05
                        else:
                            p_value = 1.0
                            confidence_level = 0.0
                            is_significant = False
                    else:
                        p_value = 1.0
                        confidence_level = 0.0
                        is_significant = False
                else:
                    p_value = 1.0
                    confidence_level = 0.0
                    is_significant = False
            
                result = session.execute(
                    text("""
                        UPDATE experiments 
                        SET control_users = :control_users,
                            control_conversions = :control_conversions,
                            control_revenue = :control_revenue,
                            treatment_users = :treatment_users,
                            treatment_conversions = :treatment_conversions,
                            treatment_revenue = :treatment_revenue,
                            lift_percentage = :lift_percentage,
                            p_value = :p_value,
                            confidence_level = :confidence_level,
                            is_significant = :is_significant,
                            updated_at = NOW()
                        WHERE id = :experiment_id
                        RETURNING id, store_id, name, description, status, target_event, traffic_allocation,
                                  primary_metric, start_date, end_date, created_at, updated_at,
                                  control_users, control_conversions, control_revenue,
                                  treatment_users, treatment_conversions, treatment_revenue,
                                  lift_percentage, p_value, confidence_level, is_significant
                    """),
                    {
                        "experiment_id": str(experiment_id),
                        "control_users": control_users,
                        "control_conversions": control_conversions,
                        "control_revenue": control_revenue,
                        "treatment_users": treatment_users,
                        "treatment_conversions": treatment_conversions,
                        "treatment_revenue": treatment_revenue,
                        "lift_percentage": lift,
                        "p_value": p_value,
                        "confidence_level": confidence_level,
                        "is_significant": is_significant
                    }
                )
                session.commit()
                row = result.fetchone()
            
                if row:
                    return Experiment(
                        id=row[0],
                        store_id=row[1],
                        name=row[2],
                        description=row[3],
                        status=row[4],
                        target_event=row[5],
                        traffic_allocation=row[6],
                        primary_metric=row[7],
                        start_date=row[8],
                        end_date=row[9],
                        created_at=row[10],
                        updated_at=row[11],
                        control_users=row[12] or 0,
                        control_conversions=row[13] or 0,
                        control_revenue=float(row[14] or 0),
                        treatment_users=row[15] or 0,
                        treatment_conversions=row[16] or 0,
                        treatment_revenue=float(row[17] or 0),
                        lift_percentage=float(row[18] or 0),
                        p_value=float(row[19] or 1.0),
                        confidence_level=float(row[20] or 0),
                        is_significant=row[21] or False
                    )
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def delete_experiment(experiment_id: str) -> bool:
        """Delete an experiment
        
        Args:
            experiment_id: The experiment UUID
            
        Returns:
            True if deleted, False if not found
        """
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        DELETE FROM experiments
                        WHERE id = :experiment_id
                        RETURNING id
                    """),
                    {"experiment_id": str(experiment_id)}
                )
                session.commit()
                return result.fetchone() is not None
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_experiment_summary(store_id: str) -> Dict[str, Any]:
        """Get summary statistics for experiments in a store
        
        Args:
            store_id: The store UUID
            
        Returns:
            Dictionary with summary statistics
        """
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                # Count by status
                status_result = session.execute(
                    text("""
                        SELECT status, COUNT(*)
                        FROM experiments
                        WHERE store_id = :store_id
                        GROUP BY status
                    """),
                    {"store_id": str(store_id)}
                )
                status_counts = {row[0]: row[1] for row in status_result.fetchall()}
            
                # Calculate total revenue lift from running/completed experiments
                # Use normalized calculation: treatment_revenue - (control_revenue * treatment_users/control_users)
                # This accounts for unequal group sizes (e.g., 90/10 traffic split)
                revenue_result = session.execute(
                    text("""
                        SELECT 
                            COALESCE(SUM(
                                treatment_revenue - (control_revenue * 
                                    CASE WHEN control_users > 0 
                                    THEN CAST(treatment_users AS DECIMAL) / CAST(control_users AS DECIMAL) 
                                    ELSE 1 END
                                )
                            ), 0) as total_lift,
                            COALESCE(AVG(CASE WHEN is_significant THEN lift_percentage END), 0) as avg_lift
                        FROM experiments
                        WHERE store_id = :store_id
                        AND status IN ('running', 'completed')
                    """),
                    {"store_id": str(store_id)}
                )
                revenue_row = revenue_result.fetchone()
            
                return {
                    "total": sum(status_counts.values()),
                    "running_count": status_counts.get("running", 0),
                    "completed_count": status_counts.get("completed", 0),
                    "paused_count": status_counts.get("paused", 0),
                    "draft_count": status_counts.get("draft", 0),
                    "archived_count": status_counts.get("archived", 0),
                    "total_revenue_lift": float(revenue_row[0] or 0),
                    "average_lift": float(revenue_row[1] or 0)
                }
        return await run_in_threadpool(_sync)

    @staticmethod
    def _get_agent_performance_sync(store_id: str, time_range: str = "7days") -> Dict[str, Any]:
        _t0 = time.perf_counter()
        cache_key = f"agent_perf:{store_id}:{time_range}"
        cached = DatabaseService._get_cached(cache_key)
        if cached is not None:
            _total_ms = (time.perf_counter() - _t0) * 1000
            logger.info(f"[PERF-DB] agent_performance: cache_hit, total={_total_ms:.1f}ms, store={store_id}")
            return cached
        with Session(DatabaseService.get_engine()) as session:
            from datetime import timedelta

            now = datetime.now(timezone.utc)
            today = now.replace(hour=0, minute=0, second=0, microsecond=0)
            if time_range == "today":
                start_date = today
            elif time_range == "7days":
                start_date = today - timedelta(days=7)
            else:  # 30days
                start_date = today - timedelta(days=30)

            current_week_start = today - timedelta(days=7)
            previous_week_start = today - timedelta(days=14)

            combined_result = session.execute(
                _get_prepared("agent_performance", """
                    WITH current_week AS (
                        SELECT
                            COUNT(DISTINCT ra.order_id) as conversions,
                            COUNT(DISTINCT m.id) as messages
                        FROM messages m
                        LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                        WHERE m.store_id = :store_id
                        AND m.sent_at >= :current_week_start
                    ),
                    previous_week AS (
                        SELECT
                            COUNT(DISTINCT ra.order_id) as conversions,
                            COUNT(DISTINCT m.id) as messages
                        FROM messages m
                        LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                        WHERE m.store_id = :store_id
                        AND m.sent_at >= :previous_week_start
                        AND m.sent_at < :current_week_start
                    ),
                    decisions_stats AS (
                        SELECT 
                            COUNT(*) as total_decisions,
                            decision_type,
                            COUNT(*) as type_count
                        FROM ai_decisions
                        WHERE store_id = :store_id
                        AND created_at >= :start_date
                        GROUP BY decision_type
                    ),
                    latency_stats AS (
                        SELECT AVG(ag.latency_ms) as avg_latency_ms,
                               COUNT(*) as total_generations
                        FROM ai_generations ag
                        JOIN ai_decisions ad ON ag.decision_id = ad.id
                        WHERE ad.store_id = :store_id
                        AND ag.created_at >= :start_date
                    )
                    SELECT 
                        cw.conversions as curr_conversions, cw.messages as curr_messages,
                        pw.conversions as prev_conversions, pw.messages as prev_messages,
                        (SELECT total_decisions FROM decisions_stats LIMIT 1) as total_decisions,
                        (SELECT json_object_agg(decision_type, type_count) FROM decisions_stats) as decisions_by_type,
                        (SELECT avg_latency_ms FROM latency_stats) as avg_latency_ms,
                        (SELECT total_generations FROM latency_stats) as total_generations
                    FROM current_week cw
                    CROSS JOIN previous_week pw
                """),
                {
                    "store_id": str(store_id),
                    "current_week_start": current_week_start,
                    "previous_week_start": previous_week_start,
                    "start_date": start_date
                }
            )
            
            row = combined_result.fetchone()
            if row:
                current_conversions, current_messages = row[0] or 0, row[1] or 0
                previous_conversions, previous_messages = row[2] or 0, row[3] or 0
                total_decisions = row[4] or 0
                decisions_by_type = row[5] or {}
                avg_latency_ms = float(row[6]) if row[6] is not None else 0
                total_generations = row[7] or 0
            else:
                current_conversions = current_messages = 0
                previous_conversions = previous_messages = 0
                total_decisions = 0
                decisions_by_type = {}
                avg_latency_ms = 0
                total_generations = 0
            
            decision_speed_seconds = round(avg_latency_ms / 1000, 1)
            
            current_conversion_rate = (current_conversions / current_messages * 100) if current_messages > 0 else 0
            previous_conversion_rate = (previous_conversions / previous_messages * 100) if previous_messages > 0 else 0
            
            # Calculate learning rate (improvement percentage)
            if previous_conversion_rate > 0:
                learning_rate = ((current_conversion_rate - previous_conversion_rate) / previous_conversion_rate) * 100
            else:
                learning_rate = 0 if current_conversion_rate == 0 else 100
            
            result = {
                "decision_speed_seconds": decision_speed_seconds,
                "decision_speed_ms": round(avg_latency_ms, 0),
                "learning_rate_percent": round(learning_rate, 1),
                "current_conversion_rate": round(current_conversion_rate, 2),
                "previous_conversion_rate": round(previous_conversion_rate, 2),
                "total_decisions": total_decisions,
                "total_generations": total_generations,
                "decisions_by_type": decisions_by_type,
                "time_range": time_range,
                "generated_at": datetime.now(timezone.utc).isoformat()
            }
            _total_ms = (time.perf_counter() - _t0) * 1000
            logger.info(f"[PERF-DB] agent_performance: cache_miss, total={_total_ms:.1f}ms, store={store_id}, range={time_range}")
            DatabaseService._set_cached(cache_key, result)
            return result

    @staticmethod
    async def get_agent_performance(store_id: str, time_range: str = "7days") -> Dict[str, Any]:
        """Get AI agent performance metrics for a specific store

        OPTIMIZED: Uses single query with CTEs and runs in threadpool to avoid blocking event loop.

        Args:
            store_id: The store UUID
            time_range: 'today', '7days', or '30days' (default: 7days for weekly learning rate)

        Returns:
            Dictionary with decision_speed_ms, learning_rate_percent, and other metrics
        """
        return await run_in_threadpool(
            DatabaseService._get_agent_performance_sync,
            store_id,
            time_range
        )

    @staticmethod
    async def get_newer_decisions(customer_id: str, store_id: str, decision_created_at: datetime)-> List[Dict[str, Any]]:
        """Get decisions that were created after the given timestamp for a specific customer and store"""
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT ad.id, ad.context_id, ad.decision_type, ad.campaign_type, 
                               ad.channel, ad.scheduled_at, ad.decision_reason, ad.created_at,
                               ad.store_id
                        FROM ai_decisions ad
                        JOIN ai_contexts ac ON ad.context_id = ac.id
                        WHERE ac.customer_id = :customer_id
                        AND ad.store_id = :store_id
                        AND ad.created_at > :decision_created_at
                        ORDER BY ad.created_at ASC
                    """),
                    {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id),
                        "decision_created_at": decision_created_at
                    }
                )
            
                decisions = []
                for row in result.fetchall():
                    decisions.append({
                        "id": str(row[0]),
                        "context_id": str(row[1]),
                        "decision_type": row[2],
                        "campaign_type": row[3],
                        "channel": row[4],
                        "scheduled_at": row[5],
                        "decision_reason": row[6],
                        "created_at": row[7],
                        "store_id": str(row[8])
                    })
            
                return decisions
        return await run_in_threadpool(_sync)

    @staticmethod
    async def cancel_pending_campaigns(
        customer_id: UUID,
        store_id: UUID,
        campaign_types: List[str],
        reason: str = "Superseded by higher intent event"
    ) -> int:
        """
        Cancel pending campaigns for a customer.
        
        Args:
            customer_id: The customer UUID
            store_id: The store UUID
            campaign_types: List of campaign types to cancel (e.g., ['cart_abandonment', 'browse_abandonment'])
            reason: Reason for cancellation
            
        Returns:
            Number of campaigns cancelled
        """
        def _sync():
            if not campaign_types:
                return 0
            
            with Session(DatabaseService.get_engine()) as session:
                # Build the IN clause for campaign types
                campaign_types_str = ', '.join([f"'{ct}'" for ct in campaign_types])
            
                result = session.execute(
                    text(f"""
                        UPDATE campaign_execution 
                        SET status = 'cancelled',
                            error_message = :reason,
                            updated_at = NOW()
                        WHERE customer_id = :customer_id
                        AND store_id = :store_id
                        AND campaign_type IN ({campaign_types_str})
                        AND status = 'pending'
                        RETURNING id, decision_id
                    """),
                    {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id),
                        "reason": reason
                    }
                )
            
                cancelled_rows = result.fetchall()
                
                session.commit()
            
                return len(cancelled_rows)
        return await run_in_threadpool(_sync)

    # ==================== GDPR COMPLIANCE OPERATIONS ====================
    
    @staticmethod
    async def get_customer_data_for_export(
        shop_domain: str,
        customer_id: Optional[str] = None,
        customer_email: Optional[str] = None,
        order_ids: Optional[List[str]] = None
    ) -> Optional[Dict[str, Any]]:
        """Get customer data for GDPR export request (customers/data_request)
        
        Returns all data associated with a customer for GDPR compliance.
        This includes customer profile, events, and AI decisions.
        
        Args:
            shop_domain: The shop domain (e.g., 'example.myshopify.com')
            customer_id: Optional customer ID from Shopify
            customer_email: Optional customer email address
            order_ids: Optional list of Shopify order IDs from orders_requested
            
        Returns:
            Dictionary containing customer data, events, and AI decisions,
            or None if customer not found
        """
        def _sync():
            if not customer_id and not customer_email:
                raise ValueError("Either customer_id or customer_email must be provided")
            
            with Session(DatabaseService.get_engine()) as session:
                try:
                    # 1. Get store_id
                    store_result = session.execute(
                        text("SELECT id FROM stores WHERE domain = :domain"),
                        {"domain": shop_domain}
                    )
                    store_row = store_result.fetchone()
                    if not store_row:
                        logger.warning(f"Store not found for domain: {shop_domain}")
                        return None
                    store_id = store_row[0]
                
                    # 2. Build query conditions for customer lookup
                    conditions = ["store_id = :store_id"]
                    params: Dict[str, Any] = {"store_id": str(store_id)}
                
                    if customer_id:
                        conditions.append("(external_customer_id = :customer_id OR id::text = :customer_id)")
                        params["customer_id"] = str(customer_id)
                
                    if customer_email:
                        conditions.append("email = :customer_email")
                        params["customer_email"] = customer_email
                
                    customer_query = f"""
                        SELECT id, external_customer_id, email, first_name, last_name, 
                               phone, address_data, created_at, updated_at
                        FROM customers 
                        WHERE {' AND '.join(conditions)}
                        LIMIT 1
                    """
                
                    customer_result = session.execute(text(customer_query), params)
                    customer_row = customer_result.fetchone()
                
                    if not customer_row:
                        logger.info(f"Customer not found for GDPR export: {shop_domain}, {customer_id}, {customer_email}")
                        return None
                
                    customer = {
                        "id": str(customer_row[0]),
                        "external_customer_id": customer_row[1],
                        "email": customer_row[2],
                        "first_name": customer_row[3],
                        "last_name": customer_row[4],
                        "phone": customer_row[5],
                        "address_data": customer_row[6],
                        "created_at": customer_row[7].isoformat() if customer_row[7] else None,
                        "updated_at": customer_row[8].isoformat() if customer_row[8] else None
                    }
                
                    customer_uuid = str(customer_row[0])
                    external_customer_id = customer_row[1] or customer_uuid
                    customer_email_value = customer_row[2] or ""
                
                    # 4. Get related events for this customer
                    events_result = session.execute(
                        text("""
                            SELECT id, event_type, payload, created_at 
                            FROM events 
                            WHERE store_id = :store_id 
                            AND (payload->>'customer_id' = :external_customer_id 
                                 OR payload->>'email' = :customer_email)
                            ORDER BY created_at DESC
                            LIMIT 1000
                        """),
                        {
                            "store_id": str(store_id),
                            "external_customer_id": external_customer_id,
                            "customer_email": customer_email_value
                        }
                    )
                
                    events = []
                    for row in events_result.fetchall():
                        events.append({
                            "id": str(row[0]),
                            "event_type": row[1],
                            "payload": row[2],
                            "created_at": row[3].isoformat() if row[3] else None
                        })
                
                    # 5. Get AI decisions related to this customer
                    decisions_result = session.execute(
                        text("""
                            SELECT ad.id, ad.decision_type, ad.customer_name, ad.created_at
                            FROM ai_decisions ad
                            WHERE ad.store_id = :store_id
                            AND ad.customer_email = :customer_email
                            ORDER BY ad.created_at DESC
                            LIMIT 500
                        """),
                        {
                            "store_id": str(store_id),
                            "customer_email": customer_email_value
                        }
                    )
                
                    ai_decisions = []
                    for row in decisions_result.fetchall():
                        ai_decisions.append({
                            "id": str(row[0]),
                            "decision_type": row[1],
                            "customer_name": row[2],
                            "created_at": row[3].isoformat() if row[3] else None
                        })

                    # 6. Get messages sent to this customer
                    messages_result = session.execute(
                        text("""
                            SELECT id, channel, status, campaign_type, sent_at
                            FROM messages 
                            WHERE store_id = :store_id 
                            AND customer_id = :customer_uuid
                            ORDER BY sent_at DESC
                            LIMIT 500
                        """),
                        {
                            "store_id": str(store_id),
                            "customer_uuid": str(customer_row[0])
                        }
                    )

                    messages = []
                    for row in messages_result.fetchall():
                        messages.append({
                            "id": str(row[0]),
                            "channel": row[1],
                            "status": row[2],
                            "campaign_type": row[3],
                            "sent_at": row[4].isoformat() if row[4] else None
                        })

                    # 7. Get orders for this customer
                    orders_query = """
                        SELECT id, external_order_id, total_amount, currency, ordered_at, created_at
                        FROM orders 
                        WHERE store_id = :store_id 
                        AND (customer_id = :customer_uuid{order_id_condition})
                        ORDER BY ordered_at DESC
                        LIMIT 500
                    """
                    order_params = {
                        "store_id": str(store_id),
                        "customer_uuid": str(customer_row[0])
                    }

                    order_id_condition = ""
                    if order_ids:
                        placeholders = []
                        for i, oid in enumerate(order_ids):
                            key = f"order_id_{i}"
                            placeholders.append(f":{key}")
                            order_params[key] = str(oid)
                        order_id_condition = f" OR external_order_id IN ({', '.join(placeholders)})"

                    orders_query = orders_query.format(order_id_condition=order_id_condition)

                    orders_result = session.execute(
                        text(orders_query),
                        order_params
                    )

                    orders = []
                    for row in orders_result.fetchall():
                        orders.append({
                            "id": str(row[0]),
                            "external_order_id": row[1],
                            "total_amount": float(row[2]) if row[2] else None,
                            "currency": row[3],
                            "ordered_at": row[4].isoformat() if row[4] else None,
                            "created_at": row[5].isoformat() if row[5] else None
                        })

                    missing_order_ids = []
                    if order_ids:
                        found_order_ids = {str(o["external_order_id"]) for o in orders if o.get("external_order_id")}
                        missing_order_ids = [str(oid) for oid in order_ids if str(oid) not in found_order_ids]

                    return {
                        "customer": customer,
                        "events": events,
                        "ai_decisions": ai_decisions,
                        "messages": messages,
                        "orders": orders,
                        "missing_order_ids": missing_order_ids,
                        "export_generated_at": datetime.now(timezone.utc).isoformat()
                    }
                
                except Exception as e:
                    logger.error(f"Error getting customer data for GDPR export: {e}", exc_info=True)
                    raise
        return await run_in_threadpool(_sync)

    @staticmethod
    async def redact_customer_data(
        shop_domain: str,
        customer_id: Optional[str] = None,
        customer_email: Optional[str] = None,
        orders_to_redact: Optional[list] = None
    ) -> None:
        """Redact customer PII for GDPR compliance (customers/redact)
        
        Anonymizes customer personal data while preserving analytics records.
        This is a soft delete that replaces PII with anonymized values.
        
        Args:
            shop_domain: The shop domain (e.g., 'example.myshopify.com')
            customer_id: Optional customer ID from Shopify
            customer_email: Optional customer email address
        """
        def _sync():
            if not customer_id and not customer_email:
                raise ValueError("Either customer_id or customer_email must be provided")
            
            with Session(DatabaseService.get_engine()) as session:
                try:
                    # 1. Get store_id
                    store_result = session.execute(
                        text("SELECT id FROM stores WHERE domain = :domain"),
                        {"domain": shop_domain}
                    )
                    store_row = store_result.fetchone()
                    if not store_row:
                        raise ValueError(f"Store not found for redaction: {shop_domain}")
                    store_id = store_row[0]
                
                    # 2. Build query conditions
                    conditions = ["store_id = :store_id"]
                    params: Dict[str, Any] = {"store_id": str(store_id)}
                
                    if customer_id:
                        conditions.append("(external_customer_id = :customer_id OR id::text = :customer_id)")
                        params["customer_id"] = str(customer_id)
                
                    if customer_email:
                        conditions.append("email = :customer_email")
                        params["customer_email"] = customer_email
                
                    # 3. Get the internal customer UUID BEFORE anonymizing (email changes)
                    customer_uuid_result = session.execute(
                        text(f"SELECT id FROM customers WHERE {' AND '.join(conditions)}"),
                        params
                    )
                    customer_uuid_row = customer_uuid_result.fetchone()
                    internal_customer_id = str(customer_uuid_row[0]) if customer_uuid_row else None

                    # 4. Anonymize customer data
                    redacted_email = f"redacted_{int(datetime.now().timestamp())}@deleted.local"
                    redacted_name = "Redacted"
                
                    update_params = {
                        "redacted_email": redacted_email,
                        "redacted_name": redacted_name,
                        **params
                    }
                
                    session.execute(
                        text(f"""
                            UPDATE customers 
                            SET email = :redacted_email,
                                first_name = :redacted_name,
                                last_name = :redacted_name,
                                phone = NULL,
                                address_data = NULL,
                                updated_at = NOW(),
                                redacted_at = NOW()
                            WHERE {' AND '.join(conditions)}
                        """),
                        update_params
                    )
                
                    # 5. Also redact PII from events payload
                    event_conditions = ["store_id = :store_id"]
                    event_params: Dict[str, Any] = {"store_id": str(store_id)}
                
                    if customer_id:
                        event_conditions.append("payload->>'customer_id' = :customer_id")
                        event_params["customer_id"] = str(customer_id)
                
                    if customer_email:
                        event_conditions.append("payload->>'email' = :customer_email")
                        event_params["customer_email"] = customer_email
                
                    session.execute(
                    text(f"""
                        UPDATE events 
                        SET payload = payload
                            || jsonb_build_object(
                                'email', 'redacted@deleted.local',
                                'phone', NULL,
                                'customer', CASE
                                    WHEN payload->'customer' IS NOT NULL
                                    THEN jsonb_build_object(
                                        'email', 'redacted@deleted.local',
                                        'first_name', 'Redacted',
                                        'last_name', 'Redacted',
                                        'phone', NULL
                                    )
                                    ELSE NULL::jsonb
                                END,
                                'shipping_address', NULL,
                                'billing_address', NULL,
                                'email_marketing_consent', NULL
                            )
                        WHERE {' AND '.join(event_conditions)}
                    """),
                    event_params
                    )

                    if not internal_customer_id:
                        session.commit()
                        invalidate_cache()
                        logger.info(
                            f"Customer data redacted (no UUID found for related tables) for {shop_domain}",
                            extra={"customer_id": customer_id, "customer_email": customer_email}
                        )
                        return

                    # 6. Cancel pending/processing campaigns for this customer
                    #    Must happen BEFORE wiping ai_contexts, otherwise campaigns
                    #    will fail with "No context data found" when the scheduler runs.
                    session.execute(
                        text("""
                            UPDATE campaign_execution
                            SET status = 'cancelled',
                                error_message = 'Customer data redacted under GDPR',
                                updated_at = NOW()
                            WHERE status IN ('pending', 'processing')
                            AND store_id = :store_id
                            AND customer_id = :internal_customer_id
                        """),
                        {"store_id": str(store_id), "internal_customer_id": internal_customer_id}
                    )

                    # 7. Redact ai_decisions table
                    session.execute(
                        text("""
                            UPDATE ai_decisions 
                            SET decision_reason = 'Redacted'
                            WHERE store_id = :store_id 
                            AND context_id IN (
                                SELECT id FROM ai_contexts 
                                WHERE store_id = :store_id
                                AND customer_id = :internal_customer_id
                            )
                        """),
                        {"store_id": str(store_id), "internal_customer_id": internal_customer_id}
                    )

                    # 8. Redact ai_contexts table
                    #    Use a redaction marker instead of empty '{}' so downstream code
                    #    can distinguish "never had data" from "redacted by GDPR".
                    session.execute(
                        text("""
                            UPDATE ai_contexts 
                            SET customer_id = NULL,
                                context_payload = jsonb_build_object(
                                    '_gdpr_redacted', true,
                                    '_redacted_at', NOW()::text
                                )
                            WHERE store_id = :store_id 
                            AND customer_id = :internal_customer_id
                        """),
                        {"store_id": str(store_id), "internal_customer_id": internal_customer_id}
                    )

                    # 9. Redact messages table
                    session.execute(
                        text("""
                            UPDATE messages 
                            SET customer_id = NULL
                            WHERE store_id = :store_id 
                            AND customer_id = :internal_customer_id
                        """),
                        {"store_id": str(store_id), "internal_customer_id": internal_customer_id}
                    )

                    # 10. Redact orders table
                    session.execute(
                        text("""
                            UPDATE orders 
                            SET customer_id = NULL
                            WHERE store_id = :store_id 
                            AND customer_id = :internal_customer_id
                        """),
                        {"store_id": str(store_id), "internal_customer_id": internal_customer_id}
                    )

                    # 10.5 Delete email_preferences for this customer (GDPR)
                    session.execute(
                        text("""
                            DELETE FROM email_preferences
                            WHERE customer_id = :internal_customer_id
                            AND store_id = :store_id
                        """),
                        {"store_id": str(store_id), "internal_customer_id": internal_customer_id}
                    )

                    # 11. Redact specific orders by Shopify order ID
                    if orders_to_redact:
                        for shopify_order_id in orders_to_redact:
                            if shopify_order_id:
                                result = session.execute(
                                text("""
                                    UPDATE orders 
                                    SET customer_id = NULL
                                    WHERE store_id = :store_id 
                                    AND external_order_id = :external_order_id
                                """),
                                {
                                    "store_id": str(store_id),
                                    "external_order_id": str(shopify_order_id)
                                }
                            )
                                if result.rowcount == 0:
                                    logger.warning(
                                        f"orders_to_redact: order {shopify_order_id} not found in DB for store {shop_domain}",
                                        extra={"shop_domain": shop_domain, "missing_order_id": str(shopify_order_id)}
                                    )

                    # 12. Redact pending_webhooks payload
                    try:
                        nested = session.begin_nested()
                        session.execute(
                            text("""
                                UPDATE pending_webhooks 
                                SET payload = payload
                                    || jsonb_build_object(
                                        'email', 'redacted@deleted.local',
                                        'phone', NULL,
                                        'customer', CASE
                                            WHEN payload->'customer' IS NOT NULL
                                            THEN jsonb_build_object(
                                                'email', 'redacted@deleted.local',
                                                'first_name', 'Redacted',
                                                'last_name', 'Redacted',
                                                'phone', NULL
                                            )
                                            ELSE NULL::jsonb
                                        END
                                    )
                                WHERE shop_domain = :shop_domain
                                AND (payload->>'email' = :original_email
                                     OR payload->'customer'->>'email' = :original_email)
                            """),
                            {
                                "shop_domain": shop_domain,
                                "original_email": customer_email or ""
                            }
                        )
                        nested.commit()
                    except Exception as pw_err:
                        try:
                            nested.rollback()
                        except Exception:
                            pass
                        logger.warning(f"Could not redact pending_webhooks (table may not exist): {pw_err}")

                    # 13. Redact pending_gdpr_operations
                    try:
                        if customer_email:
                            nested2 = session.begin_nested()
                            session.execute(
                                text("""
                                    UPDATE pending_gdpr_operations 
                                    SET customer_email = 'redacted@deleted.local',
                                        payload = CASE
                                            WHEN payload IS NOT NULL
                                            THEN payload || jsonb_build_object(
                                                'customer_email', 'redacted@deleted.local',
                                                'email', 'redacted@deleted.local'
                                            )
                                            ELSE payload
                                        END
                                    WHERE customer_email = :original_email
                                """),
                                {"original_email": customer_email}
                            )
                            nested2.commit()
                    except Exception as pgdpr_err:
                        try:
                            nested2.rollback()
                        except Exception:
                            pass
                        logger.warning(f"Could not redact pending_gdpr_operations (table may not exist): {pgdpr_err}")

                    session.commit()

                    invalidate_cache()

                    try:
                        from app.services.billing_service import BillingService
                        BillingService.invalidate_store_cache(store_id)
                    except Exception:
                        pass

                    logger.info(
                        f"Customer data redacted successfully for {shop_domain}",
                        extra={"customer_id": customer_id, "customer_email": "***" if customer_email else None}
                    )
                    
                except Exception as e:
                    session.rollback()
                    logger.error(f"Error redacting customer data: {e}", exc_info=True)
                    raise
        return await run_in_threadpool(_sync)

    @staticmethod
    async def delete_store_data(shop_domain: str) -> None:
        """Delete all store data for GDPR compliance (shop/redact) - HARD DELETE
        
        Permanently deletes all data associated with a store.
        This is triggered when merchant requests data deletion after uninstall.
        
        WARNING: This is a HARD DELETE operation and cannot be undone!
        
        Args:
            shop_domain: The shop domain (e.g., 'example.myshopify.com')
        """
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                try:
                    # 1. Get store_id
                    store_result = session.execute(
                        text("SELECT id FROM stores WHERE domain = :domain"),
                        {"domain": shop_domain}
                    )
                    store_row = store_result.fetchone()
                    if not store_row:
                        logger.info(f"Store not found for deletion (may already be deleted): {shop_domain}")
                        return
                    store_id = store_row[0]
                    store_id_str = str(store_id)
                
                    # 2. Delete data in order respecting foreign key constraints
                    # Order: child tables first, then parent tables
                
                    # 2.1 Delete revenue_attributions (references messages)
                    session.execute(
                        text("""
                            DELETE FROM revenue_attributions 
                            WHERE message_id IN (
                                SELECT id FROM messages WHERE store_id = :store_id
                            )
                        """),
                        {"store_id": store_id_str}
                    )
                
                    # 2.2 Delete messages (references ai_decisions, customers)
                    session.execute(
                        text("DELETE FROM messages WHERE store_id = :store_id"),
                        {"store_id": store_id_str}
                    )

                    # 2.4 Delete ai_decisions (references ai_contexts)
                    session.execute(
                        text("DELETE FROM ai_decisions WHERE store_id = :store_id"),
                        {"store_id": store_id_str}
                    )

                    # 2.5 Delete ai_contexts (references customers)
                    session.execute(
                        text("""
                            DELETE FROM ai_contexts
                            WHERE customer_id IN (
                                SELECT id FROM customers WHERE store_id = :store_id
                            )
                        """),
                        {"store_id": store_id_str}
                    )

                    # 2.6 Delete events (references stores)
                    session.execute(
                        text("DELETE FROM events WHERE store_id = :store_id"),
                        {"store_id": store_id_str}
                    )

                    # 2.6.5 Delete email_preferences (references customers, stores)
                    session.execute(
                        text("DELETE FROM email_preferences WHERE store_id = :store_id"),
                        {"store_id": store_id_str}
                    )

                    # 2.7 Delete customers (references stores)
                    session.execute(
                        text("DELETE FROM customers WHERE store_id = :store_id"),
                        {"store_id": store_id_str}
                    )

                    # 2.8 Delete orders (references stores, customers)
                    session.execute(
                        text("DELETE FROM orders WHERE store_id = :store_id"),
                        {"store_id": store_id_str}
                    )

                    # 2.9 Delete products (references stores)
                    try:
                        nested = session.begin_nested()
                        session.execute(
                            text("DELETE FROM products WHERE store_id = :store_id"),
                            {"store_id": store_id_str}
                        )
                    except Exception:
                        try:
                            nested.rollback()
                        except Exception:
                            pass

                    # 2.10 Delete experiments (references stores)
                    session.execute(
                        text("DELETE FROM experiments WHERE store_id = :store_id"),
                        {"store_id": store_id_str}
                    )

                    # 2.11 Delete campaign_execution (references stores)
                    session.execute(
                        text("DELETE FROM campaign_execution WHERE store_id = :store_id"),
                        {"store_id": store_id_str}
                    )

                    # 2.12 Finally delete the store itself
                    session.execute(
                        text("DELETE FROM stores WHERE id = :store_id"),
                        {"store_id": store_id_str}
                    )
                
                    session.commit()

                    invalidate_cache()

                    try:
                        from app.services.billing_service import BillingService
                        BillingService.invalidate_store_cache(store_id)
                    except Exception:
                        pass

                    try:
                        from app.core.redis import get_sync_redis
                        r = get_sync_redis()
                        is_shared = r is not None
                        if not is_shared:
                            import redis as redis_lib
                            import os
                            redis_url = os.getenv("REDIS_URL")
                            if redis_url:
                                r = redis_lib.from_url(redis_url, decode_responses=True, socket_connect_timeout=5, socket_timeout=5, max_connections=1)
                        if r:
                            try:
                                keys = r.keys(f"collection_products:{shop_domain}:*")
                                if keys:
                                    r.delete(*keys)
                                    logger.info(f"Cleared {len(keys)} Redis recommendation cache keys for {shop_domain}")
                            finally:
                                if not is_shared:
                                    r.close()
                    except Exception:
                        pass

                    logger.info(f"Store {shop_domain} and all associated data permanently deleted (GDPR)")
                
                except Exception as e:
                    session.rollback()
                    logger.error(f"Error deleting store data for {shop_domain}: {e}", exc_info=True)
                    raise
        return await run_in_threadpool(_sync)

    # ==================== BATCH QUERY METHODS (N+1 FIXES) ====================

    @staticmethod
    async def get_stores_by_ids(store_ids: List[UUID]) -> Dict[UUID, Store]:
        """Batch fetch stores by IDs to prevent N+1 queries

        Args:
            store_ids: List of store UUIDs

        Returns:
            Dictionary mapping store_id to Store object
        """
        def _sync():
            if not store_ids:
                return {}

            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, tenant_id, platform, platform_store_id, domain, currency,
                               brand_tone, status, frequency_caps, paused, installed_at, created_at,
                               name, access_token, hmac_secret, config_updated_at,
                               email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name
                        FROM stores
                        WHERE id = ANY(CAST(:store_ids AS uuid[]))
                    """),
                    {"store_ids": [str(sid) for sid in store_ids]}
                )

                stores = {}
                for row in result.fetchall():
                    store_id = row[0] if isinstance(row[0], UUID) else UUID(row[0])
                    store = Store(
                        id=str(store_id),
                        tenant_id=str(row[1]) if row[1] else None,
                        platform=row[2],
                        platform_store_id=row[3],
                        domain=row[4],
                        currency=row[5],
                        brand_tone=row[6],
                        status=row[7],
                        frequency_caps=row[8] if row[8] else None,
                        paused=row[9],
                        installed_at=row[10],
                        created_at=row[11],
                        name=row[12],
                        access_token=row[13],
                        hmac_secret=row[14],
                        config_updated_at=row[15],
                        email=row[16],
                        customer_email=row[17],
                        timezone=row[18],
                        myshopify_domain=row[19],
                        shop_owner=row[20],
                        money_format=row[21],
                        plan_display_name=row[22]
                    )
                    stores[store_id] = store

                return stores
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_customers_with_orders_batch(customer_ids: List[UUID]) -> Dict[UUID, List[Dict[str, Any]]]:
        """Batch fetch orders for multiple customers to prevent N+1 queries

        Args:
            customer_ids: List of customer UUIDs

        Returns:
            Dictionary mapping customer_id to list of order dictionaries
        """
        def _sync():
            if not customer_ids:
                return {}

            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, external_order_id, total_amount, ordered_at, created_at, customer_id
                        FROM orders
                        WHERE customer_id = ANY(CAST(:customer_ids AS uuid[]))
                        ORDER BY ordered_at DESC
                        LIMIT 1000
                    """),
                    {"customer_ids": [str(cid) for cid in customer_ids]}
                )

                orders_by_customer: Dict[UUID, List[Dict[str, Any]]] = {}
                for row in result.fetchall():
                    customer_id = row[5] if isinstance(row[5], UUID) else UUID(row[5])
                    if customer_id not in orders_by_customer:
                        orders_by_customer[customer_id] = []

                    orders_by_customer[customer_id].append({
                        "id": str(row[0]),
                        "external_order_id": row[1],
                        "total_amount": float(row[2]) if row[2] else 0.0,
                        "ordered_at": row[3],
                        "created_at": row[4]
                    })

                return orders_by_customer
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_customers_by_ids(customer_ids: List[UUID]) -> Dict[UUID, Customer]:
        """Batch fetch customers by IDs to prevent N+1 queries

        Args:
            customer_ids: List of customer UUIDs

        Returns:
            Dictionary mapping customer_id to Customer object
        """
        def _sync():
            if not customer_ids:
                return {}

            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, store_id, external_customer_id, email, first_name, last_name,
                               phone, email_opt_in, sms_opt_in, created_at, updated_at
                        FROM customers
                        WHERE id = ANY(CAST(:customer_ids AS uuid[]))
                    """),
                    {"customer_ids": [str(cid) for cid in customer_ids]}
                )

                customers = {}
                for row in result.fetchall():
                    customer_id = row[0] if isinstance(row[0], UUID) else UUID(row[0])
                    customer = Customer(
                        id=str(customer_id),
                        store_id=str(row[1]) if row[1] else None,
                        external_customer_id=row[2],
                        email=row[3],
                        first_name=row[4],
                        last_name=row[5],
                        phone=row[6],
                        email_opt_in=row[7],
                        sms_opt_in=row[8],
                        created_at=row[9],
                        updated_at=row[10]
                    )
                    customers[customer_id] = customer

                return customers
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_customers_comprehensive_batch(customer_ids: List[UUID], store_ids: List[UUID]) -> Dict[UUID, Dict[str, Any]]:
        """Batch fetch comprehensive customer data including orders and events

        This method fetches all customer data in a single query to prevent N+1 issues
        when processing multiple customers.

        Args:
            customer_ids: List of customer UUIDs
            store_ids: List of store UUIDs (for filtering)

        Returns:
            Dictionary mapping customer_id to comprehensive customer data
        """
        def _sync():
            if not customer_ids or not store_ids:
                return {}

            with Session(DatabaseService.get_engine()) as session:
                # Fetch customers with their order aggregates in a single query
                result = session.execute(
                    text("""
                        SELECT
                            c.id,
                            c.store_id,
                            c.external_customer_id,
                            c.email,
                            c.first_name,
                            c.last_name,
                            c.phone,
                            c.email_opt_in,
                            c.sms_opt_in,
                            c.created_at,
                            c.updated_at,
                            c.redacted_at,
                            COALESCE(o.total_orders, 0) as total_orders,
                            COALESCE(o.total_spent, 0.0) as total_spent,
                            o.last_order_at,
                            COALESCE(e.total_events, 0) as total_events,
                            e.last_event_at
                        FROM customers c
                        LEFT JOIN (
                            SELECT
                                customer_id,
                                COUNT(*) as total_orders,
                                SUM(total_amount) as total_spent,
                                MAX(ordered_at) as last_order_at
                            FROM orders
                            WHERE customer_id = ANY(CAST(:customer_ids AS uuid[]))
                            GROUP BY customer_id
                        ) o ON c.id = o.customer_id
                        LEFT JOIN (
                            SELECT
                                customer_id,
                                COUNT(*) as total_events,
                                MAX(occurred_at) as last_event_at
                            FROM events
                            WHERE customer_id = ANY(CAST(:customer_ids AS uuid[]))
                            GROUP BY customer_id
                        ) e ON c.id = e.customer_id
                        WHERE c.id = ANY(CAST(:customer_ids AS uuid[]))
                        AND c.store_id = ANY(CAST(:store_ids AS uuid[]))
                    """),
                    {
                        "customer_ids": [str(cid) for cid in customer_ids],
                        "store_ids": [str(sid) for sid in store_ids]
                    }
                )

                customers_data = {}
                for row in result.fetchall():
                    customer_id = row[0] if isinstance(row[0], UUID) else UUID(row[0])
                    customers_data[customer_id] = {
                        "customer": {
                            "id": str(row[0]),
                            "store_id": str(row[1]),
                            "external_customer_id": row[2],
                            "email": row[3],
                            "first_name": row[4],
                            "last_name": row[5],
                            "phone": row[6],
                            "email_opt_in": row[7],
                            "sms_opt_in": row[8],
                            "created_at": row[9],
                            "updated_at": row[10],
                            "redacted_at": row[11]
                        },
                        "metrics": {
                            "total_orders": int(row[12] or 0),
                            "total_spent": float(row[13] or 0.0),
                            "last_order_at": row[14],
                            "total_events": int(row[15] or 0),
                            "last_event_at": row[16]
                        }
                    }

                return customers_data
        return await run_in_threadpool(_sync)

    # ==================== USER OPERATIONS ====================

    @staticmethod
    async def get_user_by_id(user_id: UUID) -> Optional[Dict[str, Any]]:
        """Get user by ID
        
        Args:
            user_id: User UUID
            
        Returns:
            User dictionary or None if not found
        """
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        SELECT id, email, first_name, last_name, phone, 
                               is_active, role, created_at, updated_at, last_login_at
                        FROM users
                        WHERE id = :user_id
                    """),
                    {"user_id": str(user_id)}
                )
                row = result.fetchone()
                if row:
                    return {
                        "id": str(row[0]),
                        "email": row[1],
                        "first_name": row[2],
                        "last_name": row[3],
                        "phone": row[4],
                        "is_active": row[5],
                        "role": row[6],
                        "created_at": row[7],
                        "updated_at": row[8],
                        "last_login_at": row[9]
                    }
                return None
        return await run_in_threadpool(_sync)

    @staticmethod
    def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
        """Get user by email (synchronous version for auth_service)
        
        Args:
            email: User email address
            
        Returns:
            User dictionary or None if not found
        """
        with Session(DatabaseService.get_engine()) as session:
            result = session.execute(
                text("""
                    SELECT id, email, first_name, last_name, phone, 
                           is_active, role, created_at, updated_at, last_login_at,
                           hashed_password
                    FROM users
                    WHERE email = :email
                """),
                {"email": email.lower().strip()}
            )
            row = result.fetchone()
            if row:
                return {
                    "id": str(row[0]),
                    "email": row[1],
                    "first_name": row[2],
                    "last_name": row[3],
                    "phone": row[4],
                    "is_active": row[5],
                    "role": row[6],
                    "created_at": row[7],
                    "updated_at": row[8],
                    "last_login_at": row[9],
                    "hashed_password": row[10]
                }
            return None

    @staticmethod
    async def create_user(user_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new user
        
        Args:
            user_data: Dictionary containing user data
                - email (str, required)
                - first_name (str, optional)
                - last_name (str, optional)
                - phone (str, optional)
                - hashed_password (str, required)
                - is_active (bool, optional, default=True)
                - role (str, optional, default='user')
        
        Returns:
            Created user dictionary
        
        Raises:
            Exception: If user creation fails
        """
        def _sync():
            with Session(DatabaseService.get_engine()) as session:
                result = session.execute(
                    text("""
                        INSERT INTO users (email, first_name, last_name, phone,
                                          hashed_password, is_active, role, created_at)
                        VALUES (:email, :first_name, :last_name, :phone,
                               :hashed_password, :is_active, :role, NOW())
                        RETURNING id, email, first_name, last_name, phone,
                                 is_active, role, created_at
                    """),
                    {
                        "email": user_data["email"].lower().strip(),
                        "first_name": user_data.get("first_name"),
                        "last_name": user_data.get("last_name"),
                        "phone": user_data.get("phone"),
                        "hashed_password": user_data["hashed_password"],
                        "is_active": user_data.get("is_active", True),
                        "role": user_data.get("role", "user")
                    }
                )
                row = result.fetchone()
                session.commit()
                return {
                    "id": str(row[0]),
                    "email": row[1],
                    "first_name": row[2],
                    "last_name": row[3],
                    "phone": row[4],
                    "is_active": row[5],
                    "role": row[6],
                    "created_at": row[7]
                }
        return await run_in_threadpool(_sync)


db_service = DatabaseService()
