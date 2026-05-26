# Store Metrics Daily Module
# Handles daily aggregated metrics for stores

from pydantic import BaseModel
from typing import Optional
from datetime import datetime, date
from uuid import UUID

class StoreMetricsDailyBase(BaseModel):
    store_id: UUID
    date: date
    messages_sent: int = 0
    revenue_attributed: float = 0.0

class StoreMetricsDailyCreate(StoreMetricsDailyBase):
    pass

class StoreMetricsDailyUpdate(BaseModel):
    messages_sent: Optional[int] = None
    revenue_attributed: Optional[float] = None

class StoreMetricsDailyInDBBase(StoreMetricsDailyBase):
    # Composite primary key handled at database level
    class Config:
        from_attributes = True

class StoreMetricsDaily(StoreMetricsDailyInDBBase):
    pass