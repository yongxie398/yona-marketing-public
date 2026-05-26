# AI Decision Engine Module
# Handles AI context creation and decision making

from pydantic import BaseModel
from typing import Optional, Dict
from datetime import datetime
from uuid import UUID

# API Model - for external integration
class AIContextCreateRequest(BaseModel):
    store_id: UUID
    external_customer_id: str  # External ID from Shopify
    trigger_event_id: UUID
    context_payload: Optional[Dict] = None

# Internal Service Model - after lookup/resolution
class AIContextCreateInternal(BaseModel):
    store_id: UUID
    customer_id: Optional[UUID] = None  # Internal UUID after lookup
    trigger_event_id: Optional[UUID] = None  # Optional - can be None for system-triggered campaigns
    context_payload: Optional[Dict] = None

class AIContextCreate(AIContextCreateRequest):
    pass

class AIContextInDBBase(AIContextCreateInternal):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True

class AIContext(AIContextInDBBase):
    pass

class AIDecisionBase(BaseModel):
    context_id: UUID
    customer_id: Optional[UUID] = None
    customer_email: Optional[str] = None
    customer_name: Optional[str] = None
    decision_type: str
    campaign_type: str
    channel: str = "email"
    scheduled_at: Optional[datetime] = None
    decision_reason: Optional[str] = None

class AIDecisionCreate(AIDecisionBase):
    pass

class AIDecisionInDBBase(AIDecisionBase):
    id: UUID
    store_id: UUID
    created_at: datetime

class AIDecision(AIDecisionInDBBase):
    pass
