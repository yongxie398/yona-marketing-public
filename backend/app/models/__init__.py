# Main Models Module
# Imports all functional model modules for easy access

# Multi-tenancy models
from .multitenancy import (
    TenantBase, TenantCreate, TenantUpdate, TenantInDBBase, Tenant,
    StoreBase, StoreCreate, StoreUpdate, StoreInDBBase, Store
)

# SQLAlchemy models (renamed to avoid conflicts)
from .store_sqlalchemy import Store as SQLStore
from .tenant_sqlalchemy import Tenant as SQLTenant

# Customer models
from .customer import (
    CustomerBase, CustomerCreate, CustomerUpdate, CustomerInDBBase, Customer
)

# Catalog models (Product models removed - data fetched from Shopify API on demand)
from .catalog import (
    OrderCreateRequest, OrderCreateInternal, OrderCreate, OrderUpdate, OrderInDBBase, Order
)

# Event models
from .event import (
    EventCreateRequest, EventCreate, EventCreateInternal, EventInDBBase, Event
)

# AI Engine models
from .ai_engine import (
    AIContextCreateRequest, AIContextCreateInternal, AIContextCreate, AIContextInDBBase, AIContext,
    AIDecisionBase, AIDecisionCreate, AIDecisionInDBBase, AIDecision
)

# Communication models
from .communication import (
    MessageCreateRequest, MessageCreateInternal, MessageCreate, MessageInDBBase, Message,
    ContentTemplateBase, ContentTemplateCreate, ContentTemplateInDBBase, ContentTemplate
)

# Additional models for complete PRD schema coverage
from .ai import (
    AIGenerationRequest, AIGenerationResponse
)
from .billing_event import (
    BillingEventBase, BillingEventCreate, BillingEventUpdate, BillingEventInDBBase, BillingEvent
)
from .checkout import (
    CheckoutCreateRequest, CheckoutCreateInternal, CheckoutCreate, CheckoutUpdate, CheckoutInDBBase, Checkout
)
from .email_delivery import (
    EmailDeliveryLogBase, EmailDeliveryLogCreate, EmailDeliveryLogUpdate, EmailDeliveryLogInDBBase, EmailDeliveryLog
)
from .store_metrics import (
    StoreMetricsDailyBase, StoreMetricsDailyCreate, StoreMetricsDailyUpdate, StoreMetricsDailyInDBBase, StoreMetricsDaily
)


# Analytics models
from .analytics import (
    RevenueAttributionBase, RevenueAttributionCreate, RevenueAttributionInDBBase, RevenueAttribution,
    SuccessResponse, ErrorResponse, AnalyticsOverview, DatabaseStatus
)

# SQLAlchemy models
from .analytics import RevenueAttributionSQL

# Billing models
from .store_billing_quota import StoreBillingQuota
from .billing import (
    Plan, Subscription, Invoice, BillingEvent,
    StoreBillingSummary,
    RefundRequest, RefundPolicy, CancellationRequest
)
from .email_preference import EmailPreference, UnsubscribeLog

from .system_flag import SystemFlag

# Experiment models (A/B Testing)
from .experiment import (
    ExperimentSQL,
    ExperimentStatus,
    PrimaryMetric,
    ExperimentBase, ExperimentCreate, ExperimentUpdate, ExperimentStatsUpdate,
    ExperimentInDBBase, Experiment,
    ExperimentResponse, ExperimentListResponse,
    ExperimentCreateRequest, ExperimentActionRequest,
    ExperimentGroupStats, ExperimentStatistics,
    ExperimentDailyStats, ExperimentTimeSeriesResponse
)

# Export all models
__all__ = [
    # Multi-tenancy
    'TenantBase', 'TenantCreate', 'TenantUpdate', 'TenantInDBBase', 'Tenant',
    'StoreBase', 'StoreCreate', 'StoreUpdate', 'StoreInDBBase', 'Store',
    
    # Customer
    'CustomerBase', 'CustomerCreate', 'CustomerUpdate', 'CustomerInDBBase', 'Customer',
    
    # Catalog (Product models removed - data fetched from Shopify API on demand)
    'OrderCreateRequest', 'OrderCreateInternal', 'OrderCreate', 'OrderUpdate', 'OrderInDBBase', 'Order',
    
    # Event
    'EventCreateRequest', 'EventCreate', 'EventCreateInternal', 'EventInDBBase', 'Event',
    
    # AI Engine
    'AIContextCreateRequest', 'AIContextCreateInternal', 'AIContextCreate', 'AIContextInDBBase', 'AIContext',
    'AIDecisionBase', 'AIDecisionCreate', 'AIDecisionInDBBase', 'AIDecision',
    'AIGenerationRequest', 'AIGenerationResponse',
    
    # Communication
    'MessageCreateRequest', 'MessageCreateInternal', 'MessageCreate', 'MessageInDBBase', 'Message',
    'ContentTemplateBase', 'ContentTemplateCreate', 'ContentTemplateInDBBase', 'ContentTemplate',
    'EmailDeliveryLogBase', 'EmailDeliveryLogCreate', 'EmailDeliveryLogUpdate', 'EmailDeliveryLogInDBBase', 'EmailDeliveryLog',
    
    # Commerce
    'CheckoutCreateRequest', 'CheckoutCreateInternal', 'CheckoutCreate', 'CheckoutUpdate', 'CheckoutInDBBase', 'Checkout',
    
    # Analytics
    'RevenueAttributionBase', 'RevenueAttributionCreate', 'RevenueAttributionInDBBase', 'RevenueAttribution',
    'StoreMetricsDailyBase', 'StoreMetricsDailyCreate', 'StoreMetricsDailyUpdate', 'StoreMetricsDailyInDBBase', 'StoreMetricsDaily',
    
    # Billing
    'BillingEventBase', 'BillingEventCreate', 'BillingEventUpdate', 'BillingEventInDBBase', 'BillingEvent',
    'StoreBillingQuota',
    'SystemFlag',
    
    # System
    'SuccessResponse', 'ErrorResponse', 'AnalyticsOverview', 'DatabaseStatus',
    
    # SQLAlchemy models
    'SQLStore', 'RevenueAttributionSQL', 'SQLTenant', 'ExperimentSQL',
    
    # Experiment models
    'ExperimentStatus', 'PrimaryMetric',
    'ExperimentBase', 'ExperimentCreate', 'ExperimentUpdate', 'ExperimentStatsUpdate',
    'ExperimentInDBBase', 'Experiment',
    'ExperimentResponse', 'ExperimentListResponse',
    'ExperimentCreateRequest', 'ExperimentActionRequest',
    'ExperimentGroupStats', 'ExperimentStatistics',
    'ExperimentDailyStats', 'ExperimentTimeSeriesResponse'
]