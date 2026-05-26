-- Migration 045: Update plan features text and add capped_amount column
-- Note: The features column is TEXT (comma-separated), not JSONB

UPDATE plans SET features = 'Up to 500 AI emails/month,$200 free recovered revenue,Cart and checkout abandonment recovery,Usage fees capped at $500/month'
WHERE slug = 'starter';

UPDATE plans SET features = 'Unlimited AI emails,All recovery campaigns (cart, checkout, browse, win-back),Priority support,Advanced analytics,A/B testing,Usage fees capped at $1,000/month'
WHERE slug = 'growth';

ALTER TABLE plans ADD COLUMN IF NOT EXISTS capped_amount NUMERIC(10, 2) DEFAULT 500.00;

UPDATE plans SET capped_amount = 500.00 WHERE slug = 'starter';
UPDATE plans SET capped_amount = 1000.00 WHERE slug = 'growth';
