"""Validation middleware for sanitizing and validating incoming requests.

This middleware provides comprehensive input validation and sanitization
to protect against XSS, SQL injection, and other common attacks.
"""

import json
import logging
from typing import Any, Optional
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request, ClientDisconnect
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.core.validation import (
    InputValidator,
    ValidationError,
    detect_sql_injection,
    sanitize_string,
)

logger = logging.getLogger(__name__)


class ValidationMiddleware(BaseHTTPMiddleware):
    """Middleware for validating and sanitizing incoming HTTP requests.

    This middleware:
    - Sanitizes query parameters
    - Validates and sanitizes request bodies
    - Detects SQL injection attempts
    - Logs validation failures for security monitoring
    - Blocks requests with dangerous content
    """

    # Paths that should skip validation (e.g., webhooks with raw payloads)
    SKIP_VALIDATION_PATHS = [
        "/api/v1/shopify/webhooks",  # Shopify webhooks have signed payloads
        "/api/v1/tracking/click",    # Tracking links have encoded parameters
        "/api/v1/events",            # Events from Shopify contain user-generated content (names with apostrophes)
    ]

    # Content types that should be validated
    VALIDATABLE_CONTENT_TYPES = [
        "application/json",
        "application/x-www-form-urlencoded",
        "multipart/form-data",
    ]

    def __init__(
        self,
        app: ASGIApp,
        max_body_size: int = 1024 * 1024,  # 1MB
        log_validation_failures: bool = True,
        block_on_sql_injection: bool = True,
    ):
        super().__init__(app)
        self.max_body_size = max_body_size
        self.log_validation_failures = log_validation_failures
        self.block_on_sql_injection = block_on_sql_injection
        self.validator = InputValidator()

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Process incoming request and validate/sanitize input."""
        path = request.url.path

        # Skip validation for certain paths
        if self._should_skip_validation(path):
            return await call_next(request)

        try:
            # Validate and sanitize query parameters
            sanitized_params = await self._sanitize_query_params(request)
            if sanitized_params is not None:
                # Store sanitized params in request state for later use
                request.state.sanitized_query_params = sanitized_params

            # Validate and sanitize request body if present
            if self._should_validate_body(request):
                body_validation_result = await self._sanitize_request_body(request)
                if body_validation_result is not None and "error" in body_validation_result:
                    return self._create_error_response(
                        body_validation_result["error"],
                        body_validation_result.get("code", "VALIDATION_ERROR"),
                        400
                    )

        except ValidationError as e:
            if self.log_validation_failures:
                self._log_validation_failure(request, e)
            return self._create_error_response(e.message, e.code, 400)

        except Exception as e:
            logger.error(f"Unexpected error in validation middleware: {e}", exc_info=True)

        try:
            return await call_next(request)
        except ClientDisconnect:
            logger.warning(f"Client disconnected during validation middleware: {request.url.path}")
            raise

    def _should_skip_validation(self, path: str) -> bool:
        """Check if validation should be skipped for this path."""
        for skip_path in self.SKIP_VALIDATION_PATHS:
            if path.startswith(skip_path):
                return True
        return False

    def _should_validate_body(self, request: Request) -> bool:
        """Check if the request body should be validated."""
        content_type = request.headers.get("content-type", "").lower()

        # Check if content type is validatable
        for valid_type in self.VALIDATABLE_CONTENT_TYPES:
            if valid_type in content_type:
                return True

        return False

    async def _sanitize_query_params(self, request: Request) -> Optional[dict]:
        """Sanitize query parameters from the request.

        Returns:
            Dictionary of sanitized parameters or None if no sanitization needed
        """
        params = dict(request.query_params)
        if not params:
            return None

        sanitized = {}
        for key, value in params.items():
            # Sanitize the key
            sanitized_key = sanitize_string(key, max_length=256)
            if sanitized_key is None:
                continue

            # Check key for SQL injection
            if detect_sql_injection(key):
                raise ValidationError(
                    f"SQL injection detected in query parameter key: {key}",
                    field=key,
                    code="SQL_INJECTION"
                )

            # Handle list values (same key multiple times)
            if isinstance(value, list):
                sanitized_values = []
                for v in value:
                    sanitized_value = self._sanitize_param_value(v, key)
                    sanitized_values.append(sanitized_value)
                sanitized[sanitized_key] = sanitized_values
            else:
                sanitized[sanitized_key] = self._sanitize_param_value(value, key)

        return sanitized

    def _sanitize_param_value(self, value: str, param_name: str) -> str:
        """Sanitize a single query parameter value."""
        # Check for SQL injection
        if detect_sql_injection(value):
            raise ValidationError(
                f"SQL injection detected in query parameter: {param_name}",
                field=param_name,
                code="SQL_INJECTION"
            )

        # Sanitize the value
        sanitized = sanitize_string(value, max_length=2000)
        return sanitized if sanitized is not None else ""

    async def _sanitize_request_body(self, request: Request) -> Optional[dict]:
        """Sanitize JSON request body.

        Returns:
            Dictionary with sanitized body or error information
        """
        content_type = request.headers.get("content-type", "").lower()

        if "application/json" not in content_type:
            return None

        # Read body
        body = await request.body()

        if not body:
            return None

        # Check body size
        if len(body) > self.max_body_size:
            return {
                "error": f"Request body too large. Maximum size: {self.max_body_size} bytes",
                "code": "BODY_TOO_LARGE"
            }

        # Cache the body back to request so route handlers can read it
        # This is necessary because request.body() consumes the stream
        async def receive():
            return {"type": "http.request", "body": body}
        request._receive = receive

        try:
            data = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError as e:
            return {
                "error": f"Invalid JSON in request body: {str(e)}",
                "code": "INVALID_JSON"
            }
        except UnicodeDecodeError:
            return {
                "error": "Request body must be valid UTF-8",
                "code": "INVALID_ENCODING"
            }

        # Sanitize the data structure
        try:
            sanitized_data = self._sanitize_data_structure(data)
            # Store sanitized data in request state
            request.state.sanitized_body = sanitized_data
            return {"success": True}
        except ValidationError as e:
            return {"error": e.message, "code": e.code}

    def _sanitize_data_structure(self, data: Any, path: str = "") -> Any:
        """Recursively sanitize a data structure.

        Args:
            data: The data to sanitize
            path: Current path in the data structure (for error reporting)

        Returns:
            Sanitized data structure
        """
        if data is None:
            return None

        if isinstance(data, str):
            # Check for SQL injection
            if detect_sql_injection(data):
                raise ValidationError(
                    f"SQL injection detected in field: {path}",
                    field=path,
                    code="SQL_INJECTION"
                )

            # Sanitize string
            return sanitize_string(data, max_length=10000)

        if isinstance(data, dict):
            sanitized = {}
            for key, value in data.items():
                # Sanitize the key
                sanitized_key = sanitize_string(key, max_length=256)
                if sanitized_key is None:
                    continue

                # Check key for SQL injection
                if detect_sql_injection(key):
                    raise ValidationError(
                        f"SQL injection detected in field key: {key}",
                        field=f"{path}.{key}" if path else key,
                        code="SQL_INJECTION"
                    )

                # Recursively sanitize value
                new_path = f"{path}.{key}" if path else key
                sanitized[sanitized_key] = self._sanitize_data_structure(value, new_path)
            return sanitized

        if isinstance(data, list):
            sanitized = []
            for i, item in enumerate(data):
                new_path = f"{path}[{i}]"
                sanitized.append(self._sanitize_data_structure(item, new_path))
            return sanitized

        # Pass through other types (int, float, bool)
        return data

    def _log_validation_failure(self, request: Request, error: ValidationError) -> None:
        """Log validation failure for security monitoring."""
        client_host = request.client.host if request.client else "unknown"
        user_agent = request.headers.get("user-agent", "unknown")

        logger.warning(
            "Validation failure - Path: %s, IP: %s, Field: %s, Code: %s, Message: %s, User-Agent: %s",
            request.url.path,
            client_host,
            error.field,
            error.code,
            error.message,
            user_agent
        )

    def _create_error_response(self, message: str, code: str, status_code: int) -> JSONResponse:
        """Create a standardized error response."""
        return JSONResponse(
            status_code=status_code,
            content={
                "detail": message,
                "code": code,
                "type": "validation_error"
            }
        )


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware to add security headers to all responses."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)

        # Add security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

        # Content Security Policy
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "media-src 'self'; "
            "object-src 'none'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self';"
        )

        return response
