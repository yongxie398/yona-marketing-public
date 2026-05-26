"""
New Arrivals Builder for Re-engagement Campaigns.

Generates a 2-column product grid HTML for showcasing new arrivals
to re-engage customers who haven't interacted in 30-90 days.
"""

import logging
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timedelta

import aiohttp
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from .base import build_store_url, build_product_url, build_collection_url

logger = logging.getLogger(__name__)


class NewArrivalsBuilder:
    """
    Builds the new arrivals product grid for re-engagement emails.
    
    Fetches the latest/new products from a store using Shopify Admin GraphQL API
    and generates a 2-column HTML grid showcasing hero items.
    """
    
    @staticmethod
    async def build_new_arrivals_grid(
        store_id: str,
        limit: int = 2
    ) -> str:
        """
        Build the new arrivals grid HTML for re-engagement emails.
        
        Args:
            store_id: The store UUID
            limit: Number of products to show (default 2 for 2-column grid)
            
        Returns:
            HTML string for the product grid
        """
        try:
            # Get store credentials first (needed for both API call and URL generation)
            credentials = await NewArrivalsBuilder._get_store_credentials(store_id)
            if not credentials:
                logger.warning(f"Cannot build new arrivals grid: no credentials for store {store_id}")
                return NewArrivalsBuilder._build_fallback_grid()
            
            domain = credentials["domain"]
            store_url = build_store_url(domain)
            
            # Fetch new products from Shopify API
            products = await NewArrivalsBuilder._fetch_new_products_from_shopify(store_id, limit)
            
            # Filter out products without handles (can't link to them)
            products = [p for p in products if p.get("handle")]
            
            if not products or len(products) < 2:
                logger.warning(f"Not enough new products found for store {store_id}")
                return NewArrivalsBuilder._build_fallback_grid(store_url)
            
            # Fetch collection information for the first product (for "Shop Now" link)
            first_product = products[0]
            primary_collections = await NewArrivalsBuilder._fetch_product_collections(
                first_product.get("id"), store_id
            )
            primary_collection = primary_collections[0] if primary_collections else None
            primary_collection_handle = primary_collection.get("handle") if primary_collection else None
            
            # Fetch alternative collection (for "View Collection" link)
            # This ensures "View Collection" links to a DIFFERENT collection than "Shop Now"
            alternative_collection = None
            if primary_collection_handle:
                alternative_collection = await NewArrivalsBuilder._get_alternative_collection(
                    primary_collection_handle, store_id
                )
            elif not primary_collection:
                all_collections = await NewArrivalsBuilder._fetch_all_collections(store_id)
                if all_collections:
                    alternative_collection = all_collections[0]
            
            if primary_collection:
                shop_now_url = NewArrivalsBuilder._build_collection_url(primary_collection, store_url)
            else:
                shop_now_url = build_product_url(
                    store_url.replace("https://", "").replace("http://", ""),
                    first_product.get('handle', '')
                )
            view_collection_url = NewArrivalsBuilder._build_collection_url(alternative_collection, store_url)
            explore_all_url = f"{store_url}/collections/all"
            
            logger.info(f"Collection URLs - Shop Now: {shop_now_url}, View Collection: {view_collection_url}")
            
            # Generate the 2-column grid HTML with clickable products and dynamic collection URLs
            return NewArrivalsBuilder._generate_grid_html(
                products[:2], 
                store_url,
                shop_now_url=shop_now_url,
                view_collection_url=view_collection_url,
                explore_all_url=explore_all_url
            )
            
        except Exception as e:
            logger.error(f"Error building new arrivals grid: {e}")
            return NewArrivalsBuilder._build_fallback_grid()
    
    @staticmethod
    async def _get_store_credentials(store_id: str) -> Optional[Dict[str, Any]]:
        from app.services.database_service import db_service
        from uuid import UUID
        try:
            store = await db_service.get_store(UUID(store_id))
            if not store:
                logger.error(f"Store not found: {store_id}")
                return None
            return {
                "domain": getattr(store, 'domain', '') or getattr(store, 'myshopify_domain', ''),
                "access_token": getattr(store, 'access_token', ''),
                "name": getattr(store, 'name', ''),
            }
        except Exception as e:
            logger.error(f"Error getting store credentials for {store_id}: {e}")
            return None

    @staticmethod
    async def _get_shopify_client(store_id: str) -> Optional[Any]:
        from app.services.shopify_client import ShopifyClient
        from uuid import UUID
        try:
            client = ShopifyClient(UUID(store_id))
            return client
        except Exception as e:
            logger.error(f"Error creating ShopifyClient for store {store_id}: {e}")
            return None
    
    @staticmethod
    async def _fetch_product_collections(
        product_id: str,
        store_id: str
    ) -> List[Dict[str, Any]]:
        """
        Fetch collections for a specific product from Shopify.
        
        Args:
            product_id: The Shopify product ID (e.g., "gid://shopify/Product/12345")
            store_id: The store UUID
            
        Returns:
            List of collection dictionaries with id, title, handle
        """
        client = await NewArrivalsBuilder._get_shopify_client(store_id)
        if not client:
            logger.error(f"Cannot fetch product collections: no client for store {store_id}")
            return []

        query = """
        query GetProductCollections($id: ID!) {
          product(id: $id) {
            title
            collections(first: 5) {
              edges {
                node {
                  id
                  title
                  handle
                }
              }
            }
          }
        }
        """

        variables = {
            "id": product_id
        }

        try:
            result = await client.graphql(query, variables)

            if result.get("errors"):
                logger.error(f"Shopify GraphQL errors: {result['errors']}")
                return []

            product_data = result.get("data", {}).get("product", {})
            collections_edges = product_data.get("collections", {}).get("edges", [])

            collections = []
            for edge in collections_edges:
                node = edge.get("node", {})
                collections.append({
                    "id": node.get("id", ""),
                    "title": node.get("title", ""),
                    "handle": node.get("handle", ""),
                })

            logger.debug(f"Fetched {len(collections)} collections for product {product_id}")
            return collections

        except Exception as e:
            logger.error(f"Unexpected error fetching product collections: {e}")
            return []
    
    @staticmethod
    async def _fetch_all_collections(
        store_id: str,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Fetch all collections from a store.
        
        Args:
            store_id: The store UUID
            limit: Maximum number of collections to fetch
            
        Returns:
            List of collection dictionaries
        """
        client = await NewArrivalsBuilder._get_shopify_client(store_id)
        if not client:
            logger.error(f"Cannot fetch collections: no client for store {store_id}")
            return []

        query = """
        query GetAllCollections($first: Int!) {
          collections(first: $first) {
            edges {
              node {
                id
                title
                handle
              }
            }
          }
        }
        """

        variables = {
            "first": limit
        }

        try:
            result = await client.graphql(query, variables)

            if result.get("errors"):
                logger.error(f"Shopify GraphQL errors: {result['errors']}")
                return []

            collections_edges = result.get("data", {}).get("collections", {}).get("edges", [])

            collections = []
            for edge in collections_edges:
                node = edge.get("node", {})
                collections.append({
                    "id": node.get("id", ""),
                    "title": node.get("title", ""),
                    "handle": node.get("handle", ""),
                })

            logger.debug(f"Fetched {len(collections)} collections from store {store_id}")
            return collections

        except Exception as e:
            logger.error(f"Unexpected error fetching collections: {e}")
            return []
    
    @staticmethod
    async def _get_alternative_collection(
        primary_collection_handle: str,
        store_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get an alternative collection that is different from the primary.
        
        Strategy:
        1. Fetch all store collections
        2. Filter out the primary collection
        3. Return first different collection
        4. If no alternative found, return None (will fallback to /collections/all)
        
        Args:
            primary_collection_handle: The handle of the primary collection to exclude
            store_id: The store UUID
            
        Returns:
            Alternative collection dict or None
        """
        all_collections = await NewArrivalsBuilder._fetch_all_collections(store_id)
        
        # Filter out primary collection
        alternative_collections = [
            c for c in all_collections 
            if c.get('handle') != primary_collection_handle
        ]
        
        if alternative_collections:
            selected = alternative_collections[0]
            logger.info(f"Selected alternative collection: {selected.get('title')} ({selected.get('handle')})")
            return selected
        
        logger.warning(f"No alternative collection found for store {store_id}")
        return None
    
    @staticmethod
    def _build_collection_url(collection: Optional[Dict[str, Any]], store_url: str) -> str:
        if collection and collection.get('handle'):
            return build_collection_url(store_url.replace("https://", "").replace("http://", ""), collection['handle'])
        else:
            return f"{store_url}/collections/all"
    
    @staticmethod
    async def _fetch_new_products_from_shopify(
        store_id: str,
        limit: int = 2
    ) -> List[Dict[str, Any]]:
        """
        Fetch new/latest products from Shopify using Admin GraphQL API.
        
        Uses a progressive date range fallback strategy:
        1. Products created in last 30 days
        2. Products created in last 90 days
        3. Products created in last 365 days
        4. All products (no date filter)
        
        Args:
            store_id: The store UUID
            limit: Number of products to fetch
            
        Returns:
            List of product dictionaries with image, title, price, and handle
        """
        client = await NewArrivalsBuilder._get_shopify_client(store_id)
        if not client:
            logger.error(f"Cannot fetch new products: no client for store {store_id}")
            return []

        query = """
        query getNewArrivals($first: Int!, $query: String!) {
          products(first: $first, query: $query, sortKey: CREATED_AT, reverse: true) {
            nodes {
              id
              title
              handle
              createdAt
              priceRangeV2 {
                minVariantPrice {
                  amount
                  currencyCode
                }
              }
              featuredImage {
                url
                altText
              }
              images(first: 1) {
                nodes {
                  url
                  altText
                }
              }
            }
          }
        }
        """

        date_ranges = [30, 90, 365, None]

        for days in date_ranges:
            if days is not None:
                date_filter = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
                query_str = f"created_at:>{date_filter}"
            else:
                query_str = ""

            variables = {
                "first": limit,
                "query": query_str
            }

            try:
                result = await client.graphql(query, variables)

                if result.get("errors"):
                    logger.error(f"Shopify GraphQL errors: {result['errors']}")
                    continue

                shopify_products = result.get("data", {}).get("products", {}).get("nodes", [])

                if not shopify_products:
                    if days is not None:
                        logger.info(f"No products found within {days} days for store {store_id}, widening search")
                    continue

                products = []
                for product in shopify_products:
                    price = 0.0
                    price_range = product.get("priceRangeV2", {})
                    if price_range and price_range.get("minVariantPrice"):
                        price = float(price_range["minVariantPrice"].get("amount", 0))

                    image_url = ""
                    featured_image = product.get("featuredImage")
                    if featured_image and featured_image.get("url"):
                        image_url = featured_image["url"]
                    else:
                        images = product.get("images", {}).get("nodes", [])
                        if images and images[0].get("url"):
                            image_url = images[0]["url"]

                    if not image_url:
                        logger.warning(f"Product {product.get('title')} (ID: {product.get('id')}) has no images")

                    products.append({
                        "id": product.get("id", ""),
                        "title": product.get("title", "New Arrival"),
                        "price": price,
                        "image_url": image_url,
                        "handle": product.get("handle", ""),
                        "created_at": product.get("createdAt", "")
                    })

                logger.info(f"Fetched {len(products)} products from Shopify for store {store_id} (date range: {days or 'all'} days)")
                return products

            except Exception as e:
                logger.error(f"Unexpected error fetching products from Shopify: {e}")
                continue
        
        logger.warning(f"No products found for store {store_id} across all date ranges")
        return []
    
    @staticmethod
    def _generate_grid_html(
        products: List[Dict[str, Any]], 
        store_url: str,
        shop_now_url: str = None,
        view_collection_url: str = None,
        explore_all_url: str = None
    ) -> str:
        """
        Generate the 2-column product grid HTML with clickable products.
        
        Args:
            products: List of product dictionaries (should have at least 2)
            store_url: The store URL for generating product links
            shop_now_url: URL for "Shop Now" link (defaults to /collections/all)
            view_collection_url: URL for "View Collection" link (defaults to /collections/all)
            explore_all_url: URL for "EXPLORE THE COLLECTION" button (defaults to /collections/all)
            
        Returns:
            HTML string for the 2-column grid with New Arrivals header and Shop Now link
        """
        if len(products) < 2:
            return NewArrivalsBuilder._build_fallback_grid(store_url)
        
        product1 = products[0]
        product2 = products[1]
        
        # Format prices
        price1 = f"${product1.get('price', 0):.2f}"
        price2 = f"${product2.get('price', 0):.2f}"
        
        img1 = product1.get('image_url') or NewArrivalsBuilder._build_placeholder_img(product1.get('title', 'New Arrival'))
        img2 = product2.get('image_url') or NewArrivalsBuilder._build_placeholder_img(product2.get('title', 'New Arrival'))
        
        # Generate product URLs
        product1_url = build_product_url(store_url.replace("https://", "").replace("http://", ""), product1.get('handle', ''))
        product2_url = build_product_url(store_url.replace("https://", "").replace("http://", ""), product2.get('handle', ''))
        
        # Use provided URLs or fallback to /collections/all
        shop_now_url = shop_now_url or f"{store_url}/collections/all"
        view_collection_url = view_collection_url or f"{store_url}/collections/all"
        explore_all_url = explore_all_url or f"{store_url}/collections/all"
        
        # Build the complete grid with header and clickable products
        html = f"""<div style="text-align: center; margin-bottom: 15px;">
  <table width="100%" border="0" cellspacing="0" cellpadding="0">
    <tr>
      <td width="50%" valign="top" style="padding-right: 5px;">
        <p style="font-size: 12px; margin: 0; color: #1a1a1a;"><strong>New Arrivals</strong></p>
        <p style="font-size: 12px; margin: 4px 0 0 0;">
          <a href="{shop_now_url}" style="color: #007bff; font-weight: bold; text-decoration: none;">Shop Now</a>
        </p>
      </td>
      <td width="50%" valign="top" style="padding-left: 5px;">
        <p style="font-size: 12px; margin: 0; color: #1a1a1a;"><strong>Explore More</strong></p>
        <p style="font-size: 12px; margin: 4px 0 0 0;">
          <a href="{view_collection_url}" style="color: #007bff; font-weight: bold; text-decoration: none;">View Collection</a>
        </p>
      </td>
    </tr>
  </table>
</div>
<table width="100%" border="0" cellspacing="0" cellpadding="10">
  <tr>
    <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 15px;">
      <a href="{product1_url}" style="text-decoration: none; color: inherit;">
        <img src="{img1}" width="100%" style="border-radius: 4px; max-width: 140px; height: auto; display: block; margin: 0 auto;">
        <p style="font-size: 13px; margin: 10px 0 5px 0; color: #1a1a1a;"><strong>{product1.get('title', 'New Arrival')}</strong></p>
        <p style="font-size: 12px; color: #666; margin: 0;">Starting at {price1}</p>
      </a>
    </td>
    <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 15px;">
      <a href="{product2_url}" style="text-decoration: none; color: inherit;">
        <img src="{img2}" width="100%" style="border-radius: 4px; max-width: 140px; height: auto; display: block; margin: 0 auto;">
        <p style="font-size: 13px; margin: 10px 0 5px 0; color: #1a1a1a;"><strong>{product2.get('title', 'New Arrival')}</strong></p>
        <p style="font-size: 12px; color: #666; margin: 0;">Starting at {price2}</p>
      </a>
    </td>
  </tr>
</table>"""
        
        return html
    
    @staticmethod
    def _build_placeholder_img(title: str = "New Arrival") -> str:
        """
        Build an inline SVG data URI placeholder image for email clients.
        
        Unlike via.placeholder.com, data URIs are self-contained and work
        in most email clients (Gmail, Apple Mail). Outlook may not render
        them, but the surrounding text content remains visible.
        
        Args:
            title: Product title to display in the placeholder
            
        Returns:
            Data URI string for the placeholder image
        """
        import base64
        display_text = title[:20] + "..." if len(title) > 20 else title
        svg = f'''<svg width="140" height="140" xmlns="http://www.w3.org/2000/svg">
  <rect width="140" height="140" fill="#f0f0f0"/>
  <text x="50%" y="45%" dominant-baseline="middle" text-anchor="middle" fill="#999" font-size="12" font-family="Arial, sans-serif">{display_text}</text>
  <text x="50%" y="60%" dominant-baseline="middle" text-anchor="middle" fill="#bbb" font-size="10" font-family="Arial, sans-serif">View Details</text>
</svg>'''
        return f"data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}"
    
    @staticmethod
    def _build_fallback_grid(store_url: str = "") -> str:
        """
        Build a fallback grid when no new products are available.
        
        Uses a CTA-only design without images to ensure compatibility
        with all email clients (no external image dependencies).
        
        Args:
            store_url: The store URL for generating links (optional)
            
        Returns:
            HTML string with CTA cards instead of broken image placeholders
        """
        new_arrivals_url = f"{store_url}/collections/all" if store_url else ""
        collections_url = f"{store_url}/collections" if store_url else ""
        
        return f"""<div style="text-align: center; margin-bottom: 15px;">
  <table width="100%" border="0" cellspacing="0" cellpadding="0">
    <tr>
      <td width="50%" valign="top" style="padding-right: 5px;">
        <p style="font-size: 12px; margin: 0; color: #1a1a1a;"><strong>New Arrivals</strong></p>
        <p style="font-size: 12px; margin: 4px 0 0 0;">
          <a href="{new_arrivals_url}" style="color: #007bff; font-weight: bold; text-decoration: none;">Shop Now</a>
        </p>
      </td>
      <td width="50%" valign="top" style="padding-left: 5px;">
        <p style="font-size: 12px; margin: 0; color: #1a1a1a;"><strong>Explore More</strong></p>
        <p style="font-size: 12px; margin: 4px 0 0 0;">
          <a href="{collections_url}" style="color: #007bff; font-weight: bold; text-decoration: none;">View Collection</a>
        </p>
      </td>
    </tr>
  </table>
</div>
<table width="100%" border="0" cellspacing="0" cellpadding="10">
  <tr>
    <td width="50%" valign="top" style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); border-radius: 8px; text-align: center; padding: 30px 15px;">
      <p style="font-size: 16px; color: #ffffff; margin: 0 0 10px 0;"><strong>New Arrivals</strong></p>
      <p style="font-size: 12px; color: #e0e0e0; margin: 0 0 15px 0;">Discover our latest collection</p>
      <a href="{new_arrivals_url}" style="background-color: #ffffff; color: #667eea; padding: 10px 20px; text-decoration: none; border-radius: 20px; font-weight: bold; font-size: 12px; display: inline-block;">Shop Now</a>
    </td>
    <td width="50%" valign="top" style="background: linear-gradient(135deg, #764ba2 0%, #667eea 100%); border-radius: 8px; text-align: center; padding: 30px 15px;">
      <p style="font-size: 16px; color: #ffffff; margin: 0 0 10px 0;"><strong>Explore More</strong></p>
      <p style="font-size: 12px; color: #e0e0e0; margin: 0 0 15px 0;">See what's new in store</p>
      <a href="{collections_url}" style="background-color: #ffffff; color: #764ba2; padding: 10px 20px; text-decoration: none; border-radius: 20px; font-weight: bold; font-size: 12px; display: inline-block;">View Collection</a>
    </td>
  </tr>
</table>"""
    
    @staticmethod
    def get_variables_for_template() -> Dict[str, str]:
        """
        Get the variable placeholders used in the new arrivals grid.
        
        Returns:
            Dictionary of variable names and example values
        """
        return {
            "new_item_img_1": "https://example.com/product1.jpg",
            "new_item_title_1": "Product Title 1",
            "new_item_price_1": "$29.99",
            "new_item_img_2": "https://example.com/product2.jpg",
            "new_item_title_2": "Product Title 2",
            "new_item_price_2": "$39.99",
        }
