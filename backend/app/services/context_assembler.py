from datetime import datetime, timedelta, timezone
from typing import Dict, List, Any
import json
import logging

from app.core.config import settings
from app.services.shopify_graphql_service import ShopifyGraphQLService
from app.services.redaction_guard import RedactionGuard

logger = logging.getLogger(__name__)


def normalize_boolean(value: Any) -> bool:
    """
    Normalize a value to a boolean.

    Handles various input types that might come from Shopify webhooks:
    - Boolean True/False -> returns as-is
    - String "true" / "True" / "TRUE" -> True
    - String "false" / "False" / "FALSE" -> False
    - String "1" -> True
    - String "0" -> False
    - None -> False
    - Any other value -> bool(value)

    Args:
        value: Any value that might represent a boolean

    Returns:
        bool: Normalized boolean value
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ('true', '1', 'yes', 'on')
    if value is None:
        return False
    return bool(value)

class ContextAssembler:
    def __init__(self, db_service):
        self.db = db_service
    
    def _safe_get_attr(self, obj, attr_name, default=None):
        """Safely extract attribute from object or dictionary"""
        if hasattr(obj, attr_name):
            return getattr(obj, attr_name)
        elif isinstance(obj, dict):
            return obj.get(attr_name, default)
        else:
            return getattr(obj, attr_name, default)
    
    async def build_context(self, trigger_event_id) -> Dict[str, Any]:
        """Build comprehensive context for AI decision"""
            
        # Get the triggering event
        trigger_event = await self.db.get_event(trigger_event_id)
            
        # Extract customer and product information directly from the trigger event payload
        # This ensures we're using the most current data from the webhook
        event_payload = getattr(trigger_event, 'payload', trigger_event.get('payload') if isinstance(trigger_event, dict) else {})
            
        # The payload is now stored directly (not double-wrapped) after event_processor fix
        actual_payload = event_payload
            
        # Build customer context from event payload first, fall back to DB if needed
        customer_payload_data = actual_payload.get('customer', {})
        
        # DEBUG: Log the payload retrieved from database
        logger.info(f"[DEBUG CONTEXT ASSEMBLER] actual_payload type: {type(actual_payload)}")
        logger.info(f"[DEBUG CONTEXT ASSEMBLER] actual_payload keys: {list(actual_payload.keys()) if isinstance(actual_payload, dict) else 'NOT A DICT'}")
        logger.info(f"[DEBUG CONTEXT ASSEMBLER] customer_payload_data: {customer_payload_data}")
        logger.info(f"[DEBUG CONTEXT ASSEMBLER] customer_payload_data type: {type(customer_payload_data)}")
        
        # If customer_payload_data is empty, log the full payload for inspection
        if not customer_payload_data:
            logger.info(f"[DEBUG CONTEXT ASSEMBLER] FULL actual_payload: {actual_payload}")
        
        customer_context = await self._build_customer_context_from_payload(customer_payload_data)
                
        # Enhance with DB data for additional fields like total spent, order count, etc.
        customer_context_db = await self._build_customer_context(
            trigger_event.customer_id if trigger_event.customer_id and str(trigger_event.customer_id).lower() != 'none' else None, 
            trigger_event.store_id
        )
                
        # Prioritize payload data but fill in missing fields from DB
        for key, value in customer_context_db.items():
            if customer_context.get(key) is None or customer_context.get(key) == "":
                customer_context[key] = value
                
        # Ensure customer ID is set from the database record if available
        if customer_context.get('id') is None and customer_context_db.get('id'):
            customer_context['id'] = customer_context_db['id']
            
        # Build product context from event payload first, fall back to DB if needed
        product_context = await self._build_product_context_from_payload(actual_payload)
            
        # If no product data from payload, fall back to DB
        if not product_context and 'line_items' in actual_payload:
            product_context = await self._build_product_context(actual_payload)
        
        # Build cart context with line_items for cart abandonment emails
        cart_context = {}
        if 'line_items' in actual_payload:
            cart_context = {
                "line_items": actual_payload.get('line_items', []),
                "total_price": actual_payload.get('total_price', 0),
                "currency": actual_payload.get('currency', 'USD')
            }
            
        # Build behavioral context
        behavioral_context = await self._build_behavioral_context(
            trigger_event.customer_id if trigger_event.customer_id and str(trigger_event.customer_id).lower() != 'none' else None,
            trigger_event.store_id,
            trigger_event.occurred_at
        )
            
        # Build fatigue context
        fatigue_context = await self._build_fatigue_context(
            trigger_event.customer_id if trigger_event.customer_id and str(trigger_event.customer_id).lower() != 'none' else None,
            trigger_event.store_id
        )
            
        # Build store context
        store_context = await self._build_store_context(trigger_event.store_id)
            
        # Handle both object attributes and dictionary keys for trigger_event
        if hasattr(trigger_event, 'event_type'):
            trigger_event_type = trigger_event.event_type
        elif isinstance(trigger_event, dict):
            trigger_event_type = trigger_event.get('event_type')
        else:
            trigger_event_type = getattr(trigger_event, 'event_type', 'unknown')
            
        # Create a processed trigger_event dict to return
        processed_trigger_event = {
            "id": getattr(trigger_event, 'id', trigger_event.get('id') if isinstance(trigger_event, dict) else None),
            "event_type": trigger_event_type,
            "customer_id": getattr(trigger_event, 'customer_id', trigger_event.get('customer_id') if isinstance(trigger_event, dict) else None),
            "store_id": getattr(trigger_event, 'store_id', trigger_event.get('store_id') if isinstance(trigger_event, dict) else None),
            "occurred_at": getattr(trigger_event, 'occurred_at', trigger_event.get('occurred_at') if isinstance(trigger_event, dict) else None),
            "payload": getattr(trigger_event, 'payload', trigger_event.get('payload') if isinstance(trigger_event, dict) else {})
        }
            
        return {
            "trigger_event": processed_trigger_event,
            "customer": customer_context,
            "product": product_context,
            "cart": cart_context,
            "behavioral": behavioral_context,
            "fatigue": fatigue_context,
            "store": store_context,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    
    async def _build_customer_context_from_payload(self, customer_payload: Dict) -> Dict:
        """Build customer context directly from event payload data"""
        # DEBUG: Log the customer payload to see what we're getting
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[DEBUG CONTEXT] Building customer context from payload: {customer_payload}")
        logger.info(f"[DEBUG CONTEXT] first_name from payload: {customer_payload.get('first_name', 'NOT FOUND')}")
        
        return {
            "id": None,  # Will be filled from DB lookup
            "email": customer_payload.get("email", ""),
            "first_name": customer_payload.get("first_name", ""),
            "last_name": customer_payload.get("last_name", ""),
            "email_opt_in": normalize_boolean(customer_payload.get("accepts_marketing", False)),
            "total_spent": 0,  # Will be updated from DB
            "order_count": 0,  # Will be updated from DB
            "days_since_last_order": 0  # Will be updated from DB
        }
    
    async def _build_product_context_from_payload(self, event_payload: Dict) -> Dict:
        """Build product context directly from event payload data"""
        # Extract product information from line items if available
        line_items = event_payload.get("line_items", [])
        if line_items:
            first_item = line_items[0]
            return {
                "id": first_item.get("product_id"),
                "title": first_item.get("title", ""),
                "category": "",  # Categories might not be in line items
                "price": float(first_item.get("price", 0)),
                "margin_estimate": 50.0  # Default margin
            }
        
        # Fallback to product in payload
        product_data = event_payload.get("product", {})
        if product_data:
            return {
                "id": product_data.get("id"),
                "title": product_data.get("title", ""),
                "category": product_data.get("category", ""),
                "price": float(product_data.get("price", 0)),
                "margin_estimate": 50.0
            }
        
        return {}
    
    async def _fetch_customer_first_name_from_shopify(self, customer_id, store_id) -> str:
        """
        Fetch customer first name from Shopify GraphQL API when missing in database.
        
        Args:
            customer_id: Internal Customer ID (UUID)
            store_id: Internal Store ID (UUID)
            
        Returns:
            Customer first name or empty string
        """
        try:
            # Get customer from database to get external Shopify customer ID
            customer = await self.db.get_customer(customer_id)
            if not customer:
                logger.warning(f"[CONTEXT ASSEMBLER] Customer {customer_id} not found in database")
                return ""
            
            # Get external Shopify customer ID (shopify_customer_id or external_customer_id)
            external_customer_id = self._safe_get_attr(customer, 'external_customer_id')
            shopify_customer_id = self._safe_get_attr(customer, 'shopify_customer_id')
            
            # Use the external ID if available, otherwise we can't fetch from Shopify
            shopify_id = external_customer_id or shopify_customer_id
            if not shopify_id:
                logger.warning(f"[CONTEXT ASSEMBLER] No external Shopify customer ID found for customer {customer_id}")
                return ""
            
            logger.info(f"[CONTEXT ASSEMBLER] Using Shopify customer ID: {shopify_id} (type: {type(shopify_id).__name__})")
            
            # Get store details for Shopify API access
            store = await self.db.get_store(store_id)
            if not store:
                logger.warning(f"[CONTEXT ASSEMBLER] Store {store_id} not found for Shopify API call")
                return ""
            
            # Get Shopify credentials
            store_domain = self._safe_get_attr(store, 'domain')
            
            if not store_domain:
                logger.warning(f"[CONTEXT ASSEMBLER] Missing Shopify domain for store {store_id}")
                return ""
            
            shopify_service = ShopifyGraphQLService(store_domain, store_id=store.id)
            
            # Fetch customer details from Shopify using external ID
            customer_details = await shopify_service.get_customer_details(shopify_id)
            
            if customer_details and customer_details.get('first_name'):
                first_name = customer_details['first_name']
                logger.info(f"[CONTEXT ASSEMBLER] Successfully fetched first_name '{first_name}' from Shopify for customer {customer_id}")
                
                # Update the database with the fetched first_name
                try:
                    await self.db.update_customer_first_name(customer_id, first_name)
                    logger.info(f"[CONTEXT ASSEMBLER] Updated customer {customer_id} first_name in database")
                except Exception as e:
                    logger.warning(f"[CONTEXT ASSEMBLER] Failed to update customer first_name in DB: {e}")
                
                return first_name
            else:
                logger.warning(f"[CONTEXT ASSEMBLER] No first_name found in Shopify for customer {customer_id} (shopify_id: {shopify_id})")
                return ""
                
        except Exception as e:
            logger.error(f"[CONTEXT ASSEMBLER] Error fetching customer first_name from Shopify: {e}")
            return ""
    
    async def _build_customer_context(self, customer_id, store_id) -> Dict:
        """Build customer-specific context"""
        # Check if customer_id is None, 'None' string, or empty
        if not customer_id or str(customer_id).lower() == 'none':
            # Return default customer context when no customer ID is available
            return {
                "id": None,
                "email": None,
                "first_name": None,
                "email_opt_in": None,
                "total_spent": 0,
                "order_count": 0,
                "days_since_last_order": 0
            }
        
        customer = await self.db.get_customer(customer_id)
        
        if RedactionGuard.is_customer_object_redacted(customer):
            logger.info(f"Skipping context for redacted customer {customer_id}")
            return {
                "id": customer.id,
                "email": None,
                "first_name": None,
                "email_opt_in": False,
                "total_spent": 0,
                "order_count": 0,
                "days_since_last_order": 0,
                "redacted_at": customer.redacted_at.isoformat() if customer.redacted_at else None
            }
        
        # Get customer order history
        orders = await self.db.get_customer_orders(customer_id, limit=10)
        
        # Calculate customer metrics
        total_spent = sum(order.total_amount if hasattr(order, 'total_amount') else order.get('total_amount', 0) for order in orders)
        order_count = len(orders)
        days_since_last_order = 0
        
        if orders:
            # Handle both object attributes and dictionary keys for ordered_at
            def get_ordered_at(x):
                if hasattr(x, 'ordered_at'):
                    return x.ordered_at
                elif isinstance(x, dict):
                    return x.get('ordered_at')
                else:
                    return getattr(x, 'ordered_at', datetime.min)
            
            last_order = min(orders, key=get_ordered_at)
            # Handle both object attributes and dictionary keys for last_order.ordered_at
            if hasattr(last_order, 'ordered_at'):
                last_order_date = last_order.ordered_at
            elif isinstance(last_order, dict):
                last_order_date = last_order.get('ordered_at', datetime.min)
            else:
                last_order_date = getattr(last_order, 'ordered_at', datetime.min)
            
            # Calculate days difference - handle timezone-aware vs naive datetime
            utc_now = datetime.now(timezone.utc)
            if last_order_date:
                # Ensure both datetimes are aware for comparison
                if last_order_date.tzinfo is None:
                    # Convert timezone-naive datetime to aware
                    last_order_date = last_order_date.replace(tzinfo=timezone.utc)
                
                # Calculate difference in days
                days_since_last_order = abs((utc_now - last_order_date).days)
            else:
                days_since_last_order = 0
        
        # If first_name is missing, try to fetch from Shopify
        first_name = customer.first_name
        if not first_name:
            logger.info(f"[CONTEXT ASSEMBLER] Customer {customer_id} missing first_name, fetching from Shopify...")
            first_name = await self._fetch_customer_first_name_from_shopify(customer_id, store_id)
        
        return {
            "id": customer.id,
            "email": customer.email,
            "first_name": first_name,
            "email_opt_in": customer.email_opt_in,
            "total_spent": total_spent,
            "order_count": order_count,
            "days_since_last_order": days_since_last_order
        }
    
    async def _build_product_context(self, event_payload: Dict) -> Dict:
        """Build product-specific context from event payload only (no database lookup)"""
        # Extract product information from line_items in the webhook payload
        if "line_items" in event_payload and event_payload["line_items"]:
            first_item = event_payload["line_items"][0]
            return {
                "id": first_item.get("product_id"),
                "title": first_item.get("title", ""),
                "category": "",  # Not available in checkout webhook
                "price": float(first_item.get("price", 0)),
                "margin_estimate": 50.0  # Default margin
            }
        
        # Fallback to product in payload (for product webhooks)
        product_data = event_payload.get("product", {})
        if product_data:
            return {
                "id": product_data.get("id"),
                "title": product_data.get("title", ""),
                "category": product_data.get("category", ""),
                "price": float(product_data.get("price", 0)),
                "margin_estimate": 50.0
            }
        
        return {}
    
    async def _build_behavioral_context(self, customer_id, store_id, current_time: datetime) -> Dict:
        """Build behavioral context for the last 7 days"""
        # Get recent events for this customer - check if customer_id is valid
        if not customer_id or str(customer_id).lower() == 'none':
            # Return empty behavioral context when no customer ID is available
            return {
                "recent_events": {},
                "cart_abandons_7d": 0,
                "email_engagement": {
                    "opens_7d": 0,
                    "clicks_7d": 0
                }
            }
        
        recent_events = await self.db.get_customer_events(
            customer_id, 
            start_time=current_time - timedelta(days=7),
            limit=50
        )
        
        # Categorize events by type
        event_types = {}
        for event in recent_events:
            # Handle both object attributes and dictionary keys for event_type
            if hasattr(event, 'event_type'):
                event_type = event.event_type
            elif isinstance(event, dict):
                event_type = event.get('event_type')
            else:
                event_type = getattr(event, 'event_type', 'unknown')
            
            if event_type not in event_types:
                event_types[event_type] = []
            
            # Handle both object attributes and dictionary keys for occurred_at and payload
            if hasattr(event, 'occurred_at'):
                timestamp = event.occurred_at.isoformat()
            elif isinstance(event, dict):
                timestamp = event.get('occurred_at', datetime.now(timezone.utc)).isoformat()
            else:
                timestamp = getattr(event, 'occurred_at', datetime.now(timezone.utc)).isoformat()
            
            if hasattr(event, 'payload'):
                payload = event.payload
            elif isinstance(event, dict):
                payload = event.get('payload', {})
            else:
                payload = getattr(event, 'payload', {})
            
            event_types[event_type].append({
                "timestamp": timestamp,
                "payload": payload
            })
        
        # Calculate behavioral metrics
        cart_abandons = (len(event_types.get("checkout_started", [])) +
                        len(event_types.get("checkout_updated", []))) - \
                       len(event_types.get("purchase_completed", []))
        
        return {
            "recent_events": event_types,
            "cart_abandons_7d": cart_abandons,
            "email_engagement": {
                "opens_7d": len(event_types.get("email_opened", [])),
                "clicks_7d": len(event_types.get("email_clicked", []))
            }
        }
    
    async def _build_fatigue_context(self, customer_id, store_id) -> Dict:
        """Build fatigue context with current message counts - computed from messages table"""
        if not customer_id or str(customer_id).lower() == 'none':
            return {
                "messages_24h": 0,
                "messages_7d": 0,
                "last_sent_at": None
            }
        
        from datetime import datetime, timezone, timedelta
        from sqlalchemy import text
        from app.db import engine
        
        def _sync():
            with engine.connect() as conn:
                now = datetime.now(timezone.utc)
                time_24h_ago = now - timedelta(hours=24)
                time_7d_ago = now - timedelta(days=7)

                result_24h = conn.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM messages
                        WHERE store_id = :store_id
                        AND customer_id = :customer_id
                        AND sent_at >= :time_24h_ago
                        AND status IN ('sent', 'delivered', 'opened', 'clicked')
                    """),
                    {"store_id": str(store_id), "customer_id": str(customer_id), "time_24h_ago": time_24h_ago}
                )
                messages_24h = result_24h.scalar() or 0

                result_7d = conn.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM messages
                        WHERE store_id = :store_id
                        AND customer_id = :customer_id
                        AND sent_at >= :time_7d_ago
                        AND status IN ('sent', 'delivered', 'opened', 'clicked')
                    """),
                    {"store_id": str(store_id), "customer_id": str(customer_id), "time_7d_ago": time_7d_ago}
                )
                messages_7d = result_7d.scalar() or 0

                result_last = conn.execute(
                    text("""
                        SELECT MAX(sent_at)
                        FROM messages
                        WHERE store_id = :store_id
                        AND customer_id = :customer_id
                        AND status IN ('sent', 'delivered', 'opened', 'clicked')
                    """),
                    {"store_id": str(store_id), "customer_id": str(customer_id)}
                )
                last_sent_at = result_last.scalar()

                return {
                    "messages_24h": messages_24h,
                    "messages_7d": messages_7d,
                    "last_sent_at": last_sent_at.isoformat() if last_sent_at else None
                }
        
        import asyncio
        return await asyncio.to_thread(_sync)
    
    async def _build_store_context(self, store_id) -> Dict:
        """Build store-specific context with merchant email from store table or Shopify API"""
        store = await self.db.get_store(store_id)

        frequency_caps = self._safe_get_attr(store, 'frequency_caps', {})
        if not frequency_caps:
            frequency_caps = {"daily": settings.DEFAULT_FREQUENCY_CAPS_DAILY, "weekly": settings.DEFAULT_FREQUENCY_CAPS_WEEKLY}

        # Get brand_tone from store, fallback to 'friendly' only if not set in DB
        brand_tone = self._safe_get_attr(store, 'brand_tone')
        if not brand_tone:
            brand_tone = 'friendly'
        
        # Get store domain for support email fallback
        store_domain = self._safe_get_attr(store, 'domain', '')
        
        # Step 1: Try to get merchant_email from store.email field first
        merchant_email = self._safe_get_attr(store, 'email')
        
        # Step 2: If not in store table, try to fetch from Shopify API using existing service
        if not merchant_email:
            try:
                store_domain = self._safe_get_attr(store, 'domain')
                
                if store_domain:
                    shopify_service = ShopifyGraphQLService(store_domain, store_id=store.id)
                    
                    # Execute shop query directly using existing execute_query method
                    query = """
                    query {
                      shop {
                        name
                        email
                        contactEmail
                        myshopifyDomain
                      }
                    }
                    """
                    shop_data = await shopify_service.execute_query(query)
                    # execute_query returns data directly, not wrapped in {"data": ...}
                    # shop_data is {"shop": {"email": "...", ...}}
                    shop_info = shop_data.get('shop', {}) if shop_data else {}
                    merchant_email = shop_info.get('email')
                    
                    logger.info(f"[CONTEXT ASSEMBLER] Fetched merchant email from Shopify: {merchant_email}")
            except Exception as e:
                logger.warning(f"[CONTEXT ASSEMBLER] Failed to fetch merchant email from Shopify: {e}")
        else:
            logger.info(f"[CONTEXT ASSEMBLER] Using merchant email from store table (email field): {merchant_email}")
        
        # Step 3: Fall back to support@yonamark.com if merchant_email not available from either source
        support_email = merchant_email or "support@yonamark.com"
        
        # Get customer_email from store table (for customer-facing support)
        customer_email = self._safe_get_attr(store, 'customer_email')
        
        return {
            "id": self._safe_get_attr(store, 'id'),
            "name": self._safe_get_attr(store, 'name', ''),
            "domain": store_domain,
            "currency": self._safe_get_attr(store, 'currency', 'USD'),
            "brand_tone": brand_tone,
            "status": self._safe_get_attr(store, 'status', 'active'),
            "tenant_id": self._safe_get_attr(store, 'tenant_id'),
            "access_token": self._safe_get_attr(store, 'access_token'),  # Needed for Shopify API calls
            "platform_store_id": self._safe_get_attr(store, 'platform_store_id'),  # Shopify shop ID for order URLs
            "frequency_caps": frequency_caps,  # Include frequency caps for validation
            "merchant_email": merchant_email,
            "support_email": support_email,
            "customer_email": customer_email,
        }