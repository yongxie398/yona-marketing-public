# Downgrade Fix Plan - Comprehensive (Corrected)
## Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
## Date: 2026-04-22
## Version: 2.0 (Corrected pending flags logic)

---

## IMPORTANT CORRECTION: Pending Flags Handling

### The Issue
The webhook handler (`shopify_webhooks.py:L222-229`) has its own logic for handling pending downgrades:

```python
# 7. Handle pending downgrade (merchant approved downgrade)
elif subscription.pending_downgrade and status == "active":
    subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id
    subscription.scheduled_change_date = subscription.current_period_end
    subscription.pending_downgrade = False
    subscription.pending_downgrade_created_at = None
```

**This runs AFTER `handle_plan_change()` is called.**

### The Problem with Clearing Pending Flags in Core
If `_apply_plan_change_core()` clears `pending_downgrade = False`, then the webhook handler's logic at line 223 (`elif subscription.pending_downgrade and status == "active"`) will **NEVER execute** because the condition is already False!

### Correct Approach
The shared core should **NOT** clear pending flags. Instead:

1. **Shared Core** (`_apply_plan_change_core()`):
   - Update `plan_id` or `scheduled_plan_id` based on timing
   - Update period dates
   - Update Shopify IDs
   - Set `status = "active"`
   - **DO NOT clear pending flags**

2. **Webhook Handler** (for webhook flow):
   - Has its own logic at line 222-229 to handle pending downgrades
   - Sets `scheduled_plan_id = pending_downgrade_plan_id`
   - Clears pending flags

3. **Callback Handler** (for callback flow):
   - Should clear pending flags after processing

---

## 1. PROBLEM SUMMARY

### Current Broken State
| Field | Current Value | Expected Value |
|-------|---------------|----------------|
| plan_id | Growth Test ($39) | Starter ($0) |
| shopify_subscription_id | "" (empty) | 35981164832 |
| scheduled_plan_id | Starter | NULL (dev = immediate) |
| pending_downgrade_plan_id | Starter | NULL |

### Root Causes Identified
1. **Plan Detection Bug**: Fuzzy match (`%Growth%`) returns 67 plans, picks wrong one
2. **ID Extraction Bug**: Code looks for `id`, webhook provides `admin_graphql_api_id`
3. **No Timing Detection**: Management service doesn't detect immediate vs next_cycle
4. **No Downgrade Detection**: Management service doesn't check if it's a downgrade
5. **Missing Period Dates**: Webhook doesn't provide period dates, only `created_at`

---

## 2. SOLUTION ARCHITECTURE

### Approach: Shared Core with Wrappers (CORRECTED)

```
┌─────────────────────────────────────────────────────────────────┐
│  Webhook Handler (shopify_webhooks.py)                          │
│  - Extract: admin_graphql_api_id, name, status, created_at      │
│  - Call: SubscriptionManagementService.handle_plan_change()     │
│  - Then: Handle pending downgrade logic (line 222-229)          │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│  Management Service Wrapper                                     │
│  - Detect plan from name (exact match)                          │
│  - Detect if downgrade (compare prices)                         │
│  - Call: _apply_plan_change_core()                              │
│  - NOTE: Does NOT clear pending flags (webhook handler does)    │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│  SHARED CORE: _apply_plan_change_core()                         │
│  - Detect timing (immediate vs next_cycle)                      │
│  - Update fields based on timing                                │
│  - Handle period dates (created_at fallback)                    │
│  - DO NOT clear pending flags                                   │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│  Sync Service Wrapper (existing)                                │
│  - Parameters already prepared                                  │
│  - Call: _apply_plan_change_core()                              │
│  - Then: Clear pending flags (if needed)                        │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. IMPLEMENTATION STEPS

### Step 1: Create Shared Helper Functions

#### 3.1.1 Plan Detection (Exact Match)
**File:** `subscription_sync_service.py` (add new method)

```python
@staticmethod
def detect_plan_exact_match(subscription_name: str, session: Session) -> Optional[Plan]:
    """
    Detect plan using exact name match.
    
    Args:
        subscription_name: Plan name from Shopify (e.g., "Starter", "Growth")
        session: Database session
        
    Returns:
        Plan object if found, None otherwise
    """
    from app.models.billing import Plan
    
    if not subscription_name:
        return None
    
    name = subscription_name.strip()
    
    # Exact match (case-insensitive)
    plan = session.query(Plan).filter(
        Plan.is_active == True,
        Plan.name.ilike(name)
    ).first()
    
    return plan
