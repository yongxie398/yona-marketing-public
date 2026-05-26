-- Add store metadata columns to stores table
-- Run this on Supabase SQL Editor

ALTER TABLE stores
ADD COLUMN IF NOT EXISTS email VARCHAR(255),
ADD COLUMN IF NOT EXISTS customer_email VARCHAR(255),
ADD COLUMN IF NOT EXISTS timezone VARCHAR(50),
ADD COLUMN IF NOT EXISTS myshopify_domain VARCHAR(255),
ADD COLUMN IF NOT EXISTS shop_owner VARCHAR(255),
ADD COLUMN IF NOT EXISTS money_format VARCHAR(50),
ADD COLUMN IF NOT EXISTS plan_display_name VARCHAR(100);

-- Verify columns were added
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_name = 'stores'
AND column_name IN ('email', 'customer_email', 'timezone', 'myshopify_domain', 'shop_owner', 'money_format', 'plan_display_name')
ORDER BY column_name;
