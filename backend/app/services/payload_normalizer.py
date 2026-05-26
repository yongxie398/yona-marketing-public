#!/usr/bin/env python3
"""
Payload Normalizer for Cart/Checkout/Browse Abandonment

Normalizes Shopify event payloads from different sources (webhook, storefront)
into consistent structures for cart abandonment, checkout abandonment, and
browse abandonment campaigns.
"""

import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


class PayloadNormalizer:
    """
    Normalizes cart/checkout/browse abandonment payload fields.
    Handles differences between webhook events and storefront (JavaScript pixel) events.
    """
    
    @staticmethod
    def get_line_items(payload: dict) -> List[Dict[str, Any]]:
        """
        Extract line_items from various payload structures.
        
        Tries multiple field paths to handle both webhook and storefront events.
        Also enriches line items with product image and title from storefront events.
        
        Args:
            payload: Event payload dictionary
            
        Returns:
            List of line item dictionaries
        """
        if not isinstance(payload, dict):
            logger.debug("[PAYLOAD NORMALIZER] Payload is not a dictionary")
            return []
        
        line_items = []
        
        # Try webhook format: payload.line_items
        if "line_items" in payload and payload["line_items"]:
            line_items = payload["line_items"]
            logger.debug(f"[PAYLOAD NORMALIZER] Found line_items at root: {len(line_items)} items")
        
        # Try storefront format: payload.items
        elif "items" in payload and payload["items"]:
            line_items = payload["items"]
            logger.debug(f"[PAYLOAD NORMALIZER] Found items at root: {len(line_items)} items")
        
        # Try nested cart format: payload.cart.line_items or payload.cart.items
        elif "cart" in payload and isinstance(payload["cart"], dict):
            cart = payload["cart"]
            if "line_items" in cart and cart["line_items"]:
                line_items = cart["line_items"]
                logger.debug(f"[PAYLOAD NORMALIZER] Found line_items in cart: {len(line_items)} items")
            elif "items" in cart and cart["items"]:
                line_items = cart["items"]
                logger.debug(f"[PAYLOAD NORMALIZER] Found items in cart: {len(line_items)} items")
        
        # Enrich line items with product data from storefront events
        # Storefront events may have product_image, product_title at root level
        if line_items and len(line_items) > 0:
            for item in line_items:
                # Add product image from storefront event if item doesn't have it
                if not item.get("image") and payload.get("product_image"):
                    item["image"] = payload["product_image"]
                if not item.get("image") and payload.get("image"):
                    item["image"] = payload["image"]
                
                # Add product title from storefront event if item doesn't have it
                if not item.get("title") and payload.get("product_title"):
                    item["title"] = payload["product_title"]
                if not item.get("title") and payload.get("title"):
                    item["title"] = payload["title"]
                
                # Add product handle from storefront event
                if not item.get("handle") and payload.get("product_handle"):
                    item["handle"] = payload["product_handle"]
        
        # Special case: storefront add_to_cart event with single product but no line_items array
        # Create a line_item from the root payload data
        if not line_items and payload.get("product_id"):
            line_item = {
                "product_id": payload.get("product_id"),
                "variant_id": payload.get("variant_id") or payload.get("product_id"),
                "quantity": payload.get("quantity", 1),
                "price": payload.get("price"),
                "title": payload.get("product_title") or payload.get("title"),
                "image": payload.get("product_image") or payload.get("image"),
                "handle": payload.get("product_handle")
            }
            line_items = [line_item]
            logger.debug(f"[PAYLOAD NORMALIZER] Created line_item from root payload data")
        
        return line_items
    
    @staticmethod
    def get_cart_token(payload: dict) -> str:
        """
        Extract cart token from various payload structures.
        
        Args:
            payload: Event payload dictionary
            
        Returns:
            Cart token string or empty string
        """
        if not isinstance(payload, dict):
            return ""
        
        # Try webhook format: payload.token
        if "token" in payload and payload["token"]:
            logger.debug(f"[PAYLOAD NORMALIZER] Found token at root: {payload['token']}")
            return str(payload["token"])
        
        # Try storefront format: payload.cart_token
        if "cart_token" in payload and payload["cart_token"]:
            logger.debug(f"[PAYLOAD NORMALIZER] Found cart_token: {payload['cart_token']}")
            return str(payload["cart_token"])
        
        # Try nested cart format: payload.cart.token
        if "cart" in payload and isinstance(payload["cart"], dict):
            cart_token = payload["cart"].get("token", "")
            if cart_token:
                logger.debug(f"[PAYLOAD NORMALIZER] Found token in cart: {cart_token}")
                return str(cart_token)
        
        logger.debug("[PAYLOAD NORMALIZER] No cart token found")
        return ""
    
    @staticmethod
    def get_checkout_url(payload: dict, store_domain: str = "", cart_token: str = "") -> str:
        """
        Extract or construct checkout URL from payload.
        
        Tries multiple field paths and falls back to constructing URL from domain and token.
        
        Args:
            payload: Event payload dictionary
            store_domain: Store domain for URL construction
            cart_token: Cart token for URL construction
            
        Returns:
            Checkout URL string or empty string
        """
        if not isinstance(payload, dict):
            payload = {}
        
        # Try direct URL fields (webhook format)
        for field in ["abandoned_checkout_url", "checkout_url", "recovery_url"]:
            if field in payload and payload[field]:
                logger.debug(f"[PAYLOAD NORMALIZER] Found checkout URL in {field}")
                return str(payload[field])
        
        # Try nested checkout object
        checkout = payload.get("checkout", {})
        if isinstance(checkout, dict):
            for field in ["abandoned_checkout_url", "recovery_url", "checkout_url", "url"]:
                if field in checkout and checkout[field]:
                    logger.debug(f"[PAYLOAD NORMALIZER] Found checkout URL in checkout.{field}")
                    return str(checkout[field])
        
        # Try nested cart object
        cart = payload.get("cart", {})
        if isinstance(cart, dict):
            for field in ["checkout_url", "abandoned_checkout_url", "recovery_url"]:
                if field in cart and cart[field]:
                    logger.debug(f"[PAYLOAD NORMALIZER] Found checkout URL in cart.{field}")
                    return str(cart[field])
        
        # Construct from domain and token if available
        if store_domain and cart_token:
            constructed_url = f"https://{store_domain}/checkouts/cn/{cart_token}"
            logger.debug(f"[PAYLOAD NORMALIZER] Constructed checkout URL: {constructed_url}")
            return constructed_url
        
        logger.debug("[PAYLOAD NORMALIZER] No checkout URL found or constructable")
        return ""
    
    @staticmethod
    def get_customer_data(payload: dict) -> Dict[str, Any]:
        """
        Extract customer data from various payload structures.
        
        Handles both nested customer objects and flat fields.
        
        Args:
            payload: Event payload dictionary
            
        Returns:
            Dictionary with normalized customer data
        """
        customer = {}
        
        if not isinstance(payload, dict):
            return customer
        
        # Try nested customer object (webhook format): payload.customer
        if "customer" in payload and isinstance(payload["customer"], dict):
            customer.update(payload["customer"])
            logger.debug(f"[PAYLOAD NORMALIZER] Found nested customer object")
        
        # Try flat fields (storefront format)
        flat_field_mappings = {
            "customer_id": "id",
            "customer_email": "email",
            "customer_first_name": "first_name",
            "customer_last_name": "last_name",
            "email": "email",
            "first_name": "first_name",
            "last_name": "last_name",
        }
        
        for source_field, target_field in flat_field_mappings.items():
            if source_field in payload and payload[source_field]:
                if target_field not in customer or not customer[target_field]:
                    customer[target_field] = payload[source_field]
                    logger.debug(f"[PAYLOAD NORMALIZER] Found customer {target_field} from {source_field}")
        
        # Normalize customer_id to id
        if "customer_id" in customer and "id" not in customer:
            customer["id"] = customer["customer_id"]
        
        # Handle accepts_marketing / email_opt_in
        if "accepts_marketing" in payload:
            customer["accepts_marketing"] = payload["accepts_marketing"]
        if "email_opt_in" in payload:
            customer["email_opt_in"] = payload["email_opt_in"]
        
        return customer
    
    @staticmethod
    def get_product_data(payload: dict) -> Dict[str, Any]:
        """
        Extract product data for browse abandonment from various payload structures.
        
        Args:
            payload: Event payload dictionary
            
        Returns:
            Dictionary with normalized product data
        """
        product = {}
        
        if not isinstance(payload, dict):
            return product
        
        # Try nested product object (webhook format): payload.product
        if "product" in payload and isinstance(payload["product"], dict):
            product.update(payload["product"])
            logger.debug("[PAYLOAD NORMALIZER] Found nested product object")
        
        # Try flat fields (storefront format)
        field_mappings = {
            "product_name": "title",
            "product_title": "title",
            "product_price": "price",
            "price": "price",
            "product_handle": "handle",
            "handle": "handle",
            "product_id": "id",
            "id": "id",
            "product_image_url": "image",
            "product_image": "image",
            "image_url": "image",
            "featured_image": "image",
            "image": "image",
        }
        
        for source_field, target_field in field_mappings.items():
            if source_field in payload and payload[source_field]:
                if target_field not in product or not product[target_field]:
                    product[target_field] = payload[source_field]
                    logger.debug(f"[PAYLOAD NORMALIZER] Found product {target_field} from {source_field}")
        
        return product
    
    @staticmethod
    def get_cart_value(payload: dict) -> float:
        """
        Extract cart value from various payload structures.
        
        This complements the existing logic in ai_decision_engine.py.
        
        Args:
            payload: Event payload dictionary
            
        Returns:
            Cart value as float
        """
        if not isinstance(payload, dict):
            return 0.0
        
        # Try line_items calculation first (most accurate)
        line_items = PayloadNormalizer.get_line_items(payload)
        if line_items:
            total = 0.0
            for item in line_items:
                price = float(item.get("price", 0) or item.get("final_price", 0) or 0)
                quantity = int(item.get("quantity", 1) or 1)
                total += price * quantity
            if total > 0:
                logger.debug(f"[PAYLOAD NORMALIZER] Calculated cart value from line_items: ${total}")
                return total
        
        # Try direct total_price fields
        for field in ["total_price", "current_total_price", "cart_value", "subtotal"]:
            if field in payload and payload[field]:
                try:
                    value = float(payload[field])
                    logger.debug(f"[PAYLOAD NORMALIZER] Found cart value in {field}: ${value}")
                    return value
                except (ValueError, TypeError):
                    continue
        
        # Try nested cart object
        cart = payload.get("cart", {})
        if isinstance(cart, dict):
            for field in ["total_price", "current_total_price", "cart_value"]:
                if field in cart and cart[field]:
                    try:
                        value = float(cart[field])
                        logger.debug(f"[PAYLOAD NORMALIZER] Found cart value in cart.{field}: ${value}")
                        return value
                    except (ValueError, TypeError):
                        continue
        
        logger.debug("[PAYLOAD NORMALIZER] No cart value found in payload")
        return 0.0
    
    @staticmethod
    async def get_cart_value_with_api_fallback(
        payload: dict, 
        store_domain: str = "", 
        store_access_token: str = "",
        store_id: str = ""
    ) -> float:
        """
        Extract cart value from payload, with fallback to Shopify API if needed.
        
        This method first tries to get the cart value from the event payload.
        If the value is 0 but line_items exist with variant_ids, it fetches
        prices from Shopify API to calculate the cart value.
        
        Args:
            payload: Event payload dictionary
            store_domain: Store domain for Shopify API
            store_access_token: Access token for Shopify API
            
        Returns:
            Cart value as float
        """
        # First try to get value from payload
        cart_value = PayloadNormalizer.get_cart_value(payload)
        
        if cart_value > 0:
            logger.info(f"[PAYLOAD NORMALIZER] Cart value from event: ${cart_value}")
            return cart_value
        
        # If no value and we have store credentials, try fetching from API
        if store_domain and (store_access_token or store_id):
            line_items = PayloadNormalizer.get_line_items(payload)
            
            if line_items:
                logger.info(f"[PAYLOAD NORMALIZER] Cart value is 0, fetching prices from API for {len(line_items)} items")
                
                try:
                    from app.services.shopify_graphql_service import ShopifyGraphQLService
                    from uuid import UUID
                    sid = UUID(store_id) if store_id else None
                    shopify_service = ShopifyGraphQLService(store_domain, access_token=store_access_token or None, store_id=sid)
                    
                    total = 0.0
                    fetched_count = 0
                    
                    for item in line_items:
                        variant_id = item.get("variant_id") or item.get("id")
                        quantity = int(item.get("quantity", 1) or 1)
                        
                        if variant_id:
                            price_str = await shopify_service.get_variant_price(variant_id)
                            if price_str:
                                price = float(price_str)
                                total += price * quantity
                                fetched_count += 1
                                logger.debug(f"[PAYLOAD NORMALIZER] Fetched price for variant {variant_id}: ${price} x {quantity}")
                    
                    if total > 0:
                        logger.info(f"[PAYLOAD NORMALIZER] Calculated cart value from API: ${total} (fetched {fetched_count} prices)")
                        return total
                    else:
                        logger.warning("[PAYLOAD NORMALIZER] Could not fetch any prices from API")
                        
                except Exception as e:
                    logger.error(f"[PAYLOAD NORMALIZER] Error fetching prices from API: {e}")
        
        logger.info(f"[PAYLOAD NORMALIZER] Returning cart value: ${cart_value}")
        return cart_value
    
    @staticmethod
    async def get_line_items_with_api_fallback(
        payload: dict,
        store_domain: str = "",
        store_access_token: str = "",
        store_id: str = ""
    ) -> List[Dict[str, Any]]:
        line_items = PayloadNormalizer.get_line_items(payload)

        if line_items:
            needs_price = any(
                not item.get("price") or float(item.get("price", 0) or 0) == 0
                for item in line_items
            )
            if not needs_price:
                return line_items

            if store_domain and (store_access_token or store_id):
                logger.info(f"[PAYLOAD NORMALIZER] Enriching line_items prices from API for {len(line_items)} items")
                try:
                    from app.services.shopify_graphql_service import ShopifyGraphQLService
                    from uuid import UUID
                    sid = UUID(store_id) if store_id else None
                    shopify_service = ShopifyGraphQLService(store_domain, access_token=store_access_token or None, store_id=sid)

                    for item in line_items:
                        if not item.get("price") or float(item.get("price", 0) or 0) == 0:
                            variant_id = item.get("variant_id") or item.get("id")
                            if variant_id:
                                price_str = await shopify_service.get_variant_price(variant_id)
                                if price_str:
                                    item["price"] = float(price_str)
                                    logger.debug(f"[PAYLOAD NORMALIZER] Fetched price for variant {variant_id}: ${price_str}")

                except Exception as e:
                    logger.error(f"[PAYLOAD NORMALIZER] Error enriching line_items from API: {e}")

        return line_items

    @staticmethod
    def normalize_cart_payload(payload: dict, store_domain: str = "") -> Dict[str, Any]:
        """
        Normalize a complete cart/checkout payload into a standard structure.
        
        Args:
            payload: Event payload dictionary
            store_domain: Store domain for URL construction
            
        Returns:
            Normalized payload dictionary
        """
        if not isinstance(payload, dict):
            logger.warning("[PAYLOAD NORMALIZER] Payload is not a dictionary, returning empty structure")
            return {
                "line_items": [],
                "total_price": 0.0,
                "cart_token": "",
                "checkout_url": "",
                "customer": {},
                "currency": "USD"
            }
        
        cart_token = PayloadNormalizer.get_cart_token(payload)
        
        normalized = {
            "line_items": PayloadNormalizer.get_line_items(payload),
            "total_price": PayloadNormalizer.get_cart_value(payload),
            "cart_token": cart_token,
            "checkout_url": PayloadNormalizer.get_checkout_url(payload, store_domain, cart_token),
            "customer": PayloadNormalizer.get_customer_data(payload),
            "currency": payload.get("currency", "USD")
        }
        
        logger.info(f"[PAYLOAD NORMALIZER] Normalized payload: {len(normalized['line_items'])} items, "
                   f"${normalized['total_price']}, token={bool(normalized['cart_token'])}, "
                   f"url={bool(normalized['checkout_url'])}")
        
        return normalized
    
    @staticmethod
    def normalize_browse_payload(payload: dict, store_domain: str = "") -> Dict[str, Any]:
        """
        Normalize a browse abandonment payload into a standard structure.
        
        Args:
            payload: Event payload dictionary
            store_domain: Store domain for URL construction
            
        Returns:
            Normalized payload dictionary
        """
        if not isinstance(payload, dict):
            logger.warning("[PAYLOAD NORMALIZER] Payload is not a dictionary, returning empty structure")
            return {
                "product": {},
                "customer": {},
                "currency": "USD"
            }
        
        product = PayloadNormalizer.get_product_data(payload)
        
        # Ensure product URL is set
        if product and store_domain:
            if "url" not in product or not product["url"]:
                handle = product.get("handle", "")
                if handle:
                    from app.services.message_builders.base import build_product_url
                    product["url"] = build_product_url(store_domain, handle)
        
        normalized = {
            "product": product,
            "customer": PayloadNormalizer.get_customer_data(payload),
            "currency": payload.get("currency", "USD")
        }
        
        logger.info(f"[PAYLOAD NORMALIZER] Normalized browse payload: "
                   f"product={bool(normalized['product'])}, "
                   f"customer={bool(normalized['customer'])}")
        
        return normalized
