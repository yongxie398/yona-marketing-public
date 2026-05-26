UPDATE plans
SET is_active = false
WHERE slug LIKE 'test%' OR name LIKE 'Test Plan%';

DELETE FROM plans
WHERE (slug LIKE 'test%' OR name LIKE 'Test Plan%')
AND NOT EXISTS (SELECT 1 FROM subscriptions WHERE subscriptions.plan_id = plans.id)
AND NOT EXISTS (SELECT 1 FROM billing_events WHERE billing_events.plan_id = plans.id);