```

#### 3.1.2 Shopify ID Extraction
**File:** `subscription_sync_service.py` (add new method)

```python
@staticmethod
def extract_shopify_subscription_id(shopify_data: Dict[str, Any]) -> str:
    """
    Extract Shopify subscription ID from various field names.
    
    Supports:
    - id: "35981164832"
    - admin_graphql_api_id: "gid://shopify/AppSubscription/35981164832"
    
    Args:
        shopify_data: Shopify webhook/API data
        
    Returns:
        Extracted subscription ID or empty string
    """
    # Try "id" field first
    shopify_id = shopify_data.get("id", "")
    
    # Fall back to "admin_graphql_api_id"
    if not shopify_id:
        shopify_id = shopify_data.get("admin_graphql_api_id", "")
    
    # Strip GID prefix if present
    if shopify_id.startswith("gid://shopify/AppSubscription/"):
        shopify_id = shopify_id.replace("gid://shopify/AppSubscription/", "")
    
    return shopify_id
```

#### 3.1.3 Period Date Handling
**File:** `subscription_sync_service.py` (add new method)

```python
@staticmethod
def parse_period_dates(
    subscription: Subscription,
    shopify_data: Dict[str, Any]
) -> Tuple[datetime, datetime]:
    """
    Parse or calculate period dates from Shopify data.
    
    For first billing cycle:
    - start_date = created_at
    - end_date = created_at + interval
    
    Args:
        subscription: Current subscription
        shopify_data: Shopify webhook/API data
        
    Returns:
        Tuple of (period_start, period_end)
    """
    from datetime import datetime, timezone, timedelta
    
    # Try to get dates from webhook data
    period_start = None
    period_end = None
    
    if "current_period_start" in shopify_data:
        try:
            period_start = datetime.fromisoformat(
                shopify_data["current_period_start"].replace("Z", "+00:00")
            )
        except (ValueError, AttributeError):
            pass
    
    if "current_period_end" in shopify_data:
        try:
            period_end = datetime.fromisoformat(
                shopify_data["current_period_end"].replace("Z", "+00:00")
            )
        except (ValueError, AttributeError):
            pass
    
    # Fallback: use created_at as period_start
    if period_start is None and "created_at" in shopify_data:
        try:
            created_at = shopify_data["created_at"]
            # Handle Shopify's format: "2026-04-22T06:42:37-04:00"
            if isinstance(created_at, str):
                period_start = datetime.fromisoformat(created_at)
        except (ValueError, AttributeError):
            pass
    
    # Final fallback: current time
    if period_start is None:
        period_start = datetime.now(timezone.utc)
    
    # Calculate period_end if not provided
    if period_end is None:
        interval = shopify_data.get("interval", "every_30_days")
        
        if interval == "every_30_days":
            period_end = period_start + timedelta(days=30)
        elif interval == "every_365_days" or interval == "yearly":
            period_end = period_start + timedelta(days=365)
        elif interval == "every_90_days" or interval == "quarterly":
            period_end = period_start + timedelta(days=90)
        else:
            # Default to 30 days
            period_end = period_start + timedelta(days=30)
    
    return period_start, period_end
