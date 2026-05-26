-- Migration to add store configuration fields to existing stores table

-- Add configuration fields to stores table
ALTER TABLE stores 
ADD COLUMN IF NOT EXISTS brand_voice VARCHAR(50) DEFAULT 'friendly',
ADD COLUMN IF NOT EXISTS frequency_caps JSONB DEFAULT '{"daily": 1, "weekly": 3}',
ADD COLUMN IF NOT EXISTS paused BOOLEAN DEFAULT FALSE,
ADD COLUMN IF NOT EXISTS config_updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;

-- Update any existing records to set default values if they have NULL values
UPDATE stores 
SET 
    brand_voice = COALESCE(brand_voice, 'friendly'),
    frequency_caps = COALESCE(frequency_caps, '{"daily": 1, "weekly": 3}'::jsonb),
    paused = COALESCE(paused, FALSE)
WHERE 
    brand_voice IS NULL 
    OR frequency_caps IS NULL 
    OR paused IS NULL;

-- Create index for performance on the paused column since it will be frequently queried
CREATE INDEX IF NOT EXISTS idx_stores_paused ON stores(paused);

-- Also update the brand_tone column to use the new brand_voice if brand_tone is missing
UPDATE stores 
SET brand_voice = brand_tone
WHERE brand_voice = 'friendly' AND brand_tone IS NOT NULL AND brand_tone != 'friendly';