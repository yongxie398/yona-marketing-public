"""Input validation and sanitization utilities for the AI Revenue Agent.

This module provides comprehensive validation and sanitization functions
to protect against common security vulnerabilities including XSS, SQL injection,
and malformed input data.
"""

import re
import html
import uuid
from typing import Optional, Pattern
from urllib.parse import urlparse


class ValidationError(Exception):
    """Exception raised for validation errors.

    Attributes:
        field: The field that failed validation
        message: Explanation of the validation failure
        code: Error code for categorization
    """

    def __init__(self, message: str, field: Optional[str] = None, code: Optional[str] = None):
        self.field = field
        self.message = message
        self.code = code or "VALIDATION_ERROR"
        super().__init__(self.message)

    def __str__(self) -> str:
        if self.field:
            return f"[{self.code}] {self.field}: {self.message}"
        return f"[{self.code}] {self.message}"


# SQL Injection detection patterns
SQL_INJECTION_PATTERNS: list[Pattern] = [
    re.compile(r"((\%3D)|(=))[^\n]*((\%27)|(\')|(\-\-)|(\%3B)|(;))", re.IGNORECASE),
    re.compile(r"\w*((\%27)|(\'))((\%6F)|o|(\%4F))((\%72)|r|(\%52))", re.IGNORECASE),
    re.compile(r"((\%27)|(\'))union", re.IGNORECASE),
    re.compile(r"exec(\s|\+)+(s|x)p\w+", re.IGNORECASE),
    re.compile(r"UNION\s+SELECT", re.IGNORECASE),
    re.compile(r"INSERT\s+INTO", re.IGNORECASE),
    re.compile(r"DELETE\s+FROM", re.IGNORECASE),
    re.compile(r"DROP\s+TABLE", re.IGNORECASE),
    re.compile(r"ALTER\s+TABLE", re.IGNORECASE),
    re.compile(r"UPDATE\s+\w+\s+SET", re.IGNORECASE),
    re.compile(r"SELECT\s+.*\s+FROM", re.IGNORECASE),
    re.compile(r";\s*SELECT", re.IGNORECASE),
    re.compile(r";\s*INSERT", re.IGNORECASE),
    re.compile(r";\s*UPDATE", re.IGNORECASE),
    re.compile(r";\s*DELETE", re.IGNORECASE),
    re.compile(r";\s*DROP", re.IGNORECASE),
    re.compile(r"WAITFOR\s+DELAY", re.IGNORECASE),
    re.compile(r"BENCHMARK\s*\(", re.IGNORECASE),
    re.compile(r"SLEEP\s*\(", re.IGNORECASE),
    re.compile(r"PG_SLEEP", re.IGNORECASE),
    re.compile(r"--\s*$", re.IGNORECASE),
    re.compile(r"/\*.*\*/", re.IGNORECASE),
    re.compile(r"1\s*=\s*1", re.IGNORECASE),
    re.compile(r"'\s*OR\s*'1'\s*=\s*'1", re.IGNORECASE),
    re.compile(r"\"\s*OR\s*\"1\"\s*=\s*\"1", re.IGNORECASE),
]

# HTML/Script tag patterns for XSS detection
HTML_TAG_PATTERN = re.compile(r"<[^>]+>", re.IGNORECASE)
SCRIPT_PATTERN = re.compile(r"<script[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL)
EVENT_HANDLER_PATTERN = re.compile(r"on\w+\s*=", re.IGNORECASE)
JAVASCRIPT_PROTOCOL = re.compile(r"javascript:", re.IGNORECASE)
DATA_PROTOCOL = re.compile(r"data:\s*text/html", re.IGNORECASE)

# Email validation pattern (RFC 5322 compliant subset)
EMAIL_PATTERN = re.compile(
    r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*$"
)

# UUID validation pattern
UUID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE
)

# Shopify domain pattern
SHOPIFY_DOMAIN_PATTERN = re.compile(
    r"^[a-zA-Z0-9][a-zA-Z0-9\-]*\.myshopify\.com$",
    re.IGNORECASE
)

