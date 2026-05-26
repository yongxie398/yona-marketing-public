# Comprehensive Database Service
# Complete CRUD operations for all PRD-compliant models

from typing import List, Optional, Dict, Any, Union
from uuid import UUID
from datetime import datetime
import logging
from sqlalchemy import text
from sqlalchemy.orm import Session

# Import all models from modular structure
from app.models import *
from app.db import engine

logger = logging.getLogger(__name__)

class DatabaseService:
    """Complete database service covering all PRD models"""
    
    # ==================== MULTI-TENANCY OPERATIONS ====================
    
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
            session.commit()
            row = result.fetchone()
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

    @staticmethod
    async def list_tenants(skip: int = 0, limit: int = 100) -> List[Tenant]:
        """List all tenants with pagination"""
        with Session(engine) as session:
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

    @staticmethod
    async def create_store(store_data: StoreCreate) -> Store:
        """Create a new store"""
        with Session(engine) as session:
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
                                        name, access_token, hmac_secret, config_updated_at)
                    VALUES (:tenant_id, :platform, :platform_store_id, :domain, :currency, :brand_tone, :status, :frequency_caps, :paused, NOW(), NOW(),
                             :name, :access_token, :hmac_secret, :config_updated_at)
                    RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                              name, access_token, hmac_secret, config_updated_at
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
                    "config_updated_at": store_data.config_updated_at
                }
            )
            session.commit()
            row = result.fetchone()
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
                config_updated_at=row[15]
            )

    @staticmethod
    async def get_store(store_id: UUID) -> Optional[Store]:
        """Get store by ID"""
        import json
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                           name, access_token, hmac_secret, config_updated_at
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
                    config_updated_at=row[15]
                )
            return None
    
    @staticmethod
    async def get_store_by_domain(domain: str) -> Optional[Store]:
        """Get store by domain"""
        import json
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                           name, access_token, hmac_secret, config_updated_at
                    FROM stores
                    WHERE domain = :domain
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
                    config_updated_at=row[15]
                )
            return None
    
    @staticmethod
    async def uninstall_store(store_id: UUID) -> Store:
        """Uninstall a store by updating status to 'uninstalled'"""
        import json
        with Session(engine) as session:
            result = session.execute(
                text("""
                    UPDATE stores
                    SET status = 'uninstalled'
                    WHERE id = :store_id
                    RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                              name, access_token, hmac_secret, config_updated_at
                """),
                {"store_id": str(store_id)}
            )
            session.commit()
            row = result.fetchone()
            if not row:
                raise ValueError(f"Store with ID {store_id} does not exist")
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
                config_updated_at=row[16]
            )

    @staticmethod
    async def update_store(store_id: UUID, store_data: StoreUpdate) -> Optional[Store]:
        """Update store information"""
        import json
        with Session(engine) as session:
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

            if store_data.frequency_caps is not None:
                updates.append("frequency_caps = :frequency_caps")
                params["frequency_caps"] = json.dumps(store_data.frequency_caps)
            if store_data.paused is not None:
                updates.append("paused = :paused")
                params["paused"] = store_data.paused
            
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
            
            if not updates:
                return await DatabaseService.get_store(store_id)
            
            updates.append("installed_at = NOW()")  # Using installed_at as general update timestamp since there's no updated_at column
            update_sql = f"""
                UPDATE stores 
                SET {', '.join(updates)}
                WHERE id = :store_id
                RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at,
                          name, access_token, hmac_secret, config_updated_at
            """
            
            result = session.execute(text(update_sql), params)
            session.commit()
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
                    config_updated_at=row[15]
                )
            return None

    # ==================== CUSTOMER OPERATIONS ====================
    
    @staticmethod
    async def create_customer(customer_data: CustomerCreate) -> Customer:
        """Create a new customer"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    INSERT INTO customers (store_id, external_customer_id, email, first_name, last_name, marketing_opt_in, created_at)
                    VALUES (:store_id, :external_customer_id, :email, :first_name, :last_name, :marketing_opt_in, NOW())
                    RETURNING id, store_id, external_customer_id, email, first_name, last_name, marketing_opt_in, created_at
                """),
                {
                    "store_id": str(customer_data.store_id),
                    "external_customer_id": customer_data.external_customer_id,
                    "email": customer_data.email,
                    "first_name": customer_data.first_name,
                    "last_name": customer_data.last_name,
                    "marketing_opt_in": customer_data.marketing_opt_in
                }
            )
            session.commit()
            row = result.fetchone()
            return Customer(
                id=row[0],
                store_id=row[1],
                external_customer_id=row[2],
                email=row[3],
                first_name=row[4],
                last_name=row[5],
                marketing_opt_in=row[6],
                created_at=row[7]
            )

    @staticmethod
    async def get_customer(customer_id: UUID) -> Optional[Customer]:
        """Get customer by ID"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, store_id, external_customer_id, email, first_name, last_name, marketing_opt_in, created_at
                    FROM customers
                    WHERE id = :customer_id
                """),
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
                    marketing_opt_in=row[6],
                    created_at=row[7]
                )
            return None

    @staticmethod
    async def update_customer(customer_id: UUID, customer_data: CustomerUpdate) -> Optional[Customer]:
        """Update customer"""
        with Session(engine) as session:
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
            if customer_data.marketing_opt_in is not None:
                updates.append("marketing_opt_in = :marketing_opt_in")
                params["marketing_opt_in"] = customer_data.marketing_opt_in
            
            if not updates:
                return await DatabaseService.get_customer(customer_id)
            
            updates.append("updated_at = NOW()")
            update_sql = f"""
                UPDATE customers 
                SET {', '.join(updates)}
                WHERE id = :customer_id
                RETURNING id, store_id, external_customer_id, email, first_name, last_name, marketing_opt_in, created_at
            """
            
            result = session.execute(text(update_sql), params)
            session.commit()
            row = result.fetchone()
            if row:
                return Customer(
                    id=row[0],
                    store_id=row[1],
                    external_customer_id=row[2],
                    email=row[3],
                    first_name=row[4],
                    last_name=row[5],
                    marketing_opt_in=row[6],
                    created_at=row[7]
                )
            return None

    # ==================== CATALOG OPERATIONS ====================
    
    @staticmethod
    async def create_product(product_data: ProductCreate) -> Product:
        """Create a new product"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    INSERT INTO products (store_id, external_product_id, title, category, price, margin_estimate, status, created_at)
                    VALUES (:store_id, :external_product_id, :title, :category, :price, :margin_estimate, :status, NOW())
                    RETURNING id, store_id, external_product_id, title, category, price, margin_estimate, status, created_at
                """),
                {
                    "store_id": str(product_data.store_id),
                    "external_product_id": product_data.external_product_id,
                    "title": product_data.title,
                    "category": product_data.category,
                    "price": product_data.price,
                    "margin_estimate": product_data.margin_estimate,
                    "status": product_data.status
                }
            )
            session.commit()
            row = result.fetchone()
            return Product(
                id=row[0],
                store_id=row[1],
                external_product_id=row[2],
                title=row[3],
                category=row[4],
                price=row[5],
                margin_estimate=row[6],
                status=row[7],
                created_at=row[8]
            )

    @staticmethod
    async def get_product(product_id: UUID) -> Optional[Product]:
        """Get product by ID"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, store_id, external_product_id, title, category, price, margin_estimate, status, created_at
                    FROM products
                    WHERE id = :product_id
                """),
                {"product_id": str(product_id)}
            )
            row = result.fetchone()
            if row:
                return Product(
                    id=row[0],
                    store_id=row[1],
                    external_product_id=row[2],
                    title=row[3],
                    category=row[4],
                    price=row[5],
                    margin_estimate=row[6],
                    status=row[7],
                    created_at=row[8]
                )
            return None

    @staticmethod
    async def create_order(order_data: OrderCreate) -> Order:
        """Create a new order"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    INSERT INTO orders (store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at)
                    VALUES (:store_id, :customer_id, :external_order_id, :total_amount, :currency, :ordered_at, NOW())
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
            session.commit()
            row = result.fetchone()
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

    # ==================== EVENT OPERATIONS ====================
    
    @staticmethod
    async def create_event(event_data: EventCreate) -> Event:
        """Create a new event"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    INSERT INTO events (store_id, customer_id, event_type, occurred_at, payload, external_event_id, created_at)
                    VALUES (:store_id, :customer_id, :event_type, :occurred_at, :payload, :external_event_id, NOW())
                    RETURNING id, store_id, customer_id, event_type, occurred_at, payload, external_event_id, created_at
                """),
                {
                    "store_id": str(event_data.store_id),
                    "customer_id": str(event_data.customer_id) if event_data.customer_id else None,
                    "event_type": event_data.event_type,
                    "occurred_at": event_data.occurred_at,
                    "payload": event_data.payload,
                    "external_event_id": event_data.external_event_id if hasattr(event_data, 'external_event_id') else None
                }
            )
            session.commit()
            row = result.fetchone()
            return Event(
                id=row[0],
                store_id=row[1],
                customer_id=row[2],
                event_type=row[3],
                occurred_at=row[4],
                payload=row[5],
                external_event_id=row[6],
                created_at=row[7]
            )

    # ==================== AI ENGINE OPERATIONS ====================
    
    @staticmethod
    async def create_ai_context(context_data: AIContextCreate) -> AIContext:
        """Create a new AI context"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    INSERT INTO ai_contexts (store_id, customer_id, trigger_event_id, context_payload, created_at)
                    VALUES (:store_id, :customer_id, :trigger_event_id, :context_payload, NOW())
                    RETURNING id, store_id, customer_id, trigger_event_id, context_payload, created_at
                """),
                {
                    "store_id": str(context_data.store_id),
                    "customer_id": str(context_data.customer_id),
                    "trigger_event_id": str(context_data.trigger_event_id),
                    "context_payload": context_data.context_payload
                }
            )
            session.commit()
            row = result.fetchone()
            return AIContext(
                id=row[0],
                store_id=row[1],
                customer_id=row[2],
                trigger_event_id=row[3],
                context_payload=row[4],
                created_at=row[5]
            )

    @staticmethod
    async def create_ai_decision(decision_data: AIDecisionCreate) -> AIDecision:
        """Create a new AI decision"""
        with Session(engine) as session:
            # Get store_id from context to link decision directly to store
            context_result = session.execute(
                text("SELECT store_id FROM ai_contexts WHERE id = :context_id"),
                {"context_id": str(decision_data.context_id)}
            )
            context_row = context_result.fetchone()
            store_id = context_row[0] if context_row else None
            
            result = session.execute(
                text("""
                    INSERT INTO ai_decisions (context_id, store_id, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at)
                    VALUES (:context_id, :store_id, :decision_type, :campaign_type, :channel, :scheduled_at, :decision_reason, NOW())
                    RETURNING id, context_id, store_id, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at
                """),
                {
                    "context_id": str(decision_data.context_id),
                    "store_id": str(store_id) if store_id else None,
                    "decision_type": decision_data.decision_type,
                    "campaign_type": decision_data.campaign_type,
                    "channel": decision_data.channel,
                    "scheduled_at": decision_data.scheduled_at,
                    "decision_reason": decision_data.decision_reason
                }
            )
            session.commit()
            row = result.fetchone()
            return AIDecision(
                id=row[0],
                context_id=row[1],
                store_id=row[2],
                decision_type=row[3],
                campaign_type=row[4],
                channel=row[5],
                scheduled_at=row[6],
                decision_reason=row[7],
                created_at=row[8]
            )

    @staticmethod
    async def update_fatigue_state(fatigue_data: FatigueStateCreate) -> FatigueState:
        """Upsert fatigue state for a customer"""
        with Session(engine) as session:
            # First try to update existing record
            result = session.execute(
                text("""
                    UPDATE fatigue_state 
                    SET messages_24h = :messages_24h, 
                        messages_7d = :messages_7d, 
                        last_sent_at = :last_sent_at
                    WHERE store_id = :store_id AND customer_id = :customer_id
                    RETURNING store_id, customer_id, messages_24h, messages_7d, last_sent_at
                """),
                {
                    "store_id": str(fatigue_data.store_id),
                    "customer_id": str(fatigue_data.customer_id),
                    "messages_24h": fatigue_data.messages_24h,
                    "messages_7d": fatigue_data.messages_7d,
                    "last_sent_at": fatigue_data.last_sent_at
                }
            )
            
            row = result.fetchone()
            if not row:
                # Insert new record if update didn't affect any rows
                result = session.execute(
                    text("""
                        INSERT INTO fatigue_state (store_id, customer_id, messages_24h, messages_7d, last_sent_at)
                        VALUES (:store_id, :customer_id, :messages_24h, :messages_7d, :last_sent_at)
                        RETURNING store_id, customer_id, messages_24h, messages_7d, last_sent_at
                    """),
                    {
                        "store_id": str(fatigue_data.store_id),
                        "customer_id": str(fatigue_data.customer_id),
                        "messages_24h": fatigue_data.messages_24h,
                        "messages_7d": fatigue_data.messages_7d,
                        "last_sent_at": fatigue_data.last_sent_at
                    }
                )
                row = result.fetchone()
            
            session.commit()
            return FatigueState(
                store_id=row[0],
                customer_id=row[1],
                messages_24h=row[2],
                messages_7d=row[3],
                last_sent_at=row[4]
            )

    @staticmethod
    async def get_fatigue_state(store_id: UUID, customer_id: UUID) -> Optional[FatigueState]:
        """Get fatigue state for a customer"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT store_id, customer_id, messages_24h, messages_7d, last_sent_at
                    FROM fatigue_state
                    WHERE store_id = :store_id AND customer_id = :customer_id
                """),
                {
                    "store_id": str(store_id),
                    "customer_id": str(customer_id)
                }
            )
            row = result.fetchone()
            if row:
                return FatigueState(
                    store_id=row[0],
                    customer_id=row[1],
                    messages_24h=row[2],
                    messages_7d=row[3],
                    last_sent_at=row[4]
                )
            return None

    @staticmethod
    async def get_ai_context(context_id: UUID) -> Optional[Dict[str, Any]]:
        """Get AI context by ID"""
        with Session(engine) as session:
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
                return {
                    "id": str(row[0]),
                    "store_id": str(row[1]),
                    "customer_id": str(row[2]),
                    "trigger_event_id": str(row[3]),
                    "context_payload": row[4],
                    "created_at": row[5]
                }
            return None

    @staticmethod
    async def get_ai_decision(decision_id: UUID) -> Optional[Dict[str, Any]]:
        """Get AI decision by ID"""
        with Session(engine) as session:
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
                    "decision_type": row[2],
                    "campaign_type": row[3],
                    "channel": row[4],
                    "scheduled_at": row[5],
                    "decision_reason": row[6],
                    "created_at": row[7]
                }
            return None

   
    @staticmethod
    async def get_ai_decisions(store_id: str) -> List[Dict[str, Any]]:
        """Get all AI decisions for a specific store"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, context_id, store_id, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at
                    FROM ai_decisions
                    WHERE store_id = :store_id
                    ORDER BY created_at DESC
                """),
                {"store_id": str(store_id)}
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

    @staticmethod
    async def get_customer_comprehensive_data(customer_id: str, store_id: str) -> Dict[str, Any]:
        """Get comprehensive customer data for AI feature engineering"""
        with Session(engine) as session:
            # Get customer info
            customer_result = session.execute(
                text("""
                    SELECT id, email, first_name, last_name, marketing_opt_in, created_at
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
                    "marketing_opt_in": customer_row[4],
                    "created_at": customer_row[5]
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
                    "payload": row[3],
                    "created_at": row[4]
                })
            
            return {
                "customer": customer_data,
                "orders": orders,
                "events": events
            }

    # ==================== COMMUNICATION OPERATIONS ====================
    
    @staticmethod
    async def create_message(message_data: MessageCreate) -> Message:
        """Create a new message"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    INSERT INTO messages 
                    (store_id, customer_id, decision_id, channel, status, sent_at, 
                     message_id, subject, content, error_details, created_at)
                    VALUES (:store_id, :customer_id, :decision_id, :channel, :status, :sent_at, 
                            :message_id, :subject, :content, :error_details, NOW())
                    RETURNING id, store_id, customer_id, decision_id, channel, status, 
                            sent_at, message_id, subject, content, error_details, created_at
                """),
                {
                    "store_id": str(message_data.store_id),
                    "customer_id": str(message_data.customer_id),
                    "decision_id": str(message_data.decision_id),
                    "channel": message_data.channel,
                    "status": message_data.status,
                    "sent_at": message_data.sent_at,
                    "message_id": message_data.message_id,
                    "subject": message_data.subject,
                    "content": message_data.content,
                    "error_details": message_data.error_details
                }
            )
            session.commit()
            row = result.fetchone()
            return Message(
                id=row[0],
                store_id=row[1],
                customer_id=row[2],
                decision_id=row[3],
                channel=row[4],
                status=row[5],
                sent_at=row[6],
                message_id=row[7],
                subject=row[8],
                content=row[9],
                error_details=row[10],
                created_at=row[11]
            )

    @staticmethod
    async def update_message_status(
        message_id: str,
        status: str,
        status_timestamp: datetime
    ) -> bool:
        """Update message status based on external webhook events"""
        with Session(engine) as session:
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
            
            session.commit()
            row = result.fetchone()
            return row is not None  # Return True if any row was updated

    @staticmethod
    async def log_campaign_execution(execution_result: Dict[str, Any]):
        """Log campaign execution for learning feedback"""
        # In a full implementation, this would store execution results in a dedicated table
        # For now, we'll update the message record with execution details
        with Session(engine) as session:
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

    @staticmethod
    async def store_decision_context(campaign_id: str, context_data: Dict[str, Any]):
        """Store decision context for future feedback"""
        # In a full implementation, this would store context data in a dedicated table
        # For now, we'll store it as part of the message record
        with Session(engine) as session:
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

    @staticmethod
    async def get_campaign_execution_data(campaign_id: str) -> Optional[Dict[str, Any]]:
        """Get campaign execution data for feedback processing"""
        with Session(engine) as session:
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

    @staticmethod
    async def get_campaigns_executed_since(since_time: datetime) -> List[Dict[str, Any]]:
        """Get campaigns executed since a specific time"""
        with Session(engine) as session:
            # Query messages table for campaigns executed since the given time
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
                """),
                {"since_time": since_time}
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

    @staticmethod
    async def schedule_campaign(customer_id: str, store_id: str, scheduled_time: datetime, decision: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Schedule a campaign for future execution"""
        with Session(engine) as session:
            # For scheduled campaigns without context, we need to create the decision with store_id
            decision_result = session.execute(
                text("""
                    INSERT INTO ai_decisions (context_id, store_id, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at)
                    VALUES (NULL, :store_id, :decision_type, :campaign_type, :channel, :scheduled_at, :decision_reason, NOW())
                    RETURNING id
                """),
                {
                    "store_id": str(store_id),
                    "decision_type": decision.get('decision_type', 'send'),
                    "campaign_type": decision.get('campaign_type', 'generic'),
                    "channel": decision.get('channel', 'email'),
                    "scheduled_at": scheduled_time,
                    "decision_reason": decision.get('reason', 'Scheduled by AI')
                }
            )
            decision_id = decision_result.fetchone()[0]
            
            # Create a message record with scheduled status
            message_result = session.execute(
                text("""
                    INSERT INTO messages (store_id, customer_id, decision_id, channel, status, sent_at, created_at)
                    VALUES (:store_id, :customer_id, :decision_id, :channel, 'scheduled', :scheduled_at, NOW())
                    RETURNING id
                """),
                {
                    "store_id": str(store_id),
                    "customer_id": str(customer_id),
                    "decision_id": str(decision_id),
                    "channel": decision.get('channel', 'email'),
                    "scheduled_at": scheduled_time
                }
            )
            message_id = message_result.fetchone()[0]
            
            session.commit()
            
            return {
                "id": str(message_id),
                "decision_id": str(decision_id),
                "scheduled_time": scheduled_time,
                "status": "scheduled"
            }

    @staticmethod
    async def get_customer_journey_state(customer_id: str, store_id: str) -> Dict[str, Any]:
        """Get customer journey state"""
        with Session(engine) as session:
            # Query the most recent event for the customer to determine journey state
            result = session.execute(
                text("""
                    SELECT event_type, occurred_at, payload
                    FROM events
                    WHERE customer_id = :customer_id
                    ORDER BY occurred_at DESC
                    LIMIT 1
                """),
                {"customer_id": str(customer_id)}
            )
            row = result.fetchone()
            
            if row:
                event_type = row[0]
                # Map event types to journey states
                event_to_state = {
                    'product_view': 'browsing',
                    'add_to_cart': 'cart_active',
                    'checkout_started': 'checkout_active',
                    'order_completed': 'purchased',
                    'order_cancelled': 'at_risk',
                    'email_opened': 're_engaged',
                    'email_clicked': 're_engaged',
                    'email_unsubscribed': 'disengaged'
                }
                
                current_state = event_to_state.get(event_type, 'browsing')
                
                return {
                    "current_state": current_state,
                    "last_event_type": event_type,
                    "last_event_time": row[1],
                    "last_event_payload": row[2]
                }
            
            # Default state if no events found
            return {"current_state": "new_customer"}

    @staticmethod
    async def get_customer_events(customer_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Get customer events for behavioral analysis"""
        with Session(engine) as session:
            # Query the events table for customer events
            result = session.execute(
                text("""
                    SELECT id, event_type, occurred_at, payload, created_at
                    FROM events
                    WHERE customer_id = :customer_id
                    ORDER BY occurred_at DESC
                    LIMIT :limit
                """),
                {
                    "customer_id": str(customer_id),
                    "limit": limit
                }
            )
            rows = result.fetchall()
            
            events = []
            for row in rows:
                events.append({
                    "id": str(row[0]),
                    "event_type": row[1],
                    "occurred_at": row[2],
                    "payload": row[3],
                    "created_at": row[4]
                })
            
            return events

    @staticmethod
    async def get_customer_orders_after_time(customer_id: str, store_id: str, after_time: datetime) -> List[Dict[str, Any]]:
        """Get customer orders after a specific time"""
        with Session(engine) as session:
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

    @staticmethod
    async def get_customer_rfm_score(customer_id: str) -> Optional[Dict[str, Any]]:
        """Get customer RFM score"""
        with Session(engine) as session:
            # Calculate RFM scores based on order data
            result = session.execute(
                text("""
                    SELECT 
                        MAX(ordered_at) as last_order,
                        COUNT(*) as order_count,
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
            recency_days = (datetime.utcnow() - last_order_date).days
            
            # Calculate normalized RFM scores (0-100 scale)
            # Recency: More recent is better
            recency_score = max(0, min(100, 100 - (recency_days / 365 * 100)))
            
            # Frequency: More orders is better (capped at 50 orders = 100 points)
            frequency_score = min(100, (order_count / 50) * 100)
            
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

    @staticmethod
    async def create_ai_generation(ai_gen_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Create a new AI generation record"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    INSERT INTO ai_generations (decision_id, model, prompt, generated_subject, generated_body, latency_ms, created_at)
                    VALUES (:decision_id, :model, :prompt, :generated_subject, :generated_body, :latency_ms, NOW())
                    RETURNING id, decision_id, model, prompt, generated_subject, generated_body, latency_ms, created_at
                """),
                {
                    "decision_id": str(ai_gen_data["decision_id"]) if ai_gen_data.get("decision_id") else None,
                    "model": ai_gen_data["model"],
                    "prompt": ai_gen_data["prompt"],
                    "generated_subject": ai_gen_data["generated_subject"],
                    "generated_body": ai_gen_data["generated_body"],
                    "latency_ms": ai_gen_data.get("latency_ms", 0)
                }
            )
            session.commit()
            row = result.fetchone()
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

    @staticmethod
    async def create_content_template(template_data: ContentTemplateCreate) -> ContentTemplate:
        """Create a new content template"""
        with Session(engine) as session:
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

    # ==================== ANALYTICS OPERATIONS ====================
    
    @staticmethod
    async def create_revenue_attribution(attribution_data: RevenueAttributionCreate) -> RevenueAttribution:
        """Create a new revenue attribution"""
        with Session(engine) as session:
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

    @staticmethod
    async def get_revenue_attribution_by_order(order_id: UUID) -> Optional[RevenueAttribution]:
        """Get revenue attribution for a specific order"""
        with Session(engine) as session:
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

    @staticmethod
    async def get_revenue_by_message(message_id: UUID) -> float:
        """Get total attributed revenue for a specific message"""
        with Session(engine) as session:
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

    @staticmethod
    async def calculate_revenue_attribution(order_id: UUID, customer_id: str, message_ids: List[str]) -> Dict[str, Any]:
        """Calculate revenue attribution for an order based on associated messages"""
        # Implementation of attribution logic based on timing and customer journey
        # For now, implementing a simple last-touch attribution model
        
        # Get all messages sent to this customer before the order was placed
        with Session(engine) as session:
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
                    AND id = ANY(:message_ids)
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
                "calculated_at": datetime.utcnow().isoformat()
            }

    @staticmethod
    async def get_attribution_report(store_id: str, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Generate attribution report for a store within a date range"""
        with Session(engine) as session:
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
                "report_generated_at": datetime.utcnow().isoformat()
            }

    # ==================== SYSTEM OPERATIONS ====================
    
    @staticmethod
    async def health_check() -> Dict[str, Any]:
        """Health check for database connectivity"""
        try:
            with Session(engine) as session:
                result = session.execute(text("SELECT 1"))
                result.fetchone()
                return {"status": "healthy", "database": "connected"}
        except Exception as e:
            logger.error(f"Database health check failed: {str(e)}")
            return {"status": "unhealthy", "database": "disconnected", "error": str(e)}

    @staticmethod
    async def get_table_counts() -> Dict[str, int]:
        """Get counts for all major tables"""
        tables = [
            'tenants', 'stores', 'customers', 'products', 'orders',
            'events', 'ai_contexts', 'ai_decisions', 'fatigue_state',
            'messages', 'revenue_attributions'
        ]
        
        counts = {}
        with Session(engine) as session:
            for table in tables:
                try:
                    result = session.execute(text(f"SELECT COUNT(*) FROM {table}"))
                    count = result.fetchone()[0]
                    counts[table] = count
                except Exception as e:
                    counts[table] = f"Error: {str(e)}"
        
        return counts

    @staticmethod
    async def get_database_stats() -> Dict[str, Any]:
        """Get comprehensive database statistics"""
        return {
            "health": await DatabaseService.health_check(),
            "table_counts": await DatabaseService.get_table_counts(),
            "schema_version": "PRD-compliant",
            "last_updated": datetime.utcnow().isoformat()
        }
    
    @staticmethod
    async def get_store_revenue_analytics(store_id: str) -> Dict[str, Any]:
        """Get revenue analytics for a specific store"""
        with Session(engine) as session:
            # Total attributed revenue for the store
            revenue_result = session.execute(
                text("""
                    SELECT SUM(ra.attributed_amount) as total_attribution,
                           COUNT(DISTINCT ra.order_id) as attributed_orders
                    FROM revenue_attributions ra
                    JOIN messages m ON ra.message_id = m.id
                    WHERE m.store_id = :store_id
                """),
                {"store_id": str(store_id)}
            )
            revenue_row = revenue_result.fetchone()
            
            total_attribution = float(revenue_row[0] or 0.0) if revenue_row else 0.0
            attributed_orders = int(revenue_row[1] or 0) if revenue_row else 0
            
            # Total messages sent for the store
            messages_result = session.execute(
                text("""
                    SELECT COUNT(*) as total_messages
                    FROM messages
                    WHERE store_id = :store_id
                """),
                {"store_id": str(store_id)}
            )
            messages_row = messages_result.fetchone()
            total_messages = int(messages_row[0] or 0) if messages_row else 0
            
            # Top performing campaigns
            campaigns_result = session.execute(
                text("""
                    SELECT ad.campaign_type as campaign_id,
                           SUM(ra.attributed_amount) as revenue,
                           COUNT(ra.order_id) as attributed_orders
                    FROM revenue_attributions ra
                    JOIN messages m ON ra.message_id = m.id
                    JOIN ai_decisions ad ON m.decision_id = ad.id
                    WHERE m.store_id = :store_id
                    GROUP BY ad.campaign_type
                    ORDER BY SUM(ra.attributed_amount) DESC
                    LIMIT 5
                """),
                {"store_id": str(store_id)}
            )
            campaign_rows = campaigns_result.fetchall()
            
            top_performing_campaigns = [
                {
                    "campaign_id": row[0],
                    "revenue": float(row[1] or 0.0),
                    "attributed_orders": int(row[2] or 0)
                }
                for row in campaign_rows
            ]
            
            # Calculate baseline revenue (if needed, we can define it differently)
            # For now, we'll use a simple calculation
            baseline_result = session.execute(
                text("""
                    SELECT COUNT(o.id) as total_orders, SUM(o.total_amount) as total_revenue
                    FROM orders o
                    JOIN customers c ON o.customer_id = c.id
                    WHERE c.store_id = :store_id
                """),
                {"store_id": str(store_id)}
            )
            baseline_row = baseline_result.fetchone()
            total_orders = int(baseline_row[0] or 0) if baseline_row else 0
            total_revenue = float(baseline_row[1] or 0.0) if baseline_row else 0.0
            baseline_revenue = total_revenue - total_attribution  # Simplified calculation
            
            # Calculate revenue lift
            revenue_lift = total_attribution
            
            # Attribution rate
            attribution_rate = (total_attribution / total_revenue * 100) if total_revenue > 0 else 0
            
            return {
                "store_id": store_id,
                "period": "all_time",
                "total_revenue": total_revenue,
                "attributed_revenue": total_attribution,
                "baseline_revenue": baseline_revenue,
                "revenue_lift": revenue_lift,
                "attribution_rate": round(attribution_rate, 2),
                "total_messages_sent": total_messages,
                "attributed_orders": attributed_orders,
                "top_performing_campaigns": top_performing_campaigns,
                "generated_at": datetime.utcnow().isoformat()
            }


    @staticmethod
    async def get_campaign_performance(store_id: str) -> List[Dict[str, Any]]:
        """Get campaign performance metrics for a specific store"""
        with Session(engine) as session:
            # Query campaign performance metrics
            # This includes emails sent, conversions, revenue generated, etc.
            result = session.execute(
                text("""
                    SELECT 
                        ad.campaign_type,
                        COUNT(m.id) as emails_sent,
                        COUNT(ra.order_id) as conversions,
                        COALESCE(SUM(ra.attributed_amount), 0) as revenue_generated,
                        COUNT(DISTINCT CASE WHEN m.status = 'opened' THEN m.id END) as email_opens,
                        COUNT(DISTINCT CASE WHEN m.status = 'clicked' THEN m.id END) as email_clicks
                    FROM ai_decisions ad
                    LEFT JOIN messages m ON ad.id = m.decision_id
                    LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                    WHERE m.store_id = :store_id
                    GROUP BY ad.campaign_type
                    ORDER BY revenue_generated DESC
                """),
                {"store_id": str(store_id)}
            )
            
            rows = result.fetchall()
            
            performance_metrics = []
            for row in rows:
                campaign_performance = {
                    "campaign_type": row[0],
                    "emails_sent": int(row[1]),
                    "conversions": int(row[2]),
                    "revenue_generated": float(row[3]),
                    "email_opens": int(row[4] or 0),
                    "email_clicks": int(row[5] or 0),
                    "conversion_rate": round((row[2] / row[1] * 100) if row[1] > 0 else 0, 2),
                    "roi": round((row[3] / (row[1] * 0.05)) if row[1] > 0 else 0, 2)  # Assuming $0.05 cost per email
                }
                performance_metrics.append(campaign_performance)
            
            # If no campaigns found, return default values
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
            
            return performance_metrics
    
    @staticmethod
    async def get_next_actions(store_id: str) -> List[str]:
        """Get next AI actions for a specific store"""
        with Session(engine) as session:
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
    async def get_store_metrics(store_id: str) -> Dict[str, Any]:
        """Get store metrics for a specific store"""
        with Session(engine) as session:
            # Get basic store metrics
            # Count events for this store
            events_result = session.execute(
                text("SELECT COUNT(*) FROM events WHERE store_id = :store_id"),
                {"store_id": str(store_id)}
            )
            events_count = events_result.scalar_one_or_none() or 0
            
            # Count AI decisions for this store
            decisions_result = session.execute(
                text("SELECT COUNT(*) FROM ai_decisions WHERE store_id = :store_id"),
                {"store_id": str(store_id)}
            )
            decisions_count = decisions_result.scalar_one_or_none() or 0
            
            # Count messages for this store
            messages_result = session.execute(
                text("SELECT COUNT(*) FROM messages WHERE store_id = :store_id"),
                {"store_id": str(store_id)}
            )
            messages_count = messages_result.scalar_one_or_none() or 0
            
            # Get revenue attribution for this store
            revenue_result = session.execute(
                text("SELECT SUM(attributed_amount) FROM revenue_attributions WHERE EXISTS (SELECT 1 FROM messages WHERE messages.id = revenue_attributions.message_id AND messages.store_id = :store_id)"),
                {"store_id": str(store_id)}
            )
            total_revenue = revenue_result.scalar_one_or_none() or 0
            
            # Get campaign performance metrics
            campaign_result = session.execute(
                text("""
                SELECT 
                    COUNT(DISTINCT m.id) as total_messages_sent,
                    COUNT(DISTINCT ra.order_id) as attributed_orders,
                    COALESCE(SUM(ra.attributed_amount), 0) as attributed_revenue
                FROM messages m
                LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                WHERE m.store_id = :store_id
                """),
                {"store_id": str(store_id)}
            )
            campaign_data = campaign_result.fetchone()
            
            # Calculate additional metrics
            avg_processing_time = 0  # Placeholder - would need actual timing data
            duplicate_events = 0  # Placeholder - would need to track duplicates
            
            # Calculate ROI (simplified calculation)
            roi = (total_revenue / 1000.0) if 1000.0 > 0 else 0  # Using $1000 as a placeholder cost
            
            metrics = {
                "eventsReceived": int(events_count),
                "eventsProcessed": int(decisions_count),  # Using decisions as a proxy for processed events
                "eventsFailed": 0,  # Placeholder - would need actual failure data
                "eventsRetried": 0,  # Placeholder - would need actual retry data
                "avgProcessingTime": avg_processing_time,
                "duplicateEventsDetected": duplicate_events,
                "recoveredRevenue": float(total_revenue),
                "messagesSent": campaign_data[0] if campaign_data else 0,
                "activeCampaigns": 0,  # Placeholder - would need to query active campaigns
                "roi": float(roi),
                "storeId": store_id,
                "generated_at": datetime.utcnow().isoformat()
            }
            
            return metrics


# Singleton instance of the database service
db_service = DatabaseService()

