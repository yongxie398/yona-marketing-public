"""
Tracking Models for Click Tracking and Attribution

This module defines database models for:
- tracking_links: Stores tracking link metadata
- click_events: Stores individual click events
- attribution_events: Stores revenue attribution data
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID, uuid4


class TrackingLinkBase(BaseModel):
    """Base model for tracking links"""
    store_id: UUID
    email_id: UUID  # Message ID
    customer_id: UUID
    campaign_type: str
    product_id: Optional[str] = None  # For product recommendation links
    target_url: str
    link_type: str = "order"  # order, product, review, recommendation
    created_at: datetime = Field(default_factory=lambda: datetime.utcnow())


class TrackingLinkCreate(TrackingLinkBase):
    """Model for creating tracking links"""
    pass


class TrackingLinkInDB(TrackingLinkBase):
    """Model for tracking links in database"""
    id: UUID = Field(default_factory=uuid4)

    class Config:
        from_attributes = True


class TrackingLink(TrackingLinkInDB):
    """Full tracking link model"""
    pass


class ClickEventBase(BaseModel):
    """Base model for click events"""
    tracking_id: UUID  # Reference to tracking_links.id
    clicked_at: datetime = Field(default_factory=lambda: datetime.utcnow())
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    referrer: Optional[str] = None


class ClickEventCreate(ClickEventBase):
    """Model for creating click events"""
    pass


class ClickEventInDB(ClickEventBase):
    """Model for click events in database"""
    id: UUID = Field(default_factory=uuid4)

    class Config:
        from_attributes = True


class ClickEvent(ClickEventInDB):
    """Full click event model"""
    pass


class AttributionEventBase(BaseModel):
    """Base model for attribution events"""
    store_id: UUID
    customer_id: UUID
    message_id: UUID
    click_event_id: UUID
    order_id: str  # External order ID from Shopify
    order_amount: float
    attributed_at: datetime = Field(default_factory=lambda: datetime.utcnow())
    attribution_window_days: int = 7  # Days between click and order


class AttributionEventCreate(AttributionEventBase):
    """Model for creating attribution events"""
    pass


class AttributionEventInDB(AttributionEventBase):
    """Model for attribution events in database"""
    id: UUID = Field(default_factory=uuid4)

    class Config:
        from_attributes = True


class AttributionEvent(AttributionEventInDB):
    """Full attribution event model"""
    pass


class TrackingMetrics(BaseModel):
    """Metrics for tracking performance"""
    store_id: UUID
    campaign_type: str
    emails_sent: int = 0
    emails_clicked: int = 0
    ctr_percentage: float = 0.0
    attributed_revenue: float = 0.0
    conversions: int = 0
    period_start: datetime
    period_end: datetime


class RecommendationClick(BaseModel):
    """Model for tracking recommendation clicks"""
    tracking_link_id: UUID
    product_id: str
    product_title: str
    clicked_at: datetime = Field(default_factory=lambda: datetime.utcnow())


class PostPurchaseCampaignSettings(BaseModel):
    """Settings for post-purchase campaign"""
    store_id: UUID
    enabled: bool = True
    delay_days: int = 1  # Changed from 7 to 1 day per PRD
    enable_recommendations: bool = True
    enable_review_cta: bool = True
    max_recommendations: int = 3
    created_at: datetime = Field(default_factory=lambda: datetime.utcnow())
    updated_at: datetime = Field(default_factory=lambda: datetime.utcnow())
