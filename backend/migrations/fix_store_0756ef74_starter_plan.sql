-- ============================================================================
-- Migration: Fix store 0756ef74-3e16-45f0-93c1-8df9bd8b725e
-- Date: 2026-05-13
-- Issue: "Managed Pricing Apps cannot use the Billing API" error caused
--        subscription to be marked as "failed". Store needs to be activated
--        on the Starter plan with correct billing data.
-- ============================================================================

-- ============================================================================
-- STEP 0: INSPECT CURRENT STATE (read-only, run this first)
-- ============================================================================

-- Store info
SELECT 'STORE' AS table_name, id, tenant_id, domain, name, paused, status, 
       myshopify_domain, plan_display_name
FROM stores 
WHERE id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e';

-- Tenant info
SELECT 'TENANT' AS table_name, t.id, t.name, t.plan, t.status
FROM tenants t
JOIN stores s ON s.tenant_id = t.id
WHERE s.id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e';

-- All subscriptions for this store (including failed ones)
SELECT 'SUBSCRIPTION' AS table_name, id, store_id, plan_id, 
       shopify_subscription_id, shopify_recurring_charge_id,
       status, shopify_status, cancelled_at,
       pending_cancellation, pending_downgrade, pending_downgrade_plan_id,
       current_period_start, current_period_end, billing_cycle,
       created_at, updated_at
FROM subscriptions 
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
ORDER BY created_at DESC;

-- Plan reference data
SELECT 'PLAN' AS table_name, id, name, slug, price_monthly, 
       revenue_share_percentage, has_free_tier, free_tier_amount, 
       ai_budget_monthly, first_month_free
FROM plans 
WHERE slug IN ('starter', 'growth');

-- Billing summaries
SELECT 'BILLING_SUMMARY' AS table_name, id, store_id, status,
       billing_period_start, billing_period_end,
       total_recovered_revenue, free_tier_remaining, billable_revenue,
       calculated_fee, fee_percentage, first_month_free_active,
       created_at, updated_at
FROM store_billing_summaries
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
ORDER BY created_at DESC;

-- Billing quotas
SELECT 'BILLING_QUOTA' AS table_name, id, store_id, monthly_budget,
       current_monthly_spent, current_monthly_recovered, reset_date
FROM store_billing_quotas
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e';

-- Recent cancellation requests
SELECT 'CANCELLATION_REQUEST' AS table_name, id, store_id, subscription_id,
       reason_category, status, retention_offer_shown, retention_offer_accepted,
       retention_offer_type, created_at, processed_at
FROM cancellation_requests
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
ORDER BY created_at DESC LIMIT 5;


-- ============================================================================
-- STEP 1: FIX SUBSCRIPTION — Activate on Starter plan
-- ============================================================================
-- The "Managed Pricing Apps" error caused the subscription to be marked as
-- "failed". We need to:
--   a) If a "failed" subscription exists, reactivate it on Starter plan
--   b) If a "cancelled" subscription exists (from before), update it to active
--   c) Clear all pending flags, set correct period dates
--   d) Sync tenant plan to "starter"

BEGIN;

-- 1a: Fix the failed/cancelled subscription — set to active on Starter plan
UPDATE subscriptions
SET 
    plan_id = (SELECT id FROM plans WHERE slug = 'starter'),
    status = 'active',
    shopify_status = 'ACTIVE',
    cancelled_at = NULL,
    pending_cancellation = FALSE,
    pending_cancellation_created_at = NULL,
    pending_downgrade = FALSE,
    pending_downgrade_plan_id = NULL,
    pending_downgrade_created_at = NULL,
    scheduled_plan_id = NULL,
    scheduled_change_date = NULL,
    current_period_start = NOW(),
    current_period_end = NOW() + INTERVAL '30 days',
    billing_cycle = 'monthly',
    original_subscription_started_at = COALESCE(original_subscription_started_at, NOW()),
    updated_at = NOW()
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
  AND status IN ('failed', 'cancelled', 'pending')
  AND id = (
      SELECT id FROM subscriptions 
      WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
      ORDER BY created_at DESC LIMIT 1
  );

-- 1b: If there are duplicate subscriptions (multiple failed/cancelled), 
--     clean up older ones by marking them cancelled
UPDATE subscriptions
SET status = 'cancelled', updated_at = NOW()
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
  AND status IN ('failed', 'pending')
  AND id != (
      SELECT id FROM subscriptions 
      WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
      AND status = 'active'
      ORDER BY created_at DESC LIMIT 1
  );

-- 1c: Sync tenant plan to "starter"
UPDATE tenants
SET plan = 'starter', updated_at = NOW()
WHERE id = (
    SELECT tenant_id FROM stores 
    WHERE id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
)
AND plan != 'starter';

