"""
Base classes for message builders.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, Any, Optional, TYPE_CHECKING
from uuid import UUID
from urllib.parse import quote
import logging

if TYPE_CHECKING:
    from app.services.enhanced_ai_agent import EnhancedAIAgentService

from app.core.config import settings
from app.services.unsubscribe_token_service import UnsubscribeTokenService

logger = logging.getLogger(__name__)


def build_store_url(store_domain: str) -> str:
    """Build storefront URL from store domain. Use store.domain (not myshopify_domain) for customer-facing URLs."""
    if store_domain:
        return f"https://{store_domain}"
    return ""


def build_product_url(store_domain: str, handle: str) -> str:
    """Build product URL with URL-encoded handle. Falls back to store home if handle is empty."""
    if store_domain and handle:
        return f"https://{store_domain}/products/{quote(handle, safe='')}"
    return build_store_url(store_domain)


def build_collection_url(store_domain: str, handle: str) -> str:
    """Build collection URL with URL-encoded handle. Falls back to store home if handle is empty."""
    if store_domain and handle:
        return f"https://{store_domain}/collections/{quote(handle, safe='')}"
    return build_store_url(store_domain)


@dataclass
class MessageBuilderContext:
    """Context object passed to variable builders."""
    context: Dict[str, Any]
    service: "EnhancedAIAgentService"
    campaign_type: str


class VariableBuilder(ABC):
    """
    Abstract base class for campaign-specific variable builders.
    
    Each campaign type has its own builder that knows how to prepare
    the variables needed for that specific campaign type.
    """
    
    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)
    
    @abstractmethod
    async def build(self, builder_context: MessageBuilderContext) -> Dict[str, Any]:
        """
        Build variables for the campaign.
        
        Args:
            builder_context: Contains context data, service reference, and campaign type
            
        Returns:
            Dictionary of variables for template/AI processing
        """
        pass
    
    def _build_base_variables(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Build common variables used across all campaign types.
        
        Args:
            context: The full context dictionary
            
        Returns:
            Dictionary with base variables
        """
        customer = context.get("customer", {})
        store = context.get("store", {})
        product = context.get("product", {})
        
        # DEBUG: Log customer data to debug first_name issue
        self.logger.info(f"[DEBUG BASE] Customer data in context: {customer}")
        self.logger.info(f"[DEBUG BASE] Customer first_name from context: {customer.get('first_name', 'NOT FOUND')}")
        
        # Capitalize first letter of customer name for proper formatting
        raw_first_name = customer.get("first_name", "")
        customer_name = raw_first_name.capitalize() if raw_first_name else ""
        first_name = raw_first_name.capitalize() if raw_first_name else "there"
        
        self.logger.info(f"[DEBUG BASE] Final first_name variable: {first_name}")

        # Build unsubscribe URL - use FRONTEND_URL for app pages, not store domain
        store_domain = store.get("domain", "")
        customer_id = str(customer.get("id", ""))
        frontend_url = settings.FRONTEND_URL.rstrip("/") if settings.FRONTEND_URL else ""

        # Use FRONTEND_URL for unsubscribe and help pages (hosted on our app)
        # Generate JWT token for secure unsubscribe validation
        customer_email_for_unsubscribe = customer.get("email", "")
        if frontend_url and customer_id and customer_email_for_unsubscribe:
            try:
                token = UnsubscribeTokenService.generate_token(
                    customer_id=UUID(customer_id),
                    email=customer_email_for_unsubscribe
                )
                unsubscribe_url = f"{frontend_url}/unsubscribe?customer={customer_id}&token={token}"
            except ValueError as e:
                logger.warning(f"[UNSUBSCRIBE] Invalid UUID for customer {customer_id}: {e}")
                unsubscribe_url = "#"
            except Exception as e:
                logger.error(f"[UNSUBSCRIBE] Failed to generate token for customer {customer_id}: {e}")
                unsubscribe_url = "#"
        else:
            logger.warning(f"[UNSUBSCRIBE] Missing data for unsubscribe URL: frontend_url={bool(frontend_url)}, customer_id={bool(customer_id)}, email={bool(customer_email_for_unsubscribe)}")
            unsubscribe_url = "#"
        
        # Use merchant_email from store context as support email (primary source)
        merchant_email = store.get("merchant_email") or ""
        # Fall back to support@yonamark.com only if merchant_email is not available
        support_email = merchant_email or "support@yonamark.com"
        
        # Build help URL with support_email parameter for customer-facing support
        # Use support_email (merchant_email with fallback) instead of customer_email
        # because customer_email is often NULL in Shopify
        if frontend_url:
            help_url = f"{frontend_url}/help?customer_email={support_email}"
        else:
            help_url = "#"

        # Use store_domain for cart/checkout URLs (hosted on Shopify store)
        cart_url = f"https://{store_domain}/cart" if store_domain else ""
        
        # Get brand tone from store context (should always be set from DB)
        brand_tone = store.get("brand_tone")
        if not brand_tone:
            brand_tone = "friendly"
        brand_colors = {
            "professional": "#1a1a1a",
            "friendly": "#4f46e5",
            "minimal": "#000000",
            "playful": "#ec4899"
        }
        greeting_lines = {
            "professional": f"{first_name}, we saved these for you",
            "friendly": f"{first_name}, your items are waiting! 💙",
            "minimal": f"{first_name} — items reserved",
            "playful": f"{first_name}, your cart misses you! 🛍️"
        }
        brand_color = brand_colors.get(brand_tone, "#1a1a1a")
        greeting_line = greeting_lines.get(brand_tone, f"Hello {customer_name},")
        
        return {
            "customer_name": customer_name,
            "first_name": first_name,
            "store_name": store.get("name", ""),
            "store_domain": store_domain,
            "cart_url": cart_url,
            "merchant_email": merchant_email,
            "support_email": support_email,
            "product_name": product.get("title", ""),
            "product_price": str(product.get("price", "")),
            "brand_tone": brand_tone,
            "brand_color": brand_color,
            "greeting_line": greeting_line,
            "unsubscribe_url": unsubscribe_url,
            "help_url": help_url
        }
