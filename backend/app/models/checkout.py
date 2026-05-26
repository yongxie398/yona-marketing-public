# Checkout Module
# Handles checkout/cart abandonment tracking

from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime
from uuid import UUID

# API Model - for external integration
class CheckoutCreateRequest(BaseModel):
    store_id: UUID
    external_customer_id: Optional[str] = None  # External ID from Shopify
    external_checkout_id: str
    cart_contents: List[Dict]  # List of product variants and quantities
    cart_value: float
    currency: str = "USD"
    abandoned_at: Optional[datetime] = None
    recovered_at: Optional[datetime] = None

# Internal Service Model - after lookup/resolution
class CheckoutCreateInternal(BaseModel):
    store_id: UUID
    customer_id: Optional[UUID] = None  # Internal UUID after lookup
    external_checkout_id: str
    cart_contents: List[Dict]  # List of product variants and quantities
    cart_value: float
    currency: str = "USD"
    abandoned_at: Optional[datetime] = None
    recovered_at: Optional[datetime] = None

class CheckoutCreate(CheckoutCreateRequest):
    pass

class CheckoutUpdate(BaseModel):
    abandoned_at: Optional[datetime] = None
    recovered_at: Optional[datetime] = None
    cart_contents: Optional[List[Dict]] = None
    cart_value: Optional[float] = None

class CheckoutInDBBase(CheckoutCreateInternal):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True

class Checkout(CheckoutInDBBase):
    pass