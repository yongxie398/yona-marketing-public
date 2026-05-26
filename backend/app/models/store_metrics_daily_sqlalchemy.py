"""SQLAlchemy model for store_metrics_daily table

This module provides the ORM model for daily aggregated store metrics.
Used for dashboard analytics and reporting with pre-aggregated data.
"""

from sqlalchemy import Column, Integer, Date, Numeric, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from app.db import Base
from datetime import date
from uuid import UUID as PyUUID


class StoreMetricsDailySQL(Base):
    """SQLAlchemy model for daily store metrics aggregation.
    
    This table stores pre-aggregated daily metrics for fast dashboard queries.
    Data is populated by MetricsAggregationService from source tables.
    
    Primary Key: (store_id, date) - composite key for unique daily metrics per store
    """
    
    __tablename__ = "store_metrics_daily"
    
    # Composite primary key
    store_id = Column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), primary_key=True)
    date = Column(Date, primary_key=True)
    
    # Message metrics
    messages_sent = Column(Integer, default=0, server_default="0", nullable=False)
    emails_sent = Column(Integer, default=0, server_default="0", nullable=False)
    ai_messages_sent = Column(Integer, default=0, server_default="0", nullable=False)

    revenue_attributed = Column(Numeric(12, 2), default=0.00, server_default="0.00", nullable=False)
    billable_revenue = Column(Numeric(12, 2), default=0.00, server_default="0.00", nullable=False)
    net_revenue = Column(Numeric(12, 2), default=0.00, server_default="0.00", nullable=False)
    calculated_fee = Column(Numeric(12, 2), default=0.00, server_default="0.00", nullable=False)

    ai_cost_incurred = Column(Numeric(10, 4), default=0.00, server_default="0.00", nullable=False)

    product_views = Column(Integer, default=0, server_default="0", nullable=False)
    cart_adds = Column(Integer, default=0, server_default="0", nullable=False)
    
    # Indexes for common query patterns
    __table_args__ = (
        Index('idx_store_metrics_date', 'date'),
        Index('idx_store_metrics_store_date', 'store_id', 'date'),
    )
    
    def __repr__(self):
        return (
            f"<StoreMetricsDailySQL(store_id={self.store_id}, date={self.date}, "
            f"messages_sent={self.messages_sent}, revenue_attributed={self.revenue_attributed})>"
        )
    
    @property
    def roi(self) -> float:
        """Calculate ROI for the day (revenue / cost)."""
        if float(self.ai_cost_incurred) > 0:
            return float(self.revenue_attributed) / float(self.ai_cost_incurred)
        return 0.0
    
    @property
    def conversion_rate(self) -> float:
        """Calculate conversion rate (revenue events / messages sent)."""
        if self.messages_sent > 0:
            return (self.cart_adds / self.messages_sent) * 100
        return 0.0
