# Comprehensive Billing Cycle Fix Plan — Store c0bd2655

## Problem Statement

When a plan switch happens mid-period, the current code:

1. Closes the old summary (sets `status = "closed"`)
2. Creates a new summary with `billing_period_start = subscription.current_period_start`

**But the old summary's** **`billing_period_end`** **is NOT updated**, so the two periods overlap. This means `recalculate_billing_summary()` would count the same billing events in both summaries, causing double-counting.

Additionally, several data-level gaps from prior migrations were never applied or didn't clean up existing data.

***

## Gaps to Fix

| #     | Gap                                                                                          | Severity  | Type             |
| ----- | -------------------------------------------------------------------------------------------- | --------- | ---------------- |
| FIX-1 | Billing summary period overlap on plan switch — old `billing_period_end` not truncated       | 🔴 HIGH   | Code + Migration |
| FIX-2 | Historical overlapping summaries need cleanup (9 stale closed summaries)                     | 🔴 HIGH   | Migration        |
| FIX-3 | Plan type drift — 5 billing\_events have `plan_type='growth'` but `plan_id` → Starter        | 🔴 HIGH   | Migration        |
| FIX-4 | Test plans not cleaned — 5 test plans still active in production                             | 🟡 MEDIUM | Migration        |
| FIX-5 | `invoices` timestamps without timezone — `shopify_billing_period_end`, `shopify_billed_at`   | 🟡 MEDIUM | Migration        |
| FIX-6 | `subscriptions` timestamps without timezone — `pause_start`, `pause_end`                     | 🟡 MEDIUM | Migration        |
| FIX-7 | Race condition in `ensure_fresh_billing_period` — no row lock                                | 🟡 MEDIUM | Code             |
| FIX-8 | `recalculate_billing_summary()` uses `created_at` instead of `ordered_at` for period scoping | 🟡 MEDIUM | SQL Function     |

***

## Implementation Steps

### Step 1: Fix `billing_cycle_manager.py` — Truncate Old Summary's `billing_period_end` on Mid-Period Reset

**Files**: `app/services/billing_cycle_manager.py`

**Key distinction**: We should ONLY truncate `billing_period_end` when a reset happens **mid-period** (plan switch, subscription activation). When a cycle expires **naturally** (end of billing period), the old summary's `billing_period_end` should remain as-is because it correctly represents the end of that period.

In `reset_for_plan_switch()` (line \~212) — **mid-period reset, truncate**:

```python
for old_summary in old_summaries:
    old_summary.status = "closed"
    old_summary.billing_period_end = now  # ← NEW: truncate — plan switch is mid-period
    old_summary.updated_at = now
```

In `reset_for_subscription_activation()` (line \~291) — **mid-period reset, truncate**:

```python
if old_summary:
    old_summary.status = "closed"
    old_summary.billing_period_end = now  # ← NEW: truncate — activation is mid-period
    old_summary.updated_at = now
```

In `_reset_billing_cycle()` (line \~140) — **natural cycle expiry, DO NOT truncate**:

```python
if old_summary:
    old_summary.status = "closed"
    # DO NOT change billing_period_end — the period ended naturally
    old_summary.updated_at = now
```

**Why the distinction?**
- `_reset_billing_cycle()` is called when `subscription.current_period_end <= now` — the period expired naturally. The old summary's `billing_period_end` is the correct end of that period. The new summary starts at `subscription.current_period_end`, so periods are already contiguous.
- `reset_for_plan_switch()` and `reset_for_subscription_activation()` are called mid-period. The old summary's `billing_period_end` extends to the end of the old period, but the new summary starts at the switch time. Without truncation, the periods overlap.

**Impact**: Future plan switches will create contiguous, non-overlapping periods. Natural cycle resets remain unchanged.

***

### Step 2: Fix `recalculate_billing_summary()` — Use `ordered_at` Instead of `created_at`

**File**: Migration SQL

The current function filters by `created_at >= v_period_start AND created_at < v_period_end`. This is wrong because:

* `created_at` is when the billing event record was inserted into the database

* `ordered_at` is when the actual order happened

* A billing event created on Apr 29 at 06:24 for an order placed on Apr 26 at 18:45 would be excluded from a period starting Apr 27, even though the order was within the period

Change to use `ordered_at`:

