"""
Variable builders for different campaign types.
"""

import logging
from typing import Dict, Any

from .base import VariableBuilder, MessageBuilderContext, build_store_url, build_product_url
from .url_processor import URLProcessor
from .order_extractor import OrderDataExtractor
from .image_processor import ProductImageProcessor
from .browse_product_enricher import BrowseProductEnricher
from app.services.payload_normalizer import PayloadNormalizer

logger = logging.getLogger(__name__)


class CartAbandonmentVariableBuilder(VariableBuilder):
    """Variable builder for cart abandonment campaigns."""
    
    async def build(self, builder_context: MessageBuilderContext) -> Dict[str, Any]:
        """Build variables for cart abandonment campaign."""
        context = builder_context.context
        service = builder_context.service
        
        # Build base variables
        variables = self._build_base_variables(context)
        
        # Get store and cart data
        store = context.get("store", {})
        store_domain = store.get("domain", "")
        store_id = store.get("id", "")
        store_access_token = store.get("access_token", "")
        
        # Process checkout URL using PayloadNormalizer for compatibility
        trigger_event = context.get("trigger_event", {})
        event_payload = trigger_event.get("payload", {})
        
        # Use PayloadNormalizer to extract cart token and checkout URL
        # This handles both webhook and storefront event formats
        cart_token = PayloadNormalizer.get_cart_token(event_payload)
        raw_checkout_url = PayloadNormalizer.get_checkout_url(event_payload, store_domain, cart_token)
        
        # Use URLProcessor for additional processing (cleaning, format conversion)
        checkout_url = URLProcessor.process_checkout_url(
            raw_checkout_url,
            store_domain,
            cart_token
        )
        
        # If the checkout URL was constructed from a cart token (not a real checkout token),
        # create a real checkout via Shopify Admin API to get a valid checkout URL
        if URLProcessor.is_cart_token_fallback(checkout_url):
            self.logger.info(
                f"[CART ABANDONMENT] Detected cart token fallback URL, "
                f"creating real checkout via Shopify API"
            )
            api_checkout_url = await self._create_checkout_via_api(
                event_payload, store_domain, store_id, store_access_token, context
            )
            if api_checkout_url:
                checkout_url = api_checkout_url
                self.logger.info(
                    f"[CART ABANDONMENT] Replaced fallback URL with API-created checkout URL"
                )
            else:
                cart_permalink = self._build_cart_permalink(event_payload, store_domain)
                if cart_permalink:
                    checkout_url = cart_permalink
                    self.logger.warning(
                        f"[CART ABANDONMENT] Failed to create checkout via API, "
                        f"using cart permalink as fallback: {cart_permalink}"
                    )
                else:
                    self.logger.warning(
                        f"[CART ABANDONMENT] Failed to create checkout via API and "
                        f"could not build cart permalink, using fallback URL (may redirect to homepage)"
                    )
        
        variables["checkout_url"] = checkout_url
        
        # Build cart-related variables (images, items, subtotal)
        cart_variables = await ProductImageProcessor.build_cart_variables(
            context, store, service
        )
        variables.update(cart_variables)
        
        self.logger.info(f"Built cart abandonment variables with checkout_url: {bool(checkout_url)}")
        
        return variables

    async def _create_checkout_via_api(
        self,
        event_payload: dict,
        store_domain: str,
        store_id,
        store_access_token: str,
        context: dict,
    ) -> str:
        """
        Create a checkout via Shopify Admin API to get a valid checkout URL.

        This is called when the checkout URL was constructed from a cart token
        (which doesn't work as a checkout token in Shopify).

        Returns:
            Valid checkout URL string, or empty string if creation failed
        """
        try:
            from app.services.shopify_graphql_service import ShopifyGraphQLService
            from uuid import UUID

            line_items = PayloadNormalizer.get_line_items(event_payload)

            if not line_items:
                self.logger.warning("[CHECKOUT API] No line items in payload, cannot create checkout")
                return ""

            customer = context.get("customer", {})
            email = customer.get("email", "")

            if store_id:
                try:
                    sid = UUID(str(store_id))
                except (ValueError, AttributeError):
                    sid = None
                shopify_service = ShopifyGraphQLService(
                    store_domain, access_token=store_access_token or None, store_id=sid
                )
            else:
                shopify_service = ShopifyGraphQLService(
                    store_domain, access_token=store_access_token
                )

            checkout_url = await shopify_service.create_checkout_url(
                line_items=line_items,
                email=email,
            )

            return checkout_url or ""

        except Exception as exc:
            self.logger.error(f"[CHECKOUT API] Error creating checkout via API: {exc}")
            return ""

    def _build_cart_permalink(self, event_payload: dict, store_domain: str) -> str:
        """
        Build a Shopify cart permalink as fallback when checkout API fails.

        Format: https://{domain}/cart/{variant_id}:{quantity}

        This takes the customer to the cart page instead of the homepage.
        """
        try:
            line_items = PayloadNormalizer.get_line_items(event_payload)
            if not line_items:
                return ""

            cart_items = []
            for item in line_items:
                variant_id = item.get("variant_id")
                quantity = item.get("quantity", 1)
                if variant_id:
                    cart_items.append(f"{variant_id}:{quantity}")

            if not cart_items:
                return ""

            cart_path = ",".join(cart_items)
            permalink = f"https://{store_domain}/cart/{cart_path}"
            self.logger.info(f"[CART PERMALINK] Built cart permalink: {permalink}")
            return permalink

        except Exception as exc:
            self.logger.error(f"[CART PERMALINK] Error building cart permalink: {exc}")
            return ""


