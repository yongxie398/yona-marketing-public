# Event Processing Module
# Handles behavioral event tracking and processing for the PRD schema

from pydantic import BaseModel, model_validator
from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID
import logging

logger = logging.getLogger(__name__)


# Base model with common fields
class EventBase(BaseModel):
    """Base event model with common fields"""
    external_customer_id: Optional[str] = None  # External ID from Shopify
    event_type: str
    occurred_at: datetime
    payload: Optional[Dict] = None

    class Config:
        from_attributes = True


# API Model - for external integration (accepts both UUID and Shopify numeric ID)
class EventCreateRequest(BaseModel):
    """
    API request model for creating events from frontend/Shopify.
    Accepts flexible formats:
    - external_store_id: Shopify numeric ID (e.g., '99472933152')
    - store_id: Alternative field name for backward compatibility
    - timestamp: Alternative to occurred_at (ISO format with Z suffix supported)
    
    Note: According to PRD spec, external IDs use 'external_' prefix
    """
    external_store_id: Optional[str] = None  # Shopify external store ID
    store_id: Optional[str] = None  # Alternative field name (backward compatibility)
    external_customer_id: Optional[str] = None  # External ID from Shopify
    event_type: str
    occurred_at: Optional[datetime] = None  # Made optional, will use timestamp if not provided
    timestamp: Optional[str] = None  # Alternative field from frontend
    payload: Optional[Dict] = None
    # Additional fields from frontend that we accept but don't store directly
    store_domain: Optional[str] = None
    customer_id: Optional[str] = None  # External customer ID from Shopify
    customer_email: Optional[str] = None
    session_id: Optional[str] = None
    page_url: Optional[str] = None
    user_agent: Optional[str] = None

    @model_validator(mode='before')
    @classmethod
    def parse_and_normalize(cls, data: Any) -> Any:
        """Parse timestamp and normalize field names"""
        if isinstance(data, dict):
            # Normalize store_id -> external_store_id (prefer external_store_id)
            if data.get('external_store_id') is None and data.get('store_id'):
                data['external_store_id'] = data['store_id']
            
            # If occurred_at is missing but timestamp is present, convert it
            if data.get('occurred_at') is None and data.get('timestamp'):
                try:
                    timestamp = data['timestamp']
                    if isinstance(timestamp, str):
                        # Handle ISO format with Z suffix
                        timestamp = timestamp.replace('Z', '+00:00')
                        data['occurred_at'] = datetime.fromisoformat(timestamp)
                except Exception as e:
                    logger.warning(f"Failed to parse timestamp {data.get('timestamp')}: {e}")
                    data['occurred_at'] = datetime.utcnow()
            
            # Ensure occurred_at has a value
            if data.get('occurred_at') is None:
                data['occurred_at'] = datetime.utcnow()
                
        return data
    
    def get_external_store_id(self) -> str:
        """Get the external store ID, raising error if not set"""
        store_id = self.external_store_id or self.store_id
        if not store_id:
            raise ValueError("Either external_store_id or store_id must be provided")
        return store_id

    class Config:
        from_attributes = True


# Internal Service Model - for internal service calls (requires UUID)
class EventCreate(BaseModel):
    """
    Internal event creation model.
    Requires resolved UUIDs - used by database service and internal components.
    """
    store_id: UUID  # Must be resolved UUID
    customer_id: Optional[UUID] = None  # Internal customer UUID (optional)
    external_customer_id: Optional[str] = None  # External ID from Shopify
    event_type: str
    occurred_at: datetime
    payload: Optional[Dict] = None

    class Config:
        from_attributes = True


# Alternative internal model with customer_id as UUID
class EventCreateInternal(BaseModel):
    store_id: UUID
    customer_id: Optional[UUID] = None
    event_type: str
    occurred_at: datetime
    payload: Optional[Dict] = None
    external_event_id: Optional[str] = None

    class Config:
        from_attributes = True


# Database Model - represents DB record
class EventInDBBase(BaseModel):
    id: UUID
    store_id: UUID
    customer_id: Optional[UUID] = None
    event_type: str
    occurred_at: datetime
    payload: Optional[Dict] = None
    external_event_id: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class Event(EventInDBBase):
    """Full event model returned from API"""
    pass
