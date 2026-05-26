from pydantic import BaseModel
from typing import Optional, Dict
from datetime import datetime
from uuid import UUID

class BillingEventBase(BaseModel):
    tenant_id: UUID
    store_id: UUID
    revenue_amount: float
    fee_percentage: float
    free_tier_used: float = 0.0
    billable_revenue: float = 0.0
    plan_type: str = "starter"

class BillingEventCreate(BillingEventBase):
    pass

class BillingEventUpdate(BaseModel):
    revenue_amount: Optional[float] = None
    fee_percentage: Optional[float] = None
    free_tier_used: Optional[float] = None
    billable_revenue: Optional[float] = None
    plan_type: Optional[str] = None

class BillingEventInDBBase(BillingEventBase):
    id: UUID
    billed_at: datetime
    created_at: datetime
    metrics_updated: bool = False

    class Config:
        from_attributes = True

class BillingEvent(BillingEventInDBBase):
    pass
