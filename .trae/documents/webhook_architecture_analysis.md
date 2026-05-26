# Webhook Architecture Analysis: Next.js Proxy vs Direct Backend

## Executive Summary

This document analyzes two webhook handling approaches in the Yona Marketing platform:
1. **Legacy Approach**: Shopify → Next.js → Backend (Python/FastAPI)
2. **Direct Approach**: Shopify → Backend (Python/FastAPI) directly

The billing webhooks (`shopify_webhooks.py`) use the **direct approach**, while other webhooks (checkouts, orders, app/uninstalled) use the **Next.js proxy approach**.

---

## 1. Current Architecture Overview

### 1.1 Legacy Flow (Next.js Proxy)

```
┌─────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│ Shopify │────▶│  Next.js    │────▶│  Event      │────▶│  Backend    │
│         │     │  /api/webhooks      │  Queue      │     │  Processor  │
└─────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                      │
                      ▼
               ┌─────────────┐
               │  In-Memory  │
               │  Deduplic.  │
               └─────────────┘
```

**File**: `yona-marketing-shopify/src/app/api/webhooks/route.ts`

**Responsibilities**:
- HMAC signature verification
- Store lookup via backend API
- Frontend-level deduplication (5-minute window)
- Event queuing for async processing
- Metrics collection
- Special handling for `app/uninstalled`

### 1.2 Direct Flow (Billing Webhooks)

```
┌─────────┐     ┌─────────────┐     ┌─────────────┐
│ Shopify │────▶│  Backend    │────▶│  Database   │
│         │     │  /api/v1/billing/webhooks/shopify     │
└─────────┘     └─────────────┘     └─────────────┘
```

**File**: `yona-marketing/backend/app/api/v1/endpoints/shopify_webhooks.py`

**Responsibilities**:
- HMAC signature verification
- Direct database operations
- Subscription status management
- Plan change application
- No intermediate queue/proxy

---

## 2. Why Two Different Approaches?

### 2.1 Historical Context

| Aspect | Next.js Proxy | Direct Backend |
|--------|--------------|----------------|
| **Primary Use Case** | General e-commerce events (checkouts, orders) | Billing/subscription events |
| **Event Volume** | High (every checkout update) | Lower (subscription changes only) |
| **Latency Sensitivity** | Medium (can queue) | High (immediate confirmation) |
| **Complexity** | Requires queue infrastructure | Direct DB operations |

### 2.2 Reasons for Separation

1. **Different Teams/Ownership**
   - E-commerce events (Next.js proxy) → Marketing/AI features
   - Billing events (direct) → Billing/Subscription team

2. **Different Reliability Requirements**
   - Checkout events: Can tolerate queue delays, need deduplication
   - Billing events: Need immediate, synchronous processing

3. **Different Scaling Patterns**
   - Checkout events: Bursty (Black Friday), needs queue buffering
   - Billing events: Predictable volume, direct processing fine

---

## 3. Detailed Comparison

### 3.1 Next.js Proxy Approach

#### Pros

| Advantage | Explanation |
|-----------|-------------|
| **Deduplication** | In-memory 5-minute dedup window prevents duplicate processing |
| **Queue Buffering** | Event queue handles backend downtime gracefully |
| **Rate Limiting** | Natural throttling via queue consumption |
| **Metrics Collection** | Built-in metrics service for observability |
| **Flexibility** | Can transform/modify events before backend |
| **Decoupling** | Backend can be down without losing webhooks |

#### Cons

| Disadvantage | Explanation |
|--------------|-------------|
| **Latency** | Additional network hop (Next.js → Backend) |
| **Complexity** | Two services to maintain, debug, deploy |
| **Failure Points** | More components = more failure modes |
| **State Management** | In-memory dedup doesn't survive restarts |
| **Cold Starts** | Next.js serverless may have cold start latency |
| **Debugging** | Harder to trace issues across service boundaries |

#### Code Analysis

```typescript
// Key responsibilities in Next.js webhook handler
1. verifySignature(payload, signature, secret)     // Security
2. fetch(`${backendUrl}/api/v1/stores/domain/${shop}`)  // Store lookup
3. recentCheckoutEvents.get(cartToken)             // Deduplication
4. eventQueue.enqueue({...})                       // Async processing
5. metricsService.recordEventReceived(shop)        // Observability
```

### 3.2 Direct Backend Approach

#### Pros

| Advantage | Explanation |
|-----------|-------------|
| **Lower Latency** | Single network hop, no proxy overhead |
| **Simplicity** | One service, easier to understand and debug |
| **Strong Consistency** | Direct DB writes, immediate confirmation |
| **No Cold Starts** | Backend is typically always running |
| **Stateless** | No in-memory state to manage |
| **Easier Testing** | Single codebase, unit tests straightforward |

#### Cons

| Disadvantage | Explanation |
|--------------|-------------|
| **No Deduplication** | Relies on Shopify's retry logic only |
| **No Queue Buffer** | Backend down = webhook failures |
| **Direct Exposure** | Backend must be publicly accessible |
| **Scaling Pressure** | All load hits backend directly |
| **Less Flexibility** | Can't easily transform events |

