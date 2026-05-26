-- Migration: Add updated_at column to customers table
-- This adds the missing updated_at column that's needed for proper customer record updates

-- Add updated_at column to customers table
ALTER TABLE customers 
ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

-- Update the updated_at column to use triggers for automatic updates
-- First drop existing trigger if it exists
DROP TRIGGER IF EXISTS update_customers_updated_at ON customers;

-- Create the function that will update the updated_at column
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Create the trigger that calls the function before any update
CREATE TRIGGER update_customers_updated_at 
    BEFORE UPDATE ON customers 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Verify the column was added
SELECT column_name, data_type, is_nullable 
FROM information_schema.columns 
WHERE table_name = 'customers' AND column_name = 'updated_at';