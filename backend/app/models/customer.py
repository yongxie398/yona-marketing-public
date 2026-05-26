# Customer Management Module
# Handles customer data and related operations for the PRD schema

from pydantic import BaseModel, field_validator, EmailStr
from typing import Optional
from datetime import datetime
from uuid import UUID
import re


class CustomerBase(BaseModel):
    store_id: UUID
    external_customer_id: str
    email: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    email_opt_in: bool = False
    sms_opt_in: bool = False

    @field_validator('email')
    @classmethod
    def validate_email(cls, v):
        """Validate email format if provided"""
        if v is None or v == '':
            return v
        # Simple regex for email validation
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, v):
            raise ValueError(f'Invalid email format: {v}')
        return v.lower().strip()

    @field_validator('phone')
    @classmethod
    def validate_phone(cls, v):
        """Normalize phone number if provided"""
        if v is None or v == '':
            return v
        # Remove common formatting characters
        cleaned = re.sub(r'[\s\-\.\(\)]', '', v)
        # Basic validation - should start with + or be digits
        if not re.match(r'^[\+]?[0-9]+$', cleaned):
            raise ValueError(f'Invalid phone format: {v}')
        return cleaned

    @field_validator('first_name', 'last_name')
    @classmethod
    def validate_name(cls, v):
        """Strip whitespace from names"""
        if v is None:
            return v
        return v.strip()

    @field_validator('external_customer_id')
    @classmethod
    def validate_external_customer_id(cls, v):
        """Ensure external_customer_id is not empty"""
        if not v or not v.strip():
            raise ValueError('external_customer_id cannot be empty')
        return v.strip()


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    email: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    email_opt_in: Optional[bool] = None
    sms_opt_in: Optional[bool] = None

    @field_validator('email')
    @classmethod
    def validate_email(cls, v):
        """Validate email format if provided"""
        if v is None or v == '':
            return v
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, v):
            raise ValueError(f'Invalid email format: {v}')
        return v.lower().strip()

    @field_validator('phone')
    @classmethod
    def validate_phone(cls, v):
        """Normalize phone number if provided"""
        if v is None or v == '':
            return v
        cleaned = re.sub(r'[\s\-\.\(\)]', '', v)
        if not re.match(r'^[\+]?[0-9]+$', cleaned):
            raise ValueError(f'Invalid phone format: {v}')
        return cleaned

    @field_validator('first_name', 'last_name')
    @classmethod
    def validate_name(cls, v):
        """Strip whitespace from names"""
        if v is None:
            return v
        return v.strip()


class CustomerInDBBase(CustomerBase):
    id: UUID
    created_at: datetime
    updated_at: Optional[datetime] = None
    redacted_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class Customer(CustomerInDBBase):
    pass