#### Code Analysis

```python
# Key responsibilities in backend webhook handler
1. verify_shopify_webhook(body, hmac_header, secret)  # Security
2. session.query(Store).filter(...)                   # Store lookup
3. session.query(Subscription).filter(...)            # Subscription ops
4. subscription.status = "active"                     # Direct DB update
5. session.commit()                                   # Immediate persistence
```

---

## 4. Best Practice Analysis

### 4.1 Industry Standards

According to Shopify's official recommendations and industry best practices:

| Best Practice | Next.js Proxy | Direct Backend | Winner |
|--------------|---------------|----------------|--------|
| **Respond Quickly** | ✅ Returns 200 immediately | ✅ Returns 200 immediately | Tie |
| **Verify Signatures** | ✅ HMAC-SHA256 | ✅ HMAC-SHA256 | Tie |
| **Idempotency** | ✅ Deduplication logic | ❌ No dedup | Proxy |
| **Queue for Processing** | ✅ Event queue | ❌ Direct processing | Proxy |
| **Separate Concerns** | ❌ Mixed responsibilities | ✅ Single purpose | Direct |
| **Observability** | ✅ Metrics + logging | ⚠️ Basic logging | Proxy |
| **Failure Recovery** | ✅ Queue retries | ❌ Shopify retries only | Proxy |

### 4.2 When to Use Each Approach

#### Use Next.js Proxy When:
- High event volume (checkouts, orders)
- Need for event transformation/enrichment
- Backend has scaling limitations
- Multiple backend services need the same events
- Deduplication is critical
- Team separation (frontend owns webhooks)

#### Use Direct Backend When:
- Low event volume (billing, subscriptions)
- Immediate consistency required
- Simple event handling
- Single team owns entire flow
- Latency is critical
- Infrastructure simplicity is priority

---

## 5. Recommendations

### 5.1 For Current Architecture

**Billing Webhooks (Current Direct Approach)**
- ✅ **KEEP** the direct approach for billing webhooks
- Rationale: Low volume, needs immediate consistency, simpler is better

**E-commerce Webhooks (Current Proxy Approach)**
- ✅ **KEEP** the Next.js proxy for high-volume events
- Rationale: Deduplication and queue buffering are valuable

### 5.2 Improvements for Direct Backend Approach

1. **Add Idempotency Key Handling**
   ```python
   # Check x-shopify-webhook-id header
   webhook_id = request.headers.get("X-Shopify-Webhook-Id")
   if already_processed(webhook_id):
       return {"status": "already processed"}
   ```

2. **Add Database-Level Deduplication**
   ```python
   # Store processed webhook IDs in Redis/DB
   class WebhookEventLog(Base):
       webhook_id = Column(String, unique=True)
       processed_at = Column(DateTime)
   ```

3. **Add Async Processing Option**
   ```python
   # For non-critical operations, use background tasks
   background_tasks.add_task(process_subscription_async, payload)
   return {"status": "queued"}
   ```

### 5.3 Improvements for Next.js Proxy Approach

1. **Persist Deduplication State**
   - Move from in-memory Map to Redis
   - Survives server restarts

2. **Add Circuit Breaker**
   - If backend is down, queue events instead of failing

3. **Standardize Error Handling**
   - Both approaches should return consistent error formats

---

## 6. Decision Matrix

| Criteria | Weight | Next.js Proxy | Direct Backend |
|----------|--------|---------------|----------------|
| Latency | High | 7/10 | 10/10 |
| Reliability | High | 9/10 | 7/10 |
| Simplicity | Medium | 5/10 | 9/10 |
| Scalability | Medium | 9/10 | 7/10 |
| Maintainability | High | 6/10 | 9/10 |
| Observability | Medium | 9/10 | 6/10 |
| **Weighted Total** | | **7.2/10** | **8.2/10** |

**Note**: Weights should be adjusted based on specific use case requirements.

---

## 7. Conclusion

### For Billing Webhooks
The **direct backend approach** is the better choice because:
1. Billing events are low-volume and infrequent
2. Immediate consistency is critical (merchant sees instant confirmation)
3. Simpler architecture reduces operational overhead
4. No need for complex deduplication (Shopify handles retries)

### For High-Volume E-commerce Events
The **Next.js proxy approach** is justified because:
1. Checkout events are high-volume and bursty
2. Deduplication prevents duplicate AI processing
3. Queue provides resilience against backend downtime
4. Metrics and observability are built-in

### Final Recommendation
**Keep both approaches**, but:
1. Document the decision criteria for future webhooks
2. Add idempotency handling to the direct backend approach
3. Consider unifying under a single approach if team structure allows

---

## Appendix: Code References

- **Next.js Webhook Handler**: `yona-marketing-shopify/src/app/api/webhooks/route.ts`
- **Backend Webhook Handler**: `yona-marketing/backend/app/api/v1/endpoints/shopify_webhooks.py`
- **Configuration**: `yona-marketing-shopify/src/lib/config.ts`
