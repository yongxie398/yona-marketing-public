from uuid import UUID
from urllib.parse import urlencode


class TokenExpiredError(Exception):
    """Raised when Shopify access token and refresh token are both expired."""

    def __init__(self, store_id: UUID, shop_domain: str, reason: str = "Token refresh failed"):
        self.store_id = store_id
        self.shop_domain = shop_domain
        self.reason = reason
        self.reauth_url = self._build_reauth_url(shop_domain)
        super().__init__(
            f"Shopify access token expired for store {store_id}. "
            f"Reason: {reason}. Re-authorization required."
        )

    @staticmethod
    def _build_reauth_url(shop_domain: str) -> str:
        from app.core.config import settings
        from app.services.shopify_token_service import ShopifyTokenService
        try:
            client_id = ShopifyTokenService._get_client_id()
        except ValueError:
            client_id = ""
        scopes = "read_customers,read_orders,read_products,read_checkouts,read_themes,write_themes,write_app_proxy"
        params = urlencode({
            "client_id": client_id,
            "scope": scopes,
            "redirect_uri": f"{settings.FRONTEND_URL}/api/auth/callback",
        })
        return f"https://{shop_domain}/admin/oauth/authorize?{params}"
