# A/B Testing Experiment Models
# Handles experiment definitions, results, and statistical analysis

from pydantic import BaseModel, Field
from typing import Optional, Literal
from datetime import datetime, timezone
from uuid import UUID, uuid4
import uuid

from sqlalchemy import Column, Integer, String, DateTime, Boolean, Numeric, ForeignKey, Text, Enum
from sqlalchemy.dialects.postgresql import UUID as SQLUUID
from sqlalchemy.orm import relationship
from app.db import Base
import enum


# SQLAlchemy Enum types
class ExperimentStatus(str, enum.Enum):
    DRAFT = "draft"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class PrimaryMetric(str, enum.Enum):
    REVENUE = "revenue"
    CONVERSION_RATE = "conversion_rate"
    AOV = "aov"


# SQLAlchemy Model
class ExperimentSQL(Base):
    __tablename__ = "experiments"
    
    id = Column(SQLUUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    store_id = Column(SQLUUID(as_uuid=True), ForeignKey("stores.id"), nullable=False, index=True)
    
    # Basic Info
    name = Column(String(255), nullable=False)
    description = Column(Text)
    status = Column(String(20), default=ExperimentStatus.DRAFT.value)
    
    # Experiment Configuration
    target_event = Column(String(100), nullable=False)  # e.g., 'cart_abandonment', 'checkout_abandonment'
    traffic_allocation = Column(Integer, default=50)  # Percentage to treatment group (0-100)
    primary_metric = Column(String(20), default=PrimaryMetric.CONVERSION_RATE.value)
    
    # Dates
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    
    # Control Group Statistics
    control_users = Column(Integer, default=0)
    control_conversions = Column(Integer, default=0)
    control_revenue = Column(Numeric(12, 2), default=0)
    
    # Treatment Group Statistics
    treatment_users = Column(Integer, default=0)
    treatment_conversions = Column(Integer, default=0)
    treatment_revenue = Column(Numeric(12, 2), default=0)
    
    # Statistical Analysis (calculated fields)
    lift_percentage = Column(Numeric(5, 2), default=0)  # Percentage lift
    p_value = Column(Numeric(10, 6), default=1.0)  # Statistical significance
    confidence_level = Column(Numeric(5, 2), default=0)  # Confidence percentage
    is_significant = Column(Boolean, default=False)
    
    # Relationships
    # store = relationship("StoreSQL", back_populates="experiments")


# Pydantic Models for API

class ExperimentGroupStats(BaseModel):
    """Statistics for a single experiment group (control or treatment)"""
    users: int = Field(default=0, description="Number of users in the group")
    conversions: int = Field(default=0, description="Number of conversions")
    revenue: float = Field(default=0.0, description="Total revenue generated")
    conversion_rate: float = Field(default=0.0, description="Conversion rate percentage")
    revenue_per_user: float = Field(default=0.0, description="Average revenue per user")


class ExperimentStatistics(BaseModel):
    """Statistical analysis results for an experiment"""
    lift: float = Field(default=0.0, description="Percentage lift of treatment over control")
    p_value: float = Field(default=1.0, description="P-value for statistical significance")
    confidence_level: float = Field(default=0.0, description="Confidence level percentage")
    is_significant: bool = Field(default=False, description="Whether results are statistically significant")


class ExperimentDailyStats(BaseModel):
    """Daily statistics for an experiment"""
    date: str = Field(..., description="Date in ISO format (YYYY-MM-DD)")
    control_revenue: float = Field(default=0.0, description="Control group revenue for the day")
    control_conversions: int = Field(default=0, description="Control group conversions for the day")
    control_users: int = Field(default=0, description="Control group unique users for the day")
    treatment_revenue: float = Field(default=0.0, description="Treatment group revenue for the day")
    treatment_conversions: int = Field(default=0, description="Treatment group conversions for the day")
    treatment_users: int = Field(default=0, description="Treatment group unique users for the day")


class ExperimentTimeSeriesResponse(BaseModel):
    """Time series data for experiment charts"""
    experiment_id: str = Field(..., description="Experiment UUID")
    store_id: str = Field(..., description="Store UUID")
    start_date: str = Field(..., description="Start date of the time series")
    end_date: str = Field(..., description="End date of the time series")
    days: list[ExperimentDailyStats] = Field(default_factory=list, description="Daily statistics")


class ExperimentBase(BaseModel):
    """Base experiment model with common fields"""
    name: str = Field(..., min_length=1, max_length=255, description="Experiment name")
    description: Optional[str] = Field(None, description="Experiment description")
    status: Literal["draft", "running", "paused", "completed", "archived"] = Field(default="draft")
    target_event: str = Field(..., description="Target event type (e.g., cart_abandonment)")
    traffic_allocation: int = Field(default=50, ge=0, le=100, description="Percentage of traffic to treatment group")
    primary_metric: Literal["revenue", "conversion_rate", "aov"] = Field(default="conversion_rate")
    start_date: Optional[datetime] = Field(None, description="When the experiment started")
    end_date: Optional[datetime] = Field(None, description="When the experiment ended (for completed)")


class ExperimentCreate(ExperimentBase):
    """Model for creating a new experiment"""
    store_id: UUID = Field(..., description="Store ID this experiment belongs to")


class ExperimentUpdate(BaseModel):
    """Model for updating an existing experiment"""
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    status: Optional[Literal["draft", "running", "paused", "completed", "archived"]] = None
    traffic_allocation: Optional[int] = Field(None, ge=0, le=100)
    primary_metric: Optional[Literal["revenue", "conversion_rate", "aov"]] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ExperimentStatsUpdate(BaseModel):
    """Model for updating experiment statistics (from data collection)"""
    control_users: Optional[int] = Field(None, ge=0)
    control_conversions: Optional[int] = Field(None, ge=0)
    control_revenue: Optional[float] = Field(None, ge=0)
    treatment_users: Optional[int] = Field(None, ge=0)
    treatment_conversions: Optional[int] = Field(None, ge=0)
    treatment_revenue: Optional[float] = Field(None, ge=0)


class ExperimentInDBBase(ExperimentBase):
    """Base model for experiments returned from database"""
    id: UUID
    store_id: UUID
    created_at: datetime
    updated_at: datetime
    
    # Statistics fields
    control_users: int = 0
    control_conversions: int = 0
    control_revenue: float = 0.0
    treatment_users: int = 0
    treatment_conversions: int = 0
    treatment_revenue: float = 0.0
    lift_percentage: float = 0.0
    p_value: float = 1.0
    confidence_level: float = 0.0
    is_significant: bool = False

    class Config:
        from_attributes = True


class Experiment(ExperimentInDBBase):
    """Full experiment model with computed properties for frontend"""
    
    @property
    def days_running(self) -> int:
        """Calculate days the experiment has been running"""
        if not self.start_date:
            return 0

        # Ensure start_date is timezone-aware
        start = self.start_date
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)

        # Calculate days from start_date to now (or end_date if experiment has ended)
        now = datetime.now(timezone.utc)
        if self.end_date:
            end = self.end_date
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            # Use the earlier of (end_date, now) to calculate actual days running
            end = min(end, now)
        else:
            end = now

        delta = end - start
        return max(0, delta.days)
    
    @property
    def control(self) -> ExperimentGroupStats:
        """Control group statistics as a structured object"""
        users = self.control_users or 0
        conversions = self.control_conversions or 0
        revenue = float(self.control_revenue or 0)
        conversion_rate = (conversions / users * 100) if users > 0 else 0
        revenue_per_user = revenue / users if users > 0 else 0
        
        return ExperimentGroupStats(
            users=users,
            conversions=conversions,
            revenue=revenue,
            conversion_rate=conversion_rate,
            revenue_per_user=revenue_per_user
        )
    
    @property
    def treatment(self) -> ExperimentGroupStats:
        """Treatment group statistics as a structured object"""
        users = self.treatment_users or 0
        conversions = self.treatment_conversions or 0
        revenue = float(self.treatment_revenue or 0)
        conversion_rate = (conversions / users * 100) if users > 0 else 0
        revenue_per_user = revenue / users if users > 0 else 0
        
        return ExperimentGroupStats(
            users=users,
            conversions=conversions,
            revenue=revenue,
            conversion_rate=conversion_rate,
            revenue_per_user=revenue_per_user
        )
    
    @property
    def statistics(self) -> ExperimentStatistics:
        """Statistical analysis results"""
        return ExperimentStatistics(
            lift=float(self.lift_percentage or 0),
            p_value=float(self.p_value or 1.0),
            confidence_level=float(self.confidence_level or 0),
            is_significant=self.is_significant or False
        )


