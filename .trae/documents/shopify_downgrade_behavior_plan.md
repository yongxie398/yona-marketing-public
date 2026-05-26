# Shopify Downgrade Behavior Differences - Implementation Plan

## 1. Problem Statement

### Current Understanding

- **Production Environment**: Downgrades take effect at the **end of the current billing cycle** (next cycle)
- **Development Environment**: Downgrades take effect **immediately** (current cycle)

### Impact on Our App

Our current implementation assumes downgrades always take effect at the next cycle, which causes issues in dev environment where downgrades are immediate.

---

## 2. Current Implementation Analysis

### 2.1 Downgrade Flow in Our Code

```
User requests downgrade
    ↓
ShopifyBillingService.cancel_app_subscription()
    - prorate=false (for scheduled cancellation)
    - Sets local subscription.status = "pending_cancellation"
    ↓
Shopify creates new subscription immediately (in dev)
    ↓
Webhook received: APP_SUBSCRIPTIONS_UPDATE
    ↓
handle_subscription_update()
    ↓
SubscriptionSyncService.sync_from_shopify()
    ↓
_handle_status_transition()
```

### 2.2 Key Code Locations

#### A. Cancellation with Future Date (shopify_billing_service.py:1251-1359)

```python
async def cancel_app_subscription(store_id, effective_date=None):
    # effective_date in future = disable auto-renewal (prorate: false)
    # effective_date None/immediate = prorated refund (prorate: true)
    prorate = effective_date is None or effective_date <= datetime.now(timezone.utc)
    
    if prorate:
        subscription.status = "cancelled"  # Immediate
    else:
        subscription.status = "pending_cancellation"  # End of period
```

#### B. Webhook Handler (shopify_webhooks.py:212-228)

```python
# Handle pending cancellation (merchant approved cancellation)
if subscription.pending_cancellation and status == "active":
    subscription.scheduled_plan_id = None
    subscription.scheduled_change_date = None
    subscription.pending_cancellation = False

# Handle pending downgrade (merchant approved downgrade)
elif subscription.pending_downgrade and status == "active":
    subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id
    subscription.scheduled_change_date = subscription.current_period_end
    subscription.pending_downgrade = False
```

### 2.3 The Problem

In **dev environment**, when a downgrade is initiated:

1. Shopify **immediately** creates a new subscription with the new plan
2. The old subscription is marked as cancelled
3. Our webhook receives the update but doesn't recognize this as an immediate downgrade
4. We still set `scheduled_change_date = current_period_end` (wrong for dev!)

---

## 3. Detection Mechanisms

### 3.1 Correct Detection Logic

Compare **old subscription period end** with **new subscription period start**:

| Environment | Old Period | New Period Start | Relationship |
|-------------|-----------|------------------|--------------|
| **Dev (Immediate)** | 4.15 - 5.15 | 4.20 | New start ≠ Old end (gap or overlap) |
| **Prod (Next-cycle)** | 4.15 - 5.15 | 5.15 | New start = Old end (seamless) |

```python
def detect_downgrade_timing(old_subscription, new_shopify_data):
    """
    Detect if downgrade is immediate or next-cycle.
    
    Returns:
        "immediate" - New period starts before old period ends (dev behavior)
        "next_cycle" - New period starts when old period ends (prod behavior)
    """
    old_period_end = old_subscription.current_period_end
    new_period_start = parse_datetime(new_shopify_data.get('current_period_start'))
    
    if not old_period_end or not new_period_start:
        return "unknown"
    
    # Calculate difference in hours
    diff_hours = (new_period_start - old_period_end).total_seconds() / 3600
    
    # If new start is within 1 hour of old end, it's next-cycle (seamless)
    if abs(diff_hours) < 1:
        return "next_cycle"
    
    # Otherwise it's immediate (new period starts mid-cycle)
    return "immediate"
```

---

## 4. Recommended Solution: Shared Service Pattern

### 4.1 Architecture Principle

Use **SubscriptionSyncService** as the single source of truth for:
1. Downgrade timing detection
2. Plan change handling (both immediate and scheduled)
3. State synchronization

This ensures callback and webhook handlers share the same logic.

### 4.2 Service Responsibilities

