"""Billing-related models for the AI Revenue Agent with input validation."""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Numeric, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from app.db import Base
from datetime import datetime
import uuid

from pydantic import BaseModel, field_validator, ConfigDict
from typing import Optional
from uuid import UUID as PydanticUUID
import re

from app.core.validation import (
    validate_uuid,
    validate_amount,
    sanitize_string,
    ValidationError,
)


# SQLAlchemy Models (Database)

class Plan(Base):
    __tablename__ = "plans"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    slug = Column(String(100), unique=True, nullable=False)
    description = Column(Text)
    price_monthly = Column(Numeric(10, 2), default=0)  # $0 for Starter, $29 for Growth
    price_annually = Column(Numeric(10, 2), nullable=True)
    revenue_share_percentage = Column(Numeric(5, 2), nullable=False)  # 2.5% for Starter, 1.5% for Growth
    # V1 Simplified: No recurring free tier - first month free for Starter instead
    first_month_free = Column(Boolean, default=False)  # true for Starter

    # Free tier configuration (separate from first month free)
    has_free_tier = Column(Boolean, default=False)  # true for Starter, false for Growth
    free_tier_amount = Column(Numeric(12, 2), default=0.0)  # $200 for Starter, $0 for Growth

    # AI configuration
    ai_budget_monthly = Column(Numeric(10, 2), default=7.50)
    ai_messages_limit = Column(Integer, default=20)  # NULL for unlimited (Growth), 500 for Starter

    is_active = Column(Boolean, default=True)
    is_recommended = Column(Boolean, default=False)
    features = Column(Text)
    capped_amount = Column(Numeric(10, 2), default=500.00)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id = Column(UUID(as_uuid=True), nullable=False)
    plan_id = Column(UUID(as_uuid=True), nullable=False)
    shopify_subscription_id = Column(String(255))
    shopify_recurring_charge_id = Column(String(255))
    shopify_line_item_id = Column(String(255))
    shopify_capped_amount = Column(Numeric(10, 2), nullable=True)
    shopify_balance_used = Column(Numeric(10, 2), nullable=True)
    status = Column(String(20), default="pending")
    billing_cycle = Column(String(20), default="monthly")
    current_period_start = Column(DateTime)
    current_period_end = Column(DateTime)
    cancelled_at = Column(DateTime)

    # Billing Engine V1: Shopify status tracking
    shopify_status = Column(String(50), nullable=True)
    
    # Billing Engine V1: First month free tracking
    # Set once on first subscription, never changes on plan switches
    original_subscription_started_at = Column(DateTime, nullable=True)

    # Pause fields
    pause_start = Column(DateTime, nullable=True)
    pause_end = Column(DateTime, nullable=True)
    # Plan change scheduling fields
    scheduled_plan_id = Column(UUID(as_uuid=True), nullable=True)  # Plan to change to
    scheduled_change_date = Column(DateTime, nullable=True)  # When to apply the change
    # Pending cancellation tracking - fields are cleared only after Shopify approval
    pending_cancellation = Column(Boolean, default=False)  # True when cancellation is awaiting approval
    pending_cancellation_created_at = Column(DateTime, nullable=True)  # When cancellation was requested
    # Pending downgrade tracking - fields are set only after Shopify approval
    pending_downgrade = Column(Boolean, default=False)  # True when downgrade is awaiting approval
    pending_downgrade_plan_id = Column(UUID(as_uuid=True), nullable=True)  # Plan to downgrade to
    pending_downgrade_created_at = Column(DateTime, nullable=True)  # When downgrade was requested
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id = Column(UUID(as_uuid=True), nullable=False)
    subscription_id = Column(UUID(as_uuid=True))

    shopify_usage_charge_id = Column(String(255))
    shopify_recurring_charge_id = Column(String(255))
    shopify_billing_on = Column(DateTime)

    # NEW: Track when Shopify actually bills the merchant
    shopify_billing_period_end = Column(DateTime, nullable=True)  # End of billing period when merchant will be billed
    shopify_billed_at = Column(DateTime, nullable=True)  # When Shopify actually billed the merchant
    shopify_invoice_id = Column(String(255), nullable=True)  # Shopify's invoice ID

    number = Column(String(50), unique=True, nullable=False)
    status = Column(String(20), default="pending")
    amount = Column(Numeric(10, 2), nullable=False)
    currency = Column(String(3), default="USD")
    description = Column(Text)

    order_reference = Column(String(255))
    recovered_amount = Column(Numeric(12, 2))
    fee_percentage = Column(Numeric(5, 2))
    invoice_type = Column(String(20), default="event")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class BillingEvent(Base):
    __tablename__ = "billing_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False)
    store_id = Column(UUID(as_uuid=True), nullable=False)
    order_id = Column(UUID(as_uuid=True))
    message_id = Column(UUID(as_uuid=True))
    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=True)  # Link to invoice
    revenue_amount = Column(Numeric(12, 2), nullable=False)
    fee_percentage = Column(Numeric(5, 2), nullable=False)
    calculated_fee = Column(Numeric(12, 2), nullable=False)
    free_tier_used = Column(Numeric(12, 2), default=0)  # Amount of free tier consumed
    billable_revenue = Column(Numeric(12, 2), default=0)  # Revenue that generates fees
    plan_type = Column(String(20), default="starter")
    plan_id = Column(UUID(as_uuid=True), ForeignKey("plans.id"), nullable=True)
    attribution_window_days = Column(Integer, default=7)
    billing_status = Column(String(20), default="pending")
    billed_at = Column(DateTime(timezone=True), server_default=func.now())
    # Order date for accurate daily metrics aggregation (revenue attributed to order date, not processing date)
    ordered_at = Column(DateTime, nullable=True)
    # Retry tracking fields
    retry_count = Column(Integer, default=0)
    last_retry_at = Column(DateTime, nullable=True)
    shopify_usage_charge_id = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    metrics_updated = Column(Boolean, default=False)