# Password strength requirements
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128
PASSWORD_PATTERN = re.compile(
    r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[@$!%*?&])[A-Za-z\d@$!%*?&]"
)


class InputValidator:
    """Centralized input validation utilities."""

    @staticmethod
    def sanitize_string(value: Optional[str], max_length: int = 1000, allow_html: bool = False) -> Optional[str]:
        """Sanitize a string input by removing dangerous content.

        Args:
            value: The string to sanitize
            max_length: Maximum allowed length
            allow_html: Whether to allow safe HTML tags

        Returns:
            Sanitized string or None if input was None

        Raises:
            ValidationError: If the string contains dangerous content
        """
        if value is None:
            return None

        if not isinstance(value, str):
            raise ValidationError("Input must be a string", code="INVALID_TYPE")

        # Check for script tags
        if SCRIPT_PATTERN.search(value):
            raise ValidationError("Script tags are not allowed", code="XSS_DETECTED")

        # Check for event handlers
        if EVENT_HANDLER_PATTERN.search(value):
            raise ValidationError("Event handlers are not allowed", code="XSS_DETECTED")

        # Check for javascript: protocol
        if JAVASCRIPT_PROTOCOL.search(value):
            raise ValidationError("JavaScript protocol is not allowed", code="XSS_DETECTED")

        # Check for data:text/html protocol
        if DATA_PROTOCOL.search(value):
            raise ValidationError("Data URI scheme is not allowed", code="XSS_DETECTED")

        # Remove HTML tags unless explicitly allowed
        if not allow_html:
            value = HTML_TAG_PATTERN.sub("", value)

        # HTML escape special characters
        value = html.escape(value)

        # Trim to max length
        if len(value) > max_length:
            value = value[:max_length]

        return value.strip()

    @staticmethod
    def validate_email(email: Optional[str], required: bool = False) -> Optional[str]:
        """Validate email address format.

        Args:
            email: Email address to validate
            required: Whether the email is required

        Returns:
            Normalized email address or None

        Raises:
            ValidationError: If email is invalid
        """
        if not email:
            if required:
                raise ValidationError("Email is required", field="email", code="REQUIRED")
            return None

        email = email.strip().lower()

        if len(email) > 254:
            raise ValidationError("Email address too long", field="email", code="TOO_LONG")

        if not EMAIL_PATTERN.match(email):
            raise ValidationError("Invalid email format", field="email", code="INVALID_FORMAT")

        # Additional checks for common issues
        if ".." in email:
            raise ValidationError("Email contains consecutive dots", field="email", code="INVALID_FORMAT")

        local_part, domain = email.rsplit("@", 1)
        if local_part.startswith(".") or local_part.endswith("."):
            raise ValidationError("Email local part cannot start or end with a dot", field="email", code="INVALID_FORMAT")

        if domain.startswith("-") or domain.endswith("-"):
            raise ValidationError("Email domain cannot start or end with a hyphen", field="email", code="INVALID_FORMAT")

        return email

    @staticmethod
    def validate_uuid(value: Optional[str], required: bool = False) -> Optional[str]:
        """Validate UUID format.

        Args:
            value: UUID string to validate
            required: Whether the UUID is required

        Returns:
            Validated UUID string or None

        Raises:
            ValidationError: If UUID format is invalid
        """
        if not value:
            if required:
                raise ValidationError("UUID is required", field="uuid", code="REQUIRED")
            return None

        value = value.strip()

        if not UUID_PATTERN.match(value):
            raise ValidationError("Invalid UUID format", field="uuid", code="INVALID_FORMAT")

        return value.lower()

    @staticmethod
    def validate_url(url: Optional[str], allowed_schemes: Optional[list[str]] = None, required: bool = False) -> Optional[str]:
        """Validate URL format and scheme.

        Args:
            url: URL to validate
            allowed_schemes: List of allowed URL schemes (default: ['https', 'http'])
            required: Whether the URL is required

        Returns:
            Validated URL string or None

        Raises:
            ValidationError: If URL is invalid
        """
        if not url:
            if required:
                raise ValidationError("URL is required", field="url", code="REQUIRED")
            return None

        url = url.strip()

        if len(url) > 2048:
            raise ValidationError("URL too long", field="url", code="TOO_LONG")

        try:
            parsed = urlparse(url)
        except Exception as e:
            raise ValidationError(f"Invalid URL format: {str(e)}", field="url", code="INVALID_FORMAT")

        if not parsed.scheme:
            raise ValidationError("URL must have a scheme", field="url", code="MISSING_SCHEME")

        allowed = allowed_schemes or ["https", "http"]
        if parsed.scheme not in allowed:
            raise ValidationError(
                f"URL scheme must be one of: {', '.join(allowed)}",
                field="url",
                code="INVALID_SCHEME"
            )

        if not parsed.netloc:
            raise ValidationError("URL must have a host", field="url", code="MISSING_HOST")

        # Check for localhost in production
        if parsed.hostname in ("localhost", "127.0.0.1", "::1"):
            raise ValidationError("Localhost URLs are not allowed", field="url", code="LOCALHOST_NOT_ALLOWED")

        return url

    @staticmethod
    def validate_shop_domain(domain: Optional[str], required: bool = False) -> Optional[str]:
        """Validate Shopify domain format (*.myshopify.com).

        Args:
            domain: Domain to validate
            required: Whether the domain is required

        Returns:
            Normalized domain string or None

        Raises:
            ValidationError: If domain format is invalid
        """
        if not domain:
            if required:
                raise ValidationError("Shop domain is required", field="domain", code="REQUIRED")
            return None

        domain = domain.strip().lower()

        # Remove protocol if present
        if domain.startswith(("http://", "https://")):
            domain = domain.split("://", 1)[1]

        # Remove path if present
        domain = domain.split("/")[0]

        if len(domain) > 255:
            raise ValidationError("Domain too long", field="domain", code="TOO_LONG")

        if not SHOPIFY_DOMAIN_PATTERN.match(domain):
            raise ValidationError(
                "Invalid Shopify domain format. Expected: *.myshopify.com",
                field="domain",
                code="INVALID_FORMAT"
            )

        # Validate subdomain length and format
        subdomain = domain.replace(".myshopify.com", "")
        if len(subdomain) < 3:
            raise ValidationError("Shopify subdomain too short", field="domain", code="TOO_SHORT")
        if len(subdomain) > 63:
            raise ValidationError("Shopify subdomain too long", field="domain", code="TOO_LONG")
        if subdomain.startswith("-") or subdomain.endswith("-"):
            raise ValidationError(
                "Shopify subdomain cannot start or end with a hyphen",
                field="domain",
                code="INVALID_FORMAT"
            )

        return domain

    @staticmethod
    def detect_sql_injection(value: str) -> bool:
        """Detect potential SQL injection patterns in input.

        Args:
            value: String to check for SQL injection patterns

        Returns:
            True if SQL injection patterns are detected
        """
        if not value or not isinstance(value, str):
            return False

        value = value.upper()

        for pattern in SQL_INJECTION_PATTERNS:
            if pattern.search(value):
                return True

        return False

    @staticmethod
    def sanitize_for_sql(value: Optional[str]) -> Optional[str]:
        """Sanitize string for safe use in SQL queries.

        Note: This is a defense-in-depth measure. Always use parameterized queries.

        Args:
            value: String to sanitize

        Returns:
            Sanitized string or None

        Raises:
            ValidationError: If SQL injection is detected
        """
        if value is None:
            return None

        if InputValidator.detect_sql_injection(value):
            raise ValidationError("Potentially dangerous SQL content detected", code="SQL_INJECTION")

        # Remove null bytes
        value = value.replace("\x00", "")

        # Escape single quotes (defense in depth)
        value = value.replace("'", "''")

        return value

    @staticmethod
    def validate_password_strength(password: str) -> dict:
        """Validate password strength.

        Args:
            password: Password to validate

        Returns:
            Dictionary with validation results

        Raises:
            ValidationError: If password doesn't meet requirements
        """
        if not password:
            raise ValidationError("Password is required", field="password", code="REQUIRED")

        errors = []

        if len(password) < PASSWORD_MIN_LENGTH:
            errors.append(f"Password must be at least {PASSWORD_MIN_LENGTH} characters long")

        if len(password) > PASSWORD_MAX_LENGTH:
            errors.append(f"Password must not exceed {PASSWORD_MAX_LENGTH} characters")

        if not re.search(r"[a-z]", password):
            errors.append("Password must contain at least one lowercase letter")

        if not re.search(r"[A-Z]", password):
            errors.append("Password must contain at least one uppercase letter")

        if not re.search(r"\d", password):
            errors.append("Password must contain at least one digit")

        if not re.search(r"[@$!%*?&]", password):
            errors.append("Password must contain at least one special character (@$!%*?&)")

        if errors:
            raise ValidationError(
                "; ".join(errors),
                field="password",
                code="WEAK_PASSWORD"
            )

        return {
            "valid": True,
            "strength": "strong" if len(password) >= 12 else "medium"
        }

    @staticmethod
    def validate_amount(amount: Optional[float], min_value: float = 0.0, max_value: float = 999999999.99, required: bool = False) -> Optional[float]:
        """Validate monetary amount.

        Args:
            amount: Amount to validate
            min_value: Minimum allowed value
            max_value: Maximum allowed value
            required: Whether the amount is required

        Returns:
            Validated amount or None

        Raises:
            ValidationError: If amount is invalid
        """
        if amount is None:
            if required:
                raise ValidationError("Amount is required", field="amount", code="REQUIRED")
            return None

        if not isinstance(amount, (int, float)):
            raise ValidationError("Amount must be a number", field="amount", code="INVALID_TYPE")

        if amount < min_value:
            raise ValidationError(f"Amount must be at least {min_value}", field="amount", code="BELOW_MIN")

        if amount > max_value:
            raise ValidationError(f"Amount must not exceed {max_value}", field="amount", code="ABOVE_MAX")

        # Check for reasonable decimal places (max 2 for currency)
        if round(amount, 2) != amount:
            raise ValidationError("Amount must have at most 2 decimal places", field="amount", code="INVALID_PRECISION")

        return float(amount)


