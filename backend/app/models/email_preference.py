"""Email preference models for unsubscribe management"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from app.db import Base
from datetime import datetime
import uuid


class EmailPreference(Base):
    """Customer email preferences for unsubscribe management"""
    __tablename__ = "email_preferences"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id = Column(UUID(as_uuid=True), ForeignKey('customers.id', ondelete='CASCADE'), nullable=False)
    store_id = Column(UUID(as_uuid=True), ForeignKey('stores.id', ondelete='CASCADE'), nullable=False)
    
    cart_abandonment = Column(Boolean, default=True)
    browse_abandonment = Column(Boolean, default=True)
    post_purchase = Column(Boolean, default=True)
    repeat_purchase = Column(Boolean, default=True)
    marketing = Column(Boolean, default=True)
    
    all_marketing = Column(Boolean, default=True)
    unsubscribed_at = Column(DateTime(timezone=True))
    
    unsubscribe_reason = Column(Text)
    unsubscribe_source = Column(String(50))
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        UniqueConstraint('customer_id', 'store_id', name='unique_customer_store_preferences'),
    )


class UnsubscribeLog(Base):
    """Log of all unsubscribe events for compliance"""
    __tablename__ = "unsubscribe_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id = Column(UUID(as_uuid=True), nullable=False)
    store_id = Column(UUID(as_uuid=True), nullable=False)
    
    action = Column(String(20), nullable=False)
    source = Column(String(50), nullable=False)
    ip_address = Column(String(45))
    user_agent = Column(Text)
    
    previous_preferences = Column(Text)
    new_preferences = Column(Text)
    
    reason = Column(Text)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
