# Communication Module
# Handles message creation, delivery tracking, and content templates

from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID

# API Model - for external integration
class MessageCreateRequest(BaseModel):
    store_id: UUID
    external_customer_id: str  # External ID from Shopify
    decision_id: UUID
    channel: str = "email"
    status: str = "pending"  # pending, sent, delivered, opened, clicked, failed
    sent_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    opened_at: Optional[datetime] = None
    clicked_at: Optional[datetime] = None
    error_details: Optional[str] = None
    message_id: Optional[str] = None  # External message ID from email provider
    subject: Optional[str] = None
    content: Optional[str] = None
    content_template_id: Optional[UUID] = None
    campaign_type: Optional[str] = None
    is_ai_generated: Optional[bool] = True

# Internal Service Model - after lookup/resolution
class MessageCreateInternal(BaseModel):
    store_id: UUID
    customer_id: UUID  # Internal UUID after lookup
    decision_id: UUID
    channel: str = "email"
    status: str = "pending"  # pending, sent, delivered, opened, clicked, failed
    sent_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    opened_at: Optional[datetime] = None
    clicked_at: Optional[datetime] = None
    error_details: Optional[str] = None
    message_id: Optional[str] = None  # External message ID from email provider
    subject: Optional[str] = None
    content: Optional[str] = None
    content_template_id: Optional[UUID] = None  # Reference to content template used
    campaign_type: Optional[str] = None  # Type of campaign (checkout_abandonment, cart_abandonment, etc.)
    is_ai_generated: Optional[bool] = True  # Whether message was AI-generated or static template

class MessageCreate(MessageCreateRequest):
    pass

class MessageInDBBase(MessageCreateInternal):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True

class Message(MessageInDBBase):
    pass

class ContentTemplateBase(BaseModel):
    campaign_type: str
    subject_tpl: str
    body_tpl: str

class ContentTemplateCreate(ContentTemplateBase):
    pass

class ContentTemplateInDBBase(ContentTemplateBase):
    id: UUID

    class Config:
        from_attributes = True

class ContentTemplate(ContentTemplateInDBBase):
    pass