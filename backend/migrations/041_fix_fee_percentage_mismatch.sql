-- Fix fee_percentage mismatch for store 0bf1a7f5-41b2-411f-bbda-ccc53529b6d1
-- This store is on the Growth plan (5%) but fee_percentage was 8% due to bug
-- in CostControlService._get_or_create_summary() which didn't set fee_percentage

UPDATE store_billing_summaries
SET fee_percentage = 5.00, updated_at = NOW()
WHERE store_id = '0bf1a7f5-41b2-411f-bbda-ccc53529b6d1'
  AND status = 'open'
  AND fee_percentage = 8.00;

-- Fix all existing fee_percentage mismatches across all stores
UPDATE store_billing_summaries sbs
SET fee_percentage = p.revenue_share_percentage, updated_at = NOW()
FROM subscriptions sub
JOIN plans p ON sub.plan_id = p.id
WHERE sbs.store_id = sub.store_id
  AND sub.status = 'active'
  AND sbs.status = 'open'
  AND sbs.fee_percentage != p.revenue_share_percentage;
