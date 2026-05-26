import httpx
import logging
from uuid import UUID
from typing import Optional, Dict, Any

from app.services.shopify_token_service import ShopifyTokenService
from app.core.exceptions import TokenExpiredError

logger = logging.getLogger(__name__)

SHOPIFY_API_VERSION = "2026-01"


class ShopifyClient:
    """Centralized Shopify API client with automatic token refresh and 401 retry."""

    def __init__(self, store_id: UUID, shop_domain: Optional[str] = None):
        self.store_id = store_id
        self._shop_domain = shop_domain
        self._timeout = 30.0

    async def _get_valid_token(self) -> str:
        return await ShopifyTokenService.get_valid_access_token(self.store_id)

    @property
    def shop_domain(self) -> str:
        if self._shop_domain:
            return self._shop_domain
        store = ShopifyTokenService._get_store(self.store_id)
        if not store:
            raise ValueError(f"Store {self.store_id} not found")
        self._shop_domain = store.myshopify_domain or store.domain
        return self._shop_domain

    async def graphql(self, query: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        token = await self._get_valid_token()
        url = f"https://{self.shop_domain}/admin/api/{SHOPIFY_API_VERSION}/graphql.json"
        headers = {
            "X-Shopify-Access-Token": token,
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {"query": query}
        if variables:
            payload["variables"] = variables

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(url, json=payload, headers=headers)

            if response.status_code == 401:
                logger.warning(f"Shopify API 401 for store {self.store_id}, retrying with fresh token")
                try:
                    token = await self._get_valid_token()
                    headers["X-Shopify-Access-Token"] = token
                    response = await client.post(url, json=payload, headers=headers)
                except TokenExpiredError:
                    raise

            if response.status_code >= 400:
                error_text = response.text
                logger.error(f"Shopify API error for store {self.store_id}: {response.status_code} {error_text}")
                raise ValueError(f"Shopify API error: {response.status_code} {error_text}")

            result = response.json()
            if "errors" in result:
                logger.error(f"Shopify GraphQL errors for store {self.store_id}: {result['errors']}")
            return result

    async def rest_get(self, endpoint: str) -> Dict[str, Any]:
        token = await self._get_valid_token()
        url = f"https://{self.shop_domain}/admin/api/{SHOPIFY_API_VERSION}{endpoint}"
        headers = {
            "X-Shopify-Access-Token": token,
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(url, headers=headers)

            if response.status_code == 401:
                logger.warning(f"Shopify API 401 for store {self.store_id}, retrying with fresh token")
                try:
                    token = await self._get_valid_token()
                    headers["X-Shopify-Access-Token"] = token
                    response = await client.get(url, headers=headers)
                except TokenExpiredError:
                    raise

            if response.status_code >= 400:
                error_text = response.text
                logger.error(f"Shopify REST API error for store {self.store_id}: {response.status_code} {error_text}")
                raise ValueError(f"Shopify API error: {response.status_code} {error_text}")

            return response.json()

    async def rest_post(self, endpoint: str, data: Dict[str, Any]) -> Dict[str, Any]:
        token = await self._get_valid_token()
        url = f"https://{self.shop_domain}/admin/api/{SHOPIFY_API_VERSION}{endpoint}"
        headers = {
            "X-Shopify-Access-Token": token,
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(url, json=data, headers=headers)

            if response.status_code == 401:
                logger.warning(f"Shopify API 401 for store {self.store_id}, retrying with fresh token")
                try:
                    token = await self._get_valid_token()
                    headers["X-Shopify-Access-Token"] = token
                    response = await client.post(url, json=data, headers=headers)
                except TokenExpiredError:
                    raise

            if response.status_code >= 400:
                error_text = response.text
                logger.error(f"Shopify REST API error for store {self.store_id}: {response.status_code} {error_text}")
                raise ValueError(f"Shopify API error: {response.status_code} {error_text}")

            return response.json()

    async def get_valid_token(self) -> str:
        return await self._get_valid_token()