class StoreBillingSummary(Base):
    __tablename__ = "store_billing_summaries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id = Column(UUID(as_uuid=True), nullable=False)
    billing_period_start = Column(DateTime, nullable=False)
    billing_period_end = Column(DateTime, nullable=False)

    total_recovered_revenue = Column(Numeric(12, 2), default=0)
    free_tier_remaining = Column(Numeric(12, 2), default=200)
    billable_revenue = Column(Numeric(12, 2), default=0)
    calculated_fee = Column(Numeric(12, 2), default=0)

    ai_messages_sent = Column(Integer, default=0)
    ai_cost_incurred = Column(Numeric(10, 4), default=0)
    emails_sent = Column(Integer, default=0)

    status = Column(String(20), default="open")
    invoice_id = Column(UUID(as_uuid=True))
    first_month_free_active = Column(Boolean, default=False)
    fee_percentage = Column(Numeric(5, 2), default=2.50)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RefundRequest(Base):
    """Refund requests from merchants"""
    __tablename__ = "refund_requests"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id = Column(UUID(as_uuid=True), ForeignKey("stores.id"), nullable=False)
    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False)

    # Refund Details
    amount_requested = Column(Numeric(10, 2), nullable=False)
    amount_approved = Column(Numeric(10, 2))
    currency = Column(String(3), default="USD")

    # Reason & Classification
    reason_category = Column(String(50))  # billing_error, service_issue, dissatisfaction, etc.
    reason_details = Column(Text)

    # Status Tracking
    status = Column(String(20), default="pending")  # pending, approved, rejected, processing, completed
    eligibility_status = Column(String(20))  # auto_eligible, manual_review, ineligible

    # Shopify Integration
    shopify_refund_id = Column(String(255))  # For tracking in Shopify (legacy field)
    shopify_credit_id = Column(String(255))  # Shopify App Credit ID when credit is created

    # Admin Review
    admin_notes = Column(Text)  # Internal notes for admin reference

    # Audit Trail
    # Note: ForeignKey constraints removed from ORM model because the users table
    # doesn't have a SQLAlchemy ORM model defined. Constraints are enforced at DB level.
    requested_by = Column(UUID(as_uuid=True))
    reviewed_by = Column(UUID(as_uuid=True))
    reviewed_at = Column(DateTime)
    completed_at = Column(DateTime)
    processed_at = Column(DateTime)  # When the refund was processed (credit created)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RefundPolicy(Base):
    """Refund policy configuration per plan"""
    __tablename__ = "refund_policies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plan_slug = Column(String(50), nullable=False)  # starter, growth

    # Policy Rules
    auto_refund_days = Column(Integer, default=14)  # Days for automatic refund
    auto_refund_max_amount = Column(Numeric(10, 2), default=100.00)
    prorated_refund_enabled = Column(Boolean, default=True)

    is_active = Column(Boolean, default=True)
    effective_from = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    effective_to = Column(DateTime(timezone=True))

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class CancellationRequest(Base):
    """Subscription cancellation requests with survey data"""
    __tablename__ = "cancellation_requests"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id = Column(UUID(as_uuid=True), ForeignKey("stores.id"), nullable=False)
    subscription_id = Column(UUID(as_uuid=True), ForeignKey("subscriptions.id"), nullable=False)

    # Cancellation Details
    reason_category = Column(String(50))  # pricing, value, technical, competitor, etc.
    reason_details = Column(Text)
    experience_rating = Column(Integer)  # 1-5
    nps_score = Column(Integer)  # 0-10

    # Status
    status = Column(String(20), default="pending")  # pending, processed, reversed
    effective_date = Column(DateTime)  # When cancellation takes effect

    # Retention Offer
    retention_offer_shown = Column(Boolean, default=False)
    retention_offer_accepted = Column(Boolean, default=False)
    retention_offer_type = Column(String(50))  # switch_to_free, pause, discount
    survey_skipped = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    processed_at = Column(DateTime(timezone=True))
    # Note: ForeignKey constraint removed - see RefundRequest comment above
    processed_by = Column(UUID(as_uuid=True))


