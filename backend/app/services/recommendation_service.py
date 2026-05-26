import logging
import json
import html
from typing import List, Dict, Any, Optional
from datetime import datetime
import httpx
from app.core.config import settings

logger = logging.getLogger(__name__)

# Try to import Redis
try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    redis = None
    REDIS_AVAILABLE = False
    logger.warning("Redis not available. Recommendation caching disabled.")


class Recommendation:
    """Product recommendation data structure"""
    def __init__(self, product_data: Dict[str, Any]):
        self.id = product_data.get('id')
        self.title = product_data.get('title', '')
        self.handle = product_data.get('handle', '')
        self.product_type = product_data.get('product_type', '')
        self.vendor = product_data.get('vendor', '')
        self.tags = product_data.get('tags', '')
        
        # Get price from first variant
        variants = product_data.get('variants', [])
        if variants:
            self.price = variants[0].get('price', '0.00')
            self.variant_id = variants[0].get('id')
        else:
            self.price = '0.00'
            self.variant_id = None
        
        # Get image from first image
        images = product_data.get('images', [])
        if images:
            self.image_url = images[0].get('src')
            self.image_alt = images[0].get('alt', '')
        else:
            self.image_url = None
            self.image_alt = ''
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'title': self.title,
            'handle': self.handle,
            'product_type': self.product_type,
            'vendor': self.vendor,
            'price': self.price,
            'variant_id': self.variant_id,
            'image_url': self.image_url,
            'image_alt': self.image_alt,
        }


