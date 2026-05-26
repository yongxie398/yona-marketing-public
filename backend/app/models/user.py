"""User models with comprehensive input validation.

This module provides Pydantic models for user data with built-in validation
for email addresses, passwords, and other user-related fields.
"""

from pydantic import BaseModel, field_validator, EmailStr, ConfigDict
from typing import Optional
from datetime import datetime
from uuid import UUID
import re

from app.core.validation import (
    validate_email,
    validate_password_strength,
    sanitize_string,
    ValidationError,
)


class UserBase(BaseModel):
    """Base user model with common fields."""

    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    is_active: bool = True
    role: str = "user"  # user, admin, owner

    model_config = ConfigDict(from_attributes=True)

    @field_validator("email")
    @classmethod
    def validate_email_field(cls, v: str) -> str:
        """Validate and normalize email address."""
        if not v:
            raise ValueError("Email is required")

        try:
            validated = validate_email(v, required=True)
            return validated if validated else v.lower().strip()
        except ValidationError as e:
            raise ValueError(f"Invalid email: {e.message}")

    @field_validator("first_name", "last_name")
    @classmethod
    def validate_name_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate and sanitize name fields."""
        if v is None:
            return None

        # Sanitize the name
        sanitized = sanitize_string(v, max_length=100, allow_html=False)
        if sanitized is None:
            return None

        # Check for valid characters (letters, spaces, hyphens, apostrophes)
        if not re.match(r"^[\w\s\-\']+$", sanitized, re.UNICODE):
            raise ValueError("Name contains invalid characters")

        # Check length after stripping
        sanitized = sanitized.strip()
        if len(sanitized) < 1:
            return None
        if len(sanitized) > 100:
            raise ValueError("Name must not exceed 100 characters")

        return sanitized

    @field_validator("phone")
    @classmethod
    def validate_phone_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate and normalize phone number."""
        if v is None or v == "":
            return None

        # Remove common formatting characters
        cleaned = re.sub(r"[\s\-\.\(\)]", "", v)

        # Basic validation - should start with + or be digits
        if not re.match(r"^[\+]?[0-9]+$", cleaned):
            raise ValueError("Invalid phone number format")

        # Check length (reasonable range for international numbers)
        if len(cleaned) < 7 or len(cleaned) > 20:
            raise ValueError("Phone number length is invalid")

        return cleaned

    @field_validator("role")
    @classmethod
    def validate_role_field(cls, v: str) -> str:
        """Validate user role."""
        allowed_roles = ["user", "admin", "owner", "support", "billing_admin"]
        v = v.lower().strip()
        if v not in allowed_roles:
            raise ValueError(f"Role must be one of: {', '.join(allowed_roles)}")
        return v


class UserCreate(UserBase):
    """User creation model with password validation."""

    password: str

    @field_validator("password")
    @classmethod
    def validate_password_field(cls, v: str) -> str:
        """Validate password strength."""
        if not v:
            raise ValueError("Password is required")

        try:
            validate_password_strength(v)
        except ValidationError as e:
            raise ValueError(f"Password validation failed: {e.message}")

        return v


class UserUpdate(BaseModel):
    """User update model - only allows updating specific fields."""

    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("first_name", "last_name")
    @classmethod
    def validate_name_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate and sanitize name fields."""
        if v is None:
            return None

        sanitized = sanitize_string(v, max_length=100, allow_html=False)
        if sanitized is None:
            return None

        if not re.match(r"^[\w\s\-\']+$", sanitized, re.UNICODE):
            raise ValueError("Name contains invalid characters")

        sanitized = sanitized.strip()
        if len(sanitized) < 1:
            return None
        if len(sanitized) > 100:
            raise ValueError("Name must not exceed 100 characters")

        return sanitized

    @field_validator("phone")
    @classmethod
    def validate_phone_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate and normalize phone number."""
        if v is None or v == "":
            return None

        cleaned = re.sub(r"[\s\-\.\(\)]", "", v)

        if not re.match(r"^[\+]?[0-9]+$", cleaned):
            raise ValueError("Invalid phone number format")

        if len(cleaned) < 7 or len(cleaned) > 20:
            raise ValueError("Phone number length is invalid")

        return cleaned


class UserPasswordChange(BaseModel):
    """Model for password change requests."""

    current_password: str
    new_password: str

    @field_validator("current_password")
    @classmethod
    def validate_current_password(cls, v: str) -> str:
        """Validate current password is provided."""
        if not v or len(v.strip()) == 0:
            raise ValueError("Current password is required")
        return v.strip()

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        """Validate new password strength."""
        if not v:
            raise ValueError("New password is required")

        try:
            validate_password_strength(v)
        except ValidationError as e:
            raise ValueError(f"Password validation failed: {e.message}")

        return v


class UserPasswordReset(BaseModel):
    """Model for password reset requests."""

    email: str

    @field_validator("email")
    @classmethod
    def validate_email_field(cls, v: str) -> str:
        """Validate email address."""
        if not v:
            raise ValueError("Email is required")

        try:
            validated = validate_email(v, required=True)
            return validated if validated else v.lower().strip()
        except ValidationError as e:
            raise ValueError(f"Invalid email: {e.message}")


class UserPasswordResetConfirm(BaseModel):
    """Model for password reset confirmation."""

    token: str
    new_password: str

    @field_validator("token")
    @classmethod
    def validate_token(cls, v: str) -> str:
        """Validate reset token."""
        if not v or len(v.strip()) == 0:
            raise ValueError("Reset token is required")
        # Tokens are typically UUIDs or secure random strings
        if len(v) < 32:
            raise ValueError("Invalid reset token format")
        return v.strip()

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        """Validate new password strength."""
        if not v:
            raise ValueError("New password is required")

        try:
            validate_password_strength(v)
        except ValidationError as e:
            raise ValueError(f"Password validation failed: {e.message}")

        return v


class UserInDBBase(UserBase):
    """Base model for user data from database."""

    id: UUID
    created_at: datetime
    updated_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None
    email_verified_at: Optional[datetime] = None


class User(UserInDBBase):
    """Full user model for API responses."""
    pass


class UserLogin(BaseModel):
    """User login model."""

    email: str
    password: str

    @field_validator("email")
    @classmethod
    def validate_email_field(cls, v: str) -> str:
        """Validate email address."""
        if not v:
            raise ValueError("Email is required")

        try:
            validated = validate_email(v, required=True)
            return validated if validated else v.lower().strip()
        except ValidationError as e:
            raise ValueError(f"Invalid email: {e.message}")

    @field_validator("password")
    @classmethod
    def validate_password_field(cls, v: str) -> str:
        """Validate password is provided."""
        if not v or len(v.strip()) == 0:
            raise ValueError("Password is required")
        return v