```
┌─────────────────────────────────────────────────────────────┐
│                 SubscriptionSyncService                     │
├─────────────────────────────────────────────────────────────┤
│  1. detect_downgrade_timing()                               │
│     - Compare old_period_end vs new_period_start            │
│     - Return: "immediate" | "next_cycle" | "unknown"        │
│                                                             │
│  2. handle_plan_change()                                    │
│     - Detect if it's upgrade or downgrade                   │
│     - For downgrade: detect timing                          │
│     - Apply immediate change OR schedule for later          │
│                                                             │
│  3. sync_from_shopify()                                     │
│     - Existing sync logic                                   │
│     - Call handle_plan_change() when plan changes           │
└─────────────────────────────────────────────────────────────┘
                              │
          ┌───────────────────┴───────────────────┐
          ▼                                       ▼
┌─────────────────────┐                 ┌─────────────────────┐
│   Callback Handler  │                 │   Webhook Handler   │
│  (billing.py:1130)  │                 │ (shopify_webhooks)  │
├─────────────────────┤                 ├─────────────────────┤
│ 1. Get new sub data │                 │ 1. Receive webhook  │
│    from Shopify API │                 │ 2. Find old sub     │
│ 2. Find old sub     │                 │ 3. Call             │
│ 3. Call             │                 │    sync_from_shopify│
│    handle_plan_     │                 │                     │
│    change()         │                 │                     │
└─────────────────────┘                 └─────────────────────┘
```

### 4.3 Implementation Steps

#### Step 1: Add detect_downgrade_timing() to SubscriptionSyncService

**File**: `subscription_sync_service.py`

Add a new static method:

```python
@staticmethod
def detect_downgrade_timing(
    old_period_end: datetime,
    new_period_start: datetime
) -> str:
    """
    Detect if a plan change is immediate or scheduled for next cycle.
    
    Args:
        old_period_end: End date of the current billing period
        new_period_start: Start date of the new billing period
        
    Returns:
        "immediate" - Change takes effect immediately (dev environment)
        "next_cycle" - Change scheduled for end of current period (prod)
        "unknown" - Cannot determine (missing dates)
    """
    pass  # Implementation
```

#### Step 2: Add handle_plan_change() to SubscriptionSyncService

**File**: `subscription_sync_service.py`

Add a new static method that centralizes plan change logic:

```python
@staticmethod
async def handle_plan_change(
    subscription,
    new_plan_id: UUID,
    new_shopify_data: Dict[str, Any],
    is_downgrade: bool,
    session: Session
) -> bool:
    """
    Handle plan change with proper timing detection.
    
    This method:
    1. Detects if it's immediate or next-cycle change
    2. Updates subscription accordingly
    3. Handles scheduled fields correctly
    
    Args:
        subscription: Current subscription object
        new_plan_id: UUID of the new plan
        new_shopify_data: Data from Shopify about new subscription
        is_downgrade: True if this is a downgrade, False if upgrade
        session: SQLAlchemy session
        
    Returns:
        True if changes were made
    """
    pass  # Implementation
```

#### Step 3: Update sync_from_shopify() to use handle_plan_change()

**File**: `subscription_sync_service.py`

Modify the plan change detection section (around line 156-181) to call `handle_plan_change()`.

#### Step 4: Update Callback Handler

**File**: `billing.py:1130-1267`

Replace the downgrade handling logic (lines 1248-1267) with a call to `SubscriptionSyncService.handle_plan_change()`.

Before:
```python
# For downgrade action, set the scheduled fields now that approval is confirmed
if action == "downgrade":
    subscription = session.query(Subscription).filter(...)
    if subscription and subscription.pending_downgrade:
        subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id
        subscription.scheduled_change_date = subscription.current_period_end
        # ... always schedules for next cycle
```

After:
```python
# For downgrade action, detect timing and handle appropriately
if action == "downgrade":
    # Get new subscription details from Shopify
    new_sub_data = await ShopifyBillingService.get_subscription_details(charge_id)
    
    # Use shared service to handle plan change
    await SubscriptionSyncService.handle_plan_change(
        subscription=subscription,
        new_plan_id=subscription.pending_downgrade_plan_id,
        new_shopify_data=new_sub_data,
        is_downgrade=True,
        session=session
    )
```

#### Step 5: Update Webhook Handler

**File**: `shopify_webhooks.py`

Ensure the webhook handler calls `sync_from_shopify()` which will internally use `handle_plan_change()`.

No major changes needed if Step 3 is done correctly.

### 4.4 Data Flow Examples

#### Scenario A: Dev Environment (Immediate Downgrade)

```
User downgrades Growth → Starter on 4.20
    ↓
Callback received with new subscription ID
    ↓
Query Shopify API:
    Old sub: period_end = 5.15
    New sub: period_start = 4.20
    ↓
detect_downgrade_timing(5.15, 4.20) → "immediate"
    ↓
handle_plan_change():
    - subscription.plan_id = starter_plan_id (immediate)
    - subscription.scheduled_plan_id = None
    - subscription.scheduled_change_date = None
    - Log: "[DOWNGRADE] Immediate downgrade applied"
```

