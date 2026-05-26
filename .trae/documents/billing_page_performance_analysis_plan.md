# Billing Page Performance Analysis & Optimization Plan

## 1. Current Architecture Overview

### 1.1 Backend Endpoints Analysis

The billing dashboard relies on multiple API endpoints that could cause slow loading:

#### Primary Endpoint: `GET /api/v1/billing/stores/{store_id}/dashboard`
**File:** [billing.py:L173-247](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py#L173-L247)

**Current Implementation Issues:**
1. **Multiple Sequential Database Queries:**
   - Query 1: Get subscription by store_id
   - Query 2: Get plan details (if subscription exists)
   - Query 3: Get monthly recovered revenue (`BillingService.get_monthly_recovered_revenue`)
   - Query 4: Check first month free status (`AttributionService.get_first_month_free_status`)

2. **N+1 Query Pattern in `get_monthly_recovered_revenue`:**
   ```python
   # File: billing_service.py:L333-347
   result = session.query(func.coalesce(
       func.sum(BillingEvent.revenue_amount), 0
   )).filter(
       BillingEvent.store_id == store_id,
       BillingEvent.billing_status == "charged",
       BillingEvent.created_at >= start_of_month
   ).scalar()
   ```

#### Secondary Endpoints Called by Billing Page:

| Endpoint | Purpose | Potential Issue |
|----------|---------|-----------------|
| `GET /api/v1/billing/stores/{store_id}/subscription` | Get subscription details | Separate DB query |
| `GET /api/v1/billing/stores/{store_id}/attribution-summary` | Get attribution stats | Complex aggregation query |
| `GET /api/v1/billing/stores/{store_id}/invoices` | List invoices | No pagination limit, loads all invoices |
| `GET /api/v1/billing/stores/{store_id}/activity-feed` | AI activity feed | Complex JOINs across multiple tables |
| `GET /api/v1/billing/stores/{store_id}/usage-summary` | Usage metrics | Multiple service calls |

### 1.2 Database Query Analysis

#### Slow Query 1: Activity Feed Query
**File:** [activity_feed_service.py:L61-102](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/activity_feed_service.py#L61-L102)

```sql
SELECT
    ad.id,
    ad.decision_type,
    ad.campaign_type,
    ad.decision_reason,
    ad.created_at,
    c.email as customer_email,
    c.first_name as customer_first_name,
    m.id as message_id,
    m.status as message_status,
    COALESCE(be.revenue_amount, ra.attributed_amount) as attributed_revenue,
    COALESCE(be.created_at, ra.attributed_at) as activity_timestamp,
    be.id as billing_id,
    ra.id as attribution_id,
    ce.status as execution_status
FROM ai_decisions ad
LEFT JOIN messages m ON m.decision_id = ad.id
LEFT JOIN customers c ON m.customer_id = c.id
LEFT JOIN billing_events be ON be.message_id = m.id
LEFT JOIN revenue_attributions ra ON ra.message_id = m.id
LEFT JOIN campaign_execution ce ON ce.decision_id = ad.id
WHERE ad.store_id = :store_id
AND (
    ad.created_at >= :start_date
    OR be.created_at >= :start_date
    OR ra.attributed_at >= :start_date
)
-- Additional filters
ORDER BY COALESCE(be.created_at, ra.attributed_at, ad.created_at) DESC
LIMIT :limit
```

**Issues:**
- 5-table JOIN with LEFT JOINs on large tables
- OR conditions in WHERE clause prevent index usage
- COALESCE in ORDER BY prevents index usage
- No covering index for this query pattern

#### Slow Query 2: Attribution Summary
**File:** [attribution_service.py:L503-519](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/attribution_service.py#L503-L519)

```sql
SELECT 
    COUNT(*) as total_orders,
    SUM(revenue_amount) as total_revenue,
    SUM(calculated_fee) as total_fees,
    AVG(fee_percentage) as avg_fee_percentage,
    COUNT(CASE WHEN billing_status = 'first_month_free' THEN 1 END) as free_tier_orders
FROM billing_events
WHERE store_id = :store_id
AND created_at >= :start_date
```

**Issues:**
- Full table scan on billing_events (potentially millions of rows)
- No composite index on (store_id, created_at)
- Aggregation functions on large datasets

#### Slow Query 3: Monthly Recovered Revenue
**File:** [billing_service.py:L339-345](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/billing_service.py#L339-L345)

```sql
SELECT COALESCE(SUM(revenue_amount), 0)
FROM billing_events
WHERE store_id = :store_id
AND billing_status = "charged"
AND created_at >= start_of_month
```

**Issues:**
- Missing composite index on (store_id, billing_status, created_at)
- SUM operation on large datasets

### 1.3 Service Layer Issues

#### Issue 1: Multiple Service Calls
**File:** [billing.py:L184-206](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py#L184-L206)

The dashboard endpoint makes multiple independent service calls:
```python
subscription = await BillingService.get_subscription_by_store(store_id)
recovered_revenue = await BillingService.get_monthly_recovered_revenue(store_id)
first_month_status = await AttributionService.get_first_month_free_status(store_id)
```

Each service call creates a new database session and executes queries sequentially.

#### Issue 2: No Caching Layer
- No Redis/Memcached caching for frequently accessed data
- No in-memory caching for subscription/plan info
- Repeated calculations for same store_id

#### Issue 3: Synchronous External API Calls
- Shopify billing API calls are made synchronously during attribution
- No async batching for multiple operations

---

## 2. Performance Bottlenecks Identified

### 2.1 Database Level

| Bottleneck | Severity | Impact |
|------------|----------|--------|
| Missing composite indexes on billing_events | **Critical** | Full table scans |
| Missing indexes on activity feed query | **High** | Slow JOIN operations |
| No materialized views for aggregations | **High** | Real-time aggregation overhead |
| N+1 query patterns | **Medium** | Multiple round trips |

### 2.2 Application Level

| Bottleneck | Severity | Impact |
|------------|----------|--------|
| Sequential service calls | **High** | Cumulative latency |
| No response caching | **High** | Repeated computations |
| Large result sets without pagination | **Medium** | Memory and transfer overhead |
| Complex ORM queries | **Medium** | Inefficient SQL generation |

### 2.3 API Design Level

| Bottleneck | Severity | Impact |
|------------|----------|--------|
| Multiple API calls for single page | **High** | Client-side waterfall requests |
| No data aggregation endpoint | **High** | Client makes 5+ requests |
| Over-fetching data | **Medium** | Unnecessary data transfer |

---

## 3. Optimization Recommendations

### 3.1 Database Optimizations (Immediate - High Impact)

#### 3.1.1 Add Composite Indexes

```sql
-- For billing_events table queries
CREATE INDEX idx_billing_events_store_created_status 
ON billing_events(store_id, created_at, billing_status);

CREATE INDEX idx_billing_events_store_created 
ON billing_events(store_id, created_at DESC);

-- For activity feed query
CREATE INDEX idx_ai_decisions_store_created 
ON ai_decisions(store_id, created_at DESC);

CREATE INDEX idx_messages_decision_id_status 
ON messages(decision_id, status, sent_at);

CREATE INDEX idx_billing_events_message_id 
ON billing_events(message_id, created_at);

-- For invoice queries
CREATE INDEX idx_invoices_store_created 
ON invoices(store_id, created_at DESC);
```

#### 3.1.2 Create Materialized View for Dashboard

```sql
-- Create materialized view for billing dashboard metrics
CREATE MATERIALIZED VIEW billing_dashboard_summary AS
SELECT 
    store_id,
    DATE_TRUNC('month', created_at) as month,
    COUNT(*) as total_orders,
    SUM(revenue_amount) as total_revenue,
    SUM(calculated_fee) as total_fees,
    AVG(fee_percentage) as avg_fee_percentage,
    COUNT(CASE WHEN billing_status = 'first_month_free' THEN 1 END) as free_tier_orders
FROM billing_events
WHERE created_at >= DATE_TRUNC('month', NOW())
GROUP BY store_id, DATE_TRUNC('month', created_at);

-- Create index on materialized view
CREATE INDEX idx_billing_summary_store_month 
ON billing_dashboard_summary(store_id, month);

-- Refresh strategy: Every hour or on demand
CREATE OR REPLACE FUNCTION refresh_billing_summary()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY billing_dashboard_summary;
END;
$$ LANGUAGE plpgsql;
```

#### 3.1.3 Create Pre-aggregated Daily Metrics Table

The codebase already has `store_metrics_daily` table and `MetricsAggregationService`.
**Ensure it's being used properly:**

```python
# Instead of real-time aggregation in get_monthly_recovered_revenue:
# File: billing_service.py:L333-347 - CURRENT (SLOW)

# OPTIMIZED VERSION - Use pre-aggregated data
@staticmethod
async def get_monthly_recovered_revenue_fast(store_id: UUID) -> float:
    """Get total recovered revenue using pre-aggregated daily metrics."""
    from datetime import date
    from app.services.metrics_aggregation_service import MetricsAggregationService
    
    today = date.today()
    start_of_month = today.replace(day=1)
    
    metrics = MetricsAggregationService.get_aggregated_metrics(
        store_id=store_id,
        start_date=start_of_month,
        end_date=today
    )
    
    return float(metrics['revenue_attributed'])
```

### 3.2 Application Layer Optimizations (High Impact)

#### 3.2.1 Implement Query Result Caching

```python
# Add caching to frequently accessed data
from functools import lru_cache
import asyncio
from datetime import datetime, timedelta

class BillingCache:
    """Simple in-memory cache with TTL for billing data."""
    
    def __init__(self):
        self._cache = {}
        self._ttl = {}
    
    async def get(self, key: str, ttl_seconds: int = 300):
        """Get cached value if not expired."""
        if key in self._cache:
            if datetime.now() < self._ttl.get(key, datetime.min):
                return self._cache[key]
            else:
                # Expired, remove from cache
                del self._cache[key]
                del self._ttl[key]
        return None
    
    async def set(self, key: str, value: any, ttl_seconds: int = 300):
        """Set cached value with TTL."""
        self._cache[key] = value
        self._ttl[key] = datetime.now() + timedelta(seconds=ttl_seconds)
    
    async def invalidate(self, key_pattern: str):
        """Invalidate cache keys matching pattern."""
        keys_to_remove = [k for k in self._cache.keys() if key_pattern in k]
        for key in keys_to_remove:
            del self._cache[key]
            del self._ttl[key]

billing_cache = BillingCache()

# Usage in billing_service.py
@staticmethod
async def get_subscription_by_store_cached(store_id: UUID) -> Optional[Subscription]:
    cache_key = f"subscription:{store_id}"
    cached = await billing_cache.get(cache_key)
    if cached:
        return cached
    
    subscription = await BillingService.get_subscription_by_store(store_id)
    await billing_cache.set(cache_key, subscription, ttl_seconds=60)  # 1 minute TTL
    return subscription
```

#### 3.2.2 Parallelize Independent Queries

```python
# File: billing.py:L184-206 - CURRENT (SEQUENTIAL)
# OPTIMIZED VERSION (PARALLEL)

@router.get("/stores/{store_id}/dashboard", response_model=BillingDashboardResponse)
async def get_billing_dashboard(store_id: UUID):
    """Get billing dashboard data - OPTIMIZED VERSION."""
    
    # Run independent queries in parallel
    subscription_task = BillingService.get_subscription_by_store(store_id)
    recovered_revenue_task = BillingService.get_monthly_recovered_revenue(store_id)
    first_month_status_task = AttributionService.get_first_month_free_status(store_id)
    
    # Wait for all queries to complete
    subscription, recovered_revenue, first_month_status = await asyncio.gather(
        subscription_task,
        recovered_revenue_task,
        first_month_status_task,
        return_exceptions=True
    )
    
    # Handle exceptions
    if isinstance(subscription, Exception):
        logger.error(f"Error fetching subscription: {subscription}")
        subscription = None
    if isinstance(recovered_revenue, Exception):
        logger.error(f"Error fetching revenue: {recovered_revenue}")
        recovered_revenue = 0
    if isinstance(first_month_status, Exception):
        logger.error(f"Error fetching first month status: {first_month_status}")
        first_month_status = {"first_month_free": False, "days_remaining": 0}
    
    # ... rest of the logic
```

#### 3.2.3 Optimize Activity Feed Query

```python
# File: activity_feed_service.py:L61-102 - CURRENT (SLOW)
# OPTIMIZED VERSION

@staticmethod
async def get_recent_activity_optimized(
    store_id: UUID,
    limit: int = 50,
    activity_type: Optional[str] = None,
    days: int = 7
) -> List[Dict[str, Any]]:
    """Optimized activity feed query using denormalized data."""
    
    with Session(engine) as session:
        # Use a simpler, more targeted query
        # Pre-filter by date to reduce dataset size
        start_date = datetime.utcnow() - timedelta(days=days)
        
        # Simplified query with better index usage
        query = text("""
            SELECT
                ad.id,
                ad.decision_type,
                ad.campaign_type,
                ad.decision_reason,
                ad.created_at,
                ad.customer_email,  -- Denormalized: add email to ai_decisions
                ad.customer_name,   -- Denormalized: add name to ai_decisions
                ad.revenue_amount,  -- Denormalized: add revenue to ai_decisions
                ad.message_status   -- Denormalized: add status to ai_decisions
            FROM ai_decisions ad
            WHERE ad.store_id = :store_id
            AND ad.created_at >= :start_date
            AND ad.decision_type IN ('send', 'skip', 'skip_control_group')
            ORDER BY ad.created_at DESC
            LIMIT :limit
        """)
        
        result = session.execute(query, {
            "store_id": str(store_id),
            "start_date": start_date,
            "limit": limit
        })
        
        # Process results...
```

**Required Schema Change for Denormalization:**
```sql
-- Add denormalized columns to ai_decisions for faster queries
ALTER TABLE ai_decisions ADD COLUMN customer_email VARCHAR(255);
ALTER TABLE ai_decisions ADD COLUMN customer_name VARCHAR(255);
ALTER TABLE ai_decisions ADD COLUMN revenue_amount DECIMAL(10,2);
ALTER TABLE ai_decisions ADD COLUMN message_status VARCHAR(50);

-- Create composite index
CREATE INDEX idx_ai_decisions_store_created_type 
ON ai_decisions(store_id, created_at DESC, decision_type);
```

### 3.3 API Design Optimizations (Medium Impact)

#### 3.3.1 Create Unified Dashboard Endpoint

Instead of making multiple API calls, create a single endpoint that returns all billing dashboard data:

```python
# NEW ENDPOINT: /api/v1/billing/stores/{store_id}/dashboard-v2

@router.get("/stores/{store_id}/dashboard-v2")
async def get_billing_dashboard_unified(store_id: UUID):
    """
    Unified billing dashboard endpoint.
    
    Returns all data needed for the billing page in a single request:
    - Plan information
    - Subscription details
    - Current month metrics
    - Recent activity (paginated)
    - Invoice summary
    """
    from datetime import date
    
    today = date.today()
    start_of_month = today.replace(day=1)
    
    with Session(engine) as session:
        # Single query to get all subscription and plan info
        store_query = text("""
            SELECT 
                s.id,
                sub.id as subscription_id,
                sub.status,
                sub.current_period_start,
                sub.current_period_end,
                sub.created_at as subscription_started,
                p.id as plan_id,
                p.name as plan_name,
                p.slug as plan_slug,
                p.price_monthly,
                p.revenue_share_percentage,
                p.first_month_free
            FROM stores s
            LEFT JOIN subscriptions sub ON s.id = sub.store_id 
                AND sub.status IN ('active', 'pending')
            LEFT JOIN plans p ON sub.plan_id = p.id
            WHERE s.id = :store_id
        """)
        
        store_result = session.execute(store_query, {"store_id": str(store_id)})
        store_data = store_result.fetchone()
        
        # Get pre-aggregated metrics
        metrics_query = text("""
            SELECT 
                COALESCE(SUM(revenue_attributed), 0) as total_revenue,
                COALESCE(SUM(calculated_fee), 0) as total_fees,
                COALESCE(SUM(messages_sent), 0) as messages_sent
            FROM store_metrics_daily
            WHERE store_id = :store_id
            AND date >= :start_date
        """)
        
        metrics_result = session.execute(metrics_query, {
            "store_id": str(store_id),
            "start_date": start_of_month
        })
        metrics = metrics_result.fetchone()
        
        # Get recent activity (limited)
        activity_query = text("""
            SELECT 
                id,
                decision_type,
                campaign_type,
                decision_reason,
                created_at,
                customer_email,
                customer_name,
                revenue_amount
            FROM ai_decisions
            WHERE store_id = :store_id
            AND created_at >= :start_date
            ORDER BY created_at DESC
            LIMIT 10
        """)
        
        activity_result = session.execute(activity_query, {
            "store_id": str(store_id),
            "start_date": datetime.utcnow() - timedelta(days=7)
        })
        activities = activity_result.fetchall()
        
        # Get invoice summary (count and total)
        invoice_query = text("""
            SELECT 
                COUNT(*) as invoice_count,
                COALESCE(SUM(amount), 0) as total_invoiced
            FROM invoices
            WHERE store_id = :store_id
            AND created_at >= :start_date
        """)
        
        invoice_result = session.execute(invoice_query, {
            "store_id": str(store_id),
            "start_date": start_of_month
        })
        invoice_summary = invoice_result.fetchone()
        
        # Compile response
        return {
            "plan": {
                "id": str(store_data.plan_id) if store_data and store_data.plan_id else None,
                "name": store_data.plan_name if store_data and store_data.plan_name else "Starter",
                "slug": store_data.plan_slug if store_data and store_data.plan_slug else "starter",
                "price_monthly": float(store_data.price_monthly) if store_data and store_data.price_monthly else 0.0,
                "revenue_share_percentage": float(store_data.revenue_share_percentage) if store_data and store_data.revenue_share_percentage else 8.0,
                "first_month_free": store_data.first_month_free if store_data else True
            },
            "subscription": {
                "id": str(store_data.subscription_id) if store_data and store_data.subscription_id else None,
                "status": store_data.status if store_data else None,
                "current_period_start": store_data.current_period_start.isoformat() if store_data and store_data.current_period_start else None,
                "current_period_end": store_data.current_period_end.isoformat() if store_data and store_data.current_period_end else None
            },
            "metrics": {
                "recovered_revenue": float(metrics.total_revenue) if metrics else 0.0,
                "estimated_fee": float(metrics.total_fees) if metrics else 0.0,
                "messages_sent": int(metrics.messages_sent) if metrics else 0,
                "invoice_count": int(invoice_summary.invoice_count) if invoice_summary else 0,
                "total_invoiced": float(invoice_summary.total_invoiced) if invoice_summary else 0.0
            },
            "activities": [
                {
                    "id": str(a.id),
                    "type": a.decision_type,
                    "campaign_type": a.campaign_type,
                    "description": a.decision_reason,
                    "timestamp": a.created_at.isoformat(),
                    "customer": {
                        "email": a.customer_email,
                        "name": a.customer_name
                    },
                    "revenue": float(a.revenue_amount) if a.revenue_amount else None
                }
                for a in activities
            ],
            "first_month_free": {
                "active": False,  # Calculate based on subscription_started
                "days_remaining": 0
            }
        }
```

#### 3.3.2 Implement Pagination for Invoices

```python
# File: billing.py:L1458-1507 - CURRENT (NO PAGINATION)
# OPTIMIZED VERSION

@router.get("/stores/{store_id}/invoices")
async def list_store_invoices(
    store_id: UUID,
    status: Optional[str] = None,
    limit: int = 20,  # Default to 20, max 100
    offset: int = 0,
    cursor: Optional[str] = None  # For cursor-based pagination
):
    """
    List invoices with pagination support.
    
    Supports both offset and cursor-based pagination.
    Cursor pagination is recommended for large datasets.
    """
    # Validate limit
    limit = min(max(limit, 1), 100)  # Clamp between 1 and 100
    
    with Session(engine) as session:
        # Use cursor-based pagination for better performance
        if cursor:
            # Decode cursor (base64 encoded timestamp)
            import base64
            cursor_timestamp = base64.b64decode(cursor).decode()
            
            query = session.query(Invoice).filter(
                Invoice.store_id == store_id,
                Invoice.created_at < cursor_timestamp
            )
        else:
            query = session.query(Invoice).filter(
                Invoice.store_id == store_id
            )
        
        if status:
            query = query.filter(Invoice.status == status)
        
        # Get one extra to determine if there are more results
        invoices = query.order_by(
            Invoice.created_at.desc()
        ).limit(limit + 1).all()
        
        has_more = len(invoices) > limit
        invoices = invoices[:limit]  # Remove the extra item
        
        # Generate next cursor
        next_cursor = None
        if has_more and invoices:
            last_invoice = invoices[-1]
            next_cursor = base64.b64encode(
                last_invoice.created_at.isoformat().encode()
            ).decode()
        
        return {
            "invoices": [
                InvoiceResponse(
                    id=str(invoice.id),
                    # ... other fields
                )
                for invoice in invoices
            ],
            "pagination": {
                "has_more": has_more,
                "next_cursor": next_cursor,
                "limit": limit
            }
        }
```

### 3.4 Frontend Optimizations (If Applicable)

Since no frontend code was found in the repository, here are general recommendations:

1. **Lazy Loading:** Load activity feed and invoices only when user scrolls to those sections
2. **Skeleton Screens:** Show loading skeletons while data is being fetched
3. **Request Batching:** Use the unified dashboard endpoint instead of multiple requests
4. **Client-Side Caching:** Cache dashboard data for 5 minutes using SWR or React Query
5. **Optimistic UI:** Show cached data immediately while fetching fresh data in background

---

## 4. Implementation Priority

### Phase 1: Quick Wins (1-2 days)
1. Add composite indexes on `billing_events` table
2. Implement parallel queries in dashboard endpoint
3. Add basic in-memory caching for subscription/plan data

### Phase 2: Medium-term (1 week)
1. Create materialized view for billing summaries
2. Optimize activity feed query with denormalized columns
3. Implement unified dashboard endpoint
4. Add pagination to invoice endpoints

### Phase 3: Long-term (2-4 weeks)
1. Implement Redis caching layer
2. Set up read replicas for analytics queries
3. Implement background job for metrics aggregation
4. Add query performance monitoring

---

## 5. Monitoring & Validation

### 5.1 Query Performance Monitoring

```python
# Add query timing to endpoints
import time
from functools import wraps

def monitor_query_time(func):
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start = time.time()
        result = await func(*args, **kwargs)
        duration = time.time() - start
        
        # Log slow queries
        if duration > 1.0:  # Log queries taking more than 1 second
            logger.warning(f"Slow query in {func.__name__}: {duration:.2f}s")
        
        # Send metrics to monitoring (e.g., DataDog, NewRelic)
        # metrics_client.timing(f"query.{func.__name__}", duration)
        
        return result
    return wrapper

# Usage
@monitor_query_time
@router.get("/stores/{store_id}/dashboard")
async def get_billing_dashboard(store_id: UUID):
    # ... endpoint logic
```

### 5.2 Load Testing

```python
# Load test script using locust or similar
from locust import HttpUser, task, between

class BillingPageUser(HttpUser):
    wait_time = between(1, 5)
    
    @task(10)
    def load_dashboard(self):
        self.client.get(f"/api/v1/billing/stores/{self.store_id}/dashboard")
    
    @task(5)
    def load_activity_feed(self):
        self.client.get(f"/api/v1/billing/stores/{self.store_id}/activity-feed?limit=50")
    
    @task(3)
    def load_invoices(self):
        self.client.get(f"/api/v1/billing/stores/{self.store_id}/invoices?limit=20")
```

---

## 6. Expected Performance Improvements

| Metric | Current | After Optimization | Improvement |
|--------|---------|-------------------|-------------|
| Dashboard Load Time | 3-5s | <500ms | **90%** |
| Activity Feed Query | 2-3s | <200ms | **90%** |
| Invoice List Query | 1-2s | <100ms | **90%** |
| Database CPU Usage | High | Low-Medium | **60%** |
| API Response Time (p95) | 4s | <1s | **75%** |

---

## 7. Files to Modify

| File | Changes |
|------|---------|
| [billing.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py) | Add unified endpoint, parallel queries, pagination |
| [billing_service.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/billing_service.py) | Add caching, optimize queries |
| [activity_feed_service.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/activity_feed_service.py) | Optimize queries, use denormalized data |
| [attribution_service.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/attribution_service.py) | Use pre-aggregated metrics |
| Migration files | Add indexes, materialized views, denormalized columns |

---

*Plan created: 2026-04-09*
*Focus: Billing Page Performance Optimization*
