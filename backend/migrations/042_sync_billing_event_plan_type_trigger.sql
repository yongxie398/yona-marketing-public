CREATE OR REPLACE FUNCTION sync_billing_event_plan_type()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.plan_id IS NOT NULL THEN
        SELECT slug INTO NEW.plan_type
        FROM plans
        WHERE id = NEW.plan_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_sync_billing_event_plan_type
    BEFORE INSERT OR UPDATE OF plan_id ON billing_events
    FOR EACH ROW
    EXECUTE FUNCTION sync_billing_event_plan_type();

UPDATE billing_events be
SET plan_type = p.slug
FROM plans p
WHERE be.plan_id = p.id
AND be.plan_type != p.slug;
