# Billing Cycle Improvement Plan

## Overview
This plan addresses 9 gaps/issues identified in the billing cycle analysis for store `ee0f1fd7-11d1-464c-a8e5-16e27a6b439e` (tenant_id) / `c0bd2655-f86e-4441-bf59-a7080e72f3e5` (store_id). The issues range from critical data integrity problems to minor schema inconsistencies.

---

## Phase 1: Critical Data Integrity Fixes (GAP-1, GAP-2, GAP-8)

### Task 1.1: Fix Billing Summary Proliferation — Add Unique Constraint
**Problem**: Multiple overlapping `store_billing_summaries` can exist for the same store, causing confusion in billing calculations. Currently 10 summaries exist (9 closed, 1 open) with overlapping periods.

**Implementation**:
1. Create migration file: `migrations/0XX_add_billing_summary_unique_open.sql`
2. Add a partial unique index to enforce at most 1 open summary per store:
   ```sql
   CREATE UNIQUE INDEX CONCURRENTLY idx_store_billing_summaries_unique_open
   ON store_billing_summaries (store_id)
   WHERE status = 'open';
   ```
3. Before creating the index, clean up any existing data violations:
   ```sql
   -- Find stores with multiple open summaries
   SELECT store_id, COUNT(*) 
   FROM store_billing_summaries 
   WHERE status = 'open' 
   GROUP BY store_id 
   HAVING COUNT(*) > 1;
   ```
4. For each violating store, keep the most recent open summary and close the rest.

**Files to modify**:
- New: `backend/migrations/0XX_add_billing_summary_unique_open.sql`
- Modify: `backend/app/services/billing_cycle_manager.py` — Add defensive check in `_get_or_create_summary_for_period()` and `_get_or_create_default_summary()` to handle the edge case where multiple open summaries exist before the constraint was added.

### Task 1.2: Fix Summary Statistics — Period-Scoped Revenue Calculation
**Problem**: `store_billing_summaries.total_recovered_revenue` ($3,874.85) doesn't match the sum of billing events within the summary's period ($8,949.80 total, but only a subset falls within the period). The summary accumulates revenue from outside its billing period.

**Implementation**:
1. Create a SQL function to recalculate summary statistics from billing_events filtered by period:
   ```sql
   CREATE OR REPLACE FUNCTION recalculate_billing_summary(p_summary_id UUID)
   RETURNS void AS $$
   DECLARE
       v_store_id UUID;
       v_period_start TIMESTAMPTZ;
       v_period_end TIMESTAMPTZ;
   BEGIN
       SELECT store_id, billing_period_start, billing_period_end
       INTO v_store_id, v_period_start, v_period_end
       FROM store_billing_summaries WHERE id = p_summary_id;

       UPDATE store_billing_summaries SET
           total_recovered_revenue = COALESCE((
               SELECT SUM(revenue_amount) FROM billing_events
               WHERE store_id = v_store_id
               AND billing_status IN ('charged', 'billed', 'first_month_free')
               AND created_at >= v_period_start
               AND created_at < v_period_end
           ), 0),
           billable_revenue = COALESCE((
               SELECT SUM(billable_revenue) FROM billing_events
               WHERE store_id = v_store_id
               AND billing_status IN ('charged', 'billed', 'first_month_free')
               AND created_at >= v_period_start
               AND created_at < v_period_end
           ), 0),
           calculated_fee = COALESCE((
               SELECT SUM(calculated_fee) FROM billing_events
               WHERE store_id = v_store_id
               AND billing_status IN ('charged', 'billed', 'first_month_free')
               AND created_at >= v_period_start
               AND created_at < v_period_end
           ), 0),
           updated_at = NOW()
       WHERE id = p_summary_id;
   END;
   $$ LANGUAGE plpgsql;
   ```
2. Create a backfill script to recalculate all existing summaries.
3. Update `BillingCycleManager` and any service that updates summary statistics to always filter by period dates.

**Files to modify**:
- New: `backend/migrations/0XX_add_recalculate_billing_summary_function.sql`
- New: `backend/scripts/recalculate_billing_summaries.py`
- Modify: `backend/app/services/billing_cycle_manager.py` — Ensure all summary update paths filter by period
- Modify: `backend/app/services/cost_control_service.py` — Verify period-scoped filtering
- Modify: `backend/app/services/attribution_service.py` — Verify period-scoped filtering

### Task 1.3: Fix First Month Free vs Free Tier Inconsistency
**Problem**: The open summary shows `free_tier_remaining: $200` while the store is in the "first month free" window. These two concepts conflict — if first month free is active, the free tier shouldn't apply (and vice versa).

