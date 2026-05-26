"""SQLAlchemy Tenant model for the AI Revenue Agent"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Numeric, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID
from app.db import Base
from datetime import datetime
import uuid


class Tenant(Base):
    __tablename__ = "tenants"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255))
    plan = Column(String(50), default="free")
    status = Column(String(20), default="active")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
