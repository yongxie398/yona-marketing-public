-- Migration script to add missing columns to stores table
-- Based on the Store model definition in multitenancy.py

-- Add missing columns to stores table
ALTER TABLE stores 
    ADD COLUMN IF NOT EXISTS brand_voice VARCHAR(50) DEFAULT 'friendly',
    ADD COLUMN IF NOT EXISTS frequency_caps JSONB DEFAULT '{"daily": 1, "weekly": 3}',
    ADD COLUMN IF NOT EXISTS paused BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW();

-- Verify the changes
SELECT 
    table_name,
    column_name,
    data_type,
    is_nullable,
    column_default
FROM information_schema.columns 
WHERE table_name = 'stores'
ORDER BY ordinal_position;

-- Verify tenants table has status column
SELECT 
    table_name,
    column_name,
    data_type,
    is_nullable,
    column_default
FROM information_schema.columns 
WHERE table_name = 'tenants' AND column_name = 'status';
