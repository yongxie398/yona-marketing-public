"""
Shopify GraphQL Service for retrieving authoritative customer data.
"""

import logging
from typing import Dict, Optional, Any, Union
import aiohttp
import asyncio
from uuid import UUID

# Configure logging at module level
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Add a console handler if not already present
if not logger.handlers:
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)


class ShopifyGraphQLService:
    """Service to interact with Shopify's GraphQL API for customer data."""

    def __init__(self, base_url: str, access_token: str = None, store_id: UUID = None):
        """
        Args:
            base_url: Shopify store domain (e.g. 'your-store.myshopify.com')
            access_token: Shopify Admin API access token (legacy, prefer store_id)
            store_id: Store UUID for automatic token refresh (preferred)
        """
        self.base_url = base_url.rstrip("/")
        self.graphql_endpoint = (
            f"https://{self.base_url}/admin/api/2026-01/graphql.json"
        )

        if store_id:
            from app.services.shopify_client import ShopifyClient
            self._shopify_client = ShopifyClient(store_id, shop_domain=self.base_url)
            self.access_token = None
        else:
            self._shopify_client = None
            self.access_token = access_token

    async def _get_auth_headers(self) -> dict:
        if self._shopify_client:
            token = await self._shopify_client.get_valid_token()
            return {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}
        return {"X-Shopify-Access-Token": self.access_token, "Content-Type": "application/json"}

    # ------------------------------------------------------------------
    # ID Normalization
    # ------------------------------------------------------------------
    def _normalize_customer_gid(
        self, customer_id: Union[int, str, UUID, None]
    ) -> Optional[str]:
        """
        Normalize customer ID into Shopify Customer GID.

        Accepted:
          - Numeric Shopify ID
          - String numeric ID
          - Full GID
        Rejected:
          - UUIDs (internal IDs)
          - store_id
          - garbage strings
        """

        if customer_id is None:
            return None

        # UUID → string (but still invalid for Shopify)
        if isinstance(customer_id, UUID):
            customer_id = str(customer_id)

        # Ensure string
        customer_id_str = str(customer_id).strip()

        # Already a valid GID
        if customer_id_str.startswith("gid://shopify/Customer/"):
            return customer_id_str

        # Numeric Shopify customer ID
        if customer_id_str.isdigit():
            return f"gid://shopify/Customer/{customer_id_str}"

        # Anything else is NOT a Shopify customer ID
        logger.error(
            f"Rejected non-Shopify customer ID for GraphQL lookup: {customer_id_str}"
        )
        return None

    # ------------------------------------------------------------------
    # Single Customer Consent Lookup
    # ------------------------------------------------------------------
    async def get_customer_email_marketing_consent(
        self, customer_id: Union[int, str, UUID]
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch authoritative email & SMS marketing consent from Shopify GraphQL.
        """

        customer_gid = self._normalize_customer_gid(customer_id)

        if not customer_gid:
            logger.warning(
                f"Skipping GraphQL consent fetch due to invalid customer ID: {customer_id}"
            )
            return None

        query = """
        query getCustomer($id: ID!) {
          customer(id: $id) {
            id
            email
            emailMarketingConsent {
              marketingState
              marketingOptInLevel
              consentUpdatedAt
            }
            smsMarketingConsent {
              marketingState
              marketingOptInLevel
              consentUpdatedAt
            }
          }
        }
        """

        payload = {
            "query": query,
            "variables": {"id": customer_gid},  # GUARANTEED STRING
        }

        headers = await self._get_auth_headers()

        try:
            timeout = aiohttp.ClientTimeout(total=30)

            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    self.graphql_endpoint,
                    json=payload,
                    headers=headers,
                ) as response:

                    if response.status != 200:
                        logger.error(
                            f"GraphQL HTTP {response.status}: {await response.text()}"
                        )
                        return None

                    result = await response.json()

                    if result.get("errors"):
                        logger.error(f"GraphQL errors: {result['errors']}")
                        return None

                    customer = result.get("data", {}).get("customer")
                    if not customer:
                        logger.warning(
                            f"No customer returned from Shopify for {customer_gid}"
                        )
                        return None

                    email_consent = customer.get("emailMarketingConsent") or {}
                    sms_consent = customer.get("smsMarketingConsent") or {}

                    consent_data = {
                        "email": customer.get("email"),
                        "email_opt_in": email_consent.get("marketingState")
                        == "SUBSCRIBED",
                        "email_marketing_state": email_consent.get("marketingState"),
                        "email_marketing_opt_in_level": email_consent.get(
                            "marketingOptInLevel"
                        ),
                        "email_consent_updated_at": email_consent.get(
                            "consentUpdatedAt"
                        ),
                        "sms_opt_in": sms_consent.get("marketingState")
                        == "SUBSCRIBED",
                        "sms_marketing_state": sms_consent.get("marketingState"),
                        "sms_marketing_opt_in_level": sms_consent.get(
                            "marketingOptInLevel"
                        ),
                        "sms_consent_updated_at": sms_consent.get(
                            "consentUpdatedAt"
                        ),
                    }

                    logger.info(
                        f"Retrieved Shopify marketing consent for customer "
                        f"{customer_gid}: {consent_data}"
                    )

                    return consent_data

        except asyncio.TimeoutError:
            logger.error(
                f"GraphQL timeout while fetching consent for {customer_gid}"
            )
            return None
        except Exception as exc:
            logger.exception(
                f"Unexpected error fetching Shopify consent for "
                f"{customer_id} ({type(customer_id).__name__}): {exc}"
            )
            return None

    # ------------------------------------------------------------------
    # Customer Details Lookup (including first_name)
    # ------------------------------------------------------------------
    async def get_customer_details(
        self, customer_id: Union[int, str, UUID]
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch customer details from Shopify GraphQL API including first_name.
        
        Args:
            customer_id: Shopify customer ID (numeric, string, or GID)
            
        Returns:
            Dictionary with customer details (first_name, last_name, email, etc.)
            or None if not found
        """
        customer_gid = self._normalize_customer_gid(customer_id)
        
        if not customer_gid:
            logger.warning(
                f"Skipping GraphQL customer fetch due to invalid customer ID: {customer_id}"
            )
            return None
        
        query = """
        query getCustomerDetails($id: ID!) {
          customer(id: $id) {
            id
            firstName
            lastName
            email
            phone
            emailMarketingConsent {
              marketingState
              marketingOptInLevel
              consentUpdatedAt
            }
            createdAt
            updatedAt
          }
        }
        """
        
        payload = {
            "query": query,
            "variables": {"id": customer_gid},
        }
        
        headers = await self._get_auth_headers()
        
        try:
            timeout = aiohttp.ClientTimeout(total=30)
            
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    self.graphql_endpoint,
                    json=payload,
                    headers=headers,
                ) as response:
                    
                    if response.status != 200:
                        logger.error(
                            f"GraphQL HTTP {response.status} fetching customer details: {await response.text()}"
                        )
                        return None
                    
                    result = await response.json()
                    
                    if result.get("errors"):
                        logger.error(f"GraphQL errors fetching customer details: {result['errors']}")
                        return None
                    
                    customer = result.get("data", {}).get("customer")
                    if not customer:
                        logger.warning(
                            f"No customer returned from Shopify for {customer_gid}"
                        )
                        return None
                    
                    customer_data = {
                        "id": customer.get("id"),
                        "first_name": customer.get("firstName"),
                        "last_name": customer.get("lastName"),
                        "email": customer.get("email"),
                        "phone": customer.get("phone"),
                        "email_opt_in": customer.get("emailMarketingConsent", {}).get("marketingState") == "SUBSCRIBED",
                        "created_at": customer.get("createdAt"),
                        "updated_at": customer.get("updatedAt"),
                    }
                    
                    logger.info(
                        f"Retrieved customer details from Shopify for {customer_gid}: "
                        f"first_name={customer_data['first_name']}, email={customer_data['email']}"
                    )
                    
                    return customer_data
                    
        except asyncio.TimeoutError:
            logger.error(
                f"GraphQL timeout while fetching customer details for {customer_gid}"
            )
            return None
        except Exception as exc:
            logger.exception(
                f"Unexpected error fetching customer details for "
                f"{customer_id} ({type(customer_id).__name__}): {exc}"
            )
            return None

    # ------------------------------------------------------------------
    # Batch Helper
    # ------------------------------------------------------------------
    async def batch_get_customers_email_consent(
        self, customer_ids: list
    ) -> Dict[str, Optional[Dict[str, Any]]]:
        """
        Batch fetch consent data with rate-limit protection.
        """
        results: Dict[str, Optional[Dict[str, Any]]] = {}

        for customer_id in customer_ids:
            results[str(customer_id)] = await self.get_customer_email_marketing_consent(
                customer_id
            )
            await asyncio.sleep(0.1)

        return results

    # ------------------------------------------------------------------
    # Product Image Lookup
    # ------------------------------------------------------------------
    async def get_product_image(
        self, product_id: Union[int, str], variant_id: Optional[Union[int, str]] = None
    ) -> Optional[str]:
        """
        Fetch product image URL from Shopify GraphQL API.
        
        Args:
            product_id: Shopify product ID (numeric or GID)
            variant_id: Optional variant ID to get variant-specific image
            
        Returns:
            Image URL string or None if not found
        """
        # Normalize product ID to GID
        if isinstance(product_id, int) or (isinstance(product_id, str) and product_id.isdigit()):
            product_gid = f"gid://shopify/Product/{product_id}"
        elif product_id.startswith("gid://"):
            product_gid = product_id
        else:
            product_gid = f"gid://shopify/Product/{product_id}"
        
        # If variant_id provided, try to get variant image first
        if variant_id:
            if isinstance(variant_id, int) or (isinstance(variant_id, str) and variant_id.isdigit()):
                variant_gid = f"gid://shopify/ProductVariant/{variant_id}"
            elif variant_id.startswith("gid://"):
                variant_gid = variant_id
            else:
                variant_gid = f"gid://shopify/ProductVariant/{variant_id}"
            
            variant_query = """
            query getVariantImage($id: ID!) {
              productVariant(id: $id) {
                image {
                  url
                }
              }
            }
            """
            
            payload = {
                "query": variant_query,
                "variables": {"id": variant_gid},
            }
            
            headers = await self._get_auth_headers()
            
            try:
                timeout = aiohttp.ClientTimeout(total=10)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.post(
                        self.graphql_endpoint,
                        json=payload,
                        headers=headers,
                    ) as response:
                        if response.status == 200:
                            result = await response.json()
                            if not result.get("errors"):
                                variant = result.get("data", {}).get("productVariant")
                                if variant and variant.get("image"):
                                    image_url = variant["image"].get("url")
                                    if image_url:
                                        logger.debug(f"Found variant image for {variant_gid}: {image_url}")
                                        return image_url
            except Exception as exc:
                logger.warning(f"Error fetching variant image for {variant_gid}: {exc}")
        
        # Fallback to product image
        product_query = """
        query getProductImage($id: ID!) {
          product(id: $id) {
            featuredImage {
              url
            }
            images(first: 1) {
              edges {
                node {
                  url
                }
              }
            }
          }
        }
        """
        
        payload = {
            "query": product_query,
            "variables": {"id": product_gid},
        }
        
        headers = await self._get_auth_headers()
        
        try:
            timeout = aiohttp.ClientTimeout(total=10)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    self.graphql_endpoint,
                    json=payload,
                    headers=headers,
                ) as response:
                    if response.status != 200:
                        logger.error(f"GraphQL HTTP {response.status}: {await response.text()}")
                        return None
                    
                    result = await response.json()
                    
                    if result.get("errors"):
                        logger.error(f"GraphQL errors: {result['errors']}")
                        return None
                    
                    product = result.get("data", {}).get("product")
                    if not product:
                        logger.warning(f"No product returned from Shopify for {product_gid}")
                        return None
                    
                    # Try featured image first
                    featured_image = product.get("featuredImage")
                    if featured_image and featured_image.get("url"):
                        logger.debug(f"Found featured image for product {product_gid}: {featured_image['url']}")
                        return featured_image["url"]
                    
                    # Fallback to first image in images list
                    images = product.get("images", {}).get("edges", [])
                    if images:
                        image_url = images[0]["node"].get("url")
                        if image_url:
                            logger.debug(f"Found first image for product {product_gid}: {image_url}")
                            return image_url
                    
                    logger.warning(f"No images found for product {product_gid}")
                    return None
                    
        except asyncio.TimeoutError:
            logger.error(
                f"GraphQL timeout while fetching product image for {product_gid}"
            )
            return None
        except Exception as exc:
            logger.exception(f"Unexpected error fetching product image for {product_id}: {exc}")
            return None

    async def execute_query(self, query: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Execute a generic GraphQL query against the Shopify API.
        
        Args:
            query: GraphQL query string
            variables: Optional dictionary of variables
            
        Returns:
            Dictionary containing the GraphQL response
        """
        payload = {
            "query": query,
            "variables": variables or {}
        }
        
        headers = await self._get_auth_headers()
        
        logger.info(f"[GraphQL] Executing query to {self.graphql_endpoint}")
        logger.info(f"[GraphQL] Query: {query[:100]}...")
        
        try:
            timeout = aiohttp.ClientTimeout(total=30)
            
            async with aiohttp.ClientSession(timeout=timeout) as session:
                logger.info(f"[GraphQL] Sending POST request...")
                async with session.post(
                    self.graphql_endpoint,
                    json=payload,
                    headers=headers,
                ) as response:
                    
                    logger.info(f"[GraphQL] Response status: {response.status}")
                    
                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(
                            f"[GraphQL] HTTP {response.status}: {error_text}"
                        )
                        return {}
                    
                    result = await response.json()
                    logger.info(f"[GraphQL] Response body: {result}")
                    
                    if result.get("errors"):
                        logger.error(f"[GraphQL] GraphQL errors: {result['errors']}")
                        return {}
                    
                    data = result.get("data", {})
                    logger.info(f"[GraphQL] Extracted data: {data}")
                    return data
                    
        except asyncio.TimeoutError:
            logger.error("[GraphQL] Timeout error")
            return {}
        except Exception as exc:
            logger.exception(f"[GraphQL] Unexpected error: {exc}")
            return {}

    async def create_checkout_url(
        self,
        line_items: list,
        email: str = "",
    ) -> Optional[str]:
        """
        Create a checkout via Shopify Admin REST API and return the checkout URL.

        This is used as a fallback when no valid checkout URL is available from
        the event payload (e.g., add_to_cart events that only have a cart_token).

        Args:
            line_items: List of dicts with 'variant_id' and 'quantity' keys
            email: Customer email to pre-fill on the checkout

        Returns:
            Checkout URL string (e.g., https://store.myshopify.com/checkouts/cn/TOKEN)
            or None if creation failed
        """
        if not line_items:
            logger.warning("[CHECKOUT CREATE] No line items provided, cannot create checkout")
            return None

        checkout_line_items = []
        for item in line_items:
            variant_id = item.get("variant_id")
            quantity = int(item.get("quantity", 1) or 1)
            if variant_id:
                checkout_line_items.append({
                    "variant_id": int(variant_id) if isinstance(variant_id, str) and variant_id.isdigit() else variant_id,
                    "quantity": quantity,
                })

        if not checkout_line_items:
            logger.warning("[CHECKOUT CREATE] No valid line items with variant_id found")
            return None

        checkout_data = {
            "checkout": {
                "line_items": checkout_line_items,
            }
        }

        if email:
            checkout_data["checkout"]["email"] = email

        headers = await self._get_auth_headers()

        rest_endpoint = f"https://{self.base_url}/admin/api/2026-01/checkouts.json"

        logger.info(
            f"[CHECKOUT CREATE] Creating checkout via Admin REST API with "
            f"{len(checkout_line_items)} line items for store {self.base_url}"
        )

        try:
            timeout = aiohttp.ClientTimeout(total=30)

            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    rest_endpoint,
                    json=checkout_data,
                    headers=headers,
                ) as response:
                    response_text = await response.text()

                    if response.status not in (200, 201):
                        logger.error(
                            f"[CHECKOUT CREATE] Admin API returned {response.status}: "
                            f"{response_text[:500]}"
                        )
                        return None

                    result = await response.json()
                    checkout = result.get("checkout", {})

                    checkout_token = checkout.get("token")
                    if not checkout_token:
                        logger.error(
                            f"[CHECKOUT CREATE] No token in checkout response. "
                            f"Keys: {list(checkout.keys())}"
                        )
                        return None

                    checkout_url = f"https://{self.base_url}/checkouts/cn/{checkout_token}"

                    logger.info(
                        f"[CHECKOUT CREATE] Successfully created checkout. "
                        f"Token: {checkout_token}, URL: {checkout_url}"
                    )

                    return checkout_url

        except asyncio.TimeoutError:
            logger.error("[CHECKOUT CREATE] Timeout while creating checkout via Admin API")
            return None
        except Exception as exc:
            logger.exception(f"[CHECKOUT CREATE] Error creating checkout: {exc}")
            return None

    async def get_variant_price(self, variant_id: Union[int, str]) -> Optional[str]:
        """
        Fetch the price of a product variant by its ID.

        Args:
            variant_id: The variant ID (can be numeric or gid format)

        Returns:
            Price as string (e.g., "29.99") or None if not found
        """
        if not variant_id:
            return None

        # Normalize variant ID to gid format
        if isinstance(variant_id, str) and variant_id.startswith("gid://"):
            variant_gid = variant_id
        else:
            variant_gid = f"gid://shopify/ProductVariant/{variant_id}"

        query = """
        query getVariantPrice($id: ID!) {
          productVariant(id: $id) {
            id
            price {
              amount
              currencyCode
            }
          }
        }
        """

        payload = {
            "query": query,
            "variables": {"id": variant_gid},
        }

        headers = await self._get_auth_headers()

        logger.info(f"[GraphQL] Fetching price for variant {variant_gid}")

        try:
            timeout = aiohttp.ClientTimeout(total=10)

            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    self.graphql_endpoint,
                    json=payload,
                    headers=headers,
                ) as response:

                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(
                            f"[GraphQL] HTTP {response.status} while fetching variant price: {error_text}"
                        )
                        return None

                    result = await response.json()

                    if result.get("errors"):
                        logger.error(f"[GraphQL] GraphQL errors: {result['errors']}")
                        return None

                    data = result.get("data", {})
                    variant = data.get("productVariant", {})
                    price_data = variant.get("price", {})
                    price = price_data.get("amount")

                    if price:
                        logger.info(f"[GraphQL] Found price for variant {variant_id}: ${price}")
                        return str(price)
                    else:
                        logger.warning(f"[GraphQL] No price found for variant {variant_id}")
                        return None

        except asyncio.TimeoutError:
            logger.error(f"[GraphQL] Timeout while fetching price for variant {variant_id}")
            return None
        except Exception as exc:
            logger.exception(f"[GraphQL] Error fetching price for variant {variant_id}: {exc}")
            return None
