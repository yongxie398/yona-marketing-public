-- Migration: Add checkout_settings_verified_at column to stores table
-- This column tracks when the merchant self-certified their checkout settings
-- during the onboarding flow (email collection and marketing opt-in)

-- Add the column
ALTER TABLE stores 
ADD COLUMN IF NOT EXISTS checkout_settings_verified_at TIMESTAMP;

-- Add comment for documentation
COMMENT ON COLUMN stores.checkout_settings_verified_at IS 
    'Timestamp when merchant self-certified checkout settings (email collection and marketing opt-in) during onboarding';

-- Create index for faster lookups (optional, but useful if filtering by this field)
CREATE INDEX IF NOT EXISTS idx_stores_checkout_verified 
ON stores(checkout_settings_verified_at) 
WHERE checkout_settings_verified_at IS NOT NULL;
