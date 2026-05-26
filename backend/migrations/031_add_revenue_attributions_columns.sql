-- Migration: Add missing columns to revenue_attributions
-- These columns were defined in the ORM model but never added to the actual table

ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS store_id UUID;
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS customer_id UUID;
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS attribution_window_days INTEGER DEFAULT 7;
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS attribution_reason VARCHAR;
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS is_billable BOOLEAN DEFAULT TRUE;

-- Create indexes for the new columns
CREATE INDEX IF NOT EXISTS idx_revenue_attributions_store_id ON revenue_attributions(store_id);
CREATE INDEX IF NOT EXISTS idx_revenue_attributions_customer_id ON revenue_attributions(customer_id);

-- Backfill existing records from orders table
UPDATE revenue_attributions ra
SET 
    store_id = o.store_id,
    customer_id = o.customer_id,
    attribution_window_days = 7,
    attribution_reason = 'last_ai_touch: backfilled',
    is_billable = true
FROM orders o
WHERE ra.order_id = o.id
AND ra.store_id IS NULL;