```sql
CREATE OR REPLACE FUNCTION public.recalculate_billing_summary(p_summary_id uuid)
RETURNS void
LANGUAGE plpgsql
AS $function$
DECLARE
    v_store_id UUID;
    v_period_start TIMESTAMPTZ;
    v_period_end TIMESTAMPTZ;
BEGIN
    SELECT store_id, billing_period_start, billing_period_end
    INTO v_store_id, v_period_start, v_period_end
    FROM store_billing_summaries WHERE id = p_summary_id;

    IF v_store_id IS NULL THEN
        RAISE EXCEPTION 'Summary % not found', p_summary_id;
    END IF;

    UPDATE store_billing_summaries SET
        total_recovered_revenue = COALESCE((
            SELECT SUM(revenue_amount) FROM billing_events
            WHERE store_id = v_store_id
            AND billing_status IN ('charged', 'billed', 'first_month_free')
            AND ordered_at >= v_period_start
            AND ordered_at < v_period_end
        ), 0),
        billable_revenue = COALESCE((
            SELECT SUM(billable_revenue) FROM billing_events
            WHERE store_id = v_store_id
            AND billing_status IN ('charged', 'billed', 'first_month_free')
            AND ordered_at >= v_period_start
            AND ordered_at < v_period_end
        ), 0),
        calculated_fee = COALESCE((
            SELECT SUM(calculated_fee) FROM billing_events
            WHERE store_id = v_store_id
            AND billing_status IN ('charged', 'billed', 'first_month_free')
            AND ordered_at >= v_period_start
            AND ordered_at < v_period_end
        ), 0),
        updated_at = NOW()
    WHERE id = p_summary_id;
END;
$function$;
```

**Impact**: Period-scoping is now based on when the order happened, not when the billing event was recorded.

***

### Step 3: Add Row Lock to `ensure_fresh_billing_period` to Prevent Race Condition

**File**: `app/services/billing_cycle_manager.py`

In `_get_or_create_summary_for_period()` and `_get_or_create_default_summary()`, add `with_for_update()` to the open summary query to prevent two concurrent processes from both seeing no open summary and creating duplicates:

```python
summary = session.query(StoreBillingSummary).filter(
    StoreBillingSummary.store_id == store_id,
    StoreBillingSummary.status == "open"
).with_for_update().first()
```

This ensures that if two processes try to create a summary at the same time, one will wait for the other.

***

### Step 4: Migration — Clean Up Historical Overlapping Summaries

**File**: `migrations/031_fix_billing_summary_overlaps.sql`

1. For each store, find closed summaries whose `billing_period_end` extends past the next summary's `billing_period_start` (i.e., overlapping)
2. Truncate their `billing_period_end` to the next summary's `billing_period_start` (making periods contiguous)
3. Do NOT touch summaries where the period ended naturally (no overlap with the next summary)
4. Recalculate all summaries to ensure statistics are correct with the new period boundaries

```sql
-- Step 4a: Make periods contiguous by truncating closed summaries' billing_period_end
-- to the start of the next summary for the same store (only where they overlap)
WITH ordered_summaries AS (
    SELECT id, store_id, billing_period_start, billing_period_end, status,
           LEAD(billing_period_start) OVER (PARTITION BY store_id ORDER BY billing_period_start) AS next_period_start
    FROM store_billing_summaries
)
UPDATE store_billing_summaries sbs
SET billing_period_end = os.next_period_start,
    updated_at = NOW()
FROM ordered_summaries os
WHERE sbs.id = os.id
AND os.next_period_start IS NOT NULL
AND sbs.billing_period_end > os.next_period_start;

-- Step 4b: Recalculate ALL summaries with corrected period boundaries
SELECT recalculate_all_stores_billing_summaries();
```

**Note**: The condition `sbs.billing_period_end > os.next_period_start` ensures we only truncate overlapping periods. Summaries where the period ended naturally (before the next summary starts) are left untouched.

***

### Step 5: Migration — Fix Plan Type Drift in billing\_events

**File**: `migrations/032_fix_billing_events_plan_type_drift.sql`

The 5 billing\_events with `plan_type='growth'` but `plan_id` pointing to Starter were created when the store was on a Growth plan. The `plan_id` was retroactively set to Starter when the subscription changed. We need to:

1. Backfill `plan_id` correctly based on the plan that was active at the time of the event
2. Or, if we can't determine the historical plan, at least make `plan_type` consistent with `plan_id`