class ExperimentResponse(BaseModel):
    """Experiment response formatted for frontend consumption"""
    id: str
    name: str
    description: Optional[str]
    status: str
    target_event: str
    traffic_allocation: int
    start_date: Optional[str]
    end_date: Optional[str]
    primary_metric: str
    days_running: int
    control: ExperimentGroupStats
    treatment: ExperimentGroupStats
    statistics: ExperimentStatistics
    time_series: Optional[list[ExperimentDailyStats]] = Field(None, description="Optional daily time series data")
    
    @classmethod
    def from_experiment(cls, exp: Experiment, time_series: Optional[list[ExperimentDailyStats]] = None) -> "ExperimentResponse":
        """Create response from Experiment model"""
        return cls(
            id=str(exp.id),
            name=exp.name,
            description=exp.description,
            status=exp.status,
            target_event=exp.target_event,
            traffic_allocation=exp.traffic_allocation,
            start_date=exp.start_date.isoformat() if exp.start_date else None,
            end_date=exp.end_date.isoformat() if exp.end_date else None,
            primary_metric=exp.primary_metric,
            days_running=exp.days_running,
            control=exp.control,
            treatment=exp.treatment,
            statistics=exp.statistics,
            time_series=time_series
        )


class ExperimentListResponse(BaseModel):
    """Response for listing experiments"""
    experiments: list[ExperimentResponse]
    total: int
    running_count: int
    completed_count: int
    total_revenue_lift: float
    average_lift: float


class ExperimentCreateRequest(BaseModel):
    """Request to create a new experiment"""
    name: str
    description: Optional[str] = None
    target_event: str
    traffic_allocation: int = Field(default=50, ge=0, le=100)
    primary_metric: Literal["revenue", "conversion_rate", "aov"] = "conversion_rate"


class ExperimentActionRequest(BaseModel):
    """Request to perform an action on an experiment"""
    action: Literal["start", "pause", "resume", "stop", "archive"]


# Export all models
__all__ = [
    "ExperimentSQL",
    "ExperimentStatus",
    "PrimaryMetric",
    "ExperimentBase",
    "ExperimentCreate",
    "ExperimentUpdate",
    "ExperimentStatsUpdate",
    "ExperimentInDBBase",
    "Experiment",
    "ExperimentResponse",
    "ExperimentListResponse",
    "ExperimentCreateRequest",
    "ExperimentActionRequest",
    "ExperimentGroupStats",
    "ExperimentStatistics",
    "ExperimentDailyStats",
    "ExperimentTimeSeriesResponse",
]
