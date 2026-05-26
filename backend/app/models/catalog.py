# Catalog and Order Management Module
# Handles order processing (products table deprecated - data fetched from Shopify API on demand)

from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID

# Note: Product models removed - product data is now fetched directly from Shopify API
# when needed in the email generation process. The products table has been deprecated.

# API Model - for external integration
class OrderCreateRequest(BaseModel):
    store_id: UUID
    external_customer_id: Optional[str] = None  # External ID from Shopify
    external_order_id: str
    total_amount: Optional[float] = None
    currency: str = "USD"
    ordered_at: Optional[datetime] = None

# Internal Service Model - after lookup/resolution
class OrderCreateInternal(BaseModel):
    store_id: UUID
    customer_id: Optional[UUID] = None  # Internal UUID after lookup
    external_order_id: str
    total_amount: Optional[float] = None
    currency: str = "USD"
    ordered_at: Optional[datetime] = None

# API Model alias for compatibility
class OrderCreate(OrderCreateRequest):
    pass

class OrderUpdate(BaseModel):
    customer_id: Optional[str] = None  # Could be UUID string or external ID
    total_amount: Optional[float] = None
    ordered_at: Optional[datetime] = None

class OrderInDBBase(OrderCreateInternal):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True

class Order(OrderInDBBase):
    pass
