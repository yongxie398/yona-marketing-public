ALTER TABLE invoices ALTER COLUMN shopify_billing_period_end TYPE timestamp with time zone
    USING shopify_billing_period_end AT TIME ZONE 'UTC';

ALTER TABLE invoices ALTER COLUMN shopify_billed_at TYPE timestamp with time zone
    USING shopify_billed_at AT TIME ZONE 'UTC';

ALTER TABLE subscriptions ALTER COLUMN pause_start TYPE timestamp with time zone
    USING pause_start AT TIME ZONE 'UTC';

ALTER TABLE subscriptions ALTER COLUMN pause_end TYPE timestamp with time zone
    USING pause_end AT TIME ZONE 'UTC';