class CheckoutAbandonmentVariableBuilder(VariableBuilder):
    """Variable builder for checkout abandonment campaigns."""
    
    async def build(self, builder_context: MessageBuilderContext) -> Dict[str, Any]:
        """Build variables for checkout abandonment campaign."""
        context = builder_context.context
        service = builder_context.service
        
        # DEBUG: Log context before building variables
        customer = context.get("customer", {})
        logger.info(f"[DEBUG CHECKOUT BUILDER] Customer from context: {customer}")
        logger.info(f"[DEBUG CHECKOUT BUILDER] Customer first_name: {customer.get('first_name', 'NOT FOUND')}")
        
        # Build base variables
        variables = self._build_base_variables(context)
        
        # Get store and cart data
        store = context.get("store", {})
        store_domain = store.get("domain", "")
        store_id = store.get("id", "")
        store_access_token = store.get("access_token", "")
        
        # Process checkout URL using PayloadNormalizer for compatibility
        trigger_event = context.get("trigger_event", {})
        event_payload = trigger_event.get("payload", {})
        
        # Use PayloadNormalizer to extract cart token and checkout URL
        # This handles both webhook and storefront event formats
        cart_token = PayloadNormalizer.get_cart_token(event_payload)
        raw_checkout_url = PayloadNormalizer.get_checkout_url(event_payload, store_domain, cart_token)
        
        # Use URLProcessor for additional processing (cleaning, format conversion)
        checkout_url = URLProcessor.process_checkout_url(
            raw_checkout_url,
            store_domain,
            cart_token
        )
        
        # If the checkout URL was constructed from a cart token (not a real checkout token),
        # create a real checkout via Shopify Admin API to get a valid checkout URL
        if URLProcessor.is_cart_token_fallback(checkout_url):
            self.logger.info(
                f"[CHECKOUT ABANDONMENT] Detected cart token fallback URL, "
                f"creating real checkout via Shopify API"
            )
            api_checkout_url = await self._create_checkout_via_api(
                event_payload, store_domain, store_id, store_access_token, context
            )
            if api_checkout_url:
                checkout_url = api_checkout_url
                self.logger.info(
                    f"[CHECKOUT ABANDONMENT] Replaced fallback URL with API-created checkout URL"
                )
            else:
                self.logger.warning(
                    f"[CHECKOUT ABANDONMENT] Failed to create checkout via API, "
                    f"using fallback URL (may redirect to homepage)"
                )
        
        variables["checkout_url"] = checkout_url
        # Gilded Pen v2: Add secure_checkout_url (same as checkout_url for trust emphasis)
        variables["secure_checkout_url"] = checkout_url
        
        # Build cart-related variables
        cart_variables = await ProductImageProcessor.build_cart_variables(
            context, store, service
        )
        variables.update(cart_variables)
        
        self.logger.info(f"Built checkout abandonment variables with checkout_url: {bool(checkout_url)}")
        
        return variables

    async def _create_checkout_via_api(
        self,
        event_payload: dict,
        store_domain: str,
        store_id,
        store_access_token: str,
        context: dict,
    ) -> str:
        """
        Create a checkout via Shopify Admin API to get a valid checkout URL.

        This is called when the checkout URL was constructed from a cart token
        (which doesn't work as a checkout token in Shopify).

        Returns:
            Valid checkout URL string, or empty string if creation failed
        """
        try:
            from app.services.shopify_graphql_service import ShopifyGraphQLService
            from uuid import UUID

            line_items = PayloadNormalizer.get_line_items(event_payload)

            if not line_items:
                self.logger.warning("[CHECKOUT API] No line items in payload, cannot create checkout")
                return ""

            customer = context.get("customer", {})
            email = customer.get("email", "")

            if store_id:
                try:
                    sid = UUID(str(store_id))
                except (ValueError, AttributeError):
                    sid = None
                shopify_service = ShopifyGraphQLService(
                    store_domain, access_token=store_access_token or None, store_id=sid
                )
            else:
                shopify_service = ShopifyGraphQLService(
                    store_domain, access_token=store_access_token
                )

            checkout_url = await shopify_service.create_checkout_url(
                line_items=line_items,
                email=email,
            )

            return checkout_url or ""

        except Exception as exc:
            self.logger.error(f"[CHECKOUT API] Error creating checkout via API: {exc}")
            return ""


