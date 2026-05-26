"""
CSRF Protection Module for FastAPI

This module provides CSRF token generation, validation, and middleware
for protecting against Cross-Site Request Forgery attacks.
"""

import secrets
import logging
from typing import Optional
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import ClientDisconnect
from app.core.config import settings

logger = logging.getLogger(__name__)

# Constants
CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
CSRF_TOKEN_LENGTH = 32  # 256 bits of entropy
SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}


class CSRFError(Exception):
    """Exception raised for CSRF validation errors."""
    
    def __init__(self, message: str = "CSRF validation failed"):
        self.message = message
        super().__init__(self.message)


def generate_csrf_token() -> str:
    """
    Generate a secure random CSRF token.
    
    Returns:
        A URL-safe base64-encoded random string.
    """
    return secrets.token_urlsafe(CSRF_TOKEN_LENGTH)


def validate_csrf_token(token: Optional[str], cookie_token: Optional[str]) -> bool:
    """
    Validate that the provided CSRF token matches the cookie token.
    
    Args:
        token: The CSRF token from the request header/body
        cookie_token: The CSRF token from the secure cookie
        
    Returns:
        True if tokens match, False otherwise
    """
    if not token or not cookie_token:
        return False
    
    # Use constant-time comparison to prevent timing attacks
    return secrets.compare_digest(token, cookie_token)