# Pydantic Models (API Validation)

class PlanBase(BaseModel):
    """Base plan model with validation."""
    name: str
    slug: str
    description: Optional[str] = None
    price_monthly: float = 0.0
    price_annually: Optional[float] = None
    revenue_share_percentage: float = 0.0
    first_month_free: bool = False
    has_free_tier: bool = False
    free_tier_amount: float = 0.0
    ai_budget_monthly: float = 7.50
    ai_messages_limit: Optional[int] = 20
    is_active: bool = True
    is_recommended: bool = False
    features: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate plan name."""
        if not v or not v.strip():
            raise ValueError("Plan name is required")

        sanitized = sanitize_string(v.strip(), max_length=100, allow_html=False)
        if not sanitized:
            raise ValueError("Plan name cannot be empty")

        if len(sanitized) < 2:
            raise ValueError("Plan name must be at least 2 characters")

        return sanitized

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        """Validate plan slug."""
        if not v or not v.strip():
            raise ValueError("Plan slug is required")

        v = v.strip().lower()

        # Slug should only contain lowercase letters, numbers, and hyphens
        if not re.match(r"^[a-z0-9\-]+$", v):
            raise ValueError("Slug can only contain lowercase letters, numbers, and hyphens")

        if len(v) < 2 or len(v) > 100:
            raise ValueError("Slug must be between 2 and 100 characters")

        return v

    @field_validator("price_monthly", "free_tier_amount")
    @classmethod
    def validate_amount_field(cls, v: float) -> float:
        """Validate monetary amounts."""
        try:
            validated = validate_amount(v, min_value=0.0, max_value=999999.99, required=True)
            return validated if validated is not None else 0.0
        except ValidationError as e:
            raise ValueError(f"Invalid amount: {e.message}")

    @field_validator("revenue_share_percentage")
    @classmethod
    def validate_percentage(cls, v: float) -> float:
        """Validate percentage value."""
        if v < 0 or v > 100:
            raise ValueError("Percentage must be between 0 and 100")
        return round(v, 2)


class PlanCreate(PlanBase):
    pass


class PlanUpdate(BaseModel):
    """Plan update model."""
    name: Optional[str] = None
    description: Optional[str] = None
    price_monthly: Optional[float] = None
    revenue_share_percentage: Optional[float] = None
    first_month_free: Optional[bool] = None
    has_free_tier: Optional[bool] = None
    free_tier_amount: Optional[float] = None
    is_active: Optional[bool] = None
    is_recommended: Optional[bool] = None
    features: Optional[str] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        """Validate plan name."""
        if v is None:
            return None

        sanitized = sanitize_string(v.strip(), max_length=100, allow_html=False)
        if not sanitized:
            raise ValueError("Plan name cannot be empty")

        if len(sanitized) < 2:
            raise ValueError("Plan name must be at least 2 characters")

        return sanitized

    @field_validator("price_monthly", "free_tier_amount")
    @classmethod
    def validate_amount_field(cls, v: Optional[float]) -> Optional[float]:
        """Validate monetary amounts."""
        if v is None:
            return None

        try:
            validated = validate_amount(v, min_value=0.0, max_value=999999.99, required=True)
            return validated
        except ValidationError as e:
            raise ValueError(f"Invalid amount: {e.message}")

    @field_validator("revenue_share_percentage")
    @classmethod
    def validate_percentage(cls, v: Optional[float]) -> Optional[float]:
        """Validate percentage value."""
        if v is None:
            return None

        if v < 0 or v > 100:
            raise ValueError("Percentage must be between 0 and 100")
        return round(v, 2)


class PlanInDB(PlanBase):
    id: PydanticUUID
    created_at: datetime
    updated_at: datetime


class SubscriptionBase(BaseModel):
    """Base subscription model with validation."""
    store_id: PydanticUUID
    plan_id: PydanticUUID
    shopify_subscription_id: Optional[str] = None
    shopify_recurring_charge_id: Optional[str] = None
    shopify_line_item_id: Optional[str] = None
    status: str = "active"
    billing_cycle: str = "monthly"

    model_config = ConfigDict(from_attributes=True)

    @field_validator("store_id", "plan_id")
    @classmethod
    def validate_uuid_field(cls, v: PydanticUUID) -> PydanticUUID:
        """Validate UUID fields."""
        if v is None:
            raise ValueError("ID is required")
        return v

    @field_validator("shopify_subscription_id", "shopify_recurring_charge_id", "shopify_line_item_id")
    @classmethod
    def validate_shopify_id(cls, v: Optional[str]) -> Optional[str]:
        """Validate Shopify IDs and strip GID prefixes."""
        if v is None or v == "":
            return None

        sanitized = sanitize_string(v.strip(), max_length=255, allow_html=False)
        if not sanitized:
            return None

        # Strip gid://shopify/AppSubscription/ prefix if present
        # Use a loop to handle corrupted data with multiple prefixes
        prefix = "gid://shopify/AppSubscription/"
        while sanitized.startswith(prefix):
            sanitized = sanitized[len(prefix):]

        # Also strip gid://shopify/AppSubscriptionLineItem/ prefix for line item IDs
        line_item_prefix = "gid://shopify/AppSubscriptionLineItem/"
        while sanitized.startswith(line_item_prefix):
            sanitized = sanitized[len(line_item_prefix):]

        # Shopify IDs are typically numeric or alphanumeric
        if not re.match(r"^[\w\-]+$", sanitized):
            raise ValueError("Invalid Shopify ID format")

        return sanitized

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        """Validate subscription status."""
        allowed_statuses = ["active", "cancelled", "pending", "paused", "trialing"]
        v = v.lower().strip()
        if v not in allowed_statuses:
            raise ValueError(f"Status must be one of: {', '.join(allowed_statuses)}")
        return v

    @field_validator("billing_cycle")
    @classmethod
    def validate_billing_cycle(cls, v: str) -> str:
        """Validate billing cycle."""
        allowed_cycles = ["monthly", "yearly", "quarterly"]
        v = v.lower().strip()
        if v not in allowed_cycles:
            raise ValueError(f"Billing cycle must be one of: {', '.join(allowed_cycles)}")
        return v


class SubscriptionCreate(SubscriptionBase):
    pass


class SubscriptionUpdate(BaseModel):
    """Subscription update model."""
    plan_id: Optional[PydanticUUID] = None
    status: Optional[str] = None
    billing_cycle: Optional[str] = None
    pending_cancellation: Optional[bool] = None
    pending_downgrade: Optional[bool] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate subscription status."""
        if v is None:
            return None

        allowed_statuses = ["active", "cancelled", "pending", "paused", "trialing"]
        v_clean = v.lower().strip()
        if v_clean not in allowed_statuses:
            raise ValueError(f"Status must be one of: {', '.join(allowed_statuses)}")
        return v_clean

    @field_validator("billing_cycle")
    @classmethod
    def validate_billing_cycle(cls, v: Optional[str]) -> Optional[str]:
        """Validate billing cycle."""
        if v is None:
            return None

        allowed_cycles = ["monthly", "yearly", "quarterly"]
        v_clean = v.lower().strip()
        if v_clean not in allowed_cycles:
            raise ValueError(f"Billing cycle must be one of: {', '.join(allowed_cycles)}")
        return v_clean


