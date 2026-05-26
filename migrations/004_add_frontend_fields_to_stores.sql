-- Migration: Add frontend integration fields to stores table

-- Add missing columns for unified store schema
-- NOTE: Removed redundant shop_domain field since domain field serves the same purpose
-- Instead, we'll use the existing domain field for Shopify domains
ALTER TABLE stores ADD COLUMN IF NOT EXISTS name VARCHAR(255);
ALTER TABLE stores ADD COLUMN IF NOT EXISTS access_token VARCHAR(255);
ALTER TABLE stores ADD COLUMN IF NOT EXISTS hmac_secret VARCHAR(255);
ALTER TABLE stores ADD COLUMN IF NOT EXISTS config_updated_at TIMESTAMPTZ;

-- Ensure domain field is used for Shopify domains
-- Remove redundant shop_domain column if it exists
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'stores' AND column_name = 'shop_domain') THEN
        ALTER TABLE stores DROP COLUMN shop_domain;
    END IF;
END $$;

-- Add constraint to prevent duplicate domains
ALTER TABLE stores DROP CONSTRAINT IF EXISTS stores_domain_unique;
ALTER TABLE stores ADD CONSTRAINT stores_domain_unique UNIQUE(domain);

-- Add missing status column if it doesn't exist (replacing ai_status with general status)
-- Only add if ai_status exists but status doesn't
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'stores' AND column_name = 'status') THEN
        ALTER TABLE stores ADD COLUMN status VARCHAR(20) DEFAULT 'active';
        
        -- Copy values from ai_status to status if ai_status exists
        IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'stores' AND column_name = 'ai_status') THEN
            UPDATE stores SET status = ai_status;
        END IF;
    END IF;
END $$;

-- Add frequency_caps column as JSONB
ALTER TABLE stores ADD COLUMN IF NOT EXISTS frequency_caps JSONB DEFAULT '{"daily": 1, "weekly": 3}';
-- Add paused column
ALTER TABLE stores ADD COLUMN IF NOT EXISTS paused BOOLEAN DEFAULT FALSE;

-- Drop ai_status column if it exists (we're consolidating to general status)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'stores' AND column_name = 'ai_status') THEN
        ALTER TABLE stores DROP COLUMN ai_status;
    END IF;
END $$;

-- Update the unique constraint to use domain instead of platform_store_id to prevent duplicates
-- First drop the existing constraint
ALTER TABLE stores DROP CONSTRAINT IF EXISTS stores_tenant_id_platform_store_id_key;

-- Add new unique constraint on domain to prevent duplicate stores
ALTER TABLE stores ADD CONSTRAINT stores_domain_unique UNIQUE(domain);

-- Add index on domain for performance
CREATE INDEX IF NOT EXISTS idx_stores_domain ON stores(domain);