-- Add name column to content_templates table
ALTER TABLE content_templates ADD COLUMN IF NOT EXISTS name VARCHAR(255);

-- Update existing templates with names
UPDATE content_templates SET name = 'Professional Checkout Abandonment' WHERE campaign_type = 'checkout_abandonment' AND brand_voice = 'professional';
UPDATE content_templates SET name = 'Friendly Checkout Abandonment' WHERE campaign_type = 'checkout_abandonment' AND brand_voice = 'friendly';
UPDATE content_templates SET name = 'Minimal Checkout Abandonment' WHERE campaign_type = 'checkout_abandonment' AND brand_voice = 'minimal';
UPDATE content_templates SET name = 'Playful Checkout Abandonment' WHERE campaign_type = 'checkout_abandonment' AND brand_voice = 'playful';