class BrowseAbandonmentVariableBuilder(VariableBuilder):
    """Variable builder for browse abandonment campaigns."""

    async def build(self, builder_context: MessageBuilderContext) -> Dict[str, Any]:
        """Build variables for browse abandonment campaign."""
        context = builder_context.context
        service = builder_context.service

        # Build base variables
        variables = self._build_base_variables(context)

        # Get store data
        store = context.get("store", {})
        store_domain = store.get("domain", "")

        # Browse abandonment focuses on a single viewed product
        # First try to get from context, then normalize from event payload
        product = context.get("product", {})

        # Get trigger event and payload for page_url
        trigger_event = context.get("trigger_event", {})
        event_payload = trigger_event.get("payload", {})
        
        # Get the original page_url from the event payload - this is the exact URL the customer visited
        page_url = event_payload.get("page_url", "")
        
        # If no product in context, try to extract from event payload using PayloadNormalizer
        if not product:
            if event_payload:
                product = PayloadNormalizer.get_product_data(event_payload)
                logger.info(f"[BROWSE BUILDER] Extracted product from payload: {product.get('title', 'N/A')}")
        
        # Product details for the hero card
        product_name = product.get("title", "") or product.get("name", "")
        product_price = product.get("price", "0.00")
        product_handle = product.get("handle", "")
        product_id = product.get("id", "")
        
        # Set product-specific variables for the template
        variables["product_name"] = product_name
        variables["product_price"] = f"${product_price}"
        
        # Build product URL - prioritize the original page_url from the event
        if page_url:
            variables["product_url"] = page_url
            logger.info(f"[BROWSE BUILDER] Using page_url from event: {page_url}")
        elif product_handle:
            variables["product_url"] = build_product_url(store_domain, product_handle)
        else:
            variables["product_url"] = build_store_url(store_domain)
        
        # Product image for hero card
        product_image = product.get("image", "") or product.get("featured_image", "")
        import json
        if product_image:
            # Ensure full URL for product image
            if product_image.startswith("http"):
                variables["product_image_url"] = product_image
            elif product_image.startswith("//"):
                variables["product_image_url"] = f"https:{product_image}"
            else:
                variables["product_image_url"] = f"https://{store_domain}{product_image}"
            
            variables["product_images"] = json.dumps([{
                "url": variables["product_image_url"],
                "title": product_name,
                "price": product_price
            }])
            variables["product_image"] = variables["product_image_url"]
        else:
            variables["product_image_url"] = ""
            variables["product_images"] = "[]"
            variables["product_image"] = ""
        
        # Legacy cart-style variables (for backward compatibility)
        variables["cart_count"] = "1"
        variables["subtotal"] = f"${product_price}"
        variables["subtotal_value"] = f"${product_price}"
        variables["shipping"] = "Calculated at checkout"
        
        self.logger.info(
            f"Built browse abandonment variables: "
            f"product_name={product_name}, "
            f"product_url={bool(variables['product_url'])}, "
            f"product_image_url={bool(variables['product_image_url'])}"
        )
        
        return variables


