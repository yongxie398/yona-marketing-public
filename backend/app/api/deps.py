from fastapi import Depends, HTTPException, status, Header, Request
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt as jose_jwt
from typing import Optional, Union
from uuid import UUID
import logging
import secrets
import requests
from functools import lru_cache

from app.core.config import settings
from app.core.security import decode_access_token
from app.services.database_service import DatabaseService, db_service

logger = logging.getLogger(__name__)


def normalize_shopify_token(token: Union[str, bytes]) -> str:
    """
    Normalize Shopify session token to string format.

    Handles cases where the token comes in as:
    - A proper string (returns as-is)
    - Bytes (decodes to string)
    - A string that looks like bytes: "b'eyJhbG...'" (strips the b'...' wrapper)

    Args:
        token: The session token from the header

    Returns:
        Clean string token
    """
    # If it's bytes, decode it
    if isinstance(token, bytes):
        token = token.decode('utf-8')

    # If it looks like a Python bytes representation, strip the wrapper
    # Case: "b'xxxxx'"
    if token.startswith("b'") and token.endswith("'"):
        token = token[2:-1]
    # Case: 'b"xxxxx"'
    elif token.startswith('b"') and token.endswith('"'):
        token = token[2:-1]

    return token


# Shopify JWKS client for session token validation
_shopify_jwks_client = None

@lru_cache(maxsize=1)
def get_shopify_jwks_client():
    """Get or create Shopify JWKS client for session token validation."""
    global _shopify_jwks_client
    if _shopify_jwks_client is None:
        try:
            from jwt import PyJWKClient
            _shopify_jwks_client = PyJWKClient("https://shopify.com/.well-known/jwks.json")
        except Exception as e:
            logger.error(f"Failed to initialize Shopify JWKS client: {e}")
            raise
    return _shopify_jwks_client


async def verify_shopify_session_token(session_token: Union[str, bytes], expected_shop: str) -> dict:
    """
    Verify Shopify session token JWT.

    Args:
        session_token: JWT token from X-Shopify-Session-Token header (str or bytes)
        expected_shop: Expected shop domain (e.g., 'example.myshopify.com')

    Returns:
        Decoded token payload

    Raises:
        HTTPException: If token is invalid
    """
    try:
        # Use explicit PyJWT import to avoid conflict with python-jose
        import jwt as pyjwt

        token_str = normalize_shopify_token(session_token)

        header = pyjwt.get_unverified_header(token_str)
        alg = header.get("alg", "unknown")
        logger.info(f"[DEBUG] Token algorithm: {alg}")

        # Support both RS256 (Shopify-issued tokens via JWKS) and HS256 (App Bridge session tokens)
        if alg == "RS256":
            # RS256 tokens are signed by Shopify and validated via JWKS
            logger.info("Token is RS256 - using JWKS validation")

            # Get signing key from Shopify JWKS (expects string JWT)
            jwks_client = get_shopify_jwks_client()
            signing_key = jwks_client.get_signing_key_from_jwt(token_str)

            # Verify client ID is configured
            if not settings.SHOPIFY_APP_CLIENT_ID:
                logger.error("SHOPIFY_APP_CLIENT_ID not configured")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Shopify app configuration incomplete"
                )

            # Get the public key in the correct format for PyJWT
            public_key = signing_key.key

            # Debug logging
            logger.info(f"Public key type: {type(public_key)}, has public_bytes: {hasattr(public_key, 'public_bytes')}")

            # If it's a cryptography object, convert to PEM bytes
            if hasattr(public_key, 'public_bytes'):
                from cryptography.hazmat.primitives import serialization
                public_key = public_key.public_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PublicFormat.SubjectPublicKeyInfo
                )
                logger.info(f"Converted public key to PEM format, new type: {type(public_key)}")

            # Ensure public_key is bytes
            if isinstance(public_key, str):
                public_key = public_key.encode('utf-8')

            # Decode and verify the RS256 token
            payload = pyjwt.decode(
                token_str,
                public_key,
                algorithms=["RS256"],
                audience=settings.SHOPIFY_APP_CLIENT_ID,
                options={"require": ["exp", "nbf", "iat", "iss", "dest", "sub"]}
            )

        elif alg == "HS256":
            # HS256 tokens are App Bridge session tokens signed with app secret
            logger.info("Token is HS256 - using app secret validation (App Bridge session token)")

            # Get app secret from settings
            app_secret = getattr(settings, 'SHOPIFY_APP_SECRET', None)
            if not app_secret:
                logger.error("SHOPIFY_APP_SECRET not configured - cannot validate HS256 tokens")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Shopify app secret not configured"
                )

            # Decode and verify the HS256 token using app secret
            try:
                payload = pyjwt.decode(
                    token_str,
                    app_secret,
                    algorithms=["HS256"],
                    audience=settings.SHOPIFY_APP_CLIENT_ID,
                    options={"require": ["exp", "nbf", "iat", "iss", "dest", "sub"]}
                )
                logger.info("HS256 token validated successfully with app secret")
            except pyjwt.ExpiredSignatureError:
                logger.warning("HS256 session token expired")
                raise
            except pyjwt.InvalidTokenError as e:
                logger.error(f"HS256 token validation failed: {e}")
                raise

        else:
            logger.error(f"Invalid token algorithm: {alg}. Expected RS256 or HS256.")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token type: expected RS256 or HS256, got {alg}.",
                headers={"WWW-Authenticate": "ShopifySession"}
            )

        # Validate claims
        token_dest = payload.get("dest", "")
        expected_dest = f"https://{expected_shop}"

        if token_dest != expected_dest:
            logger.warning(f"Session token shop mismatch: expected {expected_dest}, got {token_dest}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session token shop mismatch",
                headers={"WWW-Authenticate": "ShopifySession"}
            )

        # Validate issuer
        issuer = payload.get("iss", "")
        # Check if the domain is present and valid (handles both old format and new format with /admin)
        if ".myshopify.com" not in issuer:
            logger.warning(f"Invalid session token issuer: {issuer}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid session token issuer",
                headers={"WWW-Authenticate": "ShopifySession"}
            )

        return payload

    except HTTPException:
        raise
    except pyjwt.ExpiredSignatureError:
        logger.warning("Session token expired")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session token expired",
            headers={"WWW-Authenticate": "ShopifySession"}
        )
    except pyjwt.InvalidTokenError as e:
        logger.warning(f"Invalid session token: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid session token: {str(e)}",
            headers={"WWW-Authenticate": "ShopifySession"}
        )
    except Exception as e:
        logger.error(f"Error verifying session token: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Shopify session token",
            headers={"WWW-Authenticate": "ShopifySession"}
        )


