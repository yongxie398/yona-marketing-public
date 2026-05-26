-- Add missing paused column to stores table
ALTER TABLE stores 
    ADD COLUMN IF NOT EXISTS paused BOOLEAN DEFAULT FALSE;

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
