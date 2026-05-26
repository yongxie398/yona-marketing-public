# Consolidation Analysis: handle_plan_change Methods

## Can We Consolidate?

### Method Signatures Comparison

```python
# SubscriptionManagementService.handle_plan_change()
async def handle_plan_change(
    predecessor: Subscription,
    new_shopify_data: Dict[str, Any],
    store: Store,
    session: Session
) -> Subscription

# SubscriptionSyncService.handle_plan_change()
async def handle_plan_change(
    subscription,
    new_plan_id: UUID,
    new_shopify_data: Dict[str, Any],
    is_downgrade: bool,
    session: Session
) -> bool
```

### Key Differences

| Aspect | Management Service | Sync Service |
|--------|-------------------|--------------|
| **Returns** | Subscription object | bool (changes_made) |
| **Plan Detection** | Internal (detect_plan_from_name) | External (passed as param) |
| **Downgrade Detection** | None | Passed as `is_downgrade` param |
| **Store Parameter** | Yes | No |
| **New Plan ID** | Detected internally | Passed as parameter |

### Challenge: Different Callers Have Different Context

**Webhook Handler (`shopify_webhooks.py:172`):**
- Has: `store`, `session`, `subscription_data` (raw webhook payload)
- Needs: Plan detection from name, downgrade detection, timing detection
- Context: New subscription created in Shopify

**Billing Callback (`billing.py:1346`):**
- Has: `subscription`, `new_plan_id`, `is_downgrade`, `session`
- Needs: Timing detection, proper field updates
- Context: Merchant approved plan change in Shopify

**Sync Service (`subscription_sync_service.py:192`):**
- Has: `subscription`, `detected_plan`, `is_downgrade`, `session`
- Needs: Timing detection, proper field updates
- Context: Syncing from Shopify API/webhook

## Recommended Approach: Shared Core Logic with Wrappers

Instead of full consolidation, create a **shared core method** that both services can call.

