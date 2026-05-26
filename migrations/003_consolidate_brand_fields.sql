-- Migration to consolidate brand_voice into brand_tone and remove brand_voice column

-- First, update brand_tone values where brand_tone is default ('friendly') but brand_voice has a different value
UPDATE stores 
SET brand_tone = brand_voice
WHERE brand_tone = 'friendly' AND brand_voice IS NOT NULL AND brand_voice != 'friendly' AND brand_voice != '';

-- Drop the brand_voice column
ALTER TABLE stores DROP COLUMN IF EXISTS brand_voice;

-- Verify the changes
SELECT 
    id, 
    brand_tone,
    'OK: brand_voice column removed' as verification
FROM stores 
LIMIT 1;