-- 1d: Update store plan_display_name
UPDATE stores
SET plan_display_name = 'Starter', updated_at = NOW()
WHERE id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
  AND (plan_display_name IS NULL OR plan_display_name != 'Starter');

-- 1e: Ensure store is not paused
UPDATE stores
SET paused = FALSE, updated_at = NOW()
WHERE id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
  AND paused = TRUE;


-- ============================================================================
-- STEP 2: FIX BILLING SUMMARIES — Archive old, create new for Starter plan
-- ============================================================================
-- The billing summary may have Growth plan parameters or be missing entirely.
-- We need to:
--   a) Close any open summaries with old plan params
--   b) Create a new open summary with Starter plan params

-- 2a: Close all open billing summaries
UPDATE store_billing_summaries
SET status = 'closed', 
    billing_period_end = NOW(),
    updated_at = NOW()
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
  AND status = 'open';

-- 2b: Create new open billing summary with Starter plan parameters
--     Starter: 8% fee, $200 free tier, first_month_free based on plan
INSERT INTO store_billing_summaries (
    store_id, 
    billing_period_start, 
    billing_period_end,
    total_recovered_revenue,
    free_tier_remaining,
    billable_revenue,
    calculated_fee,
    ai_messages_sent,
    ai_cost_incurred,
    emails_sent,
    status,
    first_month_free_active,
    fee_percentage,
    created_at,
    updated_at
)
SELECT 
    '0756ef74-3e16-45f0-93c1-8df9bd8b725e'::uuid,
    NOW(),
    NOW() + INTERVAL '30 days',
    0.0,
    CASE WHEN p.has_free_tier THEN p.free_tier_amount ELSE 0.0 END,
    0.0,
    0.0,
    0,
    0.0,
    0,
    'open',
    p.first_month_free,
    p.revenue_share_percentage,
    NOW(),
    NOW()
FROM plans p
WHERE p.slug = 'starter';


-- ============================================================================
-- STEP 3: FIX BILLING QUOTAS — Reset with Starter plan budget
-- ============================================================================

-- 3a: If quota exists, reset it
UPDATE store_billing_quotas
SET 
    monthly_budget = (SELECT ai_budget_monthly FROM plans WHERE slug = 'starter'),
    current_monthly_spent = 0.0,
    current_monthly_recovered = 0.0,
    reset_date = NOW(),
    updated_at = NOW()
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e';

-- 3b: If no quota exists, create one
INSERT INTO store_billing_quotas (
    store_id, monthly_budget, current_monthly_spent, current_monthly_recovered,
    reset_date, created_at, updated_at
)
SELECT 
    '0756ef74-3e16-45f0-93c1-8df9bd8b725e'::uuid,
    ai_budget_monthly,
    0.0,
    0.0,
    NOW(),
    NOW(),
    NOW()
FROM plans
WHERE slug = 'starter'
AND NOT EXISTS (
    SELECT 1 FROM store_billing_quotas 
    WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
);


-- ============================================================================
-- STEP 4: FIX CANCELLATION REQUESTS — Reverse any processed cancellation
-- ============================================================================

UPDATE cancellation_requests
SET status = 'reversed', updated_at = NOW()
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
  AND status = 'processed'
  AND id = (
      SELECT id FROM cancellation_requests
      WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
      AND status = 'processed'
      ORDER BY created_at DESC LIMIT 1
  );


COMMIT;


-- ============================================================================
-- STEP 5: VERIFY FIX (read-only, run after the migration)
-- ============================================================================

SELECT '=== POST-FIX VERIFICATION ===' AS section;

SELECT 'STORE' AS table_name, id, tenant_id, domain, paused, status, plan_display_name
FROM stores WHERE id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e';

SELECT 'TENANT' AS table_name, t.id, t.name, t.plan, t.status
FROM tenants t
JOIN stores s ON s.tenant_id = t.id
WHERE s.id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e';

SELECT 'SUBSCRIPTION' AS table_name, id, plan_id, status, shopify_status,
       cancelled_at, pending_cancellation, pending_downgrade,
       current_period_start, current_period_end
FROM subscriptions 
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
ORDER BY created_at DESC;

SELECT 'BILLING_SUMMARY' AS table_name, id, status, 
       billing_period_start, billing_period_end,
       free_tier_remaining, fee_percentage, first_month_free_active
FROM store_billing_summaries
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
ORDER BY created_at DESC LIMIT 3;

SELECT 'BILLING_QUOTA' AS table_name, id, monthly_budget, 
       current_monthly_spent, current_monthly_recovered, reset_date
FROM store_billing_quotas
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e';

SELECT 'CANCELLATION_REQUEST' AS table_name, id, status, created_at
FROM cancellation_requests
WHERE store_id = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'
ORDER BY created_at DESC LIMIT 3;