#### Scenario B: Prod Environment (Next-Cycle Downgrade)

```
User downgrades Growth → Starter on 4.20
    ↓
Callback received with new subscription ID
    ↓
Query Shopify API:
    Old sub: period_end = 5.15
    New sub: period_start = 5.15
    ↓
detect_downgrade_timing(5.15, 5.15) → "next_cycle"
    ↓
handle_plan_change():
    - subscription.plan_id = growth_plan_id (unchanged for now)
    - subscription.scheduled_plan_id = starter_plan_id
    - subscription.scheduled_change_date = 5.15
    - Log: "[DOWNGRADE] Next-cycle downgrade scheduled"
```

---

## 5. Code Structure

### 5.1 SubscriptionSyncService Interface

```python
class SubscriptionSyncService:
    
    @staticmethod
    async def sync_from_shopify(subscription, shopify_data, source):
        """Main sync entry point - used by webhook handler."""
        pass
    
    @staticmethod
    async def handle_plan_change(subscription, new_plan_id, new_shopify_data, 
                                  is_downgrade, session):
        """Handle plan change with timing detection - used by callback handler."""
        pass
    
    @staticmethod
    def detect_downgrade_timing(old_period_end, new_period_start):
        """Detect if change is immediate or next-cycle."""
        pass
    
    @staticmethod
    def _handle_status_transition(subscription, old_status, new_status, shopify_data):
        """Internal: Handle status changes."""
        pass
    
    @staticmethod
    def _detect_plan_from_name(subscription_name):
        """Internal: Detect plan from subscription name."""
        pass
```

### 5.2 Handler Integration

**Callback Handler** (`billing.py`):
- Calls `ShopifyBillingService.get_subscription_details()` to get new sub data
- Calls `SubscriptionSyncService.handle_plan_change()` to apply changes

**Webhook Handler** (`shopify_webhooks.py`):
- Calls `SubscriptionSyncService.sync_from_shopify()` which handles everything

---

## 6. Testing Strategy

### 6.1 Unit Tests

```python
# test_downgrade_detection.py

def test_detect_downgrade_timing_immediate():
    """Dev environment: new period starts mid-cycle."""
    old_end = datetime(2026, 5, 15)
    new_start = datetime(2026, 4, 20)  # Before old end
    
    result = SubscriptionSyncService.detect_downgrade_timing(old_end, new_start)
    assert result == "immediate"

def test_detect_downgrade_timing_next_cycle():
    """Prod environment: new period starts when old ends."""
    old_end = datetime(2026, 5, 15)
    new_start = datetime(2026, 5, 15)  # Same as old end
    
    result = SubscriptionSyncService.detect_downgrade_timing(old_end, new_start)
    assert result == "next_cycle"

def test_handle_plan_change_immediate_downgrade():
    """Verify immediate downgrade updates plan immediately."""
    pass

def test_handle_plan_change_next_cycle_downgrade():
    """Verify next-cycle downgrade sets scheduled fields."""
    pass
```

### 6.2 Integration Tests

| Scenario | Old Period | New Period Start | Expected Behavior |
|----------|-----------|------------------|-------------------|
| Dev downgrade | 4.15-5.15 | 4.20 | Immediate plan change |
| Prod downgrade | 4.15-5.15 | 5.15 | Scheduled plan change |
| Upgrade | Any | Any | Immediate plan change |

---

## 7. Implementation Checklist

- [ ] **Step 1**: Add `detect_downgrade_timing()` to `subscription_sync_service.py`
- [ ] **Step 2**: Add `handle_plan_change()` to `subscription_sync_service.py`
- [ ] **Step 3**: Update `sync_from_shopify()` to use `handle_plan_change()`
- [ ] **Step 4**: Update callback handler (`billing.py:1248-1267`)
- [ ] **Step 5**: Verify webhook handler works correctly
- [ ] **Step 6**: Add comprehensive logging
- [ ] **Step 7**: Write unit tests
- [ ] **Step 8**: Test in dev environment
- [ ] **Step 9**: Deploy to production

---

## 8. Benefits of This Approach

1. **Single Source of Truth**: All plan change logic in one service
2. **Consistency**: Callback and webhook use same detection logic
3. **Testability**: Easy to unit test detection algorithm
4. **Maintainability**: Changes only needed in one place
5. **Environment Agnostic**: Works in both dev and prod without configuration
