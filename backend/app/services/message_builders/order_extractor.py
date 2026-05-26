"""
Order data extraction for post-purchase campaigns.
"""

import logging
from datetime import datetime
from typing import Dict, Any, Tuple

from .base import build_store_url

logger = logging.getLogger(__name__)


class OrderDataExtractor:
    """
    Extracts and processes order data for post-purchase campaigns.
    
    Handles detection of real orders vs abandoned checkouts and
    extracts relevant order details.
    """
    
    @staticmethod
    def is_real_order(order_data: Dict[str, Any]) -> bool:
        """
        Determine if the data represents a real order or an abandoned checkout.
        
        Real orders have order-specific fields like 'order_number' or 'name'.
        Abandoned checkouts have fields like 'abandoned_checkout_url' or 'cart_token'.
        
        Args:
            order_data: Dictionary containing order or checkout data
            
        Returns:
            True if real order, False if abandoned checkout
        """
        if not order_data or not isinstance(order_data, dict):
            return False
        
        # Check for abandoned checkout indicators
        if "abandoned_checkout_url" in order_data or "cart_token" in order_data:
            return False
        
        # Check for order-specific fields
        has_order_id = bool(order_data.get("id"))
        has_order_number = "order_number" in order_data or order_data.get("name")
        
        return has_order_id and has_order_number
    
    @classmethod
    def extract_order_data(cls, context: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        """
        Extract order data from context, checking multiple sources.
        
        Args:
            context: Full context dictionary
            
        Returns:
            Tuple of (order_data, is_real_order)
        """
        # First, check if order data is directly in the context
        context_order = context.get("order")
        if context_order and isinstance(context_order, dict):
            is_real = cls.is_real_order(context_order)
            if is_real:
                logger.debug(f"Found order data directly in context: order_id={context_order.get('id')}")
                return context_order, True
            elif "abandoned_checkout_url" in context_order:
                logger.warning("Context contains abandoned checkout data, not order data!")
                return context_order, False
        
        # Check the event payload
        trigger_event = context.get("trigger_event", {})
        event_payload = trigger_event.get("payload", {})
        
        logger.info(f"POST_PURCHASE: trigger_event keys: {list(trigger_event.keys())}")
        logger.info(f"POST_PURCHASE: event_payload type: {type(event_payload)}")
        if isinstance(event_payload, dict):
            logger.info(f"POST_PURCHASE: event_payload keys: {list(event_payload.keys())}")
        
        if isinstance(event_payload, dict):
            # Check for nested 'order' object (from orders/create webhook)
            if "order" in event_payload and isinstance(event_payload.get("order"), dict):
                order_data = event_payload.get("order", {})
                logger.info("POST_PURCHASE: Found nested order object in payload")
                return order_data, cls.is_real_order(order_data)
            
            # Check if this looks like an order
            if event_payload.get("id") and ("order_number" in event_payload or event_payload.get("name")):
                logger.info("POST_PURCHASE: Using event_payload as order data")
                return event_payload, True
            
            # Check if this is an abandoned checkout
            if "abandoned_checkout_url" in event_payload or "cart_token" in event_payload:
                logger.warning("POST_PURCHASE: Payload appears to be an abandoned checkout, not a real order!")
                logger.warning("POST_PURCHASE: This email should not be sent as post_purchase")
                return event_payload, False
            
            # Default: try to use event_payload as order data
            return event_payload, True
        
        return {}, False
    
    @staticmethod
    def extract_order_number(order_data: Dict[str, Any], is_real_order: bool) -> str:
        """
        Extract order number from order data.
        
        Args:
            order_data: Order or checkout data
            is_real_order: Whether this is a real order
            
        Returns:
            Order number string
        """
        if is_real_order:
            order_num = order_data.get("name", "") or order_data.get("order_number", "")
            return order_num.lstrip("#")
        else:
            return order_data.get("name", "N/A (Abandoned Checkout)")
    
    @staticmethod
    def extract_order_date(order_data: Dict[str, Any], is_real_order: bool) -> str:
        """
        Extract and format order date.
        
        Args:
            order_data: Order or checkout data
            is_real_order: Whether this is a real order
            
        Returns:
            Formatted date string
        """
        if not is_real_order:
            return "Pending"
        
        created_at = order_data.get("created_at", "")
        if not created_at:
            return ""
        
        try:
            dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
            return dt.strftime("%B %d, %Y")
        except (ValueError, TypeError):
            return created_at[:10] if created_at else ""
    
    @staticmethod
    def extract_order_total(order_data: Dict[str, Any], is_real_order: bool) -> str:
        """
        Extract and format order total with currency.
        
        Args:
            order_data: Order or checkout data
            is_real_order: Whether this is a real order
            
        Returns:
            Formatted total string
        """
        currency = order_data.get("currency", "USD")
        
        if is_real_order:
            total_price = order_data.get("total_price", "") or order_data.get("total", "")
            if total_price:
                return f"${total_price} {currency}"
            return ""
        else:
            # For abandoned checkouts, show the cart total
            total_price = order_data.get("total_price", "") or order_data.get("subtotal_price", "")
            if total_price:
                return f"${total_price} {currency} (Pending)"
            return "Pending"
    
    @staticmethod
    def build_review_url(order_data: Dict[str, Any], store: Dict[str, Any], is_real_order: bool) -> str:
        """
        Build review URL based on order type and store configuration.
        
        Args:
            order_data: Order or checkout data
            store: Store configuration
            is_real_order: Whether this is a real order
            
        Returns:
            Review URL or empty string
        """
        store_domain = store.get("domain", "")
        
        if not is_real_order:
            # For abandoned checkouts, link to checkout recovery
            return f"https://{store_domain}" if store_domain else ""
        
        # Only use review URL if explicitly configured by the store owner
        custom_review_url = store.get("review_url", "")
        
        if custom_review_url:
            logger.info(f"Using custom review URL for store: {custom_review_url}")
            return custom_review_url
        
        logger.info("No custom review URL configured - review section will be hidden")
        return ""
    
    @staticmethod
    def build_review_section(review_url: str) -> Tuple[str, str, str]:
        """
        Build review section HTML and related variables.
        
        Args:
            review_url: Review URL
            
        Returns:
            Tuple of (review_section_html, review_link_html, has_review_url_flag)
        """
        if review_url and review_url != "#":
            review_section = f'''<div style="text-align:center;margin:30px 0;">
    <a href="{review_url}" style="display:inline-block;padding:15px 40px;background-color:#007bff;color:#ffffff;text-decoration:none;border-radius:5px;font-weight:bold;font-size:16px;">Leave a Review</a>
</div>

'''
            review_link = f'<a href="{review_url}">Leave a review</a>'
            has_review_url = "true"
        else:
            review_section = ""
            review_link = ""
            has_review_url = "false"
            logger.info("No review URL configured - review section will be hidden")
        
        return review_section, review_link, has_review_url
    
    @staticmethod
    def build_order_url(order_data: Dict[str, Any], store: Dict[str, Any]) -> str:
        """
        Build order URL for linking product images.
        
        Uses Shopify's internal order ID format:
        https://shopify.com/{shop_id}/account/orders/{order_id}
        
        Args:
            order_data: Order data
            store: Store configuration
            
        Returns:
            Order URL
        """
        order_id = order_data.get("id", "")
        shop_id = store.get("platform_store_id", "") or store.get("shopify_shop_id", "")
        store_domain = store.get("domain", "")
        
        if shop_id and order_id:
            return f"https://shopify.com/{shop_id}/account/orders/{order_id}"
        elif store_domain and order_id:
            return f"https://{store_domain}/account/orders/{order_id}"
        elif store_domain:
            return f"{build_store_url(store_domain)}/account"
        
        return ""
    
    @classmethod
    def extract_all_order_variables(
        cls,
        context: Dict[str, Any],
        store: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Extract all order-related variables in one call.
        
        Args:
            context: Full context dictionary
            store: Store configuration
            
        Returns:
            Dictionary with all order variables
        """
        order_data, is_real = cls.extract_order_data(context)
        
        logger.info(f"POST_PURCHASE: is_real_order={is_real}")
        
        order_number = cls.extract_order_number(order_data, is_real)
        order_date = cls.extract_order_date(order_data, is_real)
        order_total = cls.extract_order_total(order_data, is_real)
        review_url = cls.build_review_url(order_data, store, is_real)
        review_section, review_link, has_review_url = cls.build_review_section(review_url)
        order_url = cls.build_order_url(order_data, store)
        
        variables = {
            "order_number": order_number,
            "order_date": order_date,
            "order_total": order_total,
            "review_url": review_url,
            "review_section": review_section,
            "review_link": review_link,
            "has_review_url": str(has_review_url).lower(),
            "order_url": order_url,
            "is_real_order": str(is_real).lower(),
            "_order_data": order_data,  # Internal use for line items processing
        }
        
        logger.info(
            f"Post-purchase variables: order_number={order_number}, "
            f"order_date={order_date}, order_total={order_total}, "
            f"is_real_order={is_real}, has_review_url={has_review_url}"
        )
        
        return variables
