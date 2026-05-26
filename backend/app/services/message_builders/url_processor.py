"""
URL processing utilities for checkout and cart URLs.
"""

import re
import logging
from urllib.parse import urlparse
from typing import Optional

logger = logging.getLogger(__name__)


class URLProcessor:
    """
    Handles URL cleaning, format conversion, and fallback construction
    for checkout and cart URLs.
    """
    
    @staticmethod
    def clean_checkout_url(url: str) -> str:
        """
        Clean checkout URL by removing backticks, quotes, and extra whitespace.
        
        Args:
            url: Raw URL that may contain unwanted characters
            
        Returns:
            Cleaned URL
        """
        if not url:
            return ""
        
        logger.info(f"RAW checkout_url before cleaning: '{url}'")
        logger.info(f"RAW checkout_url length: {len(url)}")
        logger.info(f"RAW checkout_url first 100 chars: '{url[:100]}'")
        logger.info(f"RAW checkout_url last 100 chars: '{url[-100:]}'")
        
        # Remove surrounding whitespace
        cleaned = url.strip()
        
        # Remove surrounding backticks
        while cleaned.startswith('`'):
            cleaned = cleaned[1:]
        while cleaned.endswith('`'):
            cleaned = cleaned[:-1]
        
        # Remove surrounding quotes
        cleaned = cleaned.strip('"').strip("'")
        
        # Clean up any remaining whitespace
        cleaned = cleaned.strip()
        
        logger.info(f"CLEANED checkout_url: '{cleaned}'")
        logger.info(f"CLEANED checkout_url length: {len(cleaned)}")
        
        # Parse and log URL components
        try:
            parsed = urlparse(cleaned)
            logger.info(f"URL scheme: {parsed.scheme}")
            logger.info(f"URL netloc: {parsed.netloc}")
            logger.info(f"URL path: {parsed.path}")
            logger.info(f"URL query: {parsed.query}")
        except Exception as e:
            logger.warning(f"Failed to parse checkout URL: {e}")
        
        return cleaned
    
    @staticmethod
    def convert_old_format(url: str, store_domain: str) -> str:
        """
        Convert old checkout URL format to new format.
        
        Old format: /{shop_id}/checkouts/ac/{token}/recover?key=...
        New format: /checkouts/cn/{token}
        
        Args:
            url: URL that may be in old format
            store_domain: Store domain for constructing new URL
            
        Returns:
            URL in new format if conversion was needed, original otherwise
        """
        if not url or '/checkouts/ac/' not in url:
            return url
        
        logger.warning(f"Detected old checkout URL format, converting to new format: {url[:80]}...")
        
        # Extract the token from the old URL
        token_match = re.search(r'/checkouts/ac/([^/]+)/', url)
        if token_match and store_domain:
            checkout_token = token_match.group(1)
            new_url = f"https://{store_domain}/checkouts/cn/{checkout_token}"
            logger.info(f"Converted to new checkout URL format: {new_url}")
            return new_url
        
        return url
    
    @staticmethod
    def build_fallback_url(store_domain: str, cart_token: str) -> str:
        """
        Build fallback checkout URL from domain and cart token.
        
        Args:
            store_domain: Store domain
            cart_token: Cart/checkout token
            
        Returns:
            Constructed checkout URL or empty string if inputs invalid
        """
        if not store_domain or not cart_token:
            return ""
        
        url = f"https://{store_domain}/checkouts/cn/{cart_token}"
        logger.info(f"Constructed fallback checkout URL: {url}")
        return url
    
    @classmethod
    def process_checkout_url(
        cls,
        url: str,
        store_domain: str,
        cart_token: str = ""
    ) -> str:
        """
        Full processing pipeline for checkout URLs.
        
        1. Clean the URL
        2. Convert old format to new format
        3. Build fallback if needed
        
        Args:
            url: Raw checkout URL
            store_domain: Store domain
            cart_token: Optional cart token for fallback
            
        Returns:
            Processed checkout URL
        """
        # Step 1: Clean
        cleaned = cls.clean_checkout_url(url)
        
        # Step 2: Convert format if needed
        converted = cls.convert_old_format(cleaned, store_domain)
        
        # Step 3: Build fallback if still empty
        if not converted and store_domain and cart_token:
            converted = cls.build_fallback_url(store_domain, cart_token)
        
        return converted
    
    @staticmethod
    def is_cart_token_fallback(url: str) -> bool:
        """
        Detect whether a checkout URL was constructed from a cart token (32-char hex)
        rather than a real Shopify checkout token.

        Shopify cart tokens are 32-character hex strings (MD5 format).
        Real checkout tokens are shorter base64-like strings (e.g., 'hWNCE5g17ryvMjMEh0OUbwn3').

        Args:
            url: Checkout URL to check

        Returns:
            True if the URL appears to use a cart token instead of a checkout token
        """
        if not url:
            return False

        token_match = re.search(r'/checkouts/cn/([a-zA-Z0-9\-_]+)', url)
        if not token_match:
            return False

        token = token_match.group(1)
        return bool(re.match(r'^[a-f0-9]{32}$', token))

    @staticmethod
    def extract_checkout_url_from_payload(payload: dict) -> str:
        """
        Extract checkout URL from event payload trying multiple possible fields.
        
        Args:
            payload: Event payload dictionary
            
        Returns:
            Checkout URL or empty string
        """
        # Try multiple possible field names
        url = payload.get("abandoned_checkout_url", "")
        if not url:
            url = payload.get("checkout_url", "")
        if not url:
            url = payload.get("recovery_url", "")
        
        # Try nested checkout object
        if not url:
            checkout_data = payload.get("checkout", {})
            if checkout_data:
                url = checkout_data.get("abandoned_checkout_url", "")
                if not url:
                    url = checkout_data.get("recovery_url", "")
        
        return url