```

---

### Step 2: Create Shared Core Method (CORRECTED)

**File:** `subscription_sync_service.py` (add new method)

```python
@staticmethod
async def _apply_plan_change_core(
    subscription: Subscription,
    new_plan_id: UUID,
    new_shopify_data: Dict[str, Any],
    is_downgrade: bool,
    session: Session
) -> bool:
    """
    Core logic for applying plan changes.
    
    This is the single source of truth for plan change logic.
    Both ManagementService and SyncService should call this method.
    
    IMPORTANT: This method does NOT clear pending downgrade flags.
    The caller (webhook handler or callback handler) is responsible
    for clearing pending flags at the appropriate time.
    
    Args:
        subscription: Subscription to update
        new_plan_id: UUID of the new plan
        new_shopify_data: Data from Shopify
        is_downgrade: True if this is a downgrade
        session: Database session
        
    Returns:
        True if changes were made
    """
    from datetime import datetime, timezone
    
    changes_made = False
    
    # 1. Handle downgrade timing
    if is_downgrade:
        # Detect timing using existing method
        old_period_end = subscription.current_period_end
        new_period_start = None
        
        # Try to get new period start
        if "current_period_start" in new_shopify_data:
            try:
                new_period_start = datetime.fromisoformat(
                    new_shopify_data["current_period_start"].replace("Z", "+00:00")
                )
            except (ValueError, AttributeError):
                pass
        
        # Fallback to created_at
        if new_period_start is None and "created_at" in new_shopify_data:
            try:
                created_at = new_shopify_data["created_at"]
                if isinstance(created_at, str):
                    new_period_start = datetime.fromisoformat(created_at)
            except (ValueError, AttributeError):
                pass
        
        timing = SubscriptionSyncService.detect_downgrade_timing(
            old_period_end, new_period_start
        )
        
        logger.info(f"[CORE] Downgrade timing: {timing}")
        
        if timing == "immediate":
            # Dev environment: apply immediately
            subscription.plan_id = new_plan_id
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
            logger.info(f"[CORE] Applied immediate downgrade: plan_id={new_plan_id}")
            changes_made = True
        elif timing == "next_cycle":
            # Prod environment: schedule for next cycle
            # NOTE: pending_downgrade flags are NOT cleared here
            # The webhook/callback handler will set scheduled_plan_id from pending_downgrade_plan_id
            subscription.scheduled_plan_id = new_plan_id
            subscription.scheduled_change_date = subscription.current_period_end
            logger.info(f"[CORE] Scheduled downgrade for next cycle: scheduled_plan_id={new_plan_id}")
            changes_made = True
        else:
            logger.warning(f"[CORE] Unknown timing '{timing}', no changes made")
    else:
        # Upgrade: always immediate
        subscription.plan_id = new_plan_id
        subscription.scheduled_plan_id = None
        subscription.scheduled_change_date = None
        logger.info(f"[CORE] Applied immediate upgrade: plan_id={new_plan_id}")
        changes_made = True
    
    # 2. Update period dates
    period_start, period_end = SubscriptionSyncService.parse_period_dates(
        subscription, new_shopify_data
    )
    subscription.current_period_start = period_start
    subscription.current_period_end = period_end
    
    # 3. Update Shopify IDs
    shopify_id = SubscriptionSyncService.extract_shopify_subscription_id(new_shopify_data)
    if shopify_id:
        subscription.shopify_subscription_id = shopify_id
        subscription.shopify_recurring_charge_id = shopify_id
    
    # 4. Update status and timestamps
    # NOTE: pending_downgrade flags are NOT cleared here
    subscription.status = "active"
    subscription.cancelled_at = None
    subscription.updated_at = datetime.now(timezone.utc)
    
    return changes_made
