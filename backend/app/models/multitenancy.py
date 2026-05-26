# Multi-tenancy Module
# Handles tenant and store management for the PRD-compliant schema

from pydantic import BaseModel, field_validator, ConfigDict, Field
from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID
import re

from app.core.validation import (
    validate_email,
    validate_shop_domain,
    sanitize_string,
    ValidationError,
)


def _default_frequency_caps():
    from app.core.config import settings
    return {"daily": settings.DEFAULT_FREQUENCY_CAPS_DAILY, "weekly": settings.DEFAULT_FREQUENCY_CAPS_WEEKLY}


class TenantBase(BaseModel):
    name: str
    plan: str = "free"
    status: str = "active"

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate and sanitize tenant name."""
        if not v or not v.strip():
            raise ValueError("Tenant name is required")

        sanitized = sanitize_string(v.strip(), max_length=200, allow_html=False)
        if not sanitized:
            raise ValueError("Tenant name cannot be empty")

        if len(sanitized) < 2:
            raise ValueError("Tenant name must be at least 2 characters")

        if len(sanitized) > 200:
            raise ValueError("Tenant name must not exceed 200 characters")

        return sanitized

    @field_validator("plan")
    @classmethod
    def validate_plan(cls, v: str) -> str:
        """Validate plan type."""
        allowed_plans = ["free", "starter", "growth", "enterprise"]
        v = v.lower().strip()
        if v not in allowed_plans:
            raise ValueError(f"Plan must be one of: {', '.join(allowed_plans)}")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        """Validate tenant status."""
        allowed_statuses = ["active", "suspended", "pending"]
        v = v.lower().strip()
        if v not in allowed_statuses:
            raise ValueError(f"Status must be one of: {', '.join(allowed_statuses)}")
        return v


class TenantCreate(TenantBase):
    pass


class TenantUpdate(BaseModel):
    name: Optional[str] = None
    plan: Optional[str] = None
    status: Optional[str] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        """Validate and sanitize tenant name."""
        if v is None:
            return None

        sanitized = sanitize_string(v.strip(), max_length=200, allow_html=False)
        if not sanitized:
            raise ValueError("Tenant name cannot be empty")

        if len(sanitized) < 2:
            raise ValueError("Tenant name must be at least 2 characters")

        if len(sanitized) > 200:
            raise ValueError("Tenant name must not exceed 200 characters")

        return sanitized

    @field_validator("plan")
    @classmethod
    def validate_plan(cls, v: Optional[str]) -> Optional[str]:
        """Validate plan type."""
        if v is None:
            return None

        allowed_plans = ["free", "starter", "growth", "enterprise"]
        v_clean = v.lower().strip()
        if v_clean not in allowed_plans:
            raise ValueError(f"Plan must be one of: {', '.join(allowed_plans)}")
        return v_clean

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate tenant status."""
        if v is None:
            return None

        allowed_statuses = ["active", "suspended", "pending"]
        v_clean = v.lower().strip()
        if v_clean not in allowed_statuses:
            raise ValueError(f"Status must be one of: {', '.join(allowed_statuses)}")
        return v_clean


class TenantInDBBase(TenantBase):
    id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class Tenant(TenantInDBBase):
    pass