class SubscriptionInDB(SubscriptionBase):
    id: PydanticUUID
    current_period_start: Optional[datetime] = None
    current_period_end: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class InvoiceBase(BaseModel):
    """Base invoice model with validation."""
    store_id: PydanticUUID
    subscription_id: Optional[PydanticUUID] = None
    number: str
    amount: float
    currency: str = "USD"
    status: str = "pending"
    description: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("store_id")
    @classmethod
    def validate_store_id(cls, v: PydanticUUID) -> PydanticUUID:
        """Validate store ID."""
        if v is None:
            raise ValueError("Store ID is required")
        return v

    @field_validator("number")
    @classmethod
    def validate_number(cls, v: str) -> str:
        """Validate invoice number."""
        if not v or not v.strip():
            raise ValueError("Invoice number is required")

        sanitized = sanitize_string(v.strip(), max_length=50, allow_html=False)
        if not sanitized:
            raise ValueError("Invoice number cannot be empty")

        # Invoice numbers typically contain alphanumeric, hyphens, and numbers
        if not re.match(r"^[\w\-]+$", sanitized):
            raise ValueError("Invoice number contains invalid characters")

        return sanitized

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: float) -> float:
        """Validate invoice amount."""
        try:
            validated = validate_amount(v, min_value=0.0, max_value=999999.99, required=True)
            return validated if validated is not None else 0.0
        except ValidationError as e:
            raise ValueError(f"Invalid amount: {e.message}")

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        """Validate currency code."""
        v = v.strip().upper()
        if len(v) != 3:
            raise ValueError("Currency must be a 3-letter ISO code")

        if not re.match(r"^[A-Z]{3}$", v):
            raise ValueError("Currency must be a valid 3-letter ISO code")

        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        """Validate invoice status."""
        allowed_statuses = ["pending", "paid", "failed", "cancelled", "refunded"]
        v = v.lower().strip()
        if v not in allowed_statuses:
            raise ValueError(f"Status must be one of: {', '.join(allowed_statuses)}")
        return v