```

---

### Step 3: Update SubscriptionManagementService.handle_plan_change()

**File:** `subscription_management_service.py`

Replace the entire method with:

```python
@staticmethod
async def handle_plan_change(
    predecessor: Subscription,
    new_shopify_data: Dict[str, Any],
    store: Store,
    session: Session
) -> Subscription:
    """
    Handle a plan change by updating the existing subscription.
    
    This method:
    1. Detects the new plan from subscription name (exact match)
    2. Detects if this is a downgrade
    3. Uses shared core logic for timing detection and field updates
    
    IMPORTANT: This method does NOT clear pending downgrade flags.
    The webhook handler (shopify_webhooks.py:L222-229) handles that.
    
    Args:
        predecessor: The existing subscription being updated
        new_shopify_data: Data from Shopify about the new subscription
        store: The store associated with the subscription
        session: SQLAlchemy session for database operations
        
    Returns:
        The updated Subscription object
    """
    from app.services.subscription_sync_service import SubscriptionSyncService
    from app.models.billing import Plan
    
    logger.info(
        f"[PLAN_CHANGE] Handling plan change for store {store.id}, "
        f"subscription {predecessor.id}"
    )
    
    # 1. Detect new plan from subscription name (EXACT MATCH)
    subscription_name = new_shopify_data.get("name", "")
    new_plan = SubscriptionSyncService.detect_plan_exact_match(subscription_name, session)
    
    if new_plan:
        new_plan_id = new_plan.id
        logger.info(f"[PLAN_CHANGE] Detected plan: {new_plan.name} (ID: {new_plan_id})")
    else:
        # Fallback: keep current plan
        new_plan_id = predecessor.plan_id
        logger.warning(
            f"[PLAN_CHANGE] Could not detect plan from name '{subscription_name}', "
            f"keeping existing plan_id={new_plan_id}"
        )
    
    # 2. Detect if this is a downgrade
    is_downgrade = False
    if new_plan_id != predecessor.plan_id:
        old_plan = session.query(Plan).filter(Plan.id == predecessor.plan_id).first()
        if old_plan and new_plan:
            old_price = float(old_plan.price_monthly or 0)
            new_price = float(new_plan.price_monthly or 0)
            is_downgrade = new_price < old_price
            logger.info(
                f"[PLAN_CHANGE] Price comparison: old=${old_price}, new=${new_price}, "
                f"is_downgrade={is_downgrade}"
            )
    
    # 3. Use shared core logic
    # NOTE: Core does NOT clear pending flags - webhook handler does that
    await SubscriptionSyncService._apply_plan_change_core(
        subscription=predecessor,
        new_plan_id=new_plan_id,
        new_shopify_data=new_shopify_data,
        is_downgrade=is_downgrade,
        session=session
    )
    
    logger.info(
        f"[PLAN_CHANGE] Updated subscription {predecessor.id} "
        f"for store {store.id}"
    )
    
    return predecessor
```

---

### Step 4: Update SubscriptionSyncService.handle_plan_change()

**File:** `subscription_sync_service.py`

Simplify to use shared core:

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
    Handle plan change (upgrade or downgrade) for a subscription.
    
    This is a wrapper around _apply_plan_change_core() for callers
    that have already determined the plan and downgrade status.
    
    NOTE: This method does NOT clear pending downgrade flags.
    The caller is responsible for clearing pending flags.
    
    Args:
        subscription: Local subscription object
        new_plan_id: UUID of the new plan
        new_shopify_data: Data from Shopify API or webhook
        is_downgrade: True if this is a downgrade, False for upgrade
        session: Database session
        
    Returns:
        True if changes were made, False otherwise
    """
    logger.info(
        f"[PLAN_CHANGE] Handling {'downgrade' if is_downgrade else 'upgrade'} "
        f"for subscription {subscription.id}: plan_id={new_plan_id}"
    )
    
    # NOTE: Core does NOT clear pending flags - caller does that
    return await SubscriptionSyncService._apply_plan_change_core(
        subscription=subscription,
        new_plan_id=new_plan_id,
        new_shopify_data=new_shopify_data,
        is_downgrade=is_downgrade,
        session=session
    )
```

---

### Step 5: Update Webhook Handler

**File:** `shopify_webhooks.py`

Update ID extraction (around line 139):

```python
# Before:
# shopify_subscription_id = subscription_data.get("id", "").replace("gid://shopify/AppSubscription/", "")

# After:
from app.services.subscription_sync_service import SubscriptionSyncService
shopify_subscription_id = SubscriptionSyncService.extract_shopify_subscription_id(subscription_data)
```

**IMPORTANT:** The pending downgrade logic at line 222-229 should remain as-is:

```python
# 7. Handle pending downgrade (merchant approved downgrade)
elif subscription.pending_downgrade and status == "active":
    logger.info(f"[WEBHOOK] Processing pending downgrade for subscription {subscription.id}")
    logger.debug(f"[WEBHOOK] Pending downgrade payload: {subscription_data}")
    subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id
    subscription.scheduled_change_date = subscription.current_period_end
    subscription.pending_downgrade = False
    subscription.pending_downgrade_created_at = None
```

---

