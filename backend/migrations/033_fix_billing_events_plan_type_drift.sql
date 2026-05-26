UPDATE billing_events be
SET plan_type = p.slug
FROM plans p
WHERE be.plan_id = p.id
AND be.plan_type != p.slug;
