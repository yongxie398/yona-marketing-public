# Analytics and Attribution Module
# Handles revenue attribution, metrics, and analytics reporting

from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Column, Integer, String, DateTime, Boolean, Numeric, ForeignKey
from sqlalchemy.dialects.postgresql import UUID as SQLUUID
from sqlalchemy.orm import relationship
from app.db import Base


class RevenueAttributionSQL(Base):
    __tablename__ = "revenue_attributions"
    
    id = Column(SQLUUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    order_id = Column(SQLUUID(as_uuid=True))
    message_id = Column(SQLUUID(as_uuid=True))
    customer_id = Column(SQLUUID(as_uuid=True))
    attributed_amount = Column(Numeric(12, 2))               # Amount attributed to AI
    attribution_model = Column(String(50), default="last_ai_touch")
    attribution_window_days = Column(Integer, default=7)     # Attribution window
    attribution_reason = Column(String)                       # Explanation for audit trail
    is_billable = Column(Boolean, default=True)              # Whether this can be billed
    attributed_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    
# Pydantic models remain for API

class RevenueAttributionBase(BaseModel):
    order_id: UUID
    message_id: Optional[UUID] = None
    attributed_amount: float
    attribution_model: str = "last_ai_touch"
    attributed_at: datetime

class RevenueAttributionCreate(RevenueAttributionBase):
    pass

class RevenueAttributionInDBBase(RevenueAttributionBase):
    id: UUID

    class Config:
        from_attributes = True

class RevenueAttribution(RevenueAttributionInDBBase):
    pass

# Response Models for API
class SuccessResponse(BaseModel):
    success: bool
    message: str
    data: Optional[dict] = None

class ErrorResponse(BaseModel):
    success: bool = False
    error: str
    details: Optional[str] = None

class AnalyticsOverview(BaseModel):
    metrics: dict
    period: str
    generated_at: str

class DatabaseStatus(BaseModel):
    database_health: dict
    table_counts: dict
    schema_version: str
    last_updated: str