**Implementation**:
1. In `BillingCycleManager._reset_billing_cycle()` and `reset_for_subscription_activation()`, when `first_month_free` is active, set `free_tier_remaining = 0` (or a sentinel value) to indicate the free tier doesn't apply during the first month.
2. Update the billing dashboard endpoint logic in `billing.py` to clearly separate first_month_free from free_tier_remaining.
3. Add a `first_month_free_active` boolean column to `store_billing_summaries` to explicitly track this state.

**Files to modify**:
- New: `backend/migrations/0XX_add_first_month_free_to_summaries.sql`
- Modify: `backend/app/services/billing_cycle_manager.py`
- Modify: `backend/app/api/v1/endpoints/billing.py`
- Modify: `backend/app/models/billing.py` — Add column to StoreBillingSummary model

---

## Phase 2: Schema & Relationship Fixes (GAP-4, GAP-5, GAP-7)

### Task 2.1: Add Missing Foreign Key on store_billing_quotas.store_id
**Problem**: `store_billing_quotas.store_id` has no FK constraint, unlike all other billing tables.

**Implementation**:
1. Create migration:
   ```sql
   ALTER TABLE store_billing_quotas
   ADD CONSTRAINT fk_store_billing_quotas_store_id
   FOREIGN KEY (store_id) REFERENCES stores(id) ON DELETE CASCADE;
   ```
2. First check for orphaned records:
   ```sql
   SELECT * FROM store_billing_quotas
   WHERE store_id NOT IN (SELECT id FROM stores);
   ```
3. Delete or fix any orphaned records before adding the constraint.

**Files to modify**:
- New: `backend/migrations/0XX_add_fk_store_billing_quotas.sql`

### Task 2.2: Fix billing_events.created_at Timezone Type
**Problem**: `billing_events.created_at` is `timestamp without time zone` while all other billing tables use `timestamp with time zone`.

**Implementation**:
1. Create migration:
   ```sql
   ALTER TABLE billing_events ALTER COLUMN created_at TYPE timestamp with time zone
   USING created_at AT TIME ZONE 'UTC';
   ```
2. Also fix `billed_at` if it has the same issue (check schema first).

**Files to modify**:
- New: `backend/migrations/0XX_fix_billing_events_timezone.sql`

### Task 2.3: Evaluate Missing Tables (payments, usage_records)
**Problem**: `payments` and `usage_records` tables were defined in migration 001 but don't exist in the database. The current system uses `invoices` and `billing_events` instead.

**Implementation**:
1. **Decision**: Rather than recreating these tables, update the migration 001 to remove their creation (or mark them as intentionally dropped).
2. Add a comment in the codebase documenting that payment tracking is done through `invoices` and usage tracking through `billing_events`.
3. If future requirements need granular payment tracking, create the tables then.

**Files to modify**:
- Modify: `backend/migrations/001_billing_and_tracking.sql` — Add comment noting tables were intentionally removed
- New: `backend/migrations/0XX_document_removed_tables.sql` — Add documentation comments

---

## Phase 3: Data Quality & Consistency (GAP-3, GAP-6, GAP-9)

### Task 3.1: Fix Plan Type Tracking in Billing Events
**Problem**: `billing_events.plan_type` is a denormalized string column that can drift from the actual plan at the time of the event. Historical events show `plan_type: growth` but the current subscription is `starter`.

**Implementation**:
1. Add `plan_id UUID REFERENCES plans(id)` column to `billing_events` to create a proper FK reference:
   ```sql
   ALTER TABLE billing_events ADD COLUMN plan_id UUID REFERENCES plans(id);
   ```
2. Backfill `plan_id` from the subscription's plan at the time of the event (best-effort using subscription history).
3. Update `BillingService.record_billing_event()` to include `plan_id` when creating events.
4. Update all code paths that create billing events to pass `plan_id`.

**Files to modify**:
- New: `backend/migrations/0XX_add_plan_id_to_billing_events.sql`
- Modify: `backend/app/models/billing.py` — Add plan_id column to BillingEvent
- Modify: `backend/app/services/billing_service.py` — Pass plan_id in record_billing_event()
- Modify: `backend/app/services/attribution_service.py` — Pass plan_id when creating billing events
- Modify: `backend/app/services/billing_retry_service.py` — Include plan_id

### Task 3.2: Fix original_subscription_started_at Backfill
**Problem**: The backfilled `original_subscription_started_at` (Apr 15) doesn't match the subscription's `created_at` (Apr 11), suggesting `current_period_start` was already modified before the backfill ran.

