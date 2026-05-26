-- Migration: Create store_billing_quotas table
-- This table tracks per-store AI billing quotas and spending

CREATE TABLE IF NOT EXISTS store_billing_quotas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id UUID NOT NULL,
    monthly_budget NUMERIC(10, 2) DEFAULT 10.00,  -- Per-store AI budget ($5-$10)
    current_monthly_spent NUMERIC(10, 2) DEFAULT 0,  -- Current month's AI costs
    current_monthly_recovered NUMERIC(12, 2) DEFAULT 0,  -- Current month's recovered revenue
    reset_date TIMESTAMP WITH TIME ZONE,  -- Monthly quota reset date
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create index for faster lookups by store_id
CREATE INDEX IF NOT EXISTS idx_store_billing_quotas_store_id ON store_billing_quotas(store_id);

-- Add comment to table
COMMENT ON TABLE store_billing_quotas IS 'Tracks per-store AI billing quotas and monthly spending';
