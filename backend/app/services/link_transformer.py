"""
Link Transformer Service for Email Click Tracking

This service transforms URLs in email content to tracking URLs:
1. Parse email HTML content
2. Find all links (href attributes)
3. Transform product/store links to tracking URLs
4. Preserve original URLs in the tracking token

Usage:
    transformed_content = link_transformer.transform_links(
        content=email_html,
        store_id=store_id,
        customer_id=customer_id,
        message_id=message_id,
        campaign_type="cart_abandonment"
    )
"""

import re
from typing import List, Optional, Set, Tuple
from uuid import UUID
from urllib.parse import urlparse, urljoin
import logging

from app.services.tracking_token_service import TrackingTokenService, tracking_token_service
from app.core.config import settings

logger = logging.getLogger(__name__)


class LinkTransformer:
    """
    Service for transforming URLs in email content to tracking URLs.
    
    Features:
    - Detects product links, cart links, checkout links
    - Preserves unsubscribe links and system links
    - Handles both absolute and relative URLs
    - Supports multiple link patterns
    """
    
    # Track only safe URL patterns:
    # - Products, collections, and checkout URLs are tracked
    # - Cart URLs are state-sensitive and may break if transformed (skipped)
    LINK_PATTERNS = {
        'product': [
            # Match /products/... at start of string or after domain
            # Use negative lookbehind to ensure not preceded by another path segment
            r'(?:^|https?://[^/]+)/products/[\w\-]+',
        ],
        'collection': [
            r'(?:^|https?://[^/]+)/collections/[\w\-]+',
        ],
        'checkout': [
            # Match checkout URLs for click tracking and attribution
            # Checkout URLs are redirected through our tracking endpoint
            r'(?:^|https?://[^/]+)/checkouts?/[\w\-]+',
        ],
    }
    
    # URLs that should NEVER be tracked
    SKIP_PATTERNS = [
        # System/protocol URLs
        r'^mailto:',
        r'^tel:',
        r'^#',
        # Email management links
        r'unsubscribe',
        r'preferences',
        r'{{unsubscribe',
        r'{{preferences',
        r'/a/confirm_unsubscribe',
        # Cart URLs - state-sensitive, may lose items if redirected
        # Note: Cart URLs are skipped, but checkout URLs ARE tracked for attribution
        r'(^|/)cart($|/|\?)',
        # Account/admin URLs
        r'(^|/)account($|/)',
        r'(^|/)admin($|/)',
        r'(^|/)apps($|/)',
    ]
    
    def __init__(self):
        self.token_service = tracking_token_service
    
    def _is_trackable_url(self, url: str, base_domain: Optional[str] = None) -> bool:
        """
        Check if a URL should be tracked.
        
        Args:
            url: The URL to check
            base_domain: The store's domain (to identify internal links)
            
        Returns:
            True if the URL should be tracked, False otherwise
        """
        url_lower = url.lower()
        
        # Check skip patterns first
        for pattern in self.SKIP_PATTERNS:
            if re.search(pattern, url_lower, re.IGNORECASE):
                logger.debug(f"URL matches skip pattern '{pattern}': {url[:60]}...")
                return False
        
        # Domain filtering - only track links to the same store
        if base_domain:
            parsed = urlparse(url)
            if parsed.netloc:
                # Normalize domains for comparison (remove www. prefix)
                normalized_link_domain = parsed.netloc.lower()
                normalized_base_domain = base_domain.lower()
                
                if normalized_link_domain.startswith('www.'):
                    normalized_link_domain = normalized_link_domain[4:]
                if normalized_base_domain.startswith('www.'):
                    normalized_base_domain = normalized_base_domain[4:]
                
                if normalized_link_domain != normalized_base_domain:
                    logger.debug(f"URL domain mismatch: {parsed.netloc} != {base_domain}")
                    return False
        
        return True
    
    def _extract_domain(self, url: str) -> Optional[str]:
        """Extract domain from URL"""
        try:
            parsed = urlparse(url)
            return parsed.netloc
        except Exception:
            return None
    
    def _find_all_links(self, content: str) -> List[Tuple[str, int, int]]:
        """
        Find all href links in HTML content.
        
        Args:
            content: HTML content
            
        Returns:
            List of tuples: (url, start_index, end_index)
        """
        pattern = r'href=["\']([^"\']+)["\']'
        matches = []
        
        for match in re.finditer(pattern, content, re.IGNORECASE):
            url = match.group(1)
            url_start = match.start(1)
            url_end = match.end(1)
            
            # Clean URL - remove backticks, quotes, and whitespace that might have been
            # incorrectly included by AI-generated content
            original_url = url
            # Remove all types of quotes and backticks from start and end
            while url and url[0] in ('`', '"', "'", ' '):
                url = url[1:]
            while url and url[-1] in ('`', '"', "'", ' '):
                url = url[:-1]
            if url != original_url:
                logger.warning(f"Cleaned URL in href: '{original_url}' -> '{url}'")
            
            matches.append((url, url_start, url_end))
        
        return matches
    
    def _is_product_link(self, url: str) -> bool:
        """Check if URL is a trackable product/collection link"""
        for link_type, patterns in self.LINK_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, url, re.IGNORECASE):
                    logger.info(f"URL matched {link_type} pattern: {url[:80]}...")
                    return True
        logger.debug(f"URL did not match any trackable patterns: {url[:80]}...")
        return False
    
    def transform_links(
        self,
        content: str,
        store_id: UUID,
        customer_id: UUID,
        message_id: UUID,
        campaign_type: str,
        store_domain: Optional[str] = None,
        transform_all: bool = False
    ) -> str:
        """
        Transform links in email content to tracking URLs.
        
        Args:
            content: HTML email content
            store_id: UUID of the store
            customer_id: UUID of the customer
            message_id: UUID of the message
            campaign_type: Type of campaign (e.g., 'cart_abandonment')
            store_domain: Store's domain for filtering internal links
            transform_all: If True, transform all trackable links; if False, only product/cart/checkout
            
        Returns:
            Transformed HTML content with tracking URLs
        """
        links = self._find_all_links(content)
        
        if not links:
            return content
        
        replacements = []
        
        for url, start, end in links:
            logger.info(f"Found link in content: {url} (start={start}, end={end})")
            
            # Extra cleaning - remove any remaining backticks or quotes
            clean_url = url
            while clean_url and clean_url[0] in ('`', '"', "'", ' '):
                clean_url = clean_url[1:]
            while clean_url and clean_url[-1] in ('`', '"', "'", ' '):
                clean_url = clean_url[:-1]
            if clean_url != url:
                logger.warning(f"Extra cleaning applied: '{url}' -> '{clean_url}'")
                url = clean_url
            
            if not self._is_trackable_url(url, store_domain):
                logger.debug(f"Skipping non-trackable URL: {url[:50]}...")
                continue
            
            if not transform_all and not self._is_product_link(url):
                logger.debug(f"Skipping non-product URL: {url[:50]}...")
                continue
            
            logger.info(f"Generating tracking URL for: {url}")
            tracking_url = self.token_service.generate_tracking_url(
                store_id=store_id,
                customer_id=customer_id,
                message_id=message_id,
                campaign_type=campaign_type,
                original_url=url
            )
            
            replacements.append((start, end, tracking_url))
            logger.info(f"Transformed link: {url} -> {tracking_url[:80]}...")
        
        for start, end, tracking_url in reversed(replacements):
            content = content[:start] + tracking_url + content[end:]
        
        return content
    
    def transform_single_link(
        self,
        original_url: str,
        store_id: UUID,
        customer_id: UUID,
        message_id: UUID,
        campaign_type: str
    ) -> str:
        """
        Transform a single URL to a tracking URL.
        
        Args:
            original_url: The original URL
            store_id: UUID of the store
            customer_id: UUID of the customer
            message_id: UUID of the message
            campaign_type: Type of campaign
            
        Returns:
            Tracking URL
        """
        return self.token_service.generate_tracking_url(
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type,
            original_url=original_url
        )
    
    def get_tracking_links_info(self, content: str) -> List[dict]:
        """
        Get information about all trackable links in content.
        
        Args:
            content: HTML content
            
        Returns:
            List of dicts with link info
        """
        links = self._find_all_links(content)
        result = []
        
        for url, start, end in links:
            result.append({
                "url": url,
                "position": (start, end),
                "is_product_link": self._is_product_link(url),
                "is_trackable": self._is_trackable_url(url)
            })
        
        return result


link_transformer = LinkTransformer()