class RecommendationService:
    """Service for generating product recommendations"""
    
    CACHE_TTL_SECONDS = 600  # 10 minutes
    MAX_RECOMMENDATIONS = 3
    
    def __init__(self):
        self.redis_client = None
        self._init_redis()
    
    def _init_redis(self):
        """Initialize Redis connection"""
        if not REDIS_AVAILABLE:
            return

        try:
            from app.core.redis import get_sync_redis
            shared = get_sync_redis()
            if shared:
                self.redis_client = shared
                logger.info("Recommendation service using shared Redis pool")
                return
        except Exception:
            pass

        try:
            redis_host = getattr(settings, 'REDIS_CLOUD_HOST', None)
            redis_port = getattr(settings, 'REDIS_CLOUD_PORT', 6379)
            redis_username = getattr(settings, 'REDIS_CLOUD_USERNAME', 'default')
            redis_password = getattr(settings, 'REDIS_CLOUD_PASSWORD', None)

            if redis_host and redis_password:
                self.redis_client = redis.Redis(
                    host=redis_host,
                    port=int(redis_port),
                    username=redis_username,
                    password=redis_password,
                    decode_responses=True,
                    socket_connect_timeout=5,
                    socket_timeout=5,
                    max_connections=2,
                )
                logger.info("Recommendation service connected to Redis Cloud")
            else:
                redis_url = getattr(settings, 'REDIS_URL', 'redis://localhost:6379')
                self.redis_client = redis.from_url(
                    redis_url,
                    decode_responses=True,
                    socket_connect_timeout=5,
                    socket_timeout=5,
                    max_connections=2,
                )
                logger.info("Recommendation service connected to local Redis")
        except Exception as e:
            logger.warning(f"Failed to connect to Redis: {e}. Caching disabled.")
            self.redis_client = None
    
    async def _shopify_get(self, store_domain: str, access_token: str, endpoint: str, store_id: str = None) -> Dict[str, Any]:
        if store_id:
            from app.services.shopify_client import ShopifyClient
            from uuid import UUID
            client = ShopifyClient(UUID(store_id), shop_domain=store_domain)
            return await client.rest_get(endpoint)

        base_url = f"https://{store_domain}/admin/api/2026-01"
        url = f"{base_url}{endpoint}"

        headers = {
            "X-Shopify-Access-Token": access_token,
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(url, headers=headers)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"Shopify API HTTP error: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            logger.error(f"Shopify API request failed: {e}")
            raise
    
    async def _get_collection_id_for_product(
        self, 
        store_domain: str, 
        access_token: str, 
        product_id: int
    ) -> Optional[int]:
        """Get the first collection ID for a product"""
        try:
            data = await self._shopify_get(
                store_domain, 
                access_token, 
                f"/collects.json?product_id={product_id}"
            )
            
            collects = data.get('collects', [])
            if not collects:
                logger.warning(f"No collections found for product {product_id}")
                return None
            
            return collects[0].get('collection_id')
        except Exception as e:
            logger.error(f"Failed to get collection for product {product_id}: {e}")
            return None
    
    async def _get_products_from_collection(
        self, 
        store_domain: str, 
        access_token: str, 
        collection_id: int
    ) -> List[Dict[str, Any]]:
        """Get products from a collection with caching"""
        cache_key = f"collection_products:{store_domain}:{collection_id}"
        
        # Try cache first
        if self.redis_client:
            try:
                cached = self.redis_client.get(cache_key)
                if cached:
                    logger.debug(f"Cache hit for collection {collection_id}")
                    return json.loads(cached)
            except Exception as e:
                logger.warning(f"Redis cache read failed: {e}")
        
        # Fetch from Shopify
        try:
            data = await self._shopify_get(
                store_domain,
                access_token,
                f"/products.json?collection_id={collection_id}&limit=10"
            )
            
            products = data.get('products', [])
            
            # Cache the results
            if self.redis_client and products:
                try:
                    self.redis_client.setex(
                        cache_key,
                        self.CACHE_TTL_SECONDS,
                        json.dumps(products)
                    )
                    logger.debug(f"Cached {len(products)} products for collection {collection_id}")
                except Exception as e:
                    logger.warning(f"Redis cache write failed: {e}")
            
            return products
        except Exception as e:
            logger.error(f"Failed to fetch products from collection {collection_id}: {e}")
            return []
    
    def _filter_products(
        self, 
        products: List[Dict[str, Any]], 
        exclude_product_ids: List[int]
    ) -> List[Dict[str, Any]]:
        """Filter out products that have already been purchased"""
        exclude_set = set(exclude_product_ids)
        return [p for p in products if p.get('id') not in exclude_set]
    
    async def get_recommendations(
        self,
        store_domain: str,
        access_token: str,
        product_id: int,
        purchased_product_ids: List[int] = None
    ) -> List[Recommendation]:
        """
        Get product recommendations based on same collection
        
        Args:
            store_domain: Shopify store domain (e.g., 'store.myshopify.com')
            access_token: Shopify access token
            product_id: Product ID to base recommendations on
            purchased_product_ids: List of product IDs to exclude (already purchased)
        
        Returns:
            List of Recommendation objects (max 3)
        """
        purchased_product_ids = purchased_product_ids or []
        
        try:
            # Step 1: Get collection for the product
            collection_id = await self._get_collection_id_for_product(
                store_domain, access_token, product_id
            )
            
            if not collection_id:
                logger.warning(f"Cannot make recommendations - product {product_id} has no collection")
                return []
            
            # Step 2: Get products from the same collection
            products = await self._get_products_from_collection(
                store_domain, access_token, collection_id
            )
            
            if not products:
                logger.warning(f"No products found in collection {collection_id}")
                return []
            
            # Step 3: Filter out purchased products
            filtered = self._filter_products(products, purchased_product_ids)
            
            # Step 4: Return top N recommendations
            recommendations = [
                Recommendation(p) for p in filtered[:self.MAX_RECOMMENDATIONS]
            ]
            
            logger.info(
                f"Generated {len(recommendations)} recommendations for product {product_id} "
                f"(collection: {collection_id}, total: {len(products)}, filtered: {len(filtered)})"
            )
            
            return recommendations
            
        except Exception as e:
            logger.error(f"Failed to generate recommendations: {e}")
            return []  # Never block - return empty on error
    
    async def get_recommendations_for_order(
        self,
        store_domain: str,
        access_token: str,
        order: Dict[str, Any]
    ) -> List[Recommendation]:
        """
        Get recommendations based on an order's line items
        
        Args:
            store_domain: Shopify store domain
            access_token: Shopify access token
            order: Order data from Shopify webhook
        
        Returns:
            List of Recommendation objects
        """
        try:
            line_items = order.get('line_items', [])
            if not line_items:
                logger.warning("No line items in order for recommendations")
                return []
            
            # Get all purchased product IDs
            purchased_product_ids = [
                item.get('product_id') for item in line_items 
                if item.get('product_id')
            ]
            
            if not purchased_product_ids:
                logger.warning("No product IDs in order line items")
                return []
            
            # Use the first product as the basis for recommendations
            first_product_id = purchased_product_ids[0]
            
            return await self.get_recommendations(
                store_domain=store_domain,
                access_token=access_token,
                product_id=first_product_id,
                purchased_product_ids=purchased_product_ids
            )
            
        except Exception as e:
            logger.error(f"Failed to get recommendations for order: {e}")
            return []
    
    def clear_cache(self, store_domain: str, collection_id: int) -> bool:
        """Clear the cache for a specific collection"""
        if not self.redis_client:
            return False
        
        cache_key = f"collection_products:{store_domain}:{collection_id}"
        try:
            self.redis_client.delete(cache_key)
            logger.debug(f"Cleared cache for collection {collection_id}")
            return True
        except Exception as e:
            logger.warning(f"Failed to clear cache: {e}")
            return False
    
    def format_recommendations_for_email(
        self, 
        recommendations: List[Recommendation],
        store_domain: str
    ) -> str:
        """
        Format recommendations as HTML for email templates
        
        Args:
            recommendations: List of Recommendation objects
            store_domain: Store domain for building product links
        
        Returns:
            HTML string for email
        """
        if not recommendations:
            return ""
        
        html_parts = ['<div class="recommendations" style="margin: 20px 0;">']
        html_parts.append('<h3 style="font-size: 18px; margin-bottom: 15px;">You might also like</h3>')
        html_parts.append('<div style="display: flex; flex-wrap: wrap; gap: 15px;">')
        
        for rec in recommendations:
            product_url = f"https://{store_domain}/products/{html.escape(rec.handle)}"
            image_html = f'<img src="{html.escape(rec.image_url)}" alt="{html.escape(rec.image_alt)}" style="width: 100%; height: 150px; object-fit: cover; border-radius: 4px;" />' if rec.image_url else '<div style="width: 100%; height: 150px; background: #f0f0f0; display: flex; align-items: center; justify-content: center; border-radius: 4px;">No Image</div>'
            
            html_parts.append(f'''
                <div class="product-card" style="flex: 1; min-width: 150px; max-width: 200px; border: 1px solid #e0e0e0; border-radius: 8px; overflow: hidden;">
                    <a href="{product_url}" style="text-decoration: none; color: inherit;">
                        {image_html}
                        <div style="padding: 10px;">
                            <h4 style="font-size: 14px; margin: 0 0 5px 0; color: #333;">{html.escape(rec.title)}</h4>
                            <p style="font-size: 16px; font-weight: bold; margin: 0; color: #000;">${html.escape(rec.price)}</p>
                        </div>
                    </a>
                </div>
            ''')
        
        html_parts.append('</div></div>')
        return ''.join(html_parts)


# Singleton instance
recommendation_service = RecommendationService()
