"""SQLAlchemy Store model for the AI Revenue Agent"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Numeric, ForeignKey, JSON, func
from sqlalchemy.dialects.postgresql import UUID
from app.db import Base
from datetime import datetime, timezone
import uuid


def _default_frequency_caps():
    from app.core.config import settings
    return {"daily": settings.DEFAULT_FREQUENCY_CAPS_DAILY, "weekly": settings.DEFAULT_FREQUENCY_CAPS_WEEKLY}


class Store(Base):
    __tablename__ = "stores"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True))
    platform = Column(String(50), default="shopify")
    platform_store_id = Column(String(255))
    domain = Column(String(255))
    currency = Column(String(3), default="USD")
    brand_tone = Column(String(50), default="friendly")
    onboarding_complete = Column(Boolean, default=False)
    onboarding_step = Column(String(50), default=None)
    status = Column(String(20), default="active")
    installed_at = Column(DateTime(timezone=True), server_default=func.now())
    frequency_caps = Column(JSON, default=_default_frequency_caps)
    paused = Column(Boolean, default=False)
    config_updated_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    name = Column(String(255))
    access_token = Column(String(500))
    shopify_access_token_expires_at = Column(DateTime(timezone=True))
    shopify_refresh_token = Column(String(500))
    shopify_refresh_token_expires_at = Column(DateTime(timezone=True))
    token_needs_reauth = Column(Boolean, default=False)
    hmac_secret = Column(String(500))
    # Store contact and settings
    email = Column(String(255))
    customer_email = Column(String(255))
    timezone = Column(String(50))
    myshopify_domain = Column(String(255))
    shop_owner = Column(String(255))
    money_format = Column(String(50))
    plan_display_name = Column(String(100))
    # First sale celebration tracking
    first_sale_recovered = Column(Boolean, default=False)
    first_sale_celebration_shown = Column(Boolean, default=False)
    first_sale_amount = Column(Numeric(10, 2), default=0)
    first_sale_customer_name = Column(String(255), default="Customer")
    first_sale_recovery_time = Column(String(100), default="Just now")
    first_sale_campaign = Column(String(100), default="Cart Recovery")
    first_sale_recovered_at = Column(DateTime(timezone=True))
    first_sale_celebration_shown_at = Column(DateTime(timezone=True))
    checkout_settings_verified_at = Column(DateTime(timezone=True))
    uninstalled_at = Column(DateTime(timezone=True))