### Proposed Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Webhook Handler (shopify_webhooks.py)                      │
│  - Extract data from payload                                │
│ - Detect plan from name                                     │
│ - Detect if downgrade                                       │
│ - Call: SubscriptionManagementService.handle_plan_change()  │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  Billing Callback (billing.py)                              │
│  - Plan already detected                                    │
│  - Downgrade already determined                             │
│  - Call: SubscriptionSyncService.handle_plan_change()       │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  Shared Core: _apply_plan_change()                          │
│  - Timing detection                                         │
│  - Field updates (plan_id, scheduled_plan_id, etc.)         │
│  - Period date handling                                     │
│  - Clear pending flags                                      │
└─────────────────────────────────────────────────────────────┘
```

### Shared Core Method Design

```python
# In subscription_sync_service.py (or new shared module)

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
    
    Handles:
    - Timing detection for downgrades
    - Field updates (plan_id, scheduled_plan_id, etc.)
    - Period date handling
    - Clearing pending flags
    
    Returns True if changes were made.
    """
    # 1. Detect timing for downgrades
    if is_downgrade:
        timing = _detect_timing(subscription, new_shopify_data)
        if timing == "immediate":
            subscription.plan_id = new_plan_id
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
        else:  # next_cycle
            subscription.scheduled_plan_id = new_plan_id
            subscription.scheduled_change_date = subscription.current_period_end
    else:  # upgrade
        subscription.plan_id = new_plan_id
    
    # 2. Handle period dates
    _update_period_dates(subscription, new_shopify_data)
    
    # 3. Clear pending flags
    subscription.pending_downgrade = False
    subscription.pending_downgrade_plan_id = None
    subscription.pending_downgrade_created_at = None
    
    # 4. Update Shopify IDs
    _update_shopify_ids(subscription, new_shopify_data)
    
    subscription.updated_at = datetime.now(timezone.utc)
    return True
```

### Wrapper Methods

**SubscriptionManagementService.handle_plan_change():**
```python
async def handle_plan_change(
    predecessor: Subscription,
    new_shopify_data: Dict[str, Any],
    store: Store,
    session: Session
) -> Subscription:
    # 1. Detect plan from name (with exact match fix)
    new_plan = detect_plan_exact_match(new_shopify_data.get("name", ""), session)
    
    # 2. Detect if downgrade
    is_downgrade = _is_downgrade(predecessor.plan_id, new_plan.id, session)
    
    # 3. Call shared core
    await _apply_plan_change_core(
        subscription=predecessor,
        new_plan_id=new_plan.id,
        new_shopify_data=new_shopify_data,
        is_downgrade=is_downgrade,
        session=session
    )
    
    return predecessor
```

**SubscriptionSyncService.handle_plan_change():**
```python
async def handle_plan_change(
    subscription,
    new_plan_id: UUID,
    new_shopify_data: Dict[str, Any],
    is_downgrade: bool,
    session: Session
) -> bool:
    # Call shared core directly (parameters already prepared)
    return await _apply_plan_change_core(
        subscription=subscription,
        new_plan_id=new_plan_id,
        new_shopify_data=new_shopify_data,
        is_downgrade=is_downgrade,
        session=session
    )
```

## Shared Helper Functions

### 1. Plan Detection (Exact Match)
```python
def detect_plan_exact_match(subscription_name: str, session: Session) -> Optional[Plan]:
    """Detect plan using exact name match."""
    if not subscription_name:
        return None
    
    # Try exact match first
    plan = session.query(Plan).filter(
        Plan.is_active == True,
        Plan.name.ilike(subscription_name.strip())
    ).first()
    
    return plan
```

### 2. Timing Detection
```python
def _detect_timing(subscription: Subscription, new_shopify_data: Dict) -> str:
    """Detect if downgrade is immediate or next_cycle."""
    old_period_end = subscription.current_period_end
    
    # Try to get new period start from various fields
    new_period_start = None
    if "current_period_start" in new_shopify_data:
        new_period_start = parse_date(new_shopify_data["current_period_start"])
    elif "created_at" in new_shopify_data:
        new_period_start = parse_date(new_shopify_data["created_at"])
    
    return detect_downgrade_timing(old_period_end, new_period_start)
```

### 3. Period Date Handling
```python
def _update_period_dates(subscription: Subscription, new_shopify_data: Dict):
    """Update period dates from webhook data."""
    # Use current_period_start if available
    if "current_period_start" in new_shopify_data:
        subscription.current_period_start = parse_date(new_shopify_data["current_period_start"])
    elif "created_at" in new_shopify_data:
        subscription.current_period_start = parse_date(new_shopify_data["created_at"])
    
    # Use current_period_end if available, otherwise calculate
    if "current_period_end" in new_shopify_data:
        subscription.current_period_end = parse_date(new_shopify_data["current_period_end"])
    else:
        interval = new_shopify_data.get("interval", "every_30_days")
        days = 30
        if interval == "every_365_days":
            days = 365
        elif interval == "every_90_days":
            days = 90
        subscription.current_period_end = subscription.current_period_start + timedelta(days=days)
```

### 4. Shopify ID Extraction
```python
def _update_shopify_ids(subscription: Subscription, new_shopify_data: Dict):
    """Extract and update Shopify subscription ID."""
    shopify_id = new_shopify_data.get("id", "")
    if not shopify_id:
        shopify_id = new_shopify_data.get("admin_graphql_api_id", "")
    
    if shopify_id.startswith("gid://shopify/AppSubscription/"):
        shopify_id = shopify_id.replace("gid://shopify/AppSubscription/", "")
    
    if shopify_id:  # Only update if not empty
        subscription.shopify_subscription_id = shopify_id
        subscription.shopify_recurring_charge_id = shopify_id
```

## Benefits of This Approach

1. **Single Core Logic**: `_apply_plan_change_core()` is the single source of truth
2. **Context-Specific Wrappers**: Each caller can prepare parameters appropriately
3. **Shared Helpers**: Common operations (plan detection, timing, dates) are reusable
4. **Minimal Refactoring**: Existing method signatures preserved
5. **Testability**: Core logic can be tested independently

## Implementation Plan

1. Create shared helper functions
2. Create `_apply_plan_change_core()` method
3. Update `SubscriptionManagementService.handle_plan_change()` to use core
4. Update `SubscriptionSyncService.handle_plan_change()` to use core
5. Update `detect_plan_from_name()` to use exact match
6. Fix ID extraction in webhook handler

This approach balances consolidation with practicality, avoiding breaking changes while ensuring consistent behavior.
