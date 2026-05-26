UPDATE plans SET
  description = 'Perfect for getting started',
  features = '500 AI messages/month|Basic analytics dashboard|Email support|Cart & checkout abandonment recovery|First $200 recovered free each month|Usage fees capped at $500/month|First month free',
  is_recommended = false
WHERE slug = 'starter';

UPDATE plans SET
  description = 'Best for scaling businesses',
  features = 'Unlimited AI messages|Advanced analytics & insights|Priority support|All recovery campaigns|A/B testing|Usage fees capped at $1,000/month',
  is_recommended = true
WHERE slug = 'growth';
