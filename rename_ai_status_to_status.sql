-- Migration script to rename ai_status column to status in stores table
ALTER TABLE stores RENAME COLUMN ai_status TO status;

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
