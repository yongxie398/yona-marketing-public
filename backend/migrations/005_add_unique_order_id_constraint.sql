-- Migration: Add unique constraint on order_id to revenue_attributions table
-- This enforces the "One Order → One Attribution" rule
-- Each order can only be attributed to one email/message

-- First, handle any existing duplicate order_ids
-- Keep only the most recent attribution for each order_id
DELETE FROM revenue_attributions
WHERE id NOT IN (
    SELECT DISTINCT ON (order_id) id
    FROM revenue_attributions
    WHERE order_id IS NOT NULL
    ORDER BY order_id, attributed_at DESC
)
AND order_id IS NOT NULL;

-- Add unique constraint on order_id
ALTER TABLE revenue_attributions
ADD CONSTRAINT unique_revenue_attribution_order_id
UNIQUE (order_id);

-- Add comment explaining the constraint
COMMENT ON CONSTRAINT unique_revenue_attribution_order_id ON revenue_attributions 
IS 'Enforces One Order → One Attribution rule: each order can only be attributed to one email/message';

-- Create index for faster lookups (if not already exists)
CREATE INDEX IF NOT EXISTS idx_revenue_attributions_order_id_unique 
ON revenue_attributions(order_id);