class InvoiceCreate(InvoiceBase):
    pass


class InvoiceUpdate(BaseModel):
    """Invoice update model."""
    status: Optional[str] = None
    amount: Optional[float] = None
    description: Optional[str] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate invoice status."""
        if v is None:
            return None

        allowed_statuses = ["pending", "paid", "failed", "cancelled", "refunded"]
        v_clean = v.lower().strip()
        if v_clean not in allowed_statuses:
            raise ValueError(f"Status must be one of: {', '.join(allowed_statuses)}")
        return v_clean

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: Optional[float]) -> Optional[float]:
        """Validate invoice amount."""
        if v is None:
            return None

        try:
            validated = validate_amount(v, min_value=0.0, max_value=999999.99, required=True)
            return validated
        except ValidationError as e:
            raise ValueError(f"Invalid amount: {e.message}")


class InvoiceInDB(InvoiceBase):
    id: PydanticUUID
    created_at: datetime
    updated_at: datetime


class BillingEventBase(BaseModel):
    """Base billing event model with validation."""
    tenant_id: PydanticUUID
    store_id: PydanticUUID
    order_id: Optional[PydanticUUID] = None
    message_id: Optional[PydanticUUID] = None
    invoice_id: Optional[PydanticUUID] = None
    revenue_amount: float
    fee_percentage: float
    calculated_fee: float
    plan_type: str = "starter"
    billing_status: str = "pending"

    model_config = ConfigDict(from_attributes=True)

    @field_validator("tenant_id", "store_id")
    @classmethod
    def validate_required_uuid(cls, v: PydanticUUID) -> PydanticUUID:
        """Validate required UUID fields."""
        if v is None:
            raise ValueError("ID is required")
        return v

    @field_validator("revenue_amount", "calculated_fee")
    @classmethod
    def validate_amount_field(cls, v: float) -> float:
        """Validate monetary amounts."""
        try:
            validated = validate_amount(v, min_value=0.0, max_value=999999999.99, required=True)
            return validated if validated is not None else 0.0
        except ValidationError as e:
            raise ValueError(f"Invalid amount: {e.message}")

    @field_validator("fee_percentage")
    @classmethod
    def validate_fee_percentage(cls, v: float) -> float:
        """Validate fee percentage."""
        if v < 0 or v > 100:
            raise ValueError("Fee percentage must be between 0 and 100")
        return round(v, 2)

    @field_validator("plan_type")
    @classmethod
    def validate_plan_type(cls, v: str) -> str:
        """Validate plan type."""
        allowed_types = ["starter", "growth", "enterprise", "free"]
        v = v.lower().strip()
        if v not in allowed_types:
            raise ValueError(f"Plan type must be one of: {', '.join(allowed_types)}")
        return v

    @field_validator("billing_status")
    @classmethod
    def validate_billing_status(cls, v: str) -> str:
        """Validate billing status."""
        allowed_statuses = ["pending", "billed", "failed", "retrying"]
        v = v.lower().strip()
        if v not in allowed_statuses:
            raise ValueError(f"Billing status must be one of: {', '.join(allowed_statuses)}")
        return v


class BillingEventCreate(BillingEventBase):
    pass


class BillingEventInDB(BillingEventBase):
    id: PydanticUUID
    created_at: datetime


class RefundRequestBase(BaseModel):
    """Base refund request model with validation."""
    store_id: PydanticUUID
    invoice_id: PydanticUUID
    amount_requested: float
    currency: str = "USD"
    reason_category: Optional[str] = None
    reason_details: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("store_id", "invoice_id")
    @classmethod
    def validate_required_uuid(cls, v: PydanticUUID) -> PydanticUUID:
        """Validate required UUID fields."""
        if v is None:
            raise ValueError("ID is required")
        return v

    @field_validator("amount_requested")
    @classmethod
    def validate_amount(cls, v: float) -> float:
        """Validate refund amount."""
        try:
            validated = validate_amount(v, min_value=0.01, max_value=999999.99, required=True)
            return validated if validated is not None else 0.0
        except ValidationError as e:
            raise ValueError(f"Invalid amount: {e.message}")

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        """Validate currency code."""
        v = v.strip().upper()
        if len(v) != 3:
            raise ValueError("Currency must be a 3-letter ISO code")

        if not re.match(r"^[A-Z]{3}$", v):
            raise ValueError("Currency must be a valid 3-letter ISO code")

        return v

    @field_validator("reason_category")
    @classmethod
    def validate_reason_category(cls, v: Optional[str]) -> Optional[str]:
        """Validate reason category."""
        if v is None or v == "":
            return None

        allowed_categories = [
            "billing_error", "service_issue", "dissatisfaction",
            "technical_problem", "competitor", "pricing", "other"
        ]
        v = v.lower().strip().replace(" ", "_")
        if v not in allowed_categories:
            raise ValueError(f"Reason category must be one of: {', '.join(allowed_categories)}")
        return v

    @field_validator("reason_details")
    @classmethod
    def validate_reason_details(cls, v: Optional[str]) -> Optional[str]:
        """Validate reason details."""
        if v is None:
            return None

        sanitized = sanitize_string(v.strip(), max_length=2000, allow_html=False)
        if sanitized is None:
            return None

        if len(sanitized) > 2000:
            raise ValueError("Reason details must not exceed 2000 characters")

        return sanitized


class RefundRequestCreate(RefundRequestBase):
    pass


class RefundRequestUpdate(BaseModel):
    """Refund request update model."""
    status: Optional[str] = None
    amount_approved: Optional[float] = None
    admin_notes: Optional[str] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate refund status."""
        if v is None:
            return None

        allowed_statuses = ["pending", "approved", "rejected", "processing", "completed"]
        v_clean = v.lower().strip()
        if v_clean not in allowed_statuses:
            raise ValueError(f"Status must be one of: {', '.join(allowed_statuses)}")
        return v_clean

    @field_validator("amount_approved")
    @classmethod
    def validate_amount(cls, v: Optional[float]) -> Optional[float]:
        """Validate approved amount."""
        if v is None:
            return None

        try:
            validated = validate_amount(v, min_value=0.0, max_value=999999.99, required=True)
            return validated
        except ValidationError as e:
            raise ValueError(f"Invalid amount: {e.message}")

    @field_validator("admin_notes")
    @classmethod
    def validate_admin_notes(cls, v: Optional[str]) -> Optional[str]:
        """Validate admin notes."""
        if v is None:
            return None

        sanitized = sanitize_string(v.strip(), max_length=2000, allow_html=False)
        if sanitized is None:
            return None

        if len(sanitized) > 2000:
            raise ValueError("Admin notes must not exceed 2000 characters")

        return sanitized


class RefundRequestInDB(RefundRequestBase):
    id: PydanticUUID
    status: str = "pending"
    created_at: datetime
    updated_at: datetime
