-- Fix invoice fee_percentage inconsistency for store 0756ef74
-- The summary invoice was created with fee_percentage = 8.00 (from a plan switch to Starter)
-- but the actual fee was calculated at 5.00 (under the Growth plan at the time of billing)
-- This happened because _apply_plan_change_core() updated the existing summary's fee_percentage
-- in-place before closing it, causing the invoice to inherit the wrong fee_percentage

UPDATE invoices
SET fee_percentage = 5.00,
    updated_at = NOW()
WHERE id = 'f809ba87-b603-4a5f-9c07-7d45dfea78bf'
AND fee_percentage = 8.00;
