"""Store Billing Quota model for cost control in the AI Revenue Agent"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Numeric, func
from sqlalchemy.dialects.postgresql import UUID
from app.db import Base
from datetime import datetime
import uuid


class StoreBillingQuota(Base):
    __tablename__ = "store_billing_quotas"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id = Column(UUID(as_uuid=True), nullable=False)
    monthly_budget = Column(Numeric(10, 2), default=7.50)
    current_monthly_spent = Column(Numeric(10, 4), default=0)
    current_monthly_recovered = Column(Numeric(12, 2), default=0)
    reset_date = Column(DateTime(timezone=True))
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
