ALTER TABLE store_billing_summaries
ADD COLUMN IF NOT EXISTS fee_percentage NUMERIC(5,2) DEFAULT 8.00;

UPDATE store_billing_summaries sbs
SET fee_percentage = p.revenue_share_percentage
FROM subscriptions sub
JOIN plans p ON sub.plan_id = p.id
WHERE sbs.store_id = sub.store_id
AND sub.status = 'active'
AND sbs.fee_percentage = 8.00
AND p.revenue_share_percentage != 8.00;
