-- Migration script to update customer marketing consent fields
-- Adds separate email_opt_in and sms_opt_in columns, removes old marketing_opt_in column

BEGIN;

-- Add new columns for separate email and SMS opt-in
ALTER TABLE customers ADD COLUMN IF NOT EXISTS email_opt_in BOOLEAN DEFAULT FALSE;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS sms_opt_in BOOLEAN DEFAULT FALSE;

-- Populate the new email_opt_in column from the existing marketing_opt_in column
UPDATE customers 
SET email_opt_in = marketing_opt_in 
WHERE marketing_opt_in IS NOT NULL AND email_opt_in IS NULL;

-- Drop the old marketing_opt_in column
ALTER TABLE customers DROP COLUMN IF EXISTS marketing_opt_in;

-- Update the table comment to document the new columns
COMMENT ON COLUMN customers.email_opt_in IS 'Indicates if customer has opted in to email marketing';
COMMENT ON COLUMN customers.sms_opt_in IS 'Indicates if customer has opted in to SMS marketing';

COMMIT;