# Convenience functions for direct use
def sanitize_string(value: Optional[str], max_length: int = 1000, allow_html: bool = False) -> Optional[str]:
    """Sanitize a string input. See InputValidator.sanitize_string for details."""
    return InputValidator.sanitize_string(value, max_length, allow_html)


def validate_email(email: Optional[str], required: bool = False) -> Optional[str]:
    """Validate email address. See InputValidator.validate_email for details."""
    return InputValidator.validate_email(email, required)


def validate_uuid(value: Optional[str], required: bool = False) -> Optional[str]:
    """Validate UUID format. See InputValidator.validate_uuid for details."""
    return InputValidator.validate_uuid(value, required)


def validate_url(url: Optional[str], allowed_schemes: Optional[list[str]] = None, required: bool = False) -> Optional[str]:
    """Validate URL format. See InputValidator.validate_url for details."""
    return InputValidator.validate_url(url, allowed_schemes, required)


def validate_shop_domain(domain: Optional[str], required: bool = False) -> Optional[str]:
    """Validate Shopify domain. See InputValidator.validate_shop_domain for details."""
    return InputValidator.validate_shop_domain(domain, required)


def detect_sql_injection(value: str) -> bool:
    """Detect SQL injection patterns. See InputValidator.detect_sql_injection for details."""
    return InputValidator.detect_sql_injection(value)


def sanitize_for_sql(value: Optional[str]) -> Optional[str]:
    """Sanitize for SQL. See InputValidator.sanitize_for_sql for details."""
    return InputValidator.sanitize_for_sql(value)


def validate_password_strength(password: str) -> dict:
    """Validate password strength. See InputValidator.validate_password_strength for details."""
    return InputValidator.validate_password_strength(password)


def validate_amount(amount: Optional[float], min_value: float = 0.0, max_value: float = 999999999.99, required: bool = False) -> Optional[float]:
    """Validate monetary amount. See InputValidator.validate_amount for details."""
    return InputValidator.validate_amount(amount, min_value, max_value, required)
