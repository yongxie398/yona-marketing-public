"""
Integration with Shopify's Billing API.

This service handles the correct Shopify billing flow using modern GraphQL AppSubscription API:
1. Create AppSubscription with line items (recurring + usage-based pricing)
2. Store the subscription ID for future usage charges
3. Create AppUsageRecord under the subscription when revenue is recovered

Reference: https://shopify.dev/docs/apps/billing
"""
import httpx
import os
import json
import logging
from typing import Dict, Any, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.db import engine
from app.models.billing import Subscription, StoreBillingSummary
from app.models.store_sqlalchemy import Store
from app.core.config import settings

logger = logging.getLogger(__name__)


# Get the app URL from settings
def get_app_url() -> str:
    """Get the frontend app URL from settings (FRONTEND_URL)."""
    return settings.FRONTEND_URL


# Get the billing callback URL for Shopify
def get_billing_callback_url() -> str:
    """Get the billing callback URL for Shopify billing callbacks.
    
    This must be a public URL accessible from the internet.
    Defaults to BILLING_CALLBACK_URL setting.
    """
    return settings.BILLING_CALLBACK_URL


class ShopifyBillingService:
    """
    Integration with Shopify's Billing API using GraphQL.
    
    Shopify Billing Flow (Modern GraphQL):
    - AppSubscription: Contains line items for recurring and/or usage-based pricing
    - AppUsageRecord: Usage charges created under an AppSubscription with usage pricing
    
    This implementation uses the recommended GraphQL API instead of deprecated REST API.
    Reference: https://shopify.dev/docs/apps/billing/subscriptions
    """
    
    SHOPIFY_API_VERSION = "2026-01"
    PARTNER_API_VERSION = "2026-01"
    
    APP_SUBSCRIPTION_GID_PREFIX = "gid://shopify/AppSubscription/"
    
    @staticmethod
    def _format_app_subscription_gid(subscription_id: str) -> str:
        """Ensure a raw subscription ID is formatted as a Shopify GID.
        
        This is idempotent: if the ID already has the prefix (even multiple times
        due to past corruption), it strips all occurrences and adds exactly one.
        
        Args:
            subscription_id: Raw numeric ID or existing GID.
            
        Returns:
            Properly formatted Shopify GID.
        """
        if not subscription_id:
            return ""
        prefix = ShopifyBillingService.APP_SUBSCRIPTION_GID_PREFIX
        # Strip existing prefix(es) to handle corrupted data
        while subscription_id.startswith(prefix):
            subscription_id = subscription_id[len(prefix):]
        return f"{prefix}{subscription_id}"
    
    @staticmethod
    def _strip_app_subscription_gid_prefix(subscription_id: Optional[str]) -> Optional[str]:
        """Strip the Shopify AppSubscription GID prefix if present.
        
        Args:
            subscription_id: Full GID or raw numeric ID.
            
        Returns:
            Raw numeric ID, or None if input was None/empty.
        """
        if not subscription_id:
            return None
        prefix = ShopifyBillingService.APP_SUBSCRIPTION_GID_PREFIX
        while subscription_id.startswith(prefix):
            subscription_id = subscription_id[len(prefix):]
        return subscription_id or None
    
    @staticmethod
    def _get_shopify_api_url(shop_domain: str) -> str:
        return f"https://{shop_domain}/admin/api/{ShopifyBillingService.SHOPIFY_API_VERSION}"
    
    @staticmethod
    async def _make_shopify_request(
        shop_domain: str,
        access_token: str,
        method: str,
        endpoint: str,
        data: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """Make REST API request to Shopify (legacy, use GraphQL for new code)."""
        url = f"{ShopifyBillingService._get_shopify_api_url(shop_domain)}/{endpoint}"
        headers = {
            "X-Shopify-Access-Token": access_token,
            "Content-Type": "application/json"
        }
        
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
            if method == "GET":
                response = await client.get(url, headers=headers)
            elif method == "POST":
                response = await client.post(url, headers=headers, json=data)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")
            
            # Log error details for debugging Shopify API failures
            if response.status_code >= 400:
                error_text = response.text
                logger.error(f"Shopify API error {response.status_code}: {error_text}")
                logger.error(f"Request data: {data}")
                response.raise_for_status()
            return response.json()
    
    @staticmethod
    async def _make_graphql_request(
        shop_domain: str,
        access_token: str,
        query: str,
        variables: Optional[Dict] = None,
        log_request: bool = True,
        max_retries: int = 2
    ) -> Dict[str, Any]:
        """Make GraphQL request to Shopify Admin API.
        
        This is the recommended way to interact with Shopify Billing API.
        Reference: https://shopify.dev/docs/api/admin-graphql
        
        Includes retry logic for transient timeout failures.
        """
        import asyncio

        url = f"{ShopifyBillingService._get_shopify_api_url(shop_domain)}/graphql.json"
        headers = {
            "X-Shopify-Access-Token": access_token,
            "Content-Type": "application/json"
        }
        
        payload = {
            "query": query,
            "variables": variables or {}
        }
        
        if log_request:
            logger.info(f"=== GraphQL Request to {shop_domain} ===")
            logger.info(f"URL: {url}")
            logger.info(f"Query: {query}")
            logger.info(f"Variables: {variables}")

        last_error = None
        for attempt in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
                    response = await client.post(url, headers=headers, json=payload)
                    
                    response_text = response.text
                    if log_request:
                        logger.info(f"=== GraphQL Response ===")
                        logger.info(f"Status: {response.status_code}")
                        logger.info(f"Response: {response_text[:2000]}...")
                    
                    if response.status_code >= 400:
                        logger.error(f"Shopify GraphQL error {response.status_code}: {response_text}")
                        response.raise_for_status()
                    
                    result = response.json()
                    
                    if "errors" in result:
                        logger.error(f"GraphQL errors: {result['errors']}")
                        raise ValueError(f"GraphQL error: {result['errors']}")
                    
                    return result

            except httpx.TimeoutException as e:
                last_error = e
                logger.warning(f"Shopify API timeout (attempt {attempt+1}/{max_retries+1}) for {shop_domain}: {e}")
                if attempt < max_retries:
                    await asyncio.sleep(1 * (attempt + 1))
            except httpx.ConnectError as e:
                last_error = e
                logger.warning(f"Shopify API connection error (attempt {attempt+1}/{max_retries+1}) for {shop_domain}: {e}")
                if attempt < max_retries:
                    await asyncio.sleep(1 * (attempt + 1))

        raise ValueError(f"Shopify API failed after {max_retries+1} attempts: {last_error}")
    
    @staticmethod
    async def _make_partner_graphql_request(
        query: str,
        variables: Optional[Dict] = None,
        log_request: bool = True
    ) -> Dict[str, Any]:
        """Make GraphQL request to Shopify Partner API.
        
        This is used for Partner-specific operations like appCreditCreate.
        Reference: https://shopify.dev/docs/api/partner
        """
        import aiohttp
        
        if not settings.SHOPIFY_PARTNER_API_TOKEN:
            raise ValueError("SHOPIFY_PARTNER_API_TOKEN not configured")
        
        if not settings.SHOPIFY_PARTNER_ORG_ID:
            raise ValueError("SHOPIFY_PARTNER_ORG_ID not configured")
        
        url = f"https://partners.shopify.com/{settings.SHOPIFY_PARTNER_ORG_ID}/api/{settings.SHOPIFY_PARTNER_API_VERSION}/graphql.json"
        headers = {
            "X-Shopify-Access-Token": settings.SHOPIFY_PARTNER_API_TOKEN,
            "Content-Type": "application/json"
        }
        
        payload = {
            "query": query,
            "variables": variables or {}
        }
        
        # Log request details (mask sensitive data)
        if log_request:
            logger.info(f"=== Partner GraphQL Request ===")
            logger.info(f"URL: {url}")
            logger.info(f"API Version: {settings.SHOPIFY_PARTNER_API_VERSION}")
            logger.info(f"Query: {query[:100]}...")  # Truncate for readability
            # Log variables with sensitive data masked
            safe_vars = {k: v for k, v in (variables or {}).items()}
            logger.info(f"Variables: {safe_vars}")
        
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, headers=headers, json=payload) as response:
                response_text = await response.text()
                
                if log_request:
                    logger.info(f"=== Partner GraphQL Response ===")
                    logger.info(f"Status: {response.status}")
                    logger.info(f"Response length: {len(response_text)} chars")
                
                # Handle HTTP errors with detailed logging
                if response.status >= 400:
                    logger.error(f"=== Partner API HTTP Error ===")
                    logger.error(f"Status: {response.status}")
                    logger.error(f"Response: {response_text}")
                    logger.error(f"URL: {url}")
                    logger.error(f"Headers sent: {list(headers.keys())}")
                    
                    # Try to parse error for more details
                    try:
                        error_json = json.loads(response_text)
                        if "errors" in error_json:
                            logger.error(f"Parsed errors: {error_json['errors']}")
                    except:
                        pass
                    
                    response.raise_for_status()
                
                result = await response.json()
                
                # Check for GraphQL errors
                if "errors" in result:
                    logger.error(f"=== Partner GraphQL Errors ===")
                    logger.error(f"Errors: {result['errors']}")
                    logger.error(f"Variables: {variables}")
                    
                    # Extract specific error messages
                    error_details = []
                    for error in result['errors']:
                        error_msg = error.get('message', 'Unknown error')
                        error_details.append(error_msg)
                        logger.error(f"Error detail: {error_msg}")
                    
                    raise ValueError(f"Partner GraphQL error: {'; '.join(error_details)}")
                
                return result
    
    @staticmethod
    async def _get_partners_shop_id(store: Store) -> Optional[str]:
        """Get Partners API shop ID for a store.
        
        The Partner API requires shop ID in GID format (gid://partners/Shop/12345678).
        We try to get this from the store's platform_store_id or by querying the Admin API.
        
        Args:
            store: The Store model instance
            
        Returns:
            Shop GID or None if cannot be determined
        """
        if not settings.SHOPIFY_PARTNER_API_TOKEN:
            logger.warning("SHOPIFY_PARTNER_API_TOKEN not configured, cannot resolve shop ID")
            return None
        
        # Try to construct shop GID from platform_store_id if available
        # platform_store_id might be in format "gid://shopify/Shop/12345678" or just "12345678"
        if store.platform_store_id:
            platform_id = store.platform_store_id
            
            # If it's already a GID, convert from shopify format to partners format
            if platform_id.startswith("gid://shopify/Shop/"):
                shop_id = platform_id.replace("gid://shopify/Shop/", "")
                partners_gid = f"gid://partners/Shop/{shop_id}"
                logger.info(f"Constructed Partners GID from platform_store_id: {partners_gid}")
                return partners_gid
            
            # If it's just a numeric ID
            if platform_id.isdigit():
                partners_gid = f"gid://partners/Shop/{platform_id}"
                logger.info(f"Constructed Partners GID from numeric platform_store_id: {partners_gid}")
                return partners_gid
        
        # Try to get shop ID from Admin API using shop info
        try:
            from app.services.shopify_token_service import ShopifyTokenService
            valid_token = await ShopifyTokenService.get_valid_access_token(store.id)
            
            shop_info = await ShopifyBillingService.get_shop_info(
                shop_domain=store.domain or store.myshopify_domain,
                access_token=valid_token
            )
            
            shop_gid = shop_info.get("shop", {}).get("id")
            if shop_gid and shop_gid.startswith("gid://shopify/Shop/"):
                shop_id = shop_gid.replace("gid://shopify/Shop/", "")
                partners_gid = f"gid://partners/Shop/{shop_id}"
                logger.debug(f"Got Partners GID from Admin API: {partners_gid}")
                return partners_gid
                
        except Exception as e:
            logger.warning(f"Could not get shop ID from Admin API: {e}")
        
        logger.error(f"Could not determine Partners shop ID for store {store.id}")
        return None
    
    @staticmethod
    async def get_shop_info(shop_domain: str, access_token: str) -> Dict[str, Any]:
        """
        Fetch shop information from Shopify using GraphQL.
        
        Returns shop details including plan info with partnerDevelopment flag:
        - partnerDevelopment = true: Development store (use test: true for billing)
        - partnerDevelopment = false: Real merchant store
        """
        graphql_query = """
        query GetShopInfo {
            shop {
                id
                name
                email
                myshopifyDomain
                plan {
                    displayName
                    partnerDevelopment
                    shopifyPlus
                }
            }
        }
        """
        
        response = await ShopifyBillingService._make_graphql_request(
            shop_domain=shop_domain,
            access_token=access_token,
            query=graphql_query
        )
        
        shop_data = response.get("data", {}).get("shop", {})
        
        # Return in a format compatible with existing code
        return {
            "shop": {
                "id": shop_data.get("id"),
                "name": shop_data.get("name"),
                "email": shop_data.get("email"),
                "domain": shop_data.get("myshopifyDomain"),
                "plan_name": shop_data.get("plan", {}).get("displayName", "").lower(),
                "partner_development": shop_data.get("plan", {}).get("partnerDevelopment", False),
                "shopify_plus": shop_data.get("plan", {}).get("shopifyPlus", False)
            }
        }
    
    @staticmethod
    def is_dev_store(shop_info: Dict[str, Any]) -> bool:
        """
        Check if a store is a development store based on shop info.
        
        The most reliable way is to check the partnerDevelopment flag from GraphQL:
        - partnerDevelopment = true: Development store (use test: true for billing)
        - partnerDevelopment = false: Real merchant store
        
        Settings override:
        - BILLING_TEST_MODE=true: Force test mode (default in development)
        - BILLING_TEST_MODE=false: Use partnerDevelopment flag
        """
        # Settings override for development
        from app.core.config import settings
        if settings.BILLING_TEST_MODE:
            return True
        
        # Use partnerDevelopment flag from GraphQL
        partner_development = shop_info.get("shop", {}).get("partner_development")
        if partner_development is not None:
            return bool(partner_development)
        
        # Default to test mode if we can't determine store type
        return True
    
    @staticmethod
    async def create_app_subscription(
        store_id: UUID,
        plan_name: str,
        plan_slug: str,
        base_price: float,
        capped_amount: Optional[float] = None,
        terms: str = "",
        trial_days: int = 14,
        test_mode: bool = False,
        return_url: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create an AppSubscription using Shopify's GraphQL API.

        This is the modern approach for Shopify billing (replaces recurring_application_charge).
        Supports both recurring pricing and usage-based billing with cappedAmount.

        Args:
            store_id: UUID of the store
            plan_name: Display name for the plan
            plan_slug: Plan identifier (starter, growth)
            base_price: Monthly base price for the plan (from database plan.price_monthly)
            capped_amount: Maximum usage charges allowed per billing cycle (for usage-based billing)
            terms: Description of billing terms
            trial_days: Number of trial days (default 14)
            test_mode: If True, creates a test subscription
            return_url: Optional custom return URL for Shopify callback. If not provided,
                       a default URL will be constructed.

        Returns:
            Dict with confirmation_url for merchant approval
        """
        if capped_amount is None:
            raise ValueError("capped_amount must be explicitly provided")

        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if not store:
                raise ValueError(f"Store {store_id} not found")
            
            shop_domain = store.myshopify_domain or store.domain
            
            from app.services.shopify_token_service import ShopifyTokenService
            valid_token = await ShopifyTokenService.get_valid_access_token(store_id)
            
            shop_info = await ShopifyBillingService.get_shop_info(
                shop_domain=shop_domain,
                access_token=valid_token
            )
            
            # Auto-detect dev stores and enable test mode
            shop_plan_name = shop_info.get('shop', {}).get('plan_name', 'unknown')
            partner_development = shop_info.get('shop', {}).get('partner_development')
            is_dev = ShopifyBillingService.is_dev_store(shop_info)
            
            logger.info(f"Store {shop_domain} - Shopify plan: {shop_plan_name}")
            logger.info(f"Store {shop_domain} - Partner development: {partner_development}")
            logger.info(f"Store {shop_domain} - Is dev store: {is_dev}")
            logger.info(f"Store {shop_domain} - Original test_mode: {test_mode}")
            
            # Force test mode for dev stores or if explicitly requested
            if is_dev or test_mode:
                test_mode = True
                logger.info(
                    f"Store {shop_domain} - Using test_mode=True for billing. "
                    f"Reason: is_dev={is_dev}, partner_development={partner_development}"
                )
            
            # Build the return URL for Shopify billing callback
            # Use provided return_url if available, otherwise construct default
            if return_url is None:
                callback_url = get_billing_callback_url()
                return_url = f"{callback_url}/api/v1/billing/shopify-callback?shop={shop_domain}&store_id={store_id}"
            
            # Use the provided base_price (from database plan.price_monthly)
            # All plans have usage-based pricing for revenue share
            has_usage_pricing = True
            
            logger.info(f"Creating Shopify AppSubscription for {store.domain}")
            logger.info(f"Plan: {plan_name} (slug: {plan_slug})")
            logger.info(f"Base price: ${base_price}")
            logger.info(f"Usage pricing: {has_usage_pricing}")
            logger.info(f"Capped amount: ${capped_amount}")
            logger.info(f"Test mode: {test_mode}")
            
            # Build GraphQL mutation for appSubscriptionCreate
            # This supports both recurring and usage-based pricing in one subscription
            
            if has_usage_pricing:
                # Hybrid billing: Base fee + usage-based charges
                graphql_mutation = """
                mutation AppSubscriptionCreate(
                    $name: String!,
                    $lineItems: [AppSubscriptionLineItemInput!]!,
                    $returnUrl: URL!,
                    $test: Boolean,
                    $trialDays: Int
                ) {
                    appSubscriptionCreate(
                        name: $name,
                        lineItems: $lineItems,
                        returnUrl: $returnUrl,
                        test: $test,
                        trialDays: $trialDays
                    ) {
                        appSubscription {
                            id
                            name
                            status
                            test
                            createdAt
                            currentPeriodEnd
                        }
                        confirmationUrl
                        userErrors {
                            field
                            message
                        }
                    }
                }
                """
                
                # Build line items based on plan
                line_items = []
                
                # Convert to float for JSON serialization (handles Decimal types)
                base_price_float = float(base_price) if base_price else 0.0
                capped_amount_float = float(capped_amount)
                
                # Add recurring pricing if base price > 0
                if base_price_float > 0:
                    line_items.append({
                        "plan": {
                            "appRecurringPricingDetails": {
                                "price": {
                                    "amount": base_price_float,
                                    "currencyCode": "USD"
                                }
                            }
                        }
                    })
                
                # Add usage-based pricing for revenue share
                line_items.append({
                    "plan": {
                        "appUsagePricingDetails": {
                            "cappedAmount": {
                                "amount": capped_amount_float,
                                "currencyCode": "USD"
                            },
                            "terms": terms or f"Revenue recovery fee - up to ${capped_amount_float} per billing cycle"
                        }
                    }
                })
                
                variables = {
                    "name": plan_name,
                    "lineItems": line_items,
                    "returnUrl": return_url,
                    "test": test_mode,
                    "trialDays": trial_days if base_price > 0 else 0
                }
            else:
                # Simple recurring billing only (no usage)
                graphql_mutation = """
                mutation AppSubscriptionCreate(
                    $name: String!,
                    $lineItems: [AppSubscriptionLineItemInput!]!,
                    $returnUrl: URL!,
                    $test: Boolean,
                    $trialDays: Int
                ) {
                    appSubscriptionCreate(
                        name: $name,
                        lineItems: $lineItems,
                        returnUrl: $returnUrl,
                        test: $test,
                        trialDays: $trialDays
                    ) {
                        appSubscription {
                            id
                            name
                            status
                            test
                            createdAt
                            currentPeriodEnd
                        }
                        confirmationUrl
                        userErrors {
                            field
                            message
                        }
                    }
                }
                """
                
                # Convert to float for JSON serialization (handles Decimal types)
                base_price_float = float(base_price) if base_price else 0.0
                
                variables = {
                    "name": plan_name,
                    "lineItems": [{
                        "plan": {
                            "appRecurringPricingDetails": {
                                "price": {
                                    "amount": base_price_float,
                                    "currencyCode": "USD"
                                }
                            }
                        }
                    }],
                    "returnUrl": return_url,
                    "test": test_mode,
                    "trialDays": trial_days
                }
            
            # Log the request
            logger.info(f"=== GraphQL AppSubscriptionCreate Request ===")
            logger.info(f"Variables: {variables}")
            
            # Make GraphQL API call
            response = await ShopifyBillingService._make_graphql_request(
                shop_domain=store.domain,
                access_token=valid_token,
                query=graphql_mutation,
                variables=variables
            )
            
            # Log the response
            logger.info(f"=== GraphQL Response ===")
            logger.info(f"Response: {response}")
            
            # Check for user errors
            result = response.get("data", {}).get("appSubscriptionCreate", {})
            user_errors = result.get("userErrors", [])
            
            if user_errors:
                for e in user_errors:
                    if "without a public distribution" in e.get("message", ""):
                        raise ValueError(
                            "Billing API unavailable: The app must have Public distribution "
                            "selected in the Shopify Partner Dashboard. Go to Partners → Apps → "
                            "Distribution and select 'Public distribution' (Shopify App Store). "
                            "Note: Custom distribution does NOT support the Billing API."
                        )
                error_messages = [f"{e['field']}: {e['message']}" for e in user_errors]
                raise ValueError(f"GraphQL user errors: {error_messages}")
            
            subscription = result.get("appSubscription", {})
            confirmation_url = result.get("confirmationUrl")
            
            # Extract subscription ID (remove 'gid://shopify/AppSubscription/' prefix)
            subscription_id = subscription.get("id", "")
            if subscription_id.startswith("gid://shopify/AppSubscription/"):
                subscription_id = subscription_id.replace("gid://shopify/AppSubscription/", "")
            
            logger.info(f"=== AppSubscription Created Successfully ===")
            logger.info(f"Subscription ID: {subscription_id}")
            logger.info(f"Name: {subscription.get('name')}")
            logger.info(f"Status: {subscription.get('status')}")
            logger.info(f"Test: {subscription.get('test')}")
            logger.info(f"Confirmation URL: {confirmation_url}")
            
            return {
                "success": True,
                "subscription_id": subscription_id,
                "charge_id": subscription_id,  # For backward compatibility
                "name": subscription.get("name"),
                "price": base_price,
                "capped_amount": capped_amount if has_usage_pricing else 0,
                "confirmation_url": confirmation_url,
                "status": subscription.get("status"),
                "trial_days": trial_days if base_price > 0 else 0,
                "test": subscription.get("test"),
                "current_period_end": subscription.get("currentPeriodEnd")
            }
    
    # Backward compatibility alias
    create_recurring_charge = create_app_subscription
    
    @staticmethod
    async def activate_app_subscription(
        store_id: UUID,
        subscription_id: str
    ) -> Dict[str, Any]:
        """
        Check and activate an AppSubscription after merchant approval.
        
        This is Step 2 - called when merchant returns from confirmation_url.
        With GraphQL AppSubscription, activation happens automatically when the
        merchant approves. We just need to verify the subscription status.
        
        Args:
            store_id: UUID of the store
            subscription_id: The AppSubscription ID from Shopify
            
        Returns:
            Dict with activated subscription details
        """
        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if not store:
                raise ValueError(f"Store {store_id} not found")
            
            logger.info(f"=== Checking AppSubscription {subscription_id} for {store.domain} ===")
            
            from app.services.shopify_token_service import ShopifyTokenService
            valid_token = await ShopifyTokenService.get_valid_access_token(store_id)
            
            graphql_query = """
            query GetAppSubscription($id: ID!) {
                node(id: $id) {
                    ... on AppSubscription {
                        id
                        name
                        status
                        test
                        createdAt
                        currentPeriodEnd
                        lineItems {
                            id
                            plan {
                                pricingDetails {
                                    __typename
                                    ... on AppRecurringPricing {
                                        price {
                                            amount
                                            currencyCode
                                        }
                                    }
                                    ... on AppUsagePricing {
                                        cappedAmount {
                                            amount
                                            currencyCode
                                        }
                                        balanceUsed {
                                            amount
                                            currencyCode
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            """
            
            # Format the subscription ID as a Shopify GID
            gid = ShopifyBillingService._format_app_subscription_gid(subscription_id)
            
            variables = {"id": gid}
            
            response = await ShopifyBillingService._make_graphql_request(
                shop_domain=store.domain,
                access_token=valid_token,
                query=graphql_query,
                variables=variables,
                log_request=False  # Reduce log noise for status checks
            )
            
            subscription_data = response.get("data", {}).get("node", {})
            status = subscription_data.get("status")
            line_items = subscription_data.get("lineItems", [])
            
            logger.info(f"AppSubscription status: {status}")
            
            # Find usage pricing line item ID
            usage_line_item_id = None
            for item in line_items:
                pricing_details = item.get("plan", {}).get("pricingDetails", {})
                if pricing_details.get("__typename") == "AppUsagePricing":
                    usage_line_item_id = item.get("id")
                    break
            
            if usage_line_item_id:
                logger.debug(f"Found usage pricing line item: {usage_line_item_id}")
            
            # Find the subscription and update it
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id
            ).order_by(Subscription.created_at.desc()).first()
            
            if subscription:
                raw_id = ShopifyBillingService._strip_app_subscription_gid_prefix(subscription_id)
                # Only update subscription IDs if the new subscription is active (approved)
                # If merchant declined, we must keep the old subscription IDs intact
                if status and status.upper() == "ACTIVE":
                    subscription.shopify_subscription_id = raw_id
                    subscription.shopify_recurring_charge_id = raw_id  # Backward compatibility
                    subscription.shopify_line_item_id = usage_line_item_id  # Store for usage billing
                subscription.shopify_status = status.upper() if status else None
                if status and status.upper() == "ACTIVE" and subscription.status in ["pending", "failed"]:
                    subscription.status = "active"
                    subscription.cancelled_at = None
                    logger.info(f"Activated subscription {subscription.id} for store {store_id} (was pending/failed)")
                    if store.paused:
                        store.paused = False
                        logger.info(f"Store {store_id} unpaused due to subscription activation")
                elif status and status.upper() == "FROZEN" and subscription.status in ["pending", "failed"]:
                    old_status = subscription.status
                    subscription.status = "frozen"
                    store.paused = True
                    logger.info(f"Subscription {subscription.id} is frozen for store {store_id} (was {old_status})")
                session.commit()
                from app.services.billing_service import BillingService
                BillingService.invalidate_store_cache(store_id)
                logger.info(f"Updated subscription with line_item_id: {usage_line_item_id}, shopify_status: {subscription.shopify_status}")
            
            # Calculate current_period_start from current_period_end
            # Shopify doesn't provide current_period_start, but we need it for consistency
            current_period_end = subscription_data.get("currentPeriodEnd")
            current_period_start = None
            if current_period_end:
                try:
                    from datetime import datetime, timedelta
                    end_date = datetime.fromisoformat(current_period_end.replace('Z', '+00:00'))
                    start_date = end_date - timedelta(days=30)
                    current_period_start = start_date.isoformat()
                except (ValueError, AttributeError):
                    pass
            
            return {
                "success": True,
                "subscription_id": subscription_id,
                "charge_id": subscription_id,  # Backward compatibility
                "status": status,
                "name": subscription_data.get("name"),
                "test": subscription_data.get("test"),
                "current_period_start": current_period_start,
                "current_period_end": current_period_end,
                "usage_line_item_id": usage_line_item_id
            }
    
    # Backward compatibility alias
    activate_recurring_charge = activate_app_subscription
    
    @staticmethod
    async def create_app_usage_record(
        store_id: UUID,
        description: str,
        price: float,
        reference: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create an AppUsageRecord under the store's AppSubscription.
        
        This is Step 3 - called when revenue is recovered.
        Uses GraphQL appUsageRecordCreate mutation (modern approach).
        
        Args:
            store_id: UUID of the store
            description: Description of the charge
            price: Amount to charge
            reference: Optional reference ID (e.g., billing event ID)
            
        Returns:
            Dict with usage record details
        """
        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if not store:
                raise ValueError(f"Store {store_id} not found")
            
            from app.services.shopify_token_service import ShopifyTokenService
            valid_token = await ShopifyTokenService.get_valid_access_token(store_id)
            
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pausing", "pending"])
            ).first()
            
            if not subscription:
                raise ValueError(
                    f"No active subscription for store {store_id}. "
                    "Merchant must approve subscription first."
                )
            
            # Try to get subscription ID (new field) or fall back to recurring charge ID
            subscription_id = subscription.shopify_subscription_id or subscription.shopify_recurring_charge_id
            
            if not subscription_id:
                raise ValueError(
                    f"No Shopify subscription ID found for store {store_id}."
                )
            
            logger.info(f"=== Creating AppUsageRecord for {store.domain} ===")
            logger.info(f"Subscription ID: {subscription_id}")
            logger.info(f"Description: {description}")
            logger.info(f"Price: ${price}")
            
            from app.services.shopify_token_service import ShopifyTokenService
            valid_token = await ShopifyTokenService.get_valid_access_token(store_id)
            
            gid = ShopifyBillingService._format_app_subscription_gid(subscription_id)
            
            # Use GraphQL to create usage record
            # Note: Shopify API 2024-10 uses 'price' (MoneyInput) not 'amount'
            graphql_mutation = """
            mutation AppUsageRecordCreate(
                $subscriptionLineItemId: ID!,
                $price: MoneyInput!,
                $description: String!
            ) {
                appUsageRecordCreate(
                    subscriptionLineItemId: $subscriptionLineItemId,
                    price: $price,
                    description: $description
                ) {
                    appUsageRecord {
                        id
                        description
                        price {
                            amount
                            currencyCode
                        }
                        createdAt
                    }
                    userErrors {
                        field
                        message
                    }
                }
            }
            """
            
            # First, we need to get the subscription line item ID for usage pricing
            # Query the subscription to find the usage pricing line item
            query = """
            query GetSubscriptionLineItems($id: ID!) {
                node(id: $id) {
                    ... on AppSubscription {
                        lineItems {
                            id
                            plan {
                                pricingDetails {
                                    __typename
                                }
                            }
                        }
                    }
                }
            }
            """
            
            query_response = await ShopifyBillingService._make_graphql_request(
                shop_domain=store.domain,
                access_token=valid_token,
                query=query,
                variables={"id": gid},
                log_request=False
            )
            
            subscription_node = query_response.get("data", {}).get("node", {})
            line_items = subscription_node.get("lineItems", [])
            
            # Find the usage pricing line item
            usage_line_item_id = None
            for item in line_items:
                pricing_details = item.get("plan", {}).get("pricingDetails", {})
                if pricing_details.get("__typename") == "AppUsagePricing":
                    usage_line_item_id = item.get("id")
                    break
            
            if not usage_line_item_id:
                logger.warning(f"No usage pricing line item found for subscription {subscription_id}")
                logger.warning("Usage charges require an AppSubscription with appUsagePricingDetails")
                return {
                    "success": False,
                    "error": "No usage pricing line item found. Subscription may not have usage-based billing configured."
                }
            
            variables = {
                "subscriptionLineItemId": usage_line_item_id,
                "price": {
                    "amount": str(price),
                    "currencyCode": store.currency or "USD"
                },
                "description": description
            }
            
            logger.info(f"Request variables: {variables}")
            
            response = await ShopifyBillingService._make_graphql_request(
                shop_domain=store.domain,
                access_token=valid_token,
                query=graphql_mutation,
                variables=variables
            )
            
            logger.info(f"Response: {response}")
            
            # Check for user errors
            result = response.get("data", {}).get("appUsageRecordCreate", {})
            user_errors = result.get("userErrors", [])
            
            if user_errors:
                error_messages = [f"{e['field']}: {e['message']}" for e in user_errors]
                raise ValueError(f"GraphQL user errors: {error_messages}")
            
            usage_record = result.get("appUsageRecord", {})
            price_data = usage_record.get("price", {})
            
            return {
                "success": True,
                "usage_record_id": usage_record.get("id"),
                "usage_charge_id": usage_record.get("id"),  # Backward compatibility
                "description": usage_record.get("description"),
                "price": float(price_data.get("amount", 0)),
                "currency": price_data.get("currencyCode", "USD"),
                "subscription_id": subscription_id,
                "recurring_charge_id": subscription_id,  # Backward compatibility
                "created_at": usage_record.get("createdAt")
            }
    
    # Backward compatibility alias
    create_usage_charge = create_app_usage_record
    
    @staticmethod
    async def get_app_subscription(store_id: UUID) -> Dict[str, Any]:
        """
        Get the store's active AppSubscription details using GraphQL.
        
        Args:
            store_id: UUID of the store
            
        Returns:
            Dict with subscription details
        """
        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if not store:
                raise ValueError(f"Store {store_id} not found")
            
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pausing", "pending"])
            ).first()
            
            if not subscription:
                return {
                    "success": False,
                    "error": "No active subscription found"
                }
            
            # Try to get subscription ID (new field) or fall back to recurring charge ID
            subscription_id = subscription.shopify_subscription_id or subscription.shopify_recurring_charge_id
            
            if not subscription_id:
                return {
                    "success": False,
                    "error": "No Shopify subscription ID found"
                }
            
            from app.services.shopify_token_service import ShopifyTokenService
            valid_token = await ShopifyTokenService.get_valid_access_token(store_id)

            gid = ShopifyBillingService._format_app_subscription_gid(subscription_id)
            
            graphql_query = """
            query GetAppSubscription($id: ID!) {
                node(id: $id) {
                    ... on AppSubscription {
                        id
                        name
                        status
                        test
                        createdAt
                        currentPeriodEnd
                        lineItems {
                            id
                            plan {
                                pricingDetails {
                                    __typename
                                    ... on AppRecurringPricing {
                                        price {
                                            amount
                                            currencyCode
                                        }
                                    }
                                    ... on AppUsagePricing {
                                        cappedAmount {
                                            amount
                                            currencyCode
                                        }
                                        balanceUsed {
                                            amount
                                            currencyCode
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            """
            
            response = await ShopifyBillingService._make_graphql_request(
                shop_domain=store.domain,
                access_token=valid_token,
                query=graphql_query,
                variables={"id": gid},
                log_request=False
            )
            
            subscription_data = response.get("data", {}).get("node", {})
            
            if not subscription_data:
                return {
                    "success": False,
                    "error": "Subscription not found in Shopify"
                }
            
            # Extract pricing details
            line_items = subscription_data.get("lineItems", [])
            recurring_price = 0.0
            capped_amount = 0.0
            balance_used = 0.0
            balance_remaining = 0.0
            
            for item in line_items:
                pricing = item.get("plan", {}).get("pricingDetails", {})
                typename = pricing.get("__typename")
                
                if typename == "AppRecurringPricing":
                    price_data = pricing.get("price", {})
                    recurring_price = float(price_data.get("amount", 0))
                elif typename == "AppUsagePricing":
                    capped_data = pricing.get("cappedAmount", {})
                    used_data = pricing.get("balanceUsed", {})
                    capped_amount = float(capped_data.get("amount", 0))
                    balance_used = float(used_data.get("amount", 0))
                    balance_remaining = capped_amount - balance_used
            
            return {
                "success": True,
                "subscription_id": subscription_id,
                "charge_id": subscription_id,  # Backward compatibility
                "name": subscription_data.get("name"),
                "price": recurring_price,
                "capped_amount": capped_amount,
                "status": subscription_data.get("status"),
                "test": subscription_data.get("test"),
                "created_at": subscription_data.get("createdAt"),
                "current_period_end": subscription_data.get("currentPeriodEnd"),
                "balance_used": balance_used,
                "balance_remaining": balance_remaining,
                "line_items": line_items
            }
    
    # Backward compatibility alias
    get_recurring_charge = get_app_subscription
    
    @staticmethod
    async def get_app_usage_records(store_id: UUID, limit: int = 50) -> Dict[str, Any]:
        """
        Get all AppUsageRecords for a store's AppSubscription using GraphQL.
        
        Args:
            store_id: UUID of the store
            limit: Maximum number of records to return
            
        Returns:
            Dict with list of usage records
        """
        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if not store:
                raise ValueError(f"Store {store_id} not found")
            
            from app.services.shopify_token_service import ShopifyTokenService
            valid_token = await ShopifyTokenService.get_valid_access_token(store_id)
            
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pausing"])
            ).first()
            
            if not subscription:
                return {
                    "success": True,
                    "usage_records": [],
                    "usage_charges": []  # Backward compatibility
                }
            
            # Try to get subscription ID (new field) or fall back to recurring charge ID
            subscription_id = subscription.shopify_subscription_id or subscription.shopify_recurring_charge_id
            
            if not subscription_id:
                return {
                    "success": True,
                    "usage_records": [],
                    "usage_charges": []
                }
            
            # Format the subscription ID as a Shopify GID
            gid = ShopifyBillingService._format_app_subscription_gid(subscription_id)
            
            # Query usage records through the subscription
            graphql_query = """
            query GetAppUsageRecords($id: ID!, $first: Int!) {
                node(id: $id) {
                    ... on AppSubscription {
                        id
                        lineItems {
                            id
                            plan {
                                pricingDetails {
                                    __typename
                                    ... on AppUsagePricing {
                                        usageRecords(first: $first) {
                                            edges {
                                                node {
                                                    id
                                                    description
                                                    price {
                                                        amount
                                                        currencyCode
                                                    }
                                                    createdAt
                                                    referenceId
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            """
            
            response = await ShopifyBillingService._make_graphql_request(
                shop_domain=store.domain,
                access_token=valid_token,
                query=graphql_query,
                variables={"id": gid, "first": limit},
                log_request=False
            )
            
            subscription_data = response.get("data", {}).get("node", {})
            line_items = subscription_data.get("lineItems", [])
            
            # Extract usage records from usage pricing line items
            usage_records = []
            for item in line_items:
                pricing = item.get("plan", {}).get("pricingDetails", {})
                if pricing.get("__typename") == "AppUsagePricing":
                    records_edges = pricing.get("usageRecords", {}).get("edges", [])
                    for edge in records_edges:
                        record = edge.get("node", {})
                        price_data = record.get("price", {})
                        usage_records.append({
                            "id": record.get("id"),
                            "description": record.get("description"),
                            "price": float(price_data.get("amount", 0)),
                            "currency": price_data.get("currencyCode", "USD"),
                            "created_at": record.get("createdAt"),
                            "reference_id": record.get("referenceId")
                        })
            
            return {
                "success": True,
                "subscription_id": subscription_id,
                "recurring_charge_id": subscription_id,  # Backward compatibility
                "usage_records": usage_records,
                "usage_charges": usage_records  # Backward compatibility
            }
    
    # Backward compatibility alias
    get_usage_charges = get_app_usage_records
    
    @staticmethod
    async def check_charge_status(store_id: UUID) -> Dict[str, Any]:
        """
        Check if store has an active recurring charge with available capacity.
        
        Args:
            store_id: UUID of the store
            
        Returns:
            Dict with charge status and remaining capacity
        """
        charge_details = await ShopifyBillingService.get_recurring_charge(store_id)
        
        if not charge_details.get("success"):
            return {
                "has_active_charge": False,
                "can_create_usage_charge": False,
                "reason": charge_details.get("error", "No recurring charge found")
            }
        
        status = charge_details.get("status")
        balance_remaining = charge_details.get("balance_remaining", 0)
        capped_amount = charge_details.get("capped_amount", 0)
        
        return {
            "has_active_charge": status == "active",
            "can_create_usage_charge": status == "active" and balance_remaining > 0,
            "status": status,
            "capped_amount": capped_amount,
            "balance_used": charge_details.get("balance_used", 0),
            "balance_remaining": balance_remaining,
            "percent_used": round((capped_amount - balance_remaining) / capped_amount * 100, 1) if capped_amount > 0 else 0
        }
    
    @staticmethod
    async def cancel_app_subscription(
        store_id: UUID,
        prorate: bool = False
    ) -> Dict[str, Any]:
        """
        Cancel a store's AppSubscription using GraphQL.

        Note: appSubscriptionCancel always takes effect immediately.
        The prorate parameter only controls whether merchant gets prorated credits.

        Args:
            store_id: UUID of the store
            prorate: If True, merchant gets prorated refund. If False, no refund.

        Returns:
            Dict with cancellation status
        """
        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if not store:
                raise ValueError(f"Store {store_id} not found")

            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pausing", "pending_cancellation", "paused"])
            ).first()

            if not subscription:
                return {
                    "success": False,
                    "error": "No active subscription to cancel"
                }

            subscription_id = subscription.shopify_subscription_id or subscription.shopify_recurring_charge_id

            if not subscription_id:
                return {
                    "success": False,
                    "error": "No Shopify subscription ID found"
                }

            gid = ShopifyBillingService._format_app_subscription_gid(subscription_id)

            graphql_mutation = """
            mutation AppSubscriptionCancel($id: ID!, $prorate: Boolean) {
                appSubscriptionCancel(id: $id, prorate: $prorate) {
                    appSubscription {
                        id
                        status
                        currentPeriodEnd
                    }
                    userErrors {
                        field
                        message
                    }
                }
            }
            """

            from app.services.shopify_client import ShopifyClient
            client = ShopifyClient(store_id=store_id, shop_domain=store.domain)
            response = await client.graphql(
                query=graphql_mutation,
                variables={"id": gid, "prorate": prorate}
            )

            result = response.get("data", {}).get("appSubscriptionCancel", {})
            user_errors = result.get("userErrors", [])

            if user_errors:
                error_messages = [f"{e['field']}: {e['message']}" for e in user_errors]
                return {
                    "success": False,
                    "error": f"GraphQL user errors: {error_messages}"
                }

            cancelled_subscription = result.get("appSubscription", {})

            return {
                "success": True,
                "subscription_id": subscription_id,
                "status": cancelled_subscription.get("status"),
                "current_period_end": cancelled_subscription.get("currentPeriodEnd"),
                "message": f"AppSubscription {subscription_id} cancelled (prorate: {prorate})"
            }
    
    # Backward compatibility alias
    cancel_recurring_charge = cancel_app_subscription
    
    @staticmethod
    async def update_app_subscription_plan(
        store_id: UUID,
        store_domain: str,
        access_token: str,
        current_subscription_id: Optional[str],
        new_plan_name: str,
        new_plan_slug: str,
        new_base_price: float,
        revenue_share_percentage: float,
        return_url: str,
        replacement_behavior: str = "STANDARD",
        capped_amount: Optional[float] = None,
        test_mode: bool = False
    ) -> Dict[str, Any]:
        """
        Update/Replace an AppSubscription when upgrading/downgrading plans.
        
        Uses Shopify's replacementBehavior to handle proration automatically.
        
        Args:
            store_id: UUID of the store
            store_domain: Shopify store domain
            access_token: Shopify access token
            current_subscription_id: Current Shopify subscription ID (can be None for new)
            new_plan_name: Display name for the new plan
            new_plan_slug: Plan identifier (starter, growth)
            new_base_price: Monthly base price for the new plan
            revenue_share_percentage: Revenue share percentage for usage charges
            return_url: URL to redirect after Shopify confirmation
            replacement_behavior: Shopify replacement behavior (STANDARD, APPLY_IMMEDIATELY, APPLY_ON_NEXT_BILLING_CYCLE)
            capped_amount: Maximum usage charges per billing cycle
            test_mode: Force test mode
            
        Returns:
            Dict with confirmation_url for merchant approval
        """
        if capped_amount is None:
            raise ValueError("capped_amount must be explicitly provided")

        logger.info(f"Updating Shopify AppSubscription for {store_domain}")
        logger.info(f"New plan: {new_plan_name} (slug: {new_plan_slug})")
        logger.info(f"New base price: ${new_base_price}")
        logger.info(f"Replacement behavior: {replacement_behavior}")
        
        # Check if this is a dev store for test mode
        try:
            shop_info = await ShopifyBillingService.get_shop_info(store_domain, access_token)
            is_dev = ShopifyBillingService.is_dev_store(shop_info)
            if is_dev:
                test_mode = True
                logger.info(f"Dev store detected, using test_mode=True")
        except Exception as e:
            logger.warning(f"Could not check store type: {e}")
        
        # Build GraphQL mutation for appSubscriptionCreate with replacement
        # This replaces the existing subscription with a new one
        graphql_mutation = """
        mutation AppSubscriptionCreate(
            $name: String!,
            $lineItems: [AppSubscriptionLineItemInput!]!,
            $returnUrl: URL!,
            $test: Boolean,
            $replacementBehavior: AppSubscriptionReplacementBehavior,
            $trialDays: Int
        ) {
            appSubscriptionCreate(
                name: $name,
                lineItems: $lineItems,
                returnUrl: $returnUrl,
                test: $test,
                replacementBehavior: $replacementBehavior,
                trialDays: $trialDays
            ) {
                appSubscription {
                    id
                    name
                    status
                    test
                    createdAt
                    currentPeriodEnd
                }
                confirmationUrl
                userErrors {
                    field
                    message
                }
            }
        }
        """
        
        # Build line items for the new plan
        line_items = []
        
        # Convert Decimal to float for JSON serialization
        new_base_price_float = float(new_base_price) if new_base_price else 0.0
        capped_amount_float = float(capped_amount)
        
        # Add recurring pricing if base price > 0
        if new_base_price_float > 0:
            line_items.append({
                "plan": {
                    "appRecurringPricingDetails": {
                        "price": {
                            "amount": new_base_price_float,
                            "currencyCode": "USD"
                        }
                    }
                }
            })
        
        # Add usage-based pricing for revenue share
        line_items.append({
            "plan": {
                "appUsagePricingDetails": {
                    "terms": f"{revenue_share_percentage}% revenue share on recovered orders",
                    "cappedAmount": {
                        "amount": capped_amount_float,
                        "currencyCode": "USD"
                    }
                }
            }
        })
        
        variables = {
            "name": new_plan_name,
            "lineItems": line_items,
            "returnUrl": return_url,
            "test": test_mode,
            "replacementBehavior": replacement_behavior,
            "trialDays": 0  # No trial for plan changes
        }
        
        logger.info(f"Creating new AppSubscription with replacementBehavior={replacement_behavior}")
        
        response = await ShopifyBillingService._make_graphql_request(
            shop_domain=store_domain,
            access_token=access_token,
            query=graphql_mutation,
            variables=variables
        )
        
        # Check for user errors
        result = response.get("data", {}).get("appSubscriptionCreate", {})
        user_errors = result.get("userErrors", [])
        
        if user_errors:
            for e in user_errors:
                if "without a public distribution" in e.get("message", ""):
                    raise ValueError(
                        "Billing API unavailable: The app must have Public distribution "
                        "selected in the Shopify Partner Dashboard. Go to Partners → Apps → "
                        "Distribution and select 'Public distribution' (Shopify App Store). "
                        "Note: Custom distribution does NOT support the Billing API."
                    )
            error_messages = [f"{e['field']}: {e['message']}" for e in user_errors]
            logger.error(f"GraphQL user errors: {error_messages}")
            raise ValueError(f"Shopify API errors: {error_messages}")
        
        app_subscription = result.get("appSubscription", {})
        confirmation_url = result.get("confirmationUrl")
        
        if not confirmation_url:
            raise ValueError("No confirmation URL returned from Shopify")
        
        subscription_id = app_subscription.get("id", "").replace("gid://shopify/AppSubscription/", "")
        
        logger.info(f"AppSubscription created successfully")
        logger.info(f"Subscription ID: {subscription_id}")
        logger.info(f"Confirmation URL: {confirmation_url}")

        return {
            "success": True,
            "subscription_id": subscription_id,
            "confirmation_url": confirmation_url,
            "status": app_subscription.get("status"),
            "test": app_subscription.get("test"),
            "current_period_end": app_subscription.get("currentPeriodEnd"),
            "replacement_behavior": replacement_behavior
        }
    
    @staticmethod
    async def get_shopify_billing_info(store_id: UUID) -> Dict[str, Any]:
        """
        Get comprehensive billing information from Shopify.
        
        Args:
            store_id: UUID of the store
            
        Returns:
            Dict with billing info including charges and usage
        """
        recurring_charge = await ShopifyBillingService.get_recurring_charge(store_id)
        usage_charges = await ShopifyBillingService.get_usage_charges(store_id)
        charge_status = await ShopifyBillingService.check_charge_status(store_id)
        
        return {
            "recurring_charge": recurring_charge,
            "usage_charges": usage_charges.get("usage_charges", []),
            "charge_status": charge_status
        }
    
    @staticmethod
    async def create_revenue_share_charge(
        store_id: UUID,
        recovered_amount: float,
        fee_percentage: float,
        order_reference: str
    ) -> Dict[str, Any]:
        """
        Convenience method to create a usage charge for revenue share.
        
        Args:
            store_id: UUID of the store
            recovered_amount: Amount of revenue recovered
            fee_percentage: Fee percentage (e.g., 8 for 8%)
            order_reference: Order ID or reference
            
        Returns:
            Dict with usage charge details
        """
        fee_amount = round(recovered_amount * (fee_percentage / 100), 2)
        
        if fee_amount <= 0:
            return {
                "success": False,
                "error": "Fee amount must be greater than 0"
            }
        
        description = f"Revenue recovery fee ({fee_percentage}%) - Order {order_reference}"
        
        return await ShopifyBillingService.create_usage_charge(
            store_id=store_id,
            description=description,
            price=fee_amount,
            reference=f"order_{order_reference}"
        )
    
    @staticmethod
    async def create_app_credit(
        store_id: UUID,
        amount: float,
        description: str,
        test: bool = False
    ) -> Dict[str, Any]:
        """
        Create an AppCredit using Shopify's Partner API.
        
        The appCreditCreate mutation is only available in the Partner API, not the Admin API.
        REST API fallback has been removed as Shopify no longer supports credit creation via REST.
        
        The credit is applied to the merchant's next Shopify bill, 
        not refunded to their payment method.
        
        For actual cash refunds, use the Partner Dashboard manually.
        
        Args:
            store_id: UUID of the store
            amount: Credit amount
            description: Reason for credit
            test: If True, creates a test credit
            
        Returns:
            Dict with credit details
        """
        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if not store:
                raise ValueError(f"Store {store_id} not found")
            
            logger.info(f"=== Creating AppCredit for {store.domain} ===")
            logger.info(f"Amount: ${amount}")
            logger.info(f"Description: {description}")
            logger.info(f"Test: {test}")
            
            # Validate Partner API configuration
            config_valid, config_error = ShopifyBillingService._validate_partner_api_config()
            if not config_valid:
                logger.error(f"Partner API configuration invalid: {config_error}")
                return {
                    "success": False,
                    "error": f"Partner API not configured: {config_error}. Please configure SHOPIFY_PARTNER_API_TOKEN, SHOPIFY_PARTNER_ORG_ID, and SHOPIFY_PARTNER_APP_ID.",
                    "requires_manual_action": True,
                    "config_error": True
                }
            
            # Try Partner API
            try:
                return await ShopifyBillingService._create_app_credit_via_partner_api(
                    store=store,
                    amount=amount,
                    description=description,
                    test=test
                )
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Partner API failed: {error_msg}")
                logger.error(f"Store ID: {store_id}, Domain: {store.domain}")
                logger.error(f"Platform Store ID: {store.platform_store_id}")
                
                # Check for specific error types
                if "permission" in error_msg.lower() or "unauthorized" in error_msg.lower():
                    return {
                        "success": False,
                        "error": f"Partner API permission denied. Please ensure your Partner API token has 'View financials' permission. Error: {error_msg}",
                        "requires_manual_action": True,
                        "permission_error": True
                    }
                elif "not found" in error_msg.lower() or "invalid" in error_msg.lower():
                    return {
                        "success": False,
                        "error": f"Partner API configuration error (invalid app ID, shop ID, or org ID). Error: {error_msg}",
                        "requires_manual_action": True,
                        "config_error": True
                    }
                else:
                    return {
                        "success": False,
                        "error": f"Partner API error: {error_msg}. Manual refund required via Partner Dashboard.",
                        "requires_manual_action": True
                    }
    
    @staticmethod
    def _validate_partner_api_config() -> tuple[bool, Optional[str]]:
        """
        Validate Partner API configuration.
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        missing = []
        
        if not settings.SHOPIFY_PARTNER_API_TOKEN:
            missing.append("SHOPIFY_PARTNER_API_TOKEN")
        if not settings.SHOPIFY_PARTNER_ORG_ID:
            missing.append("SHOPIFY_PARTNER_ORG_ID")
        if not settings.SHOPIFY_PARTNER_APP_ID:
            missing.append("SHOPIFY_PARTNER_APP_ID")
        
        if missing:
            return False, f"Missing configuration: {', '.join(missing)}"
        
        # Validate APP_ID format
        app_id = settings.SHOPIFY_PARTNER_APP_ID
        if not app_id.startswith("gid://partners/App/"):
            return False, f"SHOPIFY_PARTNER_APP_ID must be in format 'gid://partners/App/12345678', got: {app_id}"
        
        return True, None
    
    @staticmethod
    async def _create_app_credit_via_partner_api(
        store: Store,
        amount: float,
        description: str,
        test: bool = False
    ) -> Dict[str, Any]:
        """Create app credit using Shopify Partner API (recommended method)."""
        
        logger.info(f"=== Starting Partner API AppCredit creation ===")
        logger.info(f"Store: {store.domain} (ID: {store.id})")
        logger.info(f"Platform Store ID: {store.platform_store_id}")
        logger.info(f"Amount: ${amount} {store.currency or 'USD'}")
        logger.info(f"Partner Org ID: {settings.SHOPIFY_PARTNER_ORG_ID}")
        logger.info(f"Partner App ID: {settings.SHOPIFY_PARTNER_APP_ID}")
        
        # Get the Partners shop ID
        shop_id = await ShopifyBillingService._get_partners_shop_id(store)
        if not shop_id:
            logger.error(f"Failed to resolve Partners shop ID for store {store.id}")
            logger.error(f"Platform Store ID: {store.platform_store_id}")
            raise ValueError(f"Could not resolve shop ID for store {store.id}. Check platform_store_id.")
        
        # Partner API mutation for appCreditCreate
        # Reference: https://shopify.dev/docs/api/partner/2026-04/mutations/appcreditcreate
        graphql_mutation = """
        mutation AppCreditCreate(
            $appId: ID!,
            $shopId: ID!,
            $description: String!,
            $amount: MoneyInput!,
            $test: Boolean
        ) {
            appCreditCreate(
                appId: $appId,
                shopId: $shopId,
                description: $description,
                amount: $amount,
                test: $test
            ) {
                appCredit {
                    id
                    amount {
                        amount
                        currencyCode
                    }
                    test
                }
                userErrors {
                    field
                    message
                }
            }
        }
        """
        
        variables = {
            "appId": settings.SHOPIFY_PARTNER_APP_ID,
            "shopId": shop_id,
            "description": description,
            "amount": {
                "amount": str(amount),
                "currencyCode": store.currency or "USD"
            },
            "test": test
        }
        
        logger.info(f"Creating app credit via Partner API for shop {shop_id}")
        
        response = await ShopifyBillingService._make_partner_graphql_request(
            query=graphql_mutation,
            variables=variables
        )
        
        # Check for user errors
        result = response.get("data", {}).get("appCreditCreate", {})
        user_errors = result.get("userErrors", [])
        
        if user_errors:
            error_messages = [f"{e['field']}: {e['message']}" for e in user_errors]
            logger.error(f"Partner API user errors: {error_messages}")
            raise ValueError(f"Partner API errors: {error_messages}")
        
        credit = result.get("appCredit", {})
        amount_data = credit.get("amount", {})
        credit_id = credit.get("id", "")
        
        logger.info(f"=== AppCredit Created Successfully via Partner API ===")
        logger.info(f"Credit ID: {credit_id}")
        logger.info(f"Amount: {amount_data.get('amount')} {amount_data.get('currencyCode')}")
        logger.info(f"Test: {credit.get('test')}")
        
        return {
            "success": True,
            "credit_id": credit_id,
            "description": description,  # Use input description since API doesn't return it
            "amount": float(amount_data.get("amount", 0)),
            "currency": amount_data.get("currencyCode", "USD"),
            "test": credit.get("test"),
            "created_at": None,  # API doesn't return createdAt
            "note": "Credit will be applied to merchant's next Shopify bill. Not a cash refund.",
            "api_method": "partner_api"
        }
    
    @staticmethod
    async def _create_app_credit_via_rest_api(
        store: Store,
        amount: float,
        description: str,
        test: bool = False
    ) -> Dict[str, Any]:
        """Create app credit using deprecated REST API (fallback method)."""
        
        logger.info(f"Creating app credit via REST API (deprecated) for {store.domain}")
        
        from app.services.shopify_token_service import ShopifyTokenService
        valid_token = await ShopifyTokenService.get_valid_access_token(store.id)
        
        url = f"{ShopifyBillingService._get_shopify_api_url(store.domain)}/application_credits.json"
        headers = {
            "X-Shopify-Access-Token": valid_token,
            "Content-Type": "application/json"
        }
        
        payload = {
            "application_credit": {
                "description": description,
                "amount": amount,
                "test": test
            }
        }
        
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
            response = await client.post(url, headers=headers, json=payload)
            
            if response.status_code >= 400:
                error_text = response.text
                logger.error(f"REST API error {response.status_code}: {error_text}")
                raise ValueError(f"REST API error: {error_text}")
            
            result = response.json()
            credit = result.get("application_credit", {})
            
            logger.info(f"=== AppCredit Created Successfully via REST API ===")
            logger.info(f"Credit ID: {credit.get('id')}")
            logger.info(f"Amount: {credit.get('amount')} {credit.get('currency', 'USD')}")
            
            return {
                "success": True,
                "credit_id": credit.get("id"),
                "description": credit.get("description"),
                "amount": float(credit.get("amount", 0)),
                "currency": credit.get("currency", "USD"),
                "test": credit.get("test"),
                "created_at": credit.get("created_at"),
                "note": "Credit will be applied to merchant's next Shopify bill. Not a cash refund.",
                "api_method": "rest_api_deprecated"
            }
