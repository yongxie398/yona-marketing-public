-- Migration to remove legacy shop_domain and shop_name fields from stores table
-- These fields are now redundant as we use unified domain and name fields consistently
-- NOTE: Make sure platform_store_id is properly populated with actual Shopify store IDs before removing legacy fields

-- Check current state before migration
SELECT 
    id,
    domain,
    name,
    shop_domain,
    shop_name
FROM stores
LIMIT 10;

-- Drop the legacy columns
ALTER TABLE stores DROP COLUMN IF EXISTS shop_domain;
ALTER TABLE stores DROP COLUMN IF EXISTS shop_name;

-- Verify the columns are removed by selecting sample data
SELECT 
    id,
    domain,
    name,
    access_token,
    hmac_secret,
    tenant_id,
    platform,
    platform_store_id
FROM stores
LIMIT 10;