class CSRFMiddleware(BaseHTTPMiddleware):
    """
    FastAPI middleware for CSRF protection.
    
    This middleware:
    - Exempts safe HTTP methods (GET, HEAD, OPTIONS, TRACE)
    - Validates CSRF token on state-changing methods (POST, PUT, DELETE, PATCH)
    - Sets CSRF cookie on all responses
    - Supports configurable exempt paths
    - Auto-exempts requests with trusted authentication headers (inherently CSRF-safe)
    """
    
    def __init__(
        self,
        app,
        cookie_name: str = CSRF_COOKIE_NAME,
        header_name: str = CSRF_HEADER_NAME,
        exempt_paths: Optional[set[str]] = None,
        trusted_auth_headers: Optional[set[str]] = None,
        cookie_secure: Optional[bool] = None,
        cookie_httponly: bool = True,
        cookie_samesite: str = "Lax",
        cookie_max_age: int = 3600 * 24 * 7,
    ):
        """
        Initialize CSRF middleware.
        
        Args:
            app: The FastAPI application
            cookie_name: Name of the CSRF cookie
            header_name: Name of the CSRF header
            exempt_paths: Set of path prefixes to exempt from CSRF validation
            trusted_auth_headers: Set of header names that indicate custom-header
                authentication (e.g. X-Shopify-Session-Token). Requests carrying
                any of these headers are inherently CSRF-safe because browsers
                cannot send custom headers cross-origin, so CSRF validation is
                skipped automatically.
            cookie_secure: Whether cookie requires HTTPS (auto-detected if None)
            cookie_httponly: Whether cookie is HttpOnly (should be True)
            cookie_samesite: SameSite attribute (Strict, Lax, or None)
            cookie_max_age: Cookie max age in seconds
        """
        super().__init__(app)
        self.cookie_name = cookie_name
        self.header_name = header_name
        self.exempt_paths = exempt_paths or set()
        self.trusted_auth_headers = trusted_auth_headers or set()
        
        # Auto-detect secure flag based on environment if not specified
        if cookie_secure is None:
            self.cookie_secure = settings.ENVIRONMENT == "production"
        else:
            self.cookie_secure = cookie_secure
            
        self.cookie_httponly = cookie_httponly
        self.cookie_samesite = cookie_samesite
        self.cookie_max_age = cookie_max_age
        
        logger.info(
            f"CSRF middleware initialized: secure={self.cookie_secure}, "
            f"httponly={self.cookie_httponly}, samesite={self.cookie_samesite}, "
            f"trusted_auth_headers={self.trusted_auth_headers}"
        )
    
    def _is_path_exempt(self, path: str) -> bool:
        """Check if the request path is exempt from CSRF validation."""
        for exempt_path in self.exempt_paths:
            if path.startswith(exempt_path):
                return True
        return False
    
    def _has_trusted_auth_header(self, request: Request) -> bool:
        """Check if the request includes a trusted authentication header.
        
        Requests with custom auth headers (e.g. X-Shopify-Session-Token,
        X-API-Key) are inherently CSRF-safe because browsers cannot send
        custom headers in cross-origin requests.
        """
        for header_name in self.trusted_auth_headers:
            if request.headers.get(header_name):
                return True
        return False
    
    def _get_csrf_token_from_request(self, request: Request) -> Optional[str]:
        """Extract CSRF token from request header or form data."""
        # First check header
        token = request.headers.get(self.header_name)
        if token:
            return token
        
        # Check query parameter (for cases where headers can't be set)
        token = request.query_params.get(self.cookie_name)
        if token:
            return token
        
        return None
    
    def _set_csrf_cookie(self, response: Response, token: str) -> None:
        """Set the CSRF token cookie on the response."""
        response.set_cookie(
            key=self.cookie_name,
            value=token,
            max_age=self.cookie_max_age,
            httponly=self.cookie_httponly,
            secure=self.cookie_secure,
            samesite=self.cookie_samesite,
            path="/",
        )
    
    async def dispatch(self, request: Request, call_next):
        """
        Process the request and validate CSRF token if needed.
        
        Args:
            request: The incoming request
            call_next: The next middleware/route handler
            
        Returns:
            The response from the next handler
        """
        # Get or generate CSRF token from cookie
        csrf_token = request.cookies.get(self.cookie_name)
        if not csrf_token:
            csrf_token = generate_csrf_token()
            logger.debug("Generated new CSRF token for request")
        
        # Store token in request state for potential use in routes
        request.state.csrf_token = csrf_token
        
        # Check if this is a safe method (exempt from CSRF validation)
        is_safe_method = request.method in SAFE_METHODS
        is_exempt_path = self._is_path_exempt(request.url.path)
        has_trusted_auth = self._has_trusted_auth_header(request)
        
        # Validate CSRF token for state-changing requests
        if not is_safe_method and not is_exempt_path and not has_trusted_auth:
            request_token = self._get_csrf_token_from_request(request)
            
            if not validate_csrf_token(request_token, csrf_token):
                logger.warning(
                    f"CSRF validation failed for {request.method} {request.url.path} - "
                    f"IP: {request.client.host if request.client else 'unknown'}"
                )
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": "CSRF validation failed",
                        "message": "Invalid or missing CSRF token. Please refresh the page and try again."
                    }
                )
        
        # Process the request
        try:
            response = await call_next(request)
        except ClientDisconnect:
            logger.warning(f"Client disconnected during CSRF middleware: {request.url.path}")
            raise
        
        # Set/update CSRF cookie on response
        # Use the token from request state (may have been refreshed)
        response_token = getattr(request.state, 'csrf_token', csrf_token)
        self._set_csrf_cookie(response, response_token)
        
        # Also expose token in header for frontend access
        response.headers["X-CSRF-Token"] = response_token
        
        return response


def get_csrf_token(request: Request) -> str:
    """
    Get the current CSRF token for the request.
    
    This can be used in routes to include the token in forms or meta tags.
    
    Args:
        request: The current request
        
    Returns:
        The current CSRF token
    """
    token = getattr(request.state, 'csrf_token', None)
    if not token:
        token = request.cookies.get(CSRF_COOKIE_NAME)
    if not token:
        token = generate_csrf_token()
        request.state.csrf_token = token
    return token


def refresh_csrf_token(request: Request) -> str:
    """
    Generate and set a new CSRF token for the request.
    
    Call this after successful authentication or other security-sensitive operations.
    
    Args:
        request: The current request
        
    Returns:
        The new CSRF token
    """
    new_token = generate_csrf_token()
    request.state.csrf_token = new_token
    return new_token
