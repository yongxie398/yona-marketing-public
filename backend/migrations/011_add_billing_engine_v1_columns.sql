-- Migration: 011_add_billing_engine_v1_columns.sql
-- Billing Engine V1: State-Lock and First Month Free support

-- 1. Add column to capture Shopify's actual charge/credit (State-Lock mechanism)
-- This stores the exact amount Shopify charged/credited when a plan ends
ALTER TABLE subscriptions 
ADD COLUMN actual_billed_amount NUMERIC(10, 2);

-- 2. Add column to track Shopify's reported status
-- Used for reconciliation with Shopify's system
ALTER TABLE subscriptions 
ADD COLUMN shopify_status VARCHAR(50);

-- 3. Add column to track original subscription date for first month free
-- This is set once on first subscription and NEVER changes on plan switches
-- Used to calculate 30-day first month free window
ALTER TABLE subscriptions 
ADD COLUMN original_subscription_started_at TIMESTAMP WITH TIME ZONE;

-- 4. Add index for efficient chain queries
-- Used by get_unbroken_chain() to find active + recent cancelled subscriptions
CREATE INDEX idx_subscriptions_store_status_cancelled 
ON subscriptions(store_id, status, cancelled_at DESC);

-- 5. Add index for first month free eligibility checks
CREATE INDEX idx_subscriptions_original_start 
ON subscriptions(store_id, original_subscription_started_at);

-- 6. Backfill original_subscription_started_at
-- Uses the earliest current_period_start for each store
UPDATE subscriptions s
SET original_subscription_started_at = (
    SELECT MIN(current_period_start) 
    FROM subscriptions s2
    WHERE s2.store_id = s.store_id
)
WHERE original_subscription_started_at IS NULL;

-- Note: actual_billed_amount will be populated by the State-Lock webhook handler
-- when subscriptions are cancelled or changed