class StoreBase(BaseModel):
    tenant_id: Optional[UUID] = None
    platform: str = "shopify"
    platform_store_id: Optional[str] = None
    domain: Optional[str] = None
    currency: str = "USD"
    brand_tone: str = "friendly"
    status: str = "active"

    frequency_caps: Optional[Dict[str, Any]] = Field(default_factory=_default_frequency_caps)
    paused: Optional[bool] = False

    # Fields for frontend integration
    name: Optional[str] = None
    access_token: Optional[str] = None
    shopify_access_token_expires_at: Optional[datetime] = None
    shopify_refresh_token: Optional[str] = None
    shopify_refresh_token_expires_at: Optional[datetime] = None
    hmac_secret: Optional[str] = None
    config_updated_at: Optional[datetime] = None

    # Store contact and settings from Shopify
    email: Optional[str] = None
    customer_email: Optional[str] = None
    timezone: Optional[str] = None
    myshopify_domain: Optional[str] = None
    shop_owner: Optional[str] = None
    money_format: Optional[str] = None
    plan_display_name: Optional[str] = None

    # First sale celebration fields
    first_sale_recovered: Optional[bool] = False
    first_sale_celebration_shown: Optional[bool] = False
    first_sale_amount: Optional[float] = 0
    first_sale_customer_name: Optional[str] = "Customer"
    first_sale_recovery_time: Optional[str] = "Just now"
    first_sale_campaign: Optional[str] = "Cart Recovery"
    first_sale_recovered_at: Optional[datetime] = None
    first_sale_celebration_shown_at: Optional[datetime] = None

    # Checkout settings verification (self-certification)
    checkout_settings_verified_at: Optional[datetime] = None

    # Shopify expiring token fields
    shopify_access_token_expires_at: Optional[datetime] = None
    shopify_refresh_token: Optional[str] = None
    shopify_refresh_token_expires_at: Optional[datetime] = None
    token_needs_reauth: Optional[bool] = False

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, v: str) -> str:
        """Validate platform type."""
        allowed_platforms = ["shopify", "woocommerce", "bigcommerce", "magento"]
        v = v.lower().strip()
        if v not in allowed_platforms:
            raise ValueError(f"Platform must be one of: {', '.join(allowed_platforms)}")
        return v

    @field_validator("platform_store_id")
    @classmethod
    def validate_platform_store_id(cls, v: Optional[str]) -> Optional[str]:
        """Validate platform store ID."""
        if v is None or v == "":
            return None

        sanitized = sanitize_string(v.strip(), max_length=255, allow_html=False)
        if not sanitized:
            return None

        if not re.match(r"^[\w\-]+$", sanitized):
            raise ValueError("Platform store ID contains invalid characters")

        return sanitized

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, v: Optional[str]) -> Optional[str]:
        """Validate custom domain if provided."""
        if v is None or v == "":
            return None

        # Sanitize the domain
        sanitized = sanitize_string(v.strip().lower(), max_length=255, allow_html=False)
        if not sanitized:
            return None

        # Remove protocol if present
        if sanitized.startswith(("http://", "https://")):
            sanitized = sanitized.split("://", 1)[1]

        # Remove path if present
        sanitized = sanitized.split("/")[0]

        # Basic domain validation
        if not re.match(
            r"^[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?)*$",
            sanitized
        ):
            raise ValueError("Invalid domain format")

        # Check for localhost
        if sanitized in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("Localhost domains are not allowed")

        return sanitized

    @field_validator("myshopify_domain")
    @classmethod
    def validate_myshopify_domain(cls, v: Optional[str]) -> Optional[str]:
        """Validate Shopify domain format."""
        if v is None or v == "":
            return None

        try:
            validated = validate_shop_domain(v)
            return validated
        except ValidationError as e:
            raise ValueError(f"Invalid Shopify domain: {e.message}")

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        """Validate currency code."""
        if not v or len(v.strip()) != 3:
            raise ValueError("Currency must be a 3-letter ISO code")

        v = v.strip().upper()

        # Common currency codes
        valid_currencies = {
            "USD", "EUR", "GBP", "CAD", "AUD", "JPY", "CHF", "SEK", "NZD",
            "MXN", "SGD", "HKD", "NOK", "KRW", "TRY", "RUB", "INR", "BRL",
            "ZAR", "DKK", "PLN", "THB", "IDR", "HUF", "CZK", "ILS", "CLP",
            "PHP", "AED", "COP", "SAR", "MYR", "RON", "ARS", "NGN", "QAR",
        }

        if v not in valid_currencies:
            # Allow any 3-letter code but warn (custom currencies)
            if not re.match(r"^[A-Z]{3}$", v):
                raise ValueError("Currency must be a valid 3-letter ISO code")

        return v

    @field_validator("brand_tone")
    @classmethod
    def validate_brand_tone(cls, v: str) -> str:
        """Validate brand tone."""
        allowed_tones = ["friendly", "professional", "playful", "minimal"]
        v = v.lower().strip()
        if v not in allowed_tones:
            raise ValueError(f"Brand tone must be one of: {', '.join(allowed_tones)}")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        """Validate store status."""
        allowed_statuses = ["active", "suspended", "pending_setup", "uninstalled"]
        v = v.lower().strip()
        if v not in allowed_statuses:
            raise ValueError(f"Status must be one of: {', '.join(allowed_statuses)}")
        return v

    @field_validator("email", "customer_email")
    @classmethod
    def validate_email_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate email address if provided."""
        if v is None or v == "":
            return None

        try:
            validated = validate_email(v, required=False)
            return validated
        except ValidationError as e:
            raise ValueError(f"Invalid email: {e.message}")

    @field_validator("name", "shop_owner", "first_sale_customer_name")
    @classmethod
    def validate_name_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate and sanitize name fields."""
        if v is None:
            return None

        sanitized = sanitize_string(v, max_length=255, allow_html=False)
        if sanitized is None:
            return None

        sanitized = sanitized.strip()
        if len(sanitized) > 255:
            raise ValueError("Name must not exceed 255 characters")

        return sanitized

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: Optional[str]) -> Optional[str]:
        """Validate timezone string."""
        if v is None or v == "":
            return None

        sanitized = sanitize_string(v.strip(), max_length=50, allow_html=False)
        if not sanitized:
            return None

        # Basic timezone validation (e.g., "America/New_York", "UTC")
        if not re.match(r"^[\w/\-+]+$", sanitized):
            raise ValueError("Invalid timezone format")

        return sanitized

    @field_validator("first_sale_amount")
    @classmethod
    def validate_first_sale_amount(cls, v: Optional[float]) -> Optional[float]:
        """Validate first sale amount."""
        if v is None:
            return 0.0

        if not isinstance(v, (int, float)):
            raise ValueError("Amount must be a number")

        if v < 0:
            raise ValueError("Amount cannot be negative")

        if v > 999999.99:
            raise ValueError("Amount exceeds maximum allowed value")

        return round(float(v), 2)

    @field_validator("first_sale_recovery_time", "first_sale_campaign")
    @classmethod
    def validate_string_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate and sanitize string fields."""
        if v is None:
            return None

        sanitized = sanitize_string(v, max_length=100, allow_html=False)
        if sanitized is None:
            return None

        sanitized = sanitized.strip()
        if len(sanitized) > 100:
            raise ValueError("Field must not exceed 100 characters")

        return sanitized


class StoreCreate(StoreBase):
    pass


class StoreUpdate(BaseModel):
    platform: Optional[str] = None
    domain: Optional[str] = None
    currency: Optional[str] = None
    brand_tone: Optional[str] = None
    status: Optional[str] = None
    onboarding_complete: Optional[bool] = None
    onboarding_step: Optional[str] = None  # Last completed step: 'plan_selection', 'brand_voice', 'ai_live'

    frequency_caps: Optional[Dict[str, Any]] = None
    paused: Optional[bool] = None
    uninstalled_at: Optional[datetime] = None

    # Store name - can be updated
    name: Optional[str] = None

    # Store contact and settings from Shopify - can be updated
    email: Optional[str] = None
    customer_email: Optional[str] = None
    timezone: Optional[str] = None
    myshopify_domain: Optional[str] = None
    shop_owner: Optional[str] = None
    money_format: Optional[str] = None
    plan_display_name: Optional[str] = None

    # First sale celebration fields
    first_sale_recovered: Optional[bool] = None
    first_sale_celebration_shown: Optional[bool] = None
    first_sale_amount: Optional[float] = None
    first_sale_customer_name: Optional[str] = None
    first_sale_recovery_time: Optional[str] = None
    first_sale_campaign: Optional[str] = None
    first_sale_recovered_at: Optional[datetime] = None
    first_sale_celebration_shown_at: Optional[datetime] = None

    # Checkout settings verification (self-certification)
    checkout_settings_verified_at: Optional[datetime] = None

    # Shopify expiring token fields
    shopify_access_token_expires_at: Optional[datetime] = None
    shopify_refresh_token: Optional[str] = None
    shopify_refresh_token_expires_at: Optional[datetime] = None
    token_needs_reauth: Optional[bool] = None

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, v: Optional[str]) -> Optional[str]:
        """Validate platform type."""
        if v is None:
            return None

        allowed_platforms = ["shopify", "woocommerce", "bigcommerce", "magento"]
        v_clean = v.lower().strip()
        if v_clean not in allowed_platforms:
            raise ValueError(f"Platform must be one of: {', '.join(allowed_platforms)}")
        return v_clean

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, v: Optional[str]) -> Optional[str]:
        """Validate custom domain if provided."""
        if v is None or v == "":
            return None

        sanitized = sanitize_string(v.strip().lower(), max_length=255, allow_html=False)
        if not sanitized:
            return None

        if sanitized.startswith(("http://", "https://")):
            sanitized = sanitized.split("://", 1)[1]

        sanitized = sanitized.split("/")[0]

        if not re.match(
            r"^[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?)*$",
            sanitized
        ):
            raise ValueError("Invalid domain format")

        if sanitized in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("Localhost domains are not allowed")

        return sanitized

    @field_validator("myshopify_domain")
    @classmethod
    def validate_myshopify_domain(cls, v: Optional[str]) -> Optional[str]:
        """Validate Shopify domain format."""
        if v is None or v == "":
            return None

        try:
            validated = validate_shop_domain(v)
            return validated
        except ValidationError as e:
            raise ValueError(f"Invalid Shopify domain: {e.message}")

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: Optional[str]) -> Optional[str]:
        """Validate currency code."""
        if v is None:
            return None

        v_clean = v.strip().upper()
        if len(v_clean) != 3:
            raise ValueError("Currency must be a 3-letter ISO code")

        if not re.match(r"^[A-Z]{3}$", v_clean):
            raise ValueError("Currency must be a valid 3-letter ISO code")

        return v_clean

    @field_validator("brand_tone")
    @classmethod
    def validate_brand_tone(cls, v: Optional[str]) -> Optional[str]:
        """Validate brand tone."""
        if v is None:
            return None

        allowed_tones = ["friendly", "professional", "playful", "minimal"]
        v_clean = v.lower().strip()
        if v_clean not in allowed_tones:
            raise ValueError(f"Brand tone must be one of: {', '.join(allowed_tones)}")
        return v_clean

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate store status."""
        if v is None:
            return None

        allowed_statuses = ["active", "suspended", "pending_setup", "uninstalled"]
        v_clean = v.lower().strip()
        if v_clean not in allowed_statuses:
            raise ValueError(f"Status must be one of: {', '.join(allowed_statuses)}")
        return v_clean

    @field_validator("email", "customer_email")
    @classmethod
    def validate_email_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate email address if provided."""
        if v is None or v == "":
            return None

        try:
            validated = validate_email(v, required=False)
            return validated
        except ValidationError as e:
            raise ValueError(f"Invalid email: {e.message}")

    @field_validator("name", "shop_owner")
    @classmethod
    def validate_name_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate and sanitize name fields."""
        if v is None:
            return None

        sanitized = sanitize_string(v, max_length=255, allow_html=False)
        if sanitized is None:
            return None

        sanitized = sanitized.strip()
        if len(sanitized) > 255:
            raise ValueError("Name must not exceed 255 characters")

        return sanitized

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: Optional[str]) -> Optional[str]:
        """Validate timezone string."""
        if v is None or v == "":
            return None

        sanitized = sanitize_string(v.strip(), max_length=50, allow_html=False)
        if not sanitized:
            return None

        if not re.match(r"^[\w/\-+]+$", sanitized):
            raise ValueError("Invalid timezone format")

        return sanitized

    @field_validator("first_sale_amount")
    @classmethod
    def validate_first_sale_amount(cls, v: Optional[float]) -> Optional[float]:
        """Validate first sale amount."""
        if v is None:
            return None

        if not isinstance(v, (int, float)):
            raise ValueError("Amount must be a number")

        if v < 0:
            raise ValueError("Amount cannot be negative")

        if v > 999999.99:
            raise ValueError("Amount exceeds maximum allowed value")

        return round(float(v), 2)


class StoreInDBBase(StoreBase):
    id: UUID
    installed_at: datetime
    created_at: datetime
    onboarding_complete: Optional[bool] = None
    onboarding_step: Optional[str] = None
    uninstalled_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class Store(StoreInDBBase):
    pass
