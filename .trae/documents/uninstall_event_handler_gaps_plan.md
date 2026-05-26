# Uninstall Event Handler Gap Analysis Plan

## Overview

This plan analyzes the current uninstall event handler implementation and identifies gaps according to industry best practices for Shopify app uninstallation.

## Current Architecture

### Flow: Shopify Webhook → Next.js Server → Backend API

1. **Shopify sends** **`app/uninstalled`** **webhook** to the Next.js server
2. **Next.js server** receives the webhook and forwards it to the backend via `POST /api/v1/shops/{store_id}/uninstall`
3. **Backend API** (`dynamic_router.py` lines 682-699) receives the request and calls `StoreService.uninstall_store(store_id)`

### Current Implementation

#### 1. Backend API Endpoint (`app/api/api_v1/dynamic_router.py` lines 682-699)

```python
@api_router.post("/shops/{store_id}/uninstall")
async def uninstall_shop(store_id: UUID):
    """Uninstall a shop"""
    try:
        store = await StoreService.get_store(store_id)
        if not store:
            raise HTTPException(status_code=404, detail=f"Store with ID {store_id} does not exist")
        return await StoreService.uninstall_store(store_id)
```

#### 2. Uninstall Service (`app/services/multitenancy_service.py` lines 317-352)

```python
async def uninstall_store(store_id: UUID) -> Store:
    """Uninstall a store by updating status to 'uninstalled'"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                UPDATE stores
                SET status = 'uninstalled'
                WHERE id = :store_id
                RETURNING id, tenant_id, ...
            """),
            {"store_id": str(store_id)}
        )
```

#### 3. Shopify Webhook Handler (`app/api/v1/endpoints/shopify_webhooks.py` lines 99-240)

The `handle_subscription_update()` webhook handler already handles subscription cancellation when Shopify sends `app_subscriptions/update` with status "cancelled" or "expired".

## Industry Best Practices (from Research)

### 1. Shopify Automatically Handles Subscription Cancellation

**Key Finding**: According to Shopify documentation and community discussions:

* When a merchant uninstalls an app, **Shopify automatically cancels the AppSubscription**

* Shopify sends an `app_subscriptions/update` webhook with `status=cancelled` when the subscription is cancelled due to uninstall

* The app does NOT need to manually cancel the subscription via API

