# Email Delivery Logs Module
# Handles email delivery tracking and status monitoring

from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID

class EmailDeliveryLogBase(BaseModel):
    message_id: UUID
    delivered: bool = False
    opened: bool = False
    clicked: bool = False
    unsubscribed: bool = False

class EmailDeliveryLogCreate(EmailDeliveryLogBase):
    pass

class EmailDeliveryLogUpdate(BaseModel):
    delivered: Optional[bool] = None
    opened: Optional[bool] = None
    clicked: Optional[bool] = None
    unsubscribed: Optional[bool] = None

class EmailDeliveryLogInDBBase(EmailDeliveryLogBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True

class EmailDeliveryLog(EmailDeliveryLogInDBBase):
    pass