**Implementation**:
1. For existing subscriptions, use `created_at` as the more reliable source for the original start date:
   ```sql
   UPDATE subscriptions
   SET original_subscription_started_at = created_at
   WHERE original_subscription_started_at IS NULL
   OR original_subscription_started_at != created_at
   AND original_subscription_started_at > created_at;
   ```
   (Only update where the backfilled value is later than created_at, indicating it was wrong)
2. Update the subscription creation code to set `original_subscription_started_at = now()` on first creation, and never update it on plan switches.

**Files to modify**:
- New: `backend/migrations/0XX_fix_original_subscription_started_at.sql`
- Modify: `backend/app/services/billing_service.py` — Set original_subscription_started_at on creation
- Modify: `backend/app/services/subscription_management_service.py` — Ensure it's never overwritten

### Task 3.3: Clean Up Test Plans
**Problem**: 12 test plan variants exist in the `plans` table with slugs like `starter_test_fb03277a`.

**Implementation**:
1. Create cleanup script:
   ```sql
   DELETE FROM plans WHERE slug LIKE '%_test_%';
   ```
2. Verify no subscriptions reference these test plans first:
   ```sql
   SELECT s.id, s.plan_id, p.slug
   FROM subscriptions s
   JOIN plans p ON p.id = s.plan_id
   WHERE p.slug LIKE '%_test_%';
   ```
3. If any subscriptions reference test plans, migrate them to the core plans first.
4. Add a check in the test fixtures to use transaction rollbacks instead of persisting test data.

**Files to modify**:
- New: `backend/scripts/cleanup_test_plans.py`
- Modify: Test fixtures to avoid persisting test plans

---

## Phase 4: Defensive Improvements

### Task 4.1: Add Billing Summary Period Validation
**Implementation**:
1. In `BillingCycleManager`, add validation before creating a new summary:
   - Check that no open summary exists for the same store
   - Check that the new period doesn't overlap with existing summaries
   - Log warnings when suspicious patterns are detected
2. Add a periodic health check that validates billing data integrity.

**Files to modify**:
- Modify: `backend/app/services/billing_cycle_manager.py`
- New: `backend/app/services/billing_health_check_service.py`

### Task 4.2: Add Data Reconciliation Endpoint
**Implementation**:
1. Create an admin endpoint that:
   - Compares `store_billing_summaries` totals with `billing_events` aggregates (filtered by period)
   - Detects orphaned records
   - Detects overlapping billing periods
   - Returns a health report

**Files to modify**:
- Modify: `backend/app/api/v1/endpoints/billing.py` — Add reconciliation endpoint
- New: `backend/app/services/billing_reconciliation_service.py`

---

## Execution Order

| Step | Task | Priority | Risk | Estimated Complexity |
|------|------|----------|------|---------------------|
| 1 | 1.1 — Unique open summary constraint | Critical | Low | Small |
| 2 | 2.1 — Add FK to store_billing_quotas | High | Low | Small |
| 3 | 2.2 — Fix billing_events timezone | Medium | Low | Small |
| 4 | 3.3 — Clean up test plans | Low | Low | Small |
| 5 | 1.2 — Period-scoped revenue calculation | Critical | Medium | Medium |
| 6 | 1.3 — First month free vs free tier | Critical | Medium | Medium |
| 7 | 3.1 — Add plan_id to billing_events | High | Medium | Medium |
| 8 | 3.2 — Fix original_subscription_started_at | Medium | Low | Small |
| 9 | 2.3 — Document removed tables | Low | Low | Small |
| 10 | 4.1 — Billing summary period validation | Medium | Low | Medium |
| 11 | 4.2 — Data reconciliation endpoint | Low | Low | Medium |

**Total: 11 tasks across 4 phases**

---

## Testing Strategy

1. **Before each migration**: Run the analysis scripts to capture current state
2. **After each migration**: Verify the fix was applied correctly
3. **After Phase 1**: Re-run the cross-validation queries to confirm summary statistics now match billing events
4. **After Phase 2**: Verify all FK constraints are in place and no orphaned records exist
5. **After Phase 3**: Verify plan_type consistency and clean test data
6. **After Phase 4**: Test the health check and reconciliation endpoints

---

## Rollback Plan

Each migration should have a corresponding rollback:
- Unique index: `DROP INDEX idx_store_billing_summaries_unique_open;`
- FK constraint: `ALTER TABLE store_billing_quotas DROP CONSTRAINT fk_store_billing_quotas_store_id;`
- Timezone fix: `ALTER TABLE billing_events ALTER COLUMN created_at TYPE timestamp without time zone;`
- New columns: `ALTER TABLE ... DROP COLUMN ...;`