* Reference: [Shopify Community Discussion](https://community.shopify.com/c/shopify-apps/app-subscription-upon-app-reinstallation/m-p/2897838)

### 2. Webhook-Based Subscription Sync (Already Implemented ✓)

The codebase already has proper webhook handling for subscription updates:

* `handle_subscription_update()` in `shopify_webhooks.py` (lines 99-240)

* Handles status changes: "active", "cancelled", "expired", "frozen"

* Updates local subscription status when Shopify sends cancellation webhook

### 3. Grace Period for Accidental Uninstalls

**Best Practice**: Implement a delay (6-24 hours) before fully processing uninstall to handle accidental uninstalls/reinstalls.

### 4. Soft Delete vs Hard Delete

**Best Practice**:

* Mark store as 'uninstalled' (soft delete) - ✓ Already done

* Do NOT delete data immediately

* Allow reactivation if merchant reinstalls

## Identified Gaps

### Gap 1: Store AI Agent Not Paused on Uninstall

**Location**: `app/services/multitenancy_service.py` - `uninstall_store()` method

**Current State**: Only updates store status to 'uninstalled', does NOT set `paused = True`

**Gap**: The store's AI Agent continues to be marked as active (`paused = False`) even after uninstall.

**Impact**:

* AI Agent may continue processing events for uninstalled stores

* Wasted resources on inactive stores

* Potential data inconsistency

**Best Practice**: Set `paused = True` when uninstalling to immediately stop AI processing.

### Gap 2: Missing Uninstall Timestamp

**Location**: `app/services/multitenancy_service.py`

**Gap**: No `uninstalled_at` timestamp is recorded.

**Best Practice**: Add `uninstalled_at` column to stores table and set it during uninstall.

### Gap 3: No Grace Period for Accidental Uninstalls

**Gap**: Uninstall is processed immediately with no delay.

**Best Practice**:

* Add `uninstall_scheduled_at` timestamp

* Implement a grace period (e.g., 6-24 hours) before full cleanup

* Allow cancellation of scheduled uninstall if merchant reinstalls

### Gap 4: Missing Audit Trail

**Gap**: No record is created to track when and why the uninstall occurred.

**Best Practice**: Create an `uninstall_events` table or log uninstall events with:

* Store ID

* Uninstall timestamp

* Source (webhook, API, etc.)

* Reinstall possibility (for grace period)

### Gap 5: Webhook Handler Placeholder

**Location**: `app/api/v1/endpoints/shopify_webhooks.py` lines 309-310

**Current State**:

```python
"app/uninstalled": lambda p: {"success": True, "action": "app_uninstalled", "note": "Handled by Next.js server"},
```

**Gap**: The backend doesn't have a proper handler for the `app/uninstalled` webhook if it were to receive it directly.

**Note**: This is acceptable if the Next.js server always forwards to `/shops/{store_id}/uninstall`, but having a direct handler provides redundancy.

## What the Current Code DOES RIGHT ✓

### 1. Subscription Cancellation via Webhook (Already Implemented)

The `handle_subscription_update()` webhook handler correctly:

* Receives `app_subscriptions/update` webhook from Shopify

* Updates subscription status to 'cancelled' when Shopify sends cancellation

* Sets `cancelled_at` timestamp

* Clears scheduled plan changes

**This is the CORRECT approach** - let Shopify handle the subscription cancellation and sync via webhook.

### 2. Soft Delete Pattern (Already Implemented)

Store status is set to 'uninstalled' rather than hard-deleting data.

### 3. Reactivation Support (Already Implemented)

The `reactivate_and_update_store()` method supports reinstalling merchants.

## Proposed Solution

### Step 1: Enhance Uninstall Store Service

Update `uninstall_store()` in `multitenancy_service.py` to:

1. **Update store status** to 'uninstalled' ✓ (already done)
2. **Pause the store's AI Agent** (`paused = True`) - **NEW**
3. **Set uninstall timestamp** (`uninstalled_at = NOW()`) - **NEW**
4. **Schedule delayed cleanup** (optional grace period) - **NEW**
5. **Log the uninstall event** for audit purposes - **NEW**

### Step 2: Database Schema Updates

Add columns to `stores` table:

* `uninstalled_at` (timestamp) - when the uninstall occurred

* `uninstall_grace_period_end` (timestamp, optional) - for delayed cleanup

### Step 3: Create Uninstall Event Logging

Create `uninstall_events` table for audit trail:

* `id`, `store_id`, `uninstalled_at`, `source`, `grace_period_end`, `processed_at`

### Step 4: Handle Edge Cases

* Store not found (already handled)

* Already uninstalled (idempotency)

* Reinstall during grace period

## Implementation Steps

1. **Database Migration**

   * Add `uninstalled_at` column to stores table

   * Add `uninstall_grace_period_end` column (optional)

   * Create `uninstall_events` table

2. **Enhance multitenancy service**

   * Update `uninstall_store()` to set `paused = True`

   * Update `uninstall_store()` to set `uninstalled_at` timestamp

   * Log uninstall events

3. **Mirror changes in database service**

   * Apply same changes to `database_service.py`

4. **Add grace period handling (optional)**

   * Create scheduled task for delayed cleanup

   * Handle reinstall during grace period

5. **Test scenarios**

   * Uninstall with active subscription

   * Uninstall with no subscription

   * Reinstall after uninstall

   * Retry uninstall (idempotency)

## Files to Modify

1. `backend/app/services/multitenancy_service.py`

   * Enhance `uninstall_store()` method

   * Add pause and timestamp logic

2. `backend/app/services/database_service.py`

   * Mirror changes from multitenancy\_service.py

3. **Database Migration** (new file)

   * Add `uninstalled_at` column

   * Create `uninstall_events` table

## Key Insights from Research

### Shopify Handles Subscription Cancellation Automatically

**Critical Finding**: When a merchant uninstalls an app:

1. Shopify **automatically cancels** the AppSubscription
2. Shopify sends `app_subscriptions/update` webhook with `status=cancelled`
3. The app should **NOT** call `AppSubscriptionCancel` mutation during uninstall
4. The app should rely on the webhook to sync subscription status

**Reference**: [Shopify Community - App subscription upon app reinstallation](https://community.shopify.com/c/shopify-apps/app-subscription-upon-app-reinstallation/m-p/2897838)

### Current Codebase Already Implements Best Practice ✓

The `handle_subscription_update()` webhook handler is the correct implementation. It:

* Listens for subscription updates from Shopify

* Syncs local subscription status when Shopify cancels

* Handles all subscription state changes

## Recommendation

**DO NOT** add Shopify API calls to cancel subscriptions in the uninstall handler. Instead:

1. **Keep the existing webhook-based approach** - it's the industry best practice
2. **Focus on the gaps identified**:

   * Pause AI Agent (`paused = True`)

   * Add `uninstalled_at` timestamp

   * Create audit trail

   * Consider grace period for accidental uninstalls

This approach ensures:

* Subscription status is synced correctly via Shopify webhooks

* No duplicate cancellation attempts

* Proper handling of accidental uninstalls

* Clean audit trail for compliance