# OAuth2 scheme for token authentication
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/auth/login",
    auto_error=False
)


async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    """
    FastAPI dependency to get the current authenticated user from JWT token.
    
    Args:
        token: JWT access token from Authorization header
    
    Returns:
        Dictionary containing user data
    
    Raises:
        HTTPException: If token is invalid or user not found
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    if not token:
        raise credentials_exception
    
    try:
        # Decode and validate the JWT token
        payload = decode_access_token(token)
        
        # Extract user identifier from token
        user_id: Optional[str] = payload.get("sub")
        if user_id is None:
            raise credentials_exception
        
        # Extract email if available
        email: Optional[str] = payload.get("email")
        
        # Check token type
        token_type: Optional[str] = payload.get("type")
        if token_type != "access":
            raise credentials_exception
            
    except JWTError:
        raise credentials_exception
    
    # Verify user exists in database and is active
    try:
        user = await db_service.get_user_by_id(UUID(user_id))
        if user is None:
            raise credentials_exception
        
        # Check if user is active
        if not user.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive"
            )
        
        # Add any additional claims from the token
        for key, value in payload.items():
            if key not in ["exp", "iat", "type", "sub"]:
                user[key] = value
                
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying user: {e}")
        raise credentials_exception
    
    return user


async def get_current_active_user(
    current_user: dict = Depends(get_current_user)
) -> dict:
    """
    FastAPI dependency to get the current active user.
    Extends get_current_user by checking if the user account is active.
    
    Args:
        current_user: User dict from get_current_user dependency
    
    Returns:
        Dictionary containing active user data
    
    Raises:
        HTTPException: If user is inactive
    """
    # Check if user is active
    is_active = current_user.get("is_active", True)
    
    if not is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account"
        )
    
    return current_user


async def require_admin_user(current_user: dict = Depends(get_current_user)) -> dict:
    """
    FastAPI dependency to require an admin user.
    Extends get_current_user by checking if the user has admin role.
    
    Args:
        current_user: User dict from get_current_user dependency
    
    Returns:
        Dictionary containing admin user data
    
    Raises:
        HTTPException: If user is not an admin
    """
    role = current_user.get("role", "user")
    
    if role not in ["admin", "owner", "billing_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    return current_user


async def require_api_key(api_key: str = Header(..., alias="X-API-Key")) -> bool:
    """
    FastAPI dependency to require and validate an API key.
    Used for external service authentication (e.g., Shopify app integration).
    
    Args:
        api_key: API key from X-API-Key header
    
    Returns:
        True if API key is valid
    
    Raises:
        HTTPException: If API key is missing or invalid
    """
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key is required",
            headers={"WWW-Authenticate": "X-API-Key"}
        )
    
    # Check against the configured AI service API key
    if not secrets.compare_digest(api_key, settings.AI_SERVICE_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "X-API-Key"}
        )
    
    return True


async def require_admin_api_key(api_key: str = Header(None, alias="X-Admin-API-Key")) -> bool:
    """
    FastAPI dependency to require and validate an admin API key.
    Used for admin-only endpoints (e.g., billing retry stats).
    
    Args:
        api_key: Admin API key from X-Admin-API-Key header
    
    Returns:
        True if admin API key is valid
    
    Raises:
        HTTPException: If admin API key is missing or invalid
    """
    if not settings.ADMIN_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin API key not configured"
        )
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin API key is required",
            headers={"WWW-Authenticate": "X-Admin-API-Key"}
        )
    
    if not secrets.compare_digest(api_key, settings.ADMIN_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin API key",
            headers={"WWW-Authenticate": "X-Admin-API-Key"}
        )
    
    return True


async def get_optional_current_user(token: Optional[str] = Depends(oauth2_scheme)) -> Optional[dict]:
    """
    FastAPI dependency to optionally get the current user.
    Returns None if no valid token is provided (for public endpoints that support both auth and anonymous access).
    
    Args:
        token: Optional JWT access token from Authorization header
    
    Returns:
        Dictionary containing user data or None if not authenticated
    """
    if not token:
        return None
    
    try:
        return await get_current_user(token)
    except HTTPException:
        return None


# ==================== SHOPIFY SESSION AUTHENTICATION ====================

async def verify_shopify_session(
    request: Request,
    shop: Optional[str] = None
) -> dict:
    """
    Verify Shopify embedded app session with proper token validation.

    For Shopify embedded apps, authentication is handled via session tokens
    that are passed from the Shopify Admin. This validates the session token
    JWT signature and claims, then verifies the shop domain.

    Args:
        request: FastAPI request object
        shop: Shop domain from query parameter (fallback if no session token)

    Returns:
        Dictionary containing shop information and token payload

    Raises:
        HTTPException: If session token is invalid or shop not found
    """
    # Read session token from request headers (must be done manually since this function
    # can be called directly, not just as a FastAPI dependency)
    session_token = request.headers.get("X-Shopify-Session-Token")

    # If session token is provided, validate it and extract shop from it
    if session_token:
        try:
            # Use explicit PyJWT import to avoid conflict with python-jose
            import jwt as pyjwt

            token_str = normalize_shopify_token(session_token)

            unverified = pyjwt.decode(token_str, options={"verify_signature": False})
            token_shop = unverified.get("dest", "").replace("https://", "")

            if token_shop:
                shop = token_shop

            # Validate the session token (pass string version)
            token_payload = await verify_shopify_session_token(token_str, shop)
            logger.debug(f"Session token validated for shop: {shop}")
        except HTTPException:
            raise
        except Exception as e:
            import traceback
            logger.warning(f"Failed to validate session token: {e}")
            logger.warning(f"Traceback: {traceback.format_exc()}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid session token: {str(e)}",
                headers={"WWW-Authenticate": "ShopifySession"}
            )
    
    # Get shop from query params if not extracted from token
    if not shop:
        shop = request.query_params.get("shop")
    
    if not shop:
        # Try to get from referrer or origin
        referrer = request.headers.get("referer", "")
        if "myshopify.com" in referrer:
            # Extract shop from referrer
            import re
            match = re.search(r'([\w-]+\.myshopify\.com)', referrer)
            if match:
                shop = match.group(1)
    
    if not shop:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Shop domain is required. Provide 'shop' query parameter or ensure request comes from Shopify Admin with valid session token.",
            headers={"WWW-Authenticate": "ShopifySession"}
        )
    
    # Normalize shop domain
    shop = shop.lower().strip()
    if not shop.endswith(".myshopify.com"):
        # Try to get the full domain from database
        pass
    
    # Verify shop exists in database
    try:
        from app.services.multitenancy_service import StoreService
        store = await StoreService.get_store_by_domain(shop)
        
        if not store:
            # Try with myshopify domain
            if not shop.endswith(".myshopify.com"):
                store = await StoreService.get_store_by_domain(f"{shop}.myshopify.com")
        
        if not store:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Shop {shop} not found"
            )
        
        # Check if store is active
        if store.status == "uninstalled":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Shop has uninstalled the app"
            )
        
        result = {
            "shop": shop,
            "store_id": str(store.id),
            "store": store,
            "auth_method": "shopify_session"
        }
        
        # Include token payload if available
        if session_token and 'token_payload' in locals():
            result["token_payload"] = token_payload
            result["staff_email"] = token_payload.get("sub")
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying Shopify session: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to verify shop session"
        )


async def get_current_shopify_merchant(
    request: Request,
    shop: Optional[str] = None
) -> dict:
    """
    Get current Shopify merchant from session.
    This is a convenience wrapper around verify_shopify_session for merchant-facing endpoints.
    
    Args:
        request: FastAPI request object
        shop: Shop domain from query parameter
    
    Returns:
        Dictionary containing merchant/shop information
    """
    return await verify_shopify_session(request, shop)