class PostPurchaseVariableBuilder(VariableBuilder):
    """Variable builder for post-purchase campaigns."""
    
    async def build(self, builder_context: MessageBuilderContext) -> Dict[str, Any]:
        """Build variables for post-purchase campaign."""
        context = builder_context.context
        service = builder_context.service
        
        # Build base variables
        variables = self._build_base_variables(context)
        
        # Get store data
        store = context.get("store", {})
        store_domain = store.get("domain", "")
        store_id = str(store.get("id", ""))
        
        # Build store URL and contact URL
        store_url = build_store_url(store_domain)
        variables["store_url"] = store_url
        variables["contact_url"] = f"https://{store_domain}/pages/contact" if store_domain else ""
        
        # Extract order-related variables
        order_variables = OrderDataExtractor.extract_all_order_variables(context, store)
        
        # Get order data for image processing
        order_data = order_variables.pop("_order_data", {})
        
        # Update variables with order info
        variables.update(order_variables)
        
        # Build order-related image variables (unified flow like checkout abandonment)
        order_url = variables.get("order_url", "")
        image_variables = await ProductImageProcessor.build_order_variables(
            order_data, store, service, order_url
        )
        variables.update(image_variables)
        
        # Fetch collection for first order item to populate "EXPLORE ACCESSORIES" link
        # This provides contextual upsell based on what the customer purchased
        accessories_collection_url = await self._get_accessories_collection_url(
            order_data, store_id, store_url
        )
        variables["accessories_collection_url"] = accessories_collection_url
        
        self.logger.info(
            f"Built post-purchase variables: order_number={variables.get('order_number')}, "
            f"item_count={variables.get('item_count')}, "
            f"product_name={variables.get('product_name')}, "
            f"accessories_url={accessories_collection_url}"
        )
        
        return variables
    
    async def _get_accessories_collection_url(
        self, 
        order_data: Dict[str, Any], 
        store_id: str,
        store_url: str
    ) -> str:
        """
        Get the collection URL for the first order item's collection.
        This is used for the "EXPLORE ACCESSORIES" button to provide contextual upsell.
        
        Args:
            order_data: Order data containing line items
            store_id: The store UUID
            store_url: The store URL
            
        Returns:
            Collection URL string (fallbacks to /collections/all if not found)
        """
        try:
            # Get first line item
            line_items = order_data.get("line_items", [])
            if not line_items:
                logger.warning("No line items found in order data")
                return f"{store_url}/collections/all"
            
            first_item = line_items[0]
            product_id = first_item.get("product_id")
            
            if not product_id:
                logger.warning("No product_id found in first line item")
                return f"{store_url}/collections/all"
            
            # Convert product_id to Shopify GID format
            shopify_product_id = f"gid://shopify/Product/{product_id}"
            
            # Fetch product collections using NewArrivalsBuilder's method
            from .new_arrivals_builder import NewArrivalsBuilder
            collections = await NewArrivalsBuilder._fetch_product_collections(
                shopify_product_id, store_id
            )
            
            if collections:
                primary_collection = collections[0]
                collection_url = NewArrivalsBuilder._build_collection_url(
                    primary_collection, store_url
                )
                logger.info(
                    f"Found collection for post-purchase: {primary_collection.get('title')} "
                    f"-> {collection_url}"
                )
                return collection_url
            else:
                all_collections = await NewArrivalsBuilder._fetch_all_collections(store_id)
                if all_collections:
                    collection_url = NewArrivalsBuilder._build_collection_url(
                        all_collections[0], store_url
                    )
                    logger.info(
                        f"Fallback to store collection for post-purchase: {all_collections[0].get('title')} "
                        f"-> {collection_url}"
                    )
                    return collection_url
                logger.warning(f"No collections found for product {product_id}")
                return f"{store_url}/collections/all"
                
        except Exception as e:
            logger.error(f"Error fetching accessories collection: {e}")
            return f"{store_url}/collections/all"


class ReEngagementVariableBuilder(VariableBuilder):
    """Variable builder for re-engagement campaigns."""
    
    async def build(self, builder_context: MessageBuilderContext) -> Dict[str, Any]:
        """Build variables for re-engagement campaign."""
        context = builder_context.context
        service = builder_context.service
        
        # Build base variables
        variables = self._build_base_variables(context)
        
        # Get store information
        store = context.get("store", {})
        store_id = str(store.get("id", ""))
        store_domain = store.get("domain", "")
        
        # Build store URL
        store_url = build_store_url(store_domain)
        variables["store_url"] = store_url
        variables["explore_all_url"] = f"{store_url}/collections/all"

        # Note: unsubscribe_url is already set by _build_base_variables() using FRONTEND_URL
        # Do not override it here with store_domain

        # Build new arrivals grid
        from .new_arrivals_builder import NewArrivalsBuilder
        if store_id:
            new_arrivals_grid = await NewArrivalsBuilder.build_new_arrivals_grid(store_id, limit=2)
            variables["new_arrivals_grid"] = new_arrivals_grid
        else:
            variables["new_arrivals_grid"] = NewArrivalsBuilder._build_fallback_grid()
        
        # Clear cart-related variables (not applicable for re-engagement)
        variables["cart_count"] = "0"
        variables["subtotal"] = ""
        variables["subtotal_value"] = ""
        variables["shipping"] = ""
        variables["product_images"] = "[]"
        variables["product_image"] = ""
        variables["cart_items"] = ""
        variables["product_rows"] = ""
        
        self.logger.info(
            f"Built re-engagement variables: first_name={variables.get('first_name')}, "
            f"store_id={store_id}, new_arrivals_grid_length={len(variables.get('new_arrivals_grid', ''))}"
        )
        
        return variables