### Step 6: Fix Data for Store c0bd2655-f86e-4441-bf59-a7080e72f3e5

**SQL to fix current broken state:**

```sql
-- Fix the subscription state for dev environment (immediate downgrade)
UPDATE subscriptions
SET 
    plan_id = '4961ace7-8048-49ee-96ef-5255e721e69c',  -- Starter plan
    shopify_subscription_id = '35981164832',  -- New Shopify ID from webhook
    shopify_recurring_charge_id = '35981164832',
    scheduled_plan_id = NULL,  -- Already applied in dev
    scheduled_change_date = NULL,  -- Already applied in dev
    pending_downgrade = FALSE,
    pending_downgrade_plan_id = NULL,
    pending_downgrade_created_at = NULL,
    current_period_start = '2026-04-22T10:42:37+00:00',  -- From webhook created_at
    current_period_end = '2026-05-22T10:42:37+00:00',  -- +30 days
    updated_at = NOW()
WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';
```

---

## 4. FLOW COMPARISON: Dev vs Prod

### Development Environment (Immediate)

```
1. Merchant requests downgrade
   ↓
2. BillingService sets pending_downgrade = True
   ↓
3. Shopify processes immediately (dev behavior)
   ↓
4. Webhook received with new subscription (ACTIVE)
   ↓
5. handle_plan_change() called
   - Detects plan: "Starter"
   - Detects downgrade: True
   - Timing: immediate (new_period_start < old_period_end)
   - Updates: plan_id = Starter, scheduled_plan_id = NULL
   ↓
6. Webhook handler pending logic (line 222-229)
   - Condition: pending_downgrade = True AND status = "active" ✓
   - Sets: scheduled_plan_id = pending_downgrade_plan_id (Starter)
   - Clears: pending_downgrade = False
   ↓
7. Final state:
   - plan_id = Starter (immediate)
   - scheduled_plan_id = Starter (from pending logic)
   - pending_downgrade = False
```

**Issue:** In dev, both `plan_id` and `scheduled_plan_id` end up as Starter, which is redundant but not harmful.

### Production Environment (Next Cycle)

```
1. Merchant requests downgrade
   ↓
2. BillingService sets pending_downgrade = True
   ↓
3. Shopify schedules for next cycle (prod behavior)
   ↓
4. Webhook received with new subscription (ACTIVE)
   ↓
5. handle_plan_change() called
   - Detects plan: "Starter"
   - Detects downgrade: True
   - Timing: next_cycle (new_period_start ≈ old_period_end)
   - Updates: plan_id = Growth (unchanged), scheduled_plan_id = Starter
   ↓
6. Webhook handler pending logic (line 222-229)
   - Condition: pending_downgrade = True AND status = "active" ✓
   - Sets: scheduled_plan_id = pending_downgrade_plan_id (Starter)
   - Clears: pending_downgrade = False
   ↓
7. Final state:
   - plan_id = Growth (current plan)
   - scheduled_plan_id = Starter (from pending logic)
   - pending_downgrade = False
```

**This is correct for prod!**

---

## 5. SUMMARY OF CHANGES

| File | Change Type | Description |
|------|-------------|-------------|
| `subscription_sync_service.py` | Add | `detect_plan_exact_match()` |
| `subscription_sync_service.py` | Add | `extract_shopify_subscription_id()` |
| `subscription_sync_service.py` | Add | `parse_period_dates()` |
| `subscription_sync_service.py` | Add | `_apply_plan_change_core()` (does NOT clear pending) |
| `subscription_sync_service.py` | Modify | `handle_plan_change()` - use core |
| `subscription_management_service.py` | Modify | `handle_plan_change()` - use core |
| `shopify_webhooks.py` | Modify | Use shared ID extraction |
| `shopify_webhooks.py` | Keep | Pending downgrade logic at line 222-229 |

---

## 6. KEY PRINCIPLE

**Separation of Concerns:**
- **Shared Core**: Handles timing detection and field updates
- **Webhook Handler**: Handles pending flag logic (sets scheduled fields from pending)
- **Callback Handler**: Handles pending flag logic for callback flow

This ensures the webhook handler's logic at line 222-229 can properly execute.
