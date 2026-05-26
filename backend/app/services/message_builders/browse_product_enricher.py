"""
Product Enricher for Browse Abandonment Campaigns.

Fetches product details from Shopify when the event payload doesn't contain
complete product information (title, price, image).
"""

import logging
import re
from typing import Dict, Any, Optional
import aiohttp

logger = logging.getLogger(__name__)


class BrowseProductEnricher:
    """Enriches product data for browse abandonment by fetching from Shopify."""
    
    @staticmethod
    def extract_product_handle_from_url(page_url: str) -> Optional[str]:
        """
        Extract product handle from Shopify product page URL.
        
        Args:
            page_url: Shopify product page URL (e.g., https://store.myshopify.com/products/product-handle)
            
        Returns:
            Product handle or None if not found
        """
        if not page_url:
            return None
        
        # Match /products/handle pattern
        match = re.search(r'/products/([^/?]+)', page_url)
        if match:
            return match.group(1)
        
        return None
    
    @staticmethod
    async def fetch_product_from_shopify(
        product_id: Optional[str],
        product_handle: Optional[str],
        store_domain: str,
        access_token: str = None,
        store_id: str = None
    ) -> Dict[str, Any]:
        if not store_domain:
            logger.warning("[PRODUCT ENRICHER] Missing store_domain")
            return {}

        product_data = {}

        try:
            from app.services.shopify_client import ShopifyClient
            from uuid import UUID
            client = ShopifyClient(UUID(store_id), shop_domain=store_domain) if store_id else None

            if not client and not access_token:
                logger.warning("[PRODUCT ENRICHER] Missing both store_id and access_token")
                return {}

            if product_id:
                logger.info(f"[PRODUCT ENRICHER] Fetching product by ID: {product_id}")
                try:
                    if client:
                        data = await client.rest_get(f"/products/{product_id}.json")
                    else:
                        import httpx
                        url = f"https://{store_domain}/admin/api/2026-01/products/{product_id}.json"
                        headers = {"X-Shopify-Access-Token": access_token, "Content-Type": "application/json"}
                        async with httpx.AsyncClient(timeout=10.0) as http_client:
                            resp = await http_client.get(url, headers=headers)
                            if resp.status_code != 200:
                                logger.warning(f"[PRODUCT ENRICHER] Failed to fetch by ID: {resp.status_code}")
                                data = {}
                            else:
                                data = resp.json()
                    product_data = data.get("product", {})
                    if product_data:
                        logger.info(f"[PRODUCT ENRICHER] Found product by ID: {product_data.get('title', 'N/A')}")
                except Exception as e:
                    logger.warning(f"[PRODUCT ENRICHER] Failed to fetch by ID: {e}")

            if not product_data and product_handle:
                logger.info(f"[PRODUCT ENRICHER] Fetching product by handle: {product_handle}")
                try:
                    if client:
                        data = await client.rest_get(f"/products.json?handle={product_handle}")
                    else:
                        import httpx
                        url = f"https://{store_domain}/admin/api/2026-01/products.json?handle={product_handle}"
                        headers = {"X-Shopify-Access-Token": access_token, "Content-Type": "application/json"}
                        async with httpx.AsyncClient(timeout=10.0) as http_client:
                            resp = await http_client.get(url, headers=headers)
                            if resp.status_code != 200:
                                logger.warning(f"[PRODUCT ENRICHER] Failed to fetch by handle: {resp.status_code}")
                                data = {}
                            else:
                                data = resp.json()
                    products = data.get("products", [])
                    if products:
                        product_data = products[0]
                        logger.info(f"[PRODUCT ENRICHER] Found product by handle: {product_data.get('title', 'N/A')}")
                except Exception as e:
                    logger.warning(f"[PRODUCT ENRICHER] Failed to fetch by handle: {e}")

            if product_data:
                return BrowseProductEnricher._normalize_product_data(product_data)

        except Exception as e:
            logger.error(f"[PRODUCT ENRICHER] Error fetching product from Shopify: {e}")

        return {}
    
    @staticmethod
    def _normalize_product_data(product_data: Dict) -> Dict[str, Any]:
        """
        Normalize Shopify product data to our standard format.
        
        Args:
            product_data: Raw product data from Shopify API
            
        Returns:
            Normalized product dictionary
        """
        # Get the first variant for pricing
        variants = product_data.get("variants", [])
        first_variant = variants[0] if variants else {}
        
        # Get the first image
        images = product_data.get("images", [])
        first_image = images[0] if images else {}
        image_url = first_image.get("src", "")
        
        # Handle variant image if no product image
        if not image_url and first_variant:
            image_url = first_variant.get("image_src", "")
        
        normalized = {
            "id": str(product_data.get("id", "")),
            "title": product_data.get("title", ""),
            "name": product_data.get("title", ""),  # Alias for compatibility
            "handle": product_data.get("handle", ""),
            "price": str(first_variant.get("price", "0.00")),
            "image": image_url,
            "featured_image": image_url,  # Alias for compatibility
            "vendor": product_data.get("vendor", ""),
            "product_type": product_data.get("product_type", ""),
            "variant_id": str(first_variant.get("id", "")),
            "variant_title": first_variant.get("title", ""),
        }
        
        logger.info(f"[PRODUCT ENRICHER] Normalized product: {normalized['title']} - ${normalized['price']}")
        return normalized
    
    @staticmethod
    async def enrich_product_data(
        event_payload: Dict[str, Any],
        store_domain: str,
        access_token: str
    ) -> Dict[str, Any]:
        """
        Enrich product data from event payload by fetching from Shopify if needed.
        
        Args:
            event_payload: The event payload containing product data
            store_domain: Store domain
            access_token: Shopify Admin API access token
            
        Returns:
            Enriched product dictionary
        """
        # Get existing product data from payload
        product = event_payload.get("product", {})
        
        # Check if we already have complete data
        has_title = product.get("title") or product.get("name")
        has_price = product.get("price")
        has_image = product.get("image") or product.get("featured_image")
        
        if has_title and has_price and has_image:
            logger.info("[PRODUCT ENRICHER] Product data already complete, no enrichment needed")
            return product
        
        # Extract product ID and handle
        product_id = str(product.get("id", ""))
        product_handle = product.get("handle", "")
        
        # If no handle, try to extract from page_url
        if not product_handle:
            page_url = event_payload.get("page_url", "")
            product_handle = BrowseProductEnricher.extract_product_handle_from_url(page_url)
            logger.info(f"[PRODUCT ENRICHER] Extracted handle from URL: {product_handle}")
        
        # Fetch from Shopify
        if product_id or product_handle:
            enriched_data = await BrowseProductEnricher.fetch_product_from_shopify(
                product_id=product_id if product_id else None,
                product_handle=product_handle,
                store_domain=store_domain,
                access_token=access_token
            )
            
            if enriched_data:
                # Merge with existing data (enriched data takes precedence)
                merged = {**product, **enriched_data}
                logger.info(f"[PRODUCT ENRICHER] Enriched product: {merged.get('title', 'N/A')}")
                return merged
        
        logger.warning("[PRODUCT ENRICHER] Could not enrich product data")
        return product
