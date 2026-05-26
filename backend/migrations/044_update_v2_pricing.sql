-- V2 Pricing Migration: Update revenue share percentages and base prices
-- Starter: $0/mo + 2.5% of recovered revenue (first month free)
-- Growth: $29/mo + 1.5% of recovered revenue

BEGIN;

-- Update Starter plan
UPDATE plans
SET
    price_monthly = 0,
    revenue_share_percentage = 2.50,
    description = 'Perfect for getting started. First month free, then 2.5% of recovered revenue.'
WHERE slug = 'starter';

-- Update Growth plan
UPDATE plans
SET
    price_monthly = 29,
    revenue_share_percentage = 1.50,
    description = 'For growing stores. $29/month + 1.5% of recovered revenue.'
WHERE slug = 'growth';

-- Update active billing summaries with new fee percentages
UPDATE store_billing_summaries sbs
SET fee_percentage = p.revenue_share_percentage
FROM subscriptions sub
JOIN plans p ON sub.plan_id = p.id
WHERE sbs.store_id = sub.store_id
  AND sub.status = 'active'
  AND sbs.status = 'open'
  AND ABS(sbs.fee_percentage - p.revenue_share_percentage) > 0.01;

COMMIT;