Since we can't reliably determine which plan was active at the time of each event (we don't have plan switch history), the safest approach is to make `plan_type` consistent with the current `plan_id`:

```sql
-- Fix plan_type to be consistent with plan_id
UPDATE billing_events be
SET plan_type = p.slug
FROM plans p
WHERE be.plan_id = p.id
AND be.plan_type != p.slug;
```

This will change the 5 `plan_type='growth'` events to `plan_type='starter'`, making them consistent with their `plan_id`.

**Note**: This means the historical fee\_percentage (5%) won't match the Starter plan's fee\_percentage (8%). But since these events already have `billing_status='charged'` or `'billed'`, the fee was already collected at 5%. The `plan_type` and `fee_percentage` columns are now just for reporting/audit purposes.

***

### Step 6: Migration — Clean Up Test Plans

**File**: `migrations/033_cleanup_test_plans.sql`

```sql
-- Deactivate test plans (don't delete to preserve FK references)
UPDATE plans
SET is_active = false
WHERE slug LIKE 'test%' OR name LIKE 'Test Plan%';

-- Delete test plans that have no FK references
DELETE FROM plans
WHERE (slug LIKE 'test%' OR name LIKE 'Test Plan%')
AND NOT EXISTS (SELECT 1 FROM subscriptions WHERE subscriptions.plan_id = plans.id)
AND NOT EXISTS (SELECT 1 FROM billing_events WHERE billing_events.plan_id = plans.id);
```

***

### Step 7: Migration — Fix Timezone Columns in invoices and subscriptions

**File**: `migrations/034_fix_remaining_timezone_columns.sql`

```sql
-- Fix invoices timestamps
ALTER TABLE invoices ALTER COLUMN shopify_billing_period_end TYPE timestamp with time zone
    USING shopify_billing_period_end AT TIME ZONE 'UTC';

ALTER TABLE invoices ALTER COLUMN shopify_billed_at TYPE timestamp with time zone
    USING shopify_billed_at AT TIME ZONE 'UTC';

-- Fix subscriptions timestamps
ALTER TABLE subscriptions ALTER COLUMN pause_start TYPE timestamp with time zone
    USING pause_start AT TIME ZONE 'UTC';

ALTER TABLE subscriptions ALTER COLUMN pause_end TYPE timestamp with time zone
    USING pause_end AT TIME ZONE 'UTC';
```

***

## Execution Order

| Step | Task                                                               | Type         | Risk                                                  |
| ---- | ------------------------------------------------------------------ | ------------ | ----------------------------------------------------- |
| 1    | Fix `billing_cycle_manager.py` — truncate old `billing_period_end` | Code         | Low — only affects future plan switches               |
| 2    | Fix `recalculate_billing_summary()` — use `ordered_at`             | SQL Function | Medium — changes period scoping logic                 |
| 3    | Add row lock to `ensure_fresh_billing_period`                      | Code         | Low — prevents race conditions                        |
| 4    | Migration 031 — clean up overlapping summaries                     | Migration    | **High** — modifies production data, must recalculate |
| 5    | Migration 032 — fix plan type drift                                | Migration    | Medium — changes `plan_type` on 5 records             |
| 6    | Migration 033 — clean up test plans                                | Migration    | Low — deactivates test data                           |
| 7    | Migration 034 — fix timezone columns                               | Migration    | Low — standard ALTER TABLE                            |

**Recommended order**: 1 → 2 → 3 → 7 → 6 → 5 → 4

Steps 1-3 are code changes that prevent future issues. Steps 5-7 are safe migrations. Step 4 is the most impactful and should be done last, after the code and function fixes are in place, so that the recalculation uses the corrected `ordered_at` logic.

***

## Verification Plan

After all steps are applied:

1. **Verify contiguous periods**: Query all summaries for store `c0bd2655` and confirm no overlapping periods
2. **Verify no double-counting**: Run `recalculate_all_billing_summaries()` and confirm `SUM(total_recovered_revenue)` across all summaries equals the total from `billing_events`
3. **Verify plan\_type consistency**: Query `SELECT plan_type, plan_id, p.slug FROM billing_events JOIN plans p ON plan_id = p.id` and confirm no mismatches
4. **Verify test plans**: Query `SELECT * FROM plans WHERE is_active = true AND slug LIKE 'test%'` and confirm 0 results
5. **Verify timezone columns**: Query `information_schema.columns` for invoices and subscriptions and confirm all timestamps are `timestamp with time zone`

