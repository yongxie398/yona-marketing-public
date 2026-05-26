-- Local → Supabase Structure Sync DDL
-- Generated: 2026-05-06 07:41:29
-- Total statements: 351

-- [1/351] Create table ai_generations (risk: medium)
CREATE TABLE IF NOT EXISTS ai_generations (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    decision_id uuid NOT NULL,
    model character varying(100) DEFAULT 'unknown'::character varying NOT NULL,
    prompt text DEFAULT ''::text NOT NULL,
    generated_subject text DEFAULT ''::text NOT NULL,
    generated_body text DEFAULT ''::text NOT NULL,
    latency_ms integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    CONSTRAINT ai_generations_pkey PRIMARY KEY ({, i, d, })
);

-- [2/351] Create table gdpr_audit_logs (risk: medium)
CREATE TABLE IF NOT EXISTS gdpr_audit_logs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    shop_domain character varying(255) NOT NULL,
    action_type character varying(50) NOT NULL,
    customer_id character varying(255),
    customer_email character varying(255),
    webhook_id character varying(255),
    status character varying(20) DEFAULT 'success'::character varying NOT NULL,
    details jsonb DEFAULT '{}'::jsonb,
    error_message text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT gdpr_audit_logs_pkey PRIMARY KEY ({, i, d, })
);

-- [3/351] Create table gdpr_data_exports (risk: medium)
CREATE TABLE IF NOT EXISTS gdpr_data_exports (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    shop_domain character varying(255) NOT NULL,
    customer_id character varying(255),
    customer_email character varying(255),
    webhook_id character varying(255),
    export_data jsonb DEFAULT '{}'::jsonb NOT NULL,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    delivered_at timestamp with time zone,
    expires_at timestamp with time zone DEFAULT (now() + '30 days'::interval) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT gdpr_data_exports_pkey PRIMARY KEY ({, i, d, })
);

-- [4/351] Create table pending_gdpr_operations (risk: medium)
CREATE TABLE IF NOT EXISTS pending_gdpr_operations (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    shop_domain character varying(255) NOT NULL,
    action_type character varying(50) NOT NULL,
    customer_id character varying(255),
    customer_email character varying(255),
    webhook_id character varying(255),
    payload jsonb DEFAULT '{}'::jsonb,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    max_attempts integer DEFAULT 5 NOT NULL,
    retry_after timestamp with time zone DEFAULT now() NOT NULL,
    last_error text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT pending_gdpr_operations_pkey PRIMARY KEY ({, i, d, })
);

-- [5/351] Create table pending_webhooks (risk: medium)
CREATE TABLE IF NOT EXISTS pending_webhooks (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    shop_domain character varying(255) NOT NULL,
    webhook_topic character varying(100) NOT NULL,
    payload jsonb DEFAULT '{}'::jsonb NOT NULL,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    max_attempts integer DEFAULT 5 NOT NULL,
    retry_after timestamp with time zone DEFAULT now() NOT NULL,
    last_error text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT pending_webhooks_pkey PRIMARY KEY ({, i, d, })
);

-- [6/351] Create table system_flags (risk: medium)
CREATE TABLE IF NOT EXISTS system_flags (
    key text NOT NULL,
    value text NOT NULL,
    updated_at timestamp with time zone DEFAULT now(),
    CONSTRAINT system_flags_pkey PRIMARY KEY ({, k, e, y, })
);

-- [7/351] Create table users (risk: medium)
CREATE TABLE IF NOT EXISTS users (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    email character varying(255) NOT NULL,
    first_name character varying(100),
    last_name character varying(100),
    phone character varying(20),
    hashed_password character varying(255) NOT NULL,
    is_active boolean,
    role character varying(50),
    created_at timestamp with time zone,
    updated_at timestamp with time zone,
    last_login_at timestamp with time zone,
    CONSTRAINT users_pkey PRIMARY KEY ({, i, d, })
);

-- [8/351] Add column ai_contexts.created_at (risk: low)
ALTER TABLE ai_contexts ADD COLUMN IF NOT EXISTS created_at timestamp with time zone DEFAULT now();

-- [9/351] Add column ai_decisions.customer_id (risk: low)
ALTER TABLE ai_decisions ADD COLUMN IF NOT EXISTS customer_id uuid;

-- [10/351] Add column billing_events.billable_revenue (risk: low)
ALTER TABLE billing_events ADD COLUMN IF NOT EXISTS billable_revenue numeric(12,2) DEFAULT 0;

-- [11/351] Add column billing_events.free_tier_used (risk: low)
ALTER TABLE billing_events ADD COLUMN IF NOT EXISTS free_tier_used numeric(12,2) DEFAULT 0;

-- [12/351] Add column billing_events.metrics_updated (risk: low)
ALTER TABLE billing_events ADD COLUMN IF NOT EXISTS metrics_updated boolean DEFAULT false;

-- [13/351] Add column billing_events.ordered_at (risk: low)
ALTER TABLE billing_events ADD COLUMN IF NOT EXISTS ordered_at timestamp with time zone;

-- [14/351] Add column billing_events.plan_id (risk: low)
ALTER TABLE billing_events ADD COLUMN IF NOT EXISTS plan_id uuid;

-- [15/351] Add column customers.address_data (risk: low)
ALTER TABLE customers ADD COLUMN IF NOT EXISTS address_data json;

-- [16/351] Add column customers.phone (risk: low)
ALTER TABLE customers ADD COLUMN IF NOT EXISTS phone character varying(50);

-- [17/351] Add column customers.platform_customer_id (risk: low)
ALTER TABLE customers ADD COLUMN IF NOT EXISTS platform_customer_id character varying(255);

-- [18/351] Add column customers.redacted_at (risk: low)
ALTER TABLE customers ADD COLUMN IF NOT EXISTS redacted_at timestamp with time zone;

-- [19/351] Add column invoices.invoice_type (risk: low)
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS invoice_type character varying(20) DEFAULT 'event'::character varying;

-- [20/351] Add column invoices.shopify_billed_at (risk: low)
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS shopify_billed_at timestamp with time zone;

-- [21/351] Add column invoices.shopify_billing_period_end (risk: low)
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS shopify_billing_period_end timestamp with time zone;

-- [22/351] Add column invoices.shopify_invoice_id (risk: low)
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS shopify_invoice_id character varying(255);

-- [23/351] Add column messages.content (risk: low)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS content text;

-- [24/351] Add column messages.created_at (risk: low)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS created_at timestamp with time zone DEFAULT now();

-- [25/351] Add column messages.delivered_at (risk: low)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS delivered_at timestamp with time zone;

-- [26/351] Add column messages.error_details (risk: low)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS error_details text;

-- [27/351] Add column messages.is_ai_generated (risk: low)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS is_ai_generated boolean DEFAULT true;

-- [28/351] Add column messages.message_id (risk: low)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS message_id character varying;

-- [29/351] Add column messages.subject (risk: low)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS subject text;

-- [30/351] Add column orders.created_at (risk: low)
ALTER TABLE orders ADD COLUMN IF NOT EXISTS created_at timestamp with time zone DEFAULT now();

-- [31/351] Add column plans.has_free_tier (risk: low)
ALTER TABLE plans ADD COLUMN IF NOT EXISTS has_free_tier boolean DEFAULT false;

-- [32/351] Add column plans.is_recommended (risk: low)
ALTER TABLE plans ADD COLUMN IF NOT EXISTS is_recommended boolean DEFAULT false;

-- [33/351] Add column revenue_attributions.attributed_at (risk: low)
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS attributed_at timestamp with time zone DEFAULT now();

-- [34/351] Add column revenue_attributions.attribution_reason (risk: low)
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS attribution_reason character varying;

-- [35/351] Add column revenue_attributions.attribution_window_days (risk: low)
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS attribution_window_days integer DEFAULT 7;

-- [36/351] Add column revenue_attributions.created_at (risk: low)
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS created_at timestamp with time zone DEFAULT now();

-- [37/351] Add column revenue_attributions.customer_id (risk: low)
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS customer_id uuid;

-- [38/351] Add column revenue_attributions.is_billable (risk: low)
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS is_billable boolean DEFAULT true;

-- [39/351] Add column revenue_attributions.store_id (risk: low)
ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS store_id uuid;

-- [40/351] Add column store_billing_summaries.first_month_free_active (risk: low)
ALTER TABLE store_billing_summaries ADD COLUMN IF NOT EXISTS first_month_free_active boolean DEFAULT false;

-- [41/351] Add column store_metrics_daily.net_revenue (risk: low)
ALTER TABLE store_metrics_daily ADD COLUMN IF NOT EXISTS net_revenue numeric(12,2) DEFAULT 0.00 NOT NULL;

-- [42/351] Add column stores.uninstalled_at (risk: low)
ALTER TABLE stores ADD COLUMN IF NOT EXISTS uninstalled_at timestamp without time zone;

-- [43/351] Add column stores.updated_at (risk: low)
ALTER TABLE stores ADD COLUMN IF NOT EXISTS updated_at timestamp with time zone DEFAULT now();

-- [44/351] Add column subscriptions.original_subscription_started_at (risk: low)
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS original_subscription_started_at timestamp with time zone;

-- [45/351] Add column subscriptions.pending_cancellation (risk: low)
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS pending_cancellation boolean DEFAULT false;

-- [46/351] Add column subscriptions.pending_cancellation_created_at (risk: low)
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS pending_cancellation_created_at timestamp with time zone;

-- [47/351] Add column subscriptions.pending_downgrade (risk: low)
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS pending_downgrade boolean DEFAULT false;

-- [48/351] Add column subscriptions.pending_downgrade_created_at (risk: low)
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS pending_downgrade_created_at timestamp with time zone;

-- [49/351] Add column subscriptions.pending_downgrade_plan_id (risk: low)
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS pending_downgrade_plan_id uuid;

-- [50/351] Alter column type alembic_version.version_num: varchar(32) -> varchar(128) (risk: high)
ALTER TABLE alembic_version ALTER COLUMN version_num TYPE character varying(128) USING version_num::character varying(128);

-- [51/351] Alter column type billing_events.created_at: timestamp without time zone -> timestamp with time zone (risk: high)
ALTER TABLE billing_events ALTER COLUMN created_at TYPE timestamp with time zone USING created_at::timestamp with time zone;

-- [52/351] Alter column type billing_events.invoice_id: varchar(255) -> uuid (risk: high)
ALTER TABLE billing_events ALTER COLUMN invoice_id TYPE uuid USING invoice_id::uuid;

-- [53/351] Alter column type store_billing_quotas.current_monthly_spent: numeric(10,2) -> numeric(10,4) (risk: high)
ALTER TABLE store_billing_quotas ALTER COLUMN current_monthly_spent TYPE numeric(10,4) USING current_monthly_spent::numeric(10,4);

-- [54/351] Alter column type store_billing_summaries.ai_cost_incurred: numeric(10,2) -> numeric(10,4) (risk: high)
ALTER TABLE store_billing_summaries ALTER COLUMN ai_cost_incurred TYPE numeric(10,4) USING ai_cost_incurred::numeric(10,4);

-- [55/351] Alter column type store_metrics_daily.ai_cost_incurred: numeric(10,2) -> numeric(10,4) (risk: high)
ALTER TABLE store_metrics_daily ALTER COLUMN ai_cost_incurred TYPE numeric(10,4) USING ai_cost_incurred::numeric(10,4);

-- [56/351] Alter column type subscriptions.pause_end: timestamp without time zone -> timestamp with time zone (risk: high)
ALTER TABLE subscriptions ALTER COLUMN pause_end TYPE timestamp with time zone USING pause_end::timestamp with time zone;

-- [57/351] Alter column type subscriptions.pause_start: timestamp without time zone -> timestamp with time zone (risk: high)
ALTER TABLE subscriptions ALTER COLUMN pause_start TYPE timestamp with time zone USING pause_start::timestamp with time zone;

-- [58/351] Drop NOT NULL billing_events.calculated_fee (risk: low)
ALTER TABLE billing_events ALTER COLUMN calculated_fee DROP NOT NULL;

-- [59/351] Drop NOT NULL plans.revenue_share_percentage (risk: low)
ALTER TABLE plans ALTER COLUMN revenue_share_percentage DROP NOT NULL;

-- [60/351] Set NOT NULL subscriptions.current_period_end (risk: medium)
ALTER TABLE subscriptions ALTER COLUMN current_period_end SET NOT NULL;

-- [61/351] Set NOT NULL subscriptions.current_period_start (risk: medium)
ALTER TABLE subscriptions ALTER COLUMN current_period_start SET NOT NULL;

-- [62/351] Drop default ai_prompt_templates.brand_voice (risk: low)
ALTER TABLE ai_prompt_templates ALTER COLUMN brand_voice DROP DEFAULT;

-- [63/351] Set default billing_events.created_at = CURRENT_TIMESTAMP (risk: low)
ALTER TABLE billing_events ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP;

-- [64/351] Set default content_templates.brand_voice = 'professional'::character varying (risk: low)
ALTER TABLE content_templates ALTER COLUMN brand_voice SET DEFAULT 'professional'::character varying;

-- [65/351] Set default store_billing_quotas.monthly_budget = 7.50 (risk: low)
ALTER TABLE store_billing_quotas ALTER COLUMN monthly_budget SET DEFAULT 7.50;

-- [66/351] Set default store_metrics_daily.ai_cost_incurred = 0.00 (risk: low)
ALTER TABLE store_metrics_daily ALTER COLUMN ai_cost_incurred SET DEFAULT 0.00;

-- [67/351] Set default store_metrics_daily.ai_messages_sent = 0 (risk: low)
ALTER TABLE store_metrics_daily ALTER COLUMN ai_messages_sent SET DEFAULT 0;

-- [68/351] Set default store_metrics_daily.billable_revenue = 0.00 (risk: low)
ALTER TABLE store_metrics_daily ALTER COLUMN billable_revenue SET DEFAULT 0.00;

-- [69/351] Set default store_metrics_daily.calculated_fee = 0.00 (risk: low)
ALTER TABLE store_metrics_daily ALTER COLUMN calculated_fee SET DEFAULT 0.00;

-- [70/351] Set default store_metrics_daily.cart_adds = 0 (risk: low)
ALTER TABLE store_metrics_daily ALTER COLUMN cart_adds SET DEFAULT 0;

-- [71/351] Set default store_metrics_daily.emails_sent = 0 (risk: low)
ALTER TABLE store_metrics_daily ALTER COLUMN emails_sent SET DEFAULT 0;

-- [72/351] Set default store_metrics_daily.messages_sent = 0 (risk: low)
ALTER TABLE store_metrics_daily ALTER COLUMN messages_sent SET DEFAULT 0;

-- [73/351] Set default store_metrics_daily.product_views = 0 (risk: low)
ALTER TABLE store_metrics_daily ALTER COLUMN product_views SET DEFAULT 0;

-- [74/351] Set default store_metrics_daily.revenue_attributed = 0.00 (risk: low)
ALTER TABLE store_metrics_daily ALTER COLUMN revenue_attributed SET DEFAULT 0.00;

-- [75/351] Add primary key on ai_generations ({, i, d, }) (risk: medium)
ALTER TABLE ai_generations ADD CONSTRAINT ai_generations_pkey PRIMARY KEY ({, i, d, });

-- [76/351] Add primary key on gdpr_audit_logs ({, i, d, }) (risk: medium)
ALTER TABLE gdpr_audit_logs ADD CONSTRAINT gdpr_audit_logs_pkey PRIMARY KEY ({, i, d, });

-- [77/351] Add primary key on gdpr_data_exports ({, i, d, }) (risk: medium)
ALTER TABLE gdpr_data_exports ADD CONSTRAINT gdpr_data_exports_pkey PRIMARY KEY ({, i, d, });

-- [78/351] Add primary key on pending_gdpr_operations ({, i, d, }) (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT pending_gdpr_operations_pkey PRIMARY KEY ({, i, d, });

-- [79/351] Add primary key on pending_webhooks ({, i, d, }) (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT pending_webhooks_pkey PRIMARY KEY ({, i, d, });

-- [80/351] Add primary key on product_view_sessions ({, i, d, }) (risk: medium)
ALTER TABLE product_view_sessions ADD CONSTRAINT product_view_sessions_pkey PRIMARY KEY ({, i, d, });

-- [81/351] Add primary key on store_billing_quotas ({, i, d, }) (risk: medium)
ALTER TABLE store_billing_quotas ADD CONSTRAINT store_billing_quotas_pkey PRIMARY KEY ({, i, d, });

-- [82/351] Add primary key on system_flags ({, k, e, y, }) (risk: medium)
ALTER TABLE system_flags ADD CONSTRAINT system_flags_pkey PRIMARY KEY ({, k, e, y, });

-- [83/351] Add primary key on users ({, i, d, }) (risk: medium)
ALTER TABLE users ADD CONSTRAINT users_pkey PRIMARY KEY ({, i, d, });

-- [84/351] Add unique constraint uq_billing_events_order_id on billing_events ({, o, r, d, e, r, _, i, d, }) (risk: medium)
ALTER TABLE billing_events ADD CONSTRAINT uq_billing_events_order_id UNIQUE ({, o, r, d, e, r, _, i, d, });

-- [85/351] Add unique constraint unique_campaign_brand on content_templates ({, c, a, m, p, a, i, g, n, _, t, y, p, e, ,, b, r, a, n, d, _, v, o, i, c, e, }) (risk: medium)
ALTER TABLE content_templates ADD CONSTRAINT unique_campaign_brand UNIQUE ({, c, a, m, p, a, i, g, n, _, t, y, p, e, ,, b, r, a, n, d, _, v, o, i, c, e, });

-- [86/351] Add unique constraint unique_customer_per_store on customers ({, s, t, o, r, e, _, i, d, ,, e, x, t, e, r, n, a, l, _, c, u, s, t, o, m, e, r, _, i, d, }) (risk: medium)
ALTER TABLE customers ADD CONSTRAINT unique_customer_per_store UNIQUE ({, s, t, o, r, e, _, i, d, ,, e, x, t, e, r, n, a, l, _, c, u, s, t, o, m, e, r, _, i, d, });

-- [87/351] Add unique constraint uq_store_billing_quotas_store_id on store_billing_quotas ({, s, t, o, r, e, _, i, d, }) (risk: medium)
ALTER TABLE store_billing_quotas ADD CONSTRAINT uq_store_billing_quotas_store_id UNIQUE ({, s, t, o, r, e, _, i, d, });

-- [88/351] Add unique constraint store_billing_summaries_store_id_billing_period_start_key on store_billing_summaries ({, s, t, o, r, e, _, i, d, ,, b, i, l, l, i, n, g, _, p, e, r, i, o, d, _, s, t, a, r, t, }) (risk: medium)
ALTER TABLE store_billing_summaries ADD CONSTRAINT store_billing_summaries_store_id_billing_period_start_key UNIQUE ({, s, t, o, r, e, _, i, d, ,, b, i, l, l, i, n, g, _, p, e, r, i, o, d, _, s, t, a, r, t, });

-- [89/351] Add unique constraint subscriptions_store_id_key on subscriptions ({, s, t, o, r, e, _, i, d, }) (risk: medium)
ALTER TABLE subscriptions ADD CONSTRAINT subscriptions_store_id_key UNIQUE ({, s, t, o, r, e, _, i, d, });

-- [90/351] Add unique constraint users_email_key on users ({, e, m, a, i, l, }) (risk: medium)
ALTER TABLE users ADD CONSTRAINT users_email_key UNIQUE ({, e, m, a, i, l, });

-- [91/351] Add check constraint 26105_33808_1_not_null on ai_contexts (risk: medium)
ALTER TABLE ai_contexts ADD CONSTRAINT 26105_33808_1_not_null CHECK (id IS NOT NULL);

-- [92/351] Add check constraint 26105_33832_1_not_null on ai_decisions (risk: medium)
ALTER TABLE ai_decisions ADD CONSTRAINT 26105_33832_1_not_null CHECK (id IS NOT NULL);

-- [93/351] Add check constraint 26105_33832_9_not_null on ai_decisions (risk: medium)
ALTER TABLE ai_decisions ADD CONSTRAINT 26105_33832_9_not_null CHECK (store_id IS NOT NULL);

-- [94/351] Add check constraint 26105_119697_1_not_null on ai_generations (risk: medium)
ALTER TABLE ai_generations ADD CONSTRAINT 26105_119697_1_not_null CHECK (id IS NOT NULL);

-- [95/351] Add check constraint 26105_119697_2_not_null on ai_generations (risk: medium)
ALTER TABLE ai_generations ADD CONSTRAINT 26105_119697_2_not_null CHECK (decision_id IS NOT NULL);

-- [96/351] Add check constraint 26105_119697_3_not_null on ai_generations (risk: medium)
ALTER TABLE ai_generations ADD CONSTRAINT 26105_119697_3_not_null CHECK (model IS NOT NULL);

-- [97/351] Add check constraint 26105_119697_4_not_null on ai_generations (risk: medium)
ALTER TABLE ai_generations ADD CONSTRAINT 26105_119697_4_not_null CHECK (prompt IS NOT NULL);

-- [98/351] Add check constraint 26105_119697_5_not_null on ai_generations (risk: medium)
ALTER TABLE ai_generations ADD CONSTRAINT 26105_119697_5_not_null CHECK (generated_subject IS NOT NULL);

-- [99/351] Add check constraint 26105_119697_6_not_null on ai_generations (risk: medium)
ALTER TABLE ai_generations ADD CONSTRAINT 26105_119697_6_not_null CHECK (generated_body IS NOT NULL);

-- [100/351] Add check constraint 26105_119697_7_not_null on ai_generations (risk: medium)
ALTER TABLE ai_generations ADD CONSTRAINT 26105_119697_7_not_null CHECK (latency_ms IS NOT NULL);

-- [101/351] Add check constraint 26105_75858_1_not_null on ai_prompt_templates (risk: medium)
ALTER TABLE ai_prompt_templates ADD CONSTRAINT 26105_75858_1_not_null CHECK (id IS NOT NULL);

-- [102/351] Add check constraint 26105_75858_2_not_null on ai_prompt_templates (risk: medium)
ALTER TABLE ai_prompt_templates ADD CONSTRAINT 26105_75858_2_not_null CHECK (campaign_type IS NOT NULL);

-- [103/351] Add check constraint 26105_75858_3_not_null on ai_prompt_templates (risk: medium)
ALTER TABLE ai_prompt_templates ADD CONSTRAINT 26105_75858_3_not_null CHECK (brand_voice IS NOT NULL);

-- [104/351] Add check constraint 26105_75858_4_not_null on ai_prompt_templates (risk: medium)
ALTER TABLE ai_prompt_templates ADD CONSTRAINT 26105_75858_4_not_null CHECK (system_prompt IS NOT NULL);

-- [105/351] Add check constraint 26105_75858_5_not_null on ai_prompt_templates (risk: medium)
ALTER TABLE ai_prompt_templates ADD CONSTRAINT 26105_75858_5_not_null CHECK (user_template IS NOT NULL);

-- [106/351] Add check constraint 26105_75739_1_not_null on alembic_version (risk: medium)
ALTER TABLE alembic_version ADD CONSTRAINT 26105_75739_1_not_null CHECK (version_num IS NOT NULL);

-- [107/351] Add check constraint 26105_33974_1_not_null on billing_events (risk: medium)
ALTER TABLE billing_events ADD CONSTRAINT 26105_33974_1_not_null CHECK (id IS NOT NULL);

-- [108/351] Add check constraint 26105_76713_1_not_null on campaign_execution (risk: medium)
ALTER TABLE campaign_execution ADD CONSTRAINT 26105_76713_1_not_null CHECK (id IS NOT NULL);

-- [109/351] Add check constraint 26105_76713_2_not_null on campaign_execution (risk: medium)
ALTER TABLE campaign_execution ADD CONSTRAINT 26105_76713_2_not_null CHECK (decision_id IS NOT NULL);

-- [110/351] Add check constraint 26105_76713_5_not_null on campaign_execution (risk: medium)
ALTER TABLE campaign_execution ADD CONSTRAINT 26105_76713_5_not_null CHECK (campaign_type IS NOT NULL);

-- [111/351] Add check constraint 26105_76713_6_not_null on campaign_execution (risk: medium)
ALTER TABLE campaign_execution ADD CONSTRAINT 26105_76713_6_not_null CHECK (status IS NOT NULL);

-- [112/351] Add check constraint 26105_76713_7_not_null on campaign_execution (risk: medium)
ALTER TABLE campaign_execution ADD CONSTRAINT 26105_76713_7_not_null CHECK (scheduled_at IS NOT NULL);

-- [113/351] Add check constraint 26105_87041_1_not_null on cancellation_requests (risk: medium)
ALTER TABLE cancellation_requests ADD CONSTRAINT 26105_87041_1_not_null CHECK (id IS NOT NULL);

-- [114/351] Add check constraint 26105_87041_2_not_null on cancellation_requests (risk: medium)
ALTER TABLE cancellation_requests ADD CONSTRAINT 26105_87041_2_not_null CHECK (store_id IS NOT NULL);

-- [115/351] Add check constraint 26105_87041_3_not_null on cancellation_requests (risk: medium)
ALTER TABLE cancellation_requests ADD CONSTRAINT 26105_87041_3_not_null CHECK (subscription_id IS NOT NULL);

-- [116/351] Add check constraint 26105_33884_1_not_null on content_templates (risk: medium)
ALTER TABLE content_templates ADD CONSTRAINT 26105_33884_1_not_null CHECK (id IS NOT NULL);

-- [117/351] Add check constraint 26105_33847_1_not_null on customer_journey_state (risk: medium)
ALTER TABLE customer_journey_state ADD CONSTRAINT 26105_33847_1_not_null CHECK (store_id IS NOT NULL);

-- [118/351] Add check constraint 26105_33847_2_not_null on customer_journey_state (risk: medium)
ALTER TABLE customer_journey_state ADD CONSTRAINT 26105_33847_2_not_null CHECK (customer_id IS NOT NULL);

-- [119/351] Add check constraint 26105_33704_1_not_null on customers (risk: medium)
ALTER TABLE customers ADD CONSTRAINT 26105_33704_1_not_null CHECK (id IS NOT NULL);

-- [120/351] Add check constraint 26105_87058_1_not_null on email_preferences (risk: medium)
ALTER TABLE email_preferences ADD CONSTRAINT 26105_87058_1_not_null CHECK (id IS NOT NULL);

-- [121/351] Add check constraint 26105_87058_2_not_null on email_preferences (risk: medium)
ALTER TABLE email_preferences ADD CONSTRAINT 26105_87058_2_not_null CHECK (customer_id IS NOT NULL);

-- [122/351] Add check constraint 26105_87058_3_not_null on email_preferences (risk: medium)
ALTER TABLE email_preferences ADD CONSTRAINT 26105_87058_3_not_null CHECK (store_id IS NOT NULL);

-- [123/351] Add check constraint 26105_33789_1_not_null on events (risk: medium)
ALTER TABLE events ADD CONSTRAINT 26105_33789_1_not_null CHECK (id IS NOT NULL);

-- [124/351] Add check constraint 26105_76842_1_not_null on experiments (risk: medium)
ALTER TABLE experiments ADD CONSTRAINT 26105_76842_1_not_null CHECK (id IS NOT NULL);

-- [125/351] Add check constraint 26105_76842_2_not_null on experiments (risk: medium)
ALTER TABLE experiments ADD CONSTRAINT 26105_76842_2_not_null CHECK (store_id IS NOT NULL);

-- [126/351] Add check constraint 26105_76842_3_not_null on experiments (risk: medium)
ALTER TABLE experiments ADD CONSTRAINT 26105_76842_3_not_null CHECK (name IS NOT NULL);

-- [127/351] Add check constraint 26105_76842_6_not_null on experiments (risk: medium)
ALTER TABLE experiments ADD CONSTRAINT 26105_76842_6_not_null CHECK (target_event IS NOT NULL);

-- [128/351] Add check constraint 26105_136039_10_not_null on gdpr_audit_logs (risk: medium)
ALTER TABLE gdpr_audit_logs ADD CONSTRAINT 26105_136039_10_not_null CHECK (created_at IS NOT NULL);

-- [129/351] Add check constraint 26105_136039_1_not_null on gdpr_audit_logs (risk: medium)
ALTER TABLE gdpr_audit_logs ADD CONSTRAINT 26105_136039_1_not_null CHECK (id IS NOT NULL);

-- [130/351] Add check constraint 26105_136039_2_not_null on gdpr_audit_logs (risk: medium)
ALTER TABLE gdpr_audit_logs ADD CONSTRAINT 26105_136039_2_not_null CHECK (shop_domain IS NOT NULL);

-- [131/351] Add check constraint 26105_136039_3_not_null on gdpr_audit_logs (risk: medium)
ALTER TABLE gdpr_audit_logs ADD CONSTRAINT 26105_136039_3_not_null CHECK (action_type IS NOT NULL);

-- [132/351] Add check constraint 26105_136039_7_not_null on gdpr_audit_logs (risk: medium)
ALTER TABLE gdpr_audit_logs ADD CONSTRAINT 26105_136039_7_not_null CHECK (status IS NOT NULL);

-- [133/351] Add check constraint 26105_136072_10_not_null on gdpr_data_exports (risk: medium)
ALTER TABLE gdpr_data_exports ADD CONSTRAINT 26105_136072_10_not_null CHECK (created_at IS NOT NULL);

-- [134/351] Add check constraint 26105_136072_1_not_null on gdpr_data_exports (risk: medium)
ALTER TABLE gdpr_data_exports ADD CONSTRAINT 26105_136072_1_not_null CHECK (id IS NOT NULL);

-- [135/351] Add check constraint 26105_136072_2_not_null on gdpr_data_exports (risk: medium)
ALTER TABLE gdpr_data_exports ADD CONSTRAINT 26105_136072_2_not_null CHECK (shop_domain IS NOT NULL);

-- [136/351] Add check constraint 26105_136072_6_not_null on gdpr_data_exports (risk: medium)
ALTER TABLE gdpr_data_exports ADD CONSTRAINT 26105_136072_6_not_null CHECK (export_data IS NOT NULL);

-- [137/351] Add check constraint 26105_136072_7_not_null on gdpr_data_exports (risk: medium)
ALTER TABLE gdpr_data_exports ADD CONSTRAINT 26105_136072_7_not_null CHECK (status IS NOT NULL);

-- [138/351] Add check constraint 26105_136072_9_not_null on gdpr_data_exports (risk: medium)
ALTER TABLE gdpr_data_exports ADD CONSTRAINT 26105_136072_9_not_null CHECK (expires_at IS NOT NULL);

-- [139/351] Add check constraint 26105_75644_1_not_null on invoices (risk: medium)
ALTER TABLE invoices ADD CONSTRAINT 26105_75644_1_not_null CHECK (id IS NOT NULL);

-- [140/351] Add check constraint 26105_75644_2_not_null on invoices (risk: medium)
ALTER TABLE invoices ADD CONSTRAINT 26105_75644_2_not_null CHECK (store_id IS NOT NULL);

-- [141/351] Add check constraint 26105_75644_7_not_null on invoices (risk: medium)
ALTER TABLE invoices ADD CONSTRAINT 26105_75644_7_not_null CHECK (number IS NOT NULL);

-- [142/351] Add check constraint 26105_75644_9_not_null on invoices (risk: medium)
ALTER TABLE invoices ADD CONSTRAINT 26105_75644_9_not_null CHECK (amount IS NOT NULL);

-- [143/351] Add check constraint 26105_33906_1_not_null on messages (risk: medium)
ALTER TABLE messages ADD CONSTRAINT 26105_33906_1_not_null CHECK (id IS NOT NULL);

-- [144/351] Add check constraint 26105_33750_1_not_null on orders (risk: medium)
ALTER TABLE orders ADD CONSTRAINT 26105_33750_1_not_null CHECK (id IS NOT NULL);

-- [145/351] Add check constraint 26105_136054_10_not_null on pending_gdpr_operations (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT 26105_136054_10_not_null CHECK (max_attempts IS NOT NULL);

-- [146/351] Add check constraint 26105_136054_11_not_null on pending_gdpr_operations (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT 26105_136054_11_not_null CHECK (retry_after IS NOT NULL);

-- [147/351] Add check constraint 26105_136054_13_not_null on pending_gdpr_operations (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT 26105_136054_13_not_null CHECK (created_at IS NOT NULL);

-- [148/351] Add check constraint 26105_136054_14_not_null on pending_gdpr_operations (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT 26105_136054_14_not_null CHECK (updated_at IS NOT NULL);

-- [149/351] Add check constraint 26105_136054_1_not_null on pending_gdpr_operations (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT 26105_136054_1_not_null CHECK (id IS NOT NULL);

-- [150/351] Add check constraint 26105_136054_2_not_null on pending_gdpr_operations (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT 26105_136054_2_not_null CHECK (shop_domain IS NOT NULL);

-- [151/351] Add check constraint 26105_136054_3_not_null on pending_gdpr_operations (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT 26105_136054_3_not_null CHECK (action_type IS NOT NULL);

-- [152/351] Add check constraint 26105_136054_8_not_null on pending_gdpr_operations (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT 26105_136054_8_not_null CHECK (status IS NOT NULL);

-- [153/351] Add check constraint 26105_136054_9_not_null on pending_gdpr_operations (risk: medium)
ALTER TABLE pending_gdpr_operations ADD CONSTRAINT 26105_136054_9_not_null CHECK (attempts IS NOT NULL);

-- [154/351] Add check constraint 26105_136087_10_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_10_not_null CHECK (created_at IS NOT NULL);

-- [155/351] Add check constraint 26105_136087_11_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_11_not_null CHECK (updated_at IS NOT NULL);

-- [156/351] Add check constraint 26105_136087_1_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_1_not_null CHECK (id IS NOT NULL);

-- [157/351] Add check constraint 26105_136087_2_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_2_not_null CHECK (shop_domain IS NOT NULL);

-- [158/351] Add check constraint 26105_136087_3_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_3_not_null CHECK (webhook_topic IS NOT NULL);

-- [159/351] Add check constraint 26105_136087_4_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_4_not_null CHECK (payload IS NOT NULL);

-- [160/351] Add check constraint 26105_136087_5_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_5_not_null CHECK (status IS NOT NULL);

-- [161/351] Add check constraint 26105_136087_6_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_6_not_null CHECK (attempts IS NOT NULL);

-- [162/351] Add check constraint 26105_136087_7_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_7_not_null CHECK (max_attempts IS NOT NULL);

-- [163/351] Add check constraint 26105_136087_8_not_null on pending_webhooks (risk: medium)
ALTER TABLE pending_webhooks ADD CONSTRAINT 26105_136087_8_not_null CHECK (retry_after IS NOT NULL);

-- [164/351] Add check constraint 26105_75557_1_not_null on plans (risk: medium)
ALTER TABLE plans ADD CONSTRAINT 26105_75557_1_not_null CHECK (id IS NOT NULL);

-- [165/351] Add check constraint 26105_75557_2_not_null on plans (risk: medium)
ALTER TABLE plans ADD CONSTRAINT 26105_75557_2_not_null CHECK (name IS NOT NULL);

-- [166/351] Add check constraint 26105_75557_3_not_null on plans (risk: medium)
ALTER TABLE plans ADD CONSTRAINT 26105_75557_3_not_null CHECK (slug IS NOT NULL);

-- [167/351] Add check constraint 26105_86772_1_not_null on product_view_sessions (risk: medium)
ALTER TABLE product_view_sessions ADD CONSTRAINT 26105_86772_1_not_null CHECK (id IS NOT NULL);

-- [168/351] Add check constraint 26105_86772_2_not_null on product_view_sessions (risk: medium)
ALTER TABLE product_view_sessions ADD CONSTRAINT 26105_86772_2_not_null CHECK (customer_id IS NOT NULL);

-- [169/351] Add check constraint 26105_86772_3_not_null on product_view_sessions (risk: medium)
ALTER TABLE product_view_sessions ADD CONSTRAINT 26105_86772_3_not_null CHECK (store_id IS NOT NULL);

-- [170/351] Add check constraint 26105_86772_4_not_null on product_view_sessions (risk: medium)
ALTER TABLE product_view_sessions ADD CONSTRAINT 26105_86772_4_not_null CHECK (session_started_at IS NOT NULL);

-- [171/351] Add check constraint 26105_86772_5_not_null on product_view_sessions (risk: medium)
ALTER TABLE product_view_sessions ADD CONSTRAINT 26105_86772_5_not_null CHECK (last_activity_at IS NOT NULL);

-- [172/351] Add check constraint 26105_87036_1_not_null on refund_policies (risk: medium)
ALTER TABLE refund_policies ADD CONSTRAINT 26105_87036_1_not_null CHECK (id IS NOT NULL);

-- [173/351] Add check constraint 26105_87036_2_not_null on refund_policies (risk: medium)
ALTER TABLE refund_policies ADD CONSTRAINT 26105_87036_2_not_null CHECK (plan_slug IS NOT NULL);

-- [174/351] Add check constraint 26105_87036_7_not_null on refund_policies (risk: medium)
ALTER TABLE refund_policies ADD CONSTRAINT 26105_87036_7_not_null CHECK (effective_from IS NOT NULL);

-- [175/351] Add check constraint 26105_87019_1_not_null on refund_requests (risk: medium)
ALTER TABLE refund_requests ADD CONSTRAINT 26105_87019_1_not_null CHECK (id IS NOT NULL);

-- [176/351] Add check constraint 26105_87019_2_not_null on refund_requests (risk: medium)
ALTER TABLE refund_requests ADD CONSTRAINT 26105_87019_2_not_null CHECK (store_id IS NOT NULL);

-- [177/351] Add check constraint 26105_87019_3_not_null on refund_requests (risk: medium)
ALTER TABLE refund_requests ADD CONSTRAINT 26105_87019_3_not_null CHECK (invoice_id IS NOT NULL);

-- [178/351] Add check constraint 26105_87019_4_not_null on refund_requests (risk: medium)
ALTER TABLE refund_requests ADD CONSTRAINT 26105_87019_4_not_null CHECK (amount_requested IS NOT NULL);

-- [179/351] Add check constraint 26105_33944_1_not_null on revenue_attributions (risk: medium)
ALTER TABLE revenue_attributions ADD CONSTRAINT 26105_33944_1_not_null CHECK (id IS NOT NULL);

-- [180/351] Add check constraint 26105_86984_1_not_null on store_billing_quotas (risk: medium)
ALTER TABLE store_billing_quotas ADD CONSTRAINT 26105_86984_1_not_null CHECK (id IS NOT NULL);

-- [181/351] Add check constraint 26105_86984_2_not_null on store_billing_quotas (risk: medium)
ALTER TABLE store_billing_quotas ADD CONSTRAINT 26105_86984_2_not_null CHECK (store_id IS NOT NULL);

-- [182/351] Add check constraint chk_quota_monthly_budget_positive on store_billing_quotas (risk: medium)
ALTER TABLE store_billing_quotas ADD CONSTRAINT chk_quota_monthly_budget_positive CHECK ((monthly_budget >= (0)::numeric));

-- [183/351] Add check constraint chk_quota_recovered_non_negative on store_billing_quotas (risk: medium)
ALTER TABLE store_billing_quotas ADD CONSTRAINT chk_quota_recovered_non_negative CHECK ((current_monthly_recovered >= (0)::numeric));

-- [184/351] Add check constraint chk_quota_spent_non_negative on store_billing_quotas (risk: medium)
ALTER TABLE store_billing_quotas ADD CONSTRAINT chk_quota_spent_non_negative CHECK ((current_monthly_spent >= (0)::numeric));

-- [185/351] Add check constraint 26105_75686_1_not_null on store_billing_summaries (risk: medium)
ALTER TABLE store_billing_summaries ADD CONSTRAINT 26105_75686_1_not_null CHECK (id IS NOT NULL);

-- [186/351] Add check constraint 26105_75686_2_not_null on store_billing_summaries (risk: medium)
ALTER TABLE store_billing_summaries ADD CONSTRAINT 26105_75686_2_not_null CHECK (store_id IS NOT NULL);

-- [187/351] Add check constraint 26105_75686_3_not_null on store_billing_summaries (risk: medium)
ALTER TABLE store_billing_summaries ADD CONSTRAINT 26105_75686_3_not_null CHECK (billing_period_start IS NOT NULL);

-- [188/351] Add check constraint 26105_75686_4_not_null on store_billing_summaries (risk: medium)
ALTER TABLE store_billing_summaries ADD CONSTRAINT 26105_75686_4_not_null CHECK (billing_period_end IS NOT NULL);

-- [189/351] Add check constraint 26105_87101_10_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_10_not_null CHECK (product_views IS NOT NULL);

-- [190/351] Add check constraint 26105_87101_11_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_11_not_null CHECK (cart_adds IS NOT NULL);

-- [191/351] Add check constraint 26105_87101_12_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_12_not_null CHECK (net_revenue IS NOT NULL);

-- [192/351] Add check constraint 26105_87101_1_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_1_not_null CHECK (store_id IS NOT NULL);

-- [193/351] Add check constraint 26105_87101_2_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_2_not_null CHECK (date IS NOT NULL);

-- [194/351] Add check constraint 26105_87101_3_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_3_not_null CHECK (messages_sent IS NOT NULL);

-- [195/351] Add check constraint 26105_87101_4_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_4_not_null CHECK (emails_sent IS NOT NULL);

-- [196/351] Add check constraint 26105_87101_5_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_5_not_null CHECK (ai_messages_sent IS NOT NULL);

-- [197/351] Add check constraint 26105_87101_6_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_6_not_null CHECK (revenue_attributed IS NOT NULL);

-- [198/351] Add check constraint 26105_87101_7_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_7_not_null CHECK (billable_revenue IS NOT NULL);

-- [199/351] Add check constraint 26105_87101_8_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_8_not_null CHECK (calculated_fee IS NOT NULL);

-- [200/351] Add check constraint 26105_87101_9_not_null on store_metrics_daily (risk: medium)
ALTER TABLE store_metrics_daily ADD CONSTRAINT 26105_87101_9_not_null CHECK (ai_cost_incurred IS NOT NULL);

-- [201/351] Add check constraint 26105_33684_1_not_null on stores (risk: medium)
ALTER TABLE stores ADD CONSTRAINT 26105_33684_1_not_null CHECK (id IS NOT NULL);

-- [202/351] Add check constraint 26105_75575_1_not_null on subscriptions (risk: medium)
ALTER TABLE subscriptions ADD CONSTRAINT 26105_75575_1_not_null CHECK (id IS NOT NULL);

-- [203/351] Add check constraint 26105_75575_2_not_null on subscriptions (risk: medium)
ALTER TABLE subscriptions ADD CONSTRAINT 26105_75575_2_not_null CHECK (store_id IS NOT NULL);

-- [204/351] Add check constraint 26105_75575_3_not_null on subscriptions (risk: medium)
ALTER TABLE subscriptions ADD CONSTRAINT 26105_75575_3_not_null CHECK (plan_id IS NOT NULL);

-- [205/351] Add check constraint 26105_75575_5_not_null on subscriptions (risk: medium)
ALTER TABLE subscriptions ADD CONSTRAINT 26105_75575_5_not_null CHECK (current_period_start IS NOT NULL);

-- [206/351] Add check constraint 26105_75575_6_not_null on subscriptions (risk: medium)
ALTER TABLE subscriptions ADD CONSTRAINT 26105_75575_6_not_null CHECK (current_period_end IS NOT NULL);

-- [207/351] Add check constraint 26105_172889_1_not_null on system_flags (risk: medium)
ALTER TABLE system_flags ADD CONSTRAINT 26105_172889_1_not_null CHECK (key IS NOT NULL);

-- [208/351] Add check constraint 26105_172889_2_not_null on system_flags (risk: medium)
ALTER TABLE system_flags ADD CONSTRAINT 26105_172889_2_not_null CHECK (value IS NOT NULL);

-- [209/351] Add check constraint 26105_33675_1_not_null on tenants (risk: medium)
ALTER TABLE tenants ADD CONSTRAINT 26105_33675_1_not_null CHECK (id IS NOT NULL);

-- [210/351] Add check constraint 26105_87077_1_not_null on unsubscribe_logs (risk: medium)
ALTER TABLE unsubscribe_logs ADD CONSTRAINT 26105_87077_1_not_null CHECK (id IS NOT NULL);

-- [211/351] Add check constraint 26105_87077_2_not_null on unsubscribe_logs (risk: medium)
ALTER TABLE unsubscribe_logs ADD CONSTRAINT 26105_87077_2_not_null CHECK (customer_id IS NOT NULL);

-- [212/351] Add check constraint 26105_87077_3_not_null on unsubscribe_logs (risk: medium)
ALTER TABLE unsubscribe_logs ADD CONSTRAINT 26105_87077_3_not_null CHECK (store_id IS NOT NULL);

-- [213/351] Add check constraint 26105_87077_4_not_null on unsubscribe_logs (risk: medium)
ALTER TABLE unsubscribe_logs ADD CONSTRAINT 26105_87077_4_not_null CHECK (action IS NOT NULL);

-- [214/351] Add check constraint 26105_87077_5_not_null on unsubscribe_logs (risk: medium)
ALTER TABLE unsubscribe_logs ADD CONSTRAINT 26105_87077_5_not_null CHECK (source IS NOT NULL);

-- [215/351] Add check constraint 26105_111445_1_not_null on users (risk: medium)
ALTER TABLE users ADD CONSTRAINT 26105_111445_1_not_null CHECK (id IS NOT NULL);

-- [216/351] Add check constraint 26105_111445_2_not_null on users (risk: medium)
ALTER TABLE users ADD CONSTRAINT 26105_111445_2_not_null CHECK (email IS NOT NULL);

-- [217/351] Add check constraint 26105_111445_6_not_null on users (risk: medium)
ALTER TABLE users ADD CONSTRAINT 26105_111445_6_not_null CHECK (hashed_password IS NOT NULL);

-- [218/351] Add check constraint valid_email on users (risk: medium)
ALTER TABLE users ADD CONSTRAINT valid_email CHECK (((email)::text ~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'::text));

-- [219/351] Add check constraint valid_role on users (risk: medium)
ALTER TABLE users ADD CONSTRAINT valid_role CHECK (((role)::text = ANY ((ARRAY['admin'::character varying, 'owner'::character varying, 'billing_admin'::character varying, 'support'::character varying, 'user'::character varying])::text[])));

-- [220/351] Add FK billing_events_invoice_id_fkey: billing_events(invoice_id) -> invoices(id) (risk: medium)
ALTER TABLE billing_events ADD CONSTRAINT billing_events_invoice_id_fkey
    FOREIGN KEY (invoice_id) REFERENCES invoices(id)
    ON DELETE NO ACTION ON UPDATE NO ACTION;

-- [221/351] Add FK billing_events_plan_id_fkey: billing_events(plan_id) -> plans(id) (risk: medium)
ALTER TABLE billing_events ADD CONSTRAINT billing_events_plan_id_fkey
    FOREIGN KEY (plan_id) REFERENCES plans(id)
    ON DELETE NO ACTION ON UPDATE NO ACTION;

-- [222/351] Add FK fk_store_billing_quotas_store_id: store_billing_quotas(store_id) -> stores(id) (risk: medium)
ALTER TABLE store_billing_quotas ADD CONSTRAINT fk_store_billing_quotas_store_id
    FOREIGN KEY (store_id) REFERENCES stores(id)
    ON DELETE CASCADE ON UPDATE NO ACTION;

-- [223/351] Add FK invoices_store_id_fkey: invoices(store_id) -> stores(id) (risk: medium)
ALTER TABLE invoices ADD CONSTRAINT invoices_store_id_fkey
    FOREIGN KEY (store_id) REFERENCES stores(id)
    ON DELETE CASCADE ON UPDATE NO ACTION;

-- [224/351] Add FK invoices_subscription_id_fkey: invoices(subscription_id) -> subscriptions(id) (risk: medium)
ALTER TABLE invoices ADD CONSTRAINT invoices_subscription_id_fkey
    FOREIGN KEY (subscription_id) REFERENCES subscriptions(id)
    ON DELETE SET NULL ON UPDATE NO ACTION;

-- [225/351] Add FK product_view_sessions_store_id_fkey: product_view_sessions(store_id) -> stores(id) (risk: medium)
ALTER TABLE product_view_sessions ADD CONSTRAINT product_view_sessions_store_id_fkey
    FOREIGN KEY (store_id) REFERENCES stores(id)
    ON DELETE CASCADE ON UPDATE NO ACTION;

-- [226/351] Add FK store_billing_summaries_invoice_id_fkey: store_billing_summaries(invoice_id) -> invoices(id) (risk: medium)
ALTER TABLE store_billing_summaries ADD CONSTRAINT store_billing_summaries_invoice_id_fkey
    FOREIGN KEY (invoice_id) REFERENCES invoices(id)
    ON DELETE NO ACTION ON UPDATE NO ACTION;

-- [227/351] Add FK store_billing_summaries_store_id_fkey: store_billing_summaries(store_id) -> stores(id) (risk: medium)
ALTER TABLE store_billing_summaries ADD CONSTRAINT store_billing_summaries_store_id_fkey
    FOREIGN KEY (store_id) REFERENCES stores(id)
    ON DELETE CASCADE ON UPDATE NO ACTION;

-- [228/351] Add FK subscriptions_plan_id_fkey: subscriptions(plan_id) -> plans(id) (risk: medium)
ALTER TABLE subscriptions ADD CONSTRAINT subscriptions_plan_id_fkey
    FOREIGN KEY (plan_id) REFERENCES plans(id)
    ON DELETE NO ACTION ON UPDATE NO ACTION;

-- [229/351] Add FK subscriptions_store_id_fkey: subscriptions(store_id) -> stores(id) (risk: medium)
ALTER TABLE subscriptions ADD CONSTRAINT subscriptions_store_id_fkey
    FOREIGN KEY (store_id) REFERENCES stores(id)
    ON DELETE CASCADE ON UPDATE NO ACTION;

-- [230/351] Fix FK billing_events_message_id_fkey (risk: high)
ALTER TABLE billing_events DROP CONSTRAINT IF EXISTS billing_events_message_id_fkey;
ALTER TABLE billing_events ADD CONSTRAINT billing_events_message_id_fkey
    FOREIGN KEY (message_id) REFERENCES messages(id)
    ON DELETE NO ACTION ON UPDATE NO ACTION;

-- [231/351] Fix FK billing_events_order_id_fkey (risk: high)
ALTER TABLE billing_events DROP CONSTRAINT IF EXISTS billing_events_order_id_fkey;
ALTER TABLE billing_events ADD CONSTRAINT billing_events_order_id_fkey
    FOREIGN KEY (order_id) REFERENCES orders(id)
    ON DELETE NO ACTION ON UPDATE NO ACTION;

-- [232/351] Create index idx_ai_decisions_customer_id on ai_decisions (risk: low)
CREATE INDEX idx_ai_decisions_customer_id ON public.ai_decisions USING btree (customer_id);

-- [233/351] Create index idx_ai_decisions_store_created_type_covering on ai_decisions (risk: low)
CREATE INDEX idx_ai_decisions_store_created_type_covering ON public.ai_decisions USING btree (store_id, created_at DESC, decision_type) INCLUDE (campaign_type, decision_reason);

-- [234/351] Create index idx_ai_generations_created_at on ai_generations (risk: low)
CREATE INDEX idx_ai_generations_created_at ON public.ai_generations USING btree (created_at);

-- [235/351] Create index idx_ai_generations_decision_id on ai_generations (risk: low)
CREATE INDEX idx_ai_generations_decision_id ON public.ai_generations USING btree (decision_id);

-- [236/351] Create index idx_billing_events_free_tier on billing_events (risk: low)
CREATE INDEX idx_billing_events_free_tier ON public.billing_events USING btree (store_id, billing_status, free_tier_used);

-- [237/351] Create index idx_billing_events_message_id_covering on billing_events (risk: low)
CREATE INDEX idx_billing_events_message_id_covering ON public.billing_events USING btree (message_id) INCLUDE (revenue_amount, created_at, store_id);

-- [238/351] Create index idx_billing_events_metrics_updated on billing_events (risk: low)
CREATE INDEX idx_billing_events_metrics_updated ON public.billing_events USING btree (metrics_updated) WHERE (metrics_updated = false);

-- [239/351] Create index idx_billing_events_ordered_at on billing_events (risk: low)
CREATE INDEX idx_billing_events_ordered_at ON public.billing_events USING btree (ordered_at);

-- [240/351] Create index idx_billing_events_plan_id on billing_events (risk: low)
CREATE INDEX idx_billing_events_plan_id ON public.billing_events USING btree (plan_id) WHERE (plan_id IS NOT NULL);

-- [241/351] Create index idx_billing_events_store_created_status on billing_events (risk: low)
CREATE INDEX idx_billing_events_store_created_status ON public.billing_events USING btree (store_id, created_at, billing_status);

-- [242/351] Create index idx_billing_events_store_date on billing_events (risk: low)
CREATE INDEX idx_billing_events_store_date ON public.billing_events USING btree (store_id, ordered_at);

-- [243/351] Create index uq_billing_events_order_id on billing_events (risk: low)
CREATE UNIQUE INDEX uq_billing_events_order_id ON public.billing_events USING btree (order_id);

-- [244/351] Create index uq_campaign_execution_pending on campaign_execution (risk: low)
CREATE UNIQUE INDEX uq_campaign_execution_pending ON public.campaign_execution USING btree (store_id, customer_id, campaign_type) WHERE ((status)::text = ANY ((ARRAY['pending'::character varying, 'processing'::character varying])::text[]));

-- [245/351] Create index idx_campaign_perf_daily_campaign on campaign_performance_daily (risk: low)
CREATE INDEX idx_campaign_perf_daily_campaign ON public.campaign_performance_daily USING btree (store_id, campaign_type, date);

-- [246/351] Create index idx_campaign_perf_daily_store_date on campaign_performance_daily (risk: low)
CREATE INDEX idx_campaign_perf_daily_store_date ON public.campaign_performance_daily USING btree (store_id, date);

-- [247/351] Create index idx_campaign_perf_daily_unique on campaign_performance_daily (risk: low)
CREATE UNIQUE INDEX idx_campaign_perf_daily_unique ON public.campaign_performance_daily USING btree (store_id, campaign_type, date);

-- [248/351] Create index idx_customers_re_engagement on customers (risk: low)
CREATE INDEX idx_customers_re_engagement ON public.customers USING btree (email_opt_in, last_activity_at, id) WHERE (email_opt_in = true);

-- [249/351] Create index idx_customers_redacted_at on customers (risk: low)
CREATE INDEX idx_customers_redacted_at ON public.customers USING btree (redacted_at) WHERE (redacted_at IS NOT NULL);

-- [250/351] Create index idx_customers_store_email on customers (risk: low)
CREATE INDEX idx_customers_store_email ON public.customers USING btree (store_id, email);

-- [251/351] Create index idx_customers_store_external on customers (risk: low)
CREATE INDEX idx_customers_store_external ON public.customers USING btree (store_id, external_customer_id);

-- [252/351] Create index idx_customers_store_id on customers (risk: low)
CREATE INDEX idx_customers_store_id ON public.customers USING btree (store_id);

-- [253/351] Create index ix_email_preferences_customer_id_store_id on email_preferences (risk: low)
CREATE INDEX ix_email_preferences_customer_id_store_id ON public.email_preferences USING btree (customer_id, store_id);

-- [254/351] Create index idx_events_store_created on events (risk: low)
CREATE INDEX idx_events_store_created ON public.events USING btree (store_id, created_at DESC);

-- [255/351] Create index idx_events_store_type on events (risk: low)
CREATE INDEX idx_events_store_type ON public.events USING btree (store_id, event_type);

-- [256/351] Create index idx_gdpr_audit_logs_action_type on gdpr_audit_logs (risk: low)
CREATE INDEX idx_gdpr_audit_logs_action_type ON public.gdpr_audit_logs USING btree (action_type, created_at DESC);

-- [257/351] Create index idx_gdpr_audit_logs_customer on gdpr_audit_logs (risk: low)
CREATE INDEX idx_gdpr_audit_logs_customer ON public.gdpr_audit_logs USING btree (customer_id, customer_email);

-- [258/351] Create index idx_gdpr_audit_logs_shop_domain on gdpr_audit_logs (risk: low)
CREATE INDEX idx_gdpr_audit_logs_shop_domain ON public.gdpr_audit_logs USING btree (shop_domain, created_at DESC);

-- [259/351] Create index idx_gdpr_audit_logs_status on gdpr_audit_logs (risk: low)
CREATE INDEX idx_gdpr_audit_logs_status ON public.gdpr_audit_logs USING btree (status) WHERE ((status)::text = 'failed'::text);

-- [260/351] Create index idx_gdpr_data_exports_expires on gdpr_data_exports (risk: low)
CREATE INDEX idx_gdpr_data_exports_expires ON public.gdpr_data_exports USING btree (expires_at) WHERE ((status)::text = 'pending'::text);

-- [261/351] Create index idx_gdpr_data_exports_pending on gdpr_data_exports (risk: low)
CREATE INDEX idx_gdpr_data_exports_pending ON public.gdpr_data_exports USING btree (status, created_at DESC) WHERE ((status)::text = 'pending'::text);

-- [262/351] Create index idx_gdpr_data_exports_shop on gdpr_data_exports (risk: low)
CREATE INDEX idx_gdpr_data_exports_shop ON public.gdpr_data_exports USING btree (shop_domain, created_at DESC);

-- [263/351] Create index idx_invoices_billing_period on invoices (risk: low)
CREATE INDEX idx_invoices_billing_period ON public.invoices USING btree (store_id, status, shopify_billing_period_end);

-- [264/351] Create index idx_messages_customer on messages (risk: low)
CREATE INDEX idx_messages_customer ON public.messages USING btree (customer_id);

-- [265/351] Create index idx_messages_decision_id on messages (risk: low)
CREATE INDEX idx_messages_decision_id ON public.messages USING btree (decision_id) INCLUDE (customer_id, status, store_id);

-- [266/351] Create index idx_messages_decision_id_status on messages (risk: low)
CREATE INDEX idx_messages_decision_id_status ON public.messages USING btree (decision_id, status, sent_at);

-- [267/351] Create index idx_messages_store_sent_at_covering on messages (risk: low)
CREATE INDEX idx_messages_store_sent_at_covering ON public.messages USING btree (store_id, sent_at) INCLUDE (id, status, decision_id, customer_id);

-- [268/351] Create index idx_orders_customer_ordered on orders (risk: low)
CREATE INDEX idx_orders_customer_ordered ON public.orders USING btree (customer_id, ordered_at DESC);

-- [269/351] Create index idx_orders_store on orders (risk: low)
CREATE INDEX idx_orders_store ON public.orders USING btree (store_id);

-- [270/351] Create index idx_orders_store_created on orders (risk: low)
CREATE INDEX idx_orders_store_created ON public.orders USING btree (store_id, created_at DESC);

-- [271/351] Create index idx_pending_gdpr_ops_failed on pending_gdpr_operations (risk: low)
CREATE INDEX idx_pending_gdpr_ops_failed ON public.pending_gdpr_operations USING btree (status, created_at DESC) WHERE ((status)::text = 'permanently_failed'::text);

-- [272/351] Create index idx_pending_gdpr_ops_retry on pending_gdpr_operations (risk: low)
CREATE INDEX idx_pending_gdpr_ops_retry ON public.pending_gdpr_operations USING btree (status, retry_after) WHERE ((status)::text = 'pending'::text);

-- [273/351] Create index idx_pending_gdpr_ops_shop on pending_gdpr_operations (risk: low)
CREATE INDEX idx_pending_gdpr_ops_shop ON public.pending_gdpr_operations USING btree (shop_domain, status);

-- [274/351] Create index idx_pending_webhooks_failed on pending_webhooks (risk: low)
CREATE INDEX idx_pending_webhooks_failed ON public.pending_webhooks USING btree (status, created_at DESC) WHERE ((status)::text = 'permanently_failed'::text);

-- [275/351] Create index idx_pending_webhooks_retry on pending_webhooks (risk: low)
CREATE INDEX idx_pending_webhooks_retry ON public.pending_webhooks USING btree (status, retry_after) WHERE ((status)::text = 'pending'::text);

-- [276/351] Create index idx_pending_webhooks_shop on pending_webhooks (risk: low)
CREATE INDEX idx_pending_webhooks_shop ON public.pending_webhooks USING btree (shop_domain, status);

-- [277/351] Create index idx_product_view_sessions_customer_store on product_view_sessions (risk: low)
CREATE INDEX idx_product_view_sessions_customer_store ON public.product_view_sessions USING btree (customer_id, store_id);

-- [278/351] Create index idx_product_view_sessions_last_activity on product_view_sessions (risk: low)
CREATE INDEX idx_product_view_sessions_last_activity ON public.product_view_sessions USING btree (last_activity_at);

-- [279/351] Create index idx_product_view_sessions_store_id on product_view_sessions (risk: low)
CREATE INDEX idx_product_view_sessions_store_id ON public.product_view_sessions USING btree (store_id);

-- [280/351] Create index idx_revenue_attr_message_at on revenue_attributions (risk: low)
CREATE INDEX idx_revenue_attr_message_at ON public.revenue_attributions USING btree (message_id, attributed_at);

-- [281/351] Create index idx_revenue_attributions_customer_id on revenue_attributions (risk: low)
CREATE INDEX idx_revenue_attributions_customer_id ON public.revenue_attributions USING btree (customer_id);

-- [282/351] Create index idx_revenue_attributions_store_attribution_date on revenue_attributions (risk: low)
CREATE INDEX idx_revenue_attributions_store_attribution_date ON public.revenue_attributions USING btree (store_id, attributed_at DESC) INCLUDE (attributed_amount, order_id, message_id);

-- [283/351] Create index idx_revenue_attributions_store_id on revenue_attributions (risk: low)
CREATE INDEX idx_revenue_attributions_store_id ON public.revenue_attributions USING btree (store_id);

-- [284/351] Create index idx_store_analytics_daily_date on store_analytics_daily (risk: low)
CREATE INDEX idx_store_analytics_daily_date ON public.store_analytics_daily USING btree (date);

-- [285/351] Create index idx_store_analytics_daily_store_date on store_analytics_daily (risk: low)
CREATE INDEX idx_store_analytics_daily_store_date ON public.store_analytics_daily USING btree (store_id, date);

-- [286/351] Create index idx_store_analytics_daily_unique on store_analytics_daily (risk: low)
CREATE UNIQUE INDEX idx_store_analytics_daily_unique ON public.store_analytics_daily USING btree (store_id, date);

-- [287/351] Create index idx_store_billing_quotas_reset_date on store_billing_quotas (risk: low)
CREATE INDEX idx_store_billing_quotas_reset_date ON public.store_billing_quotas USING btree (reset_date);

-- [288/351] Create index idx_store_billing_quotas_store_id on store_billing_quotas (risk: low)
CREATE INDEX idx_store_billing_quotas_store_id ON public.store_billing_quotas USING btree (store_id);

-- [289/351] Create index uq_store_billing_quotas_store_id on store_billing_quotas (risk: low)
CREATE UNIQUE INDEX uq_store_billing_quotas_store_id ON public.store_billing_quotas USING btree (store_id);

-- [290/351] Create index idx_billing_summaries_store_period on store_billing_summaries (risk: low)
CREATE INDEX idx_billing_summaries_store_period ON public.store_billing_summaries USING btree (store_id, billing_period_start, billing_period_end);

-- [291/351] Create index idx_store_billing_summaries_unique_open on store_billing_summaries (risk: low)
CREATE UNIQUE INDEX idx_store_billing_summaries_unique_open ON public.store_billing_summaries USING btree (store_id) WHERE ((status)::text = 'open'::text);

-- [292/351] Create index idx_store_revenue_analytics_campaign on store_revenue_analytics_daily (risk: low)
CREATE INDEX idx_store_revenue_analytics_campaign ON public.store_revenue_analytics_daily USING btree (store_id, date, campaign_type);

-- [293/351] Create index idx_store_revenue_analytics_date on store_revenue_analytics_daily (risk: low)
CREATE INDEX idx_store_revenue_analytics_date ON public.store_revenue_analytics_daily USING btree (date);

-- [294/351] Create index idx_store_revenue_analytics_store_date on store_revenue_analytics_daily (risk: low)
CREATE INDEX idx_store_revenue_analytics_store_date ON public.store_revenue_analytics_daily USING btree (store_id, date);

-- [295/351] Create index idx_store_revenue_analytics_unique on store_revenue_analytics_daily (risk: low)
CREATE UNIQUE INDEX idx_store_revenue_analytics_unique ON public.store_revenue_analytics_daily USING btree (id);

-- [296/351] Create index idx_stores_domain_covering on stores (risk: low)
CREATE INDEX idx_stores_domain_covering ON public.stores USING btree (domain) INCLUDE (id, tenant_id, status, first_sale_recovered, first_sale_amount, first_sale_customer_name, first_sale_recovery_time, first_sale_campaign, first_sale_recovered_at, first_sale_celebration_shown, installed_at, paused, onboarding_complete, onboarding_step);

-- [297/351] Create index idx_stores_myshopify_domain on stores (risk: low)
CREATE INDEX idx_stores_myshopify_domain ON public.stores USING btree (myshopify_domain);

-- [298/351] Create index idx_stores_uninstalled_at on stores (risk: low)
CREATE INDEX idx_stores_uninstalled_at ON public.stores USING btree (uninstalled_at) WHERE (uninstalled_at IS NOT NULL);

-- [299/351] Create index ix_stores_domain on stores (risk: low)
CREATE INDEX ix_stores_domain ON public.stores USING btree (domain);

-- [300/351] Create index idx_subscriptions_original_start on subscriptions (risk: low)
CREATE INDEX idx_subscriptions_original_start ON public.subscriptions USING btree (store_id, original_subscription_started_at);

-- [301/351] Create index idx_subscriptions_pending_cancellation on subscriptions (risk: low)
CREATE INDEX idx_subscriptions_pending_cancellation ON public.subscriptions USING btree (pending_cancellation) WHERE (pending_cancellation = true);

-- [302/351] Create index idx_subscriptions_pending_downgrade on subscriptions (risk: low)
CREATE INDEX idx_subscriptions_pending_downgrade ON public.subscriptions USING btree (pending_downgrade) WHERE (pending_downgrade = true);

-- [303/351] Create index idx_subscriptions_store_status_cancelled on subscriptions (risk: low)
CREATE INDEX idx_subscriptions_store_status_cancelled ON public.subscriptions USING btree (store_id, status, cancelled_at DESC);

-- [304/351] Create index ix_unsubscribe_logs_store_id on unsubscribe_logs (risk: low)
CREATE INDEX ix_unsubscribe_logs_store_id ON public.unsubscribe_logs USING btree (store_id);

-- [305/351] Create index idx_users_created_at on users (risk: low)
CREATE INDEX idx_users_created_at ON public.users USING btree (created_at);

-- [306/351] Create index idx_users_email on users (risk: low)
CREATE INDEX idx_users_email ON public.users USING btree (email);

-- [307/351] Create index idx_users_is_active on users (risk: low)
CREATE INDEX idx_users_is_active ON public.users USING btree (is_active);

-- [308/351] Create index idx_users_role on users (risk: low)
CREATE INDEX idx_users_role ON public.users USING btree (role);

-- [309/351] Create index users_email_key on users (risk: low)
CREATE UNIQUE INDEX users_email_key ON public.users USING btree (email);

-- [310/351] Recreate index idx_ai_decisions_store_created on ai_decisions (risk: medium)
DROP INDEX IF EXISTS idx_ai_decisions_store_created;
CREATE INDEX idx_ai_decisions_store_created ON public.ai_decisions USING btree (store_id, created_at DESC);

-- [311/351] Recreate index idx_ai_decisions_store_created_denorm on ai_decisions (risk: medium)
DROP INDEX IF EXISTS idx_ai_decisions_store_created_denorm;
CREATE INDEX idx_ai_decisions_store_created_denorm ON public.ai_decisions USING btree (store_id, created_at DESC) WHERE (customer_email IS NOT NULL);

-- [312/351] Recreate index idx_ai_decisions_store_created_type on ai_decisions (risk: medium)
DROP INDEX IF EXISTS idx_ai_decisions_store_created_type;
CREATE INDEX idx_ai_decisions_store_created_type ON public.ai_decisions USING btree (store_id, created_at DESC, decision_type);

-- [313/351] Recreate index idx_billing_summary_store_month on billing_dashboard_summary (risk: medium)
DROP INDEX IF EXISTS idx_billing_summary_store_month;
CREATE UNIQUE INDEX idx_billing_summary_store_month ON public.billing_dashboard_summary USING btree (store_id, month);

-- [314/351] Recreate index idx_billing_events_message_id on billing_events (risk: medium)
DROP INDEX IF EXISTS idx_billing_events_message_id;
CREATE INDEX idx_billing_events_message_id ON public.billing_events USING btree (message_id, created_at);

-- [315/351] Recreate index idx_billing_events_retry on billing_events (risk: medium)
DROP INDEX IF EXISTS idx_billing_events_retry;
CREATE INDEX idx_billing_events_retry ON public.billing_events USING btree (billing_status, retry_count, last_retry_at) WHERE ((billing_status)::text = 'failed'::text);

-- [316/351] Recreate index idx_billing_events_shopify_charge on billing_events (risk: medium)
DROP INDEX IF EXISTS idx_billing_events_shopify_charge;
CREATE INDEX idx_billing_events_shopify_charge ON public.billing_events USING btree (shopify_usage_charge_id) WHERE (shopify_usage_charge_id IS NOT NULL);

-- [317/351] Recreate index idx_billing_events_store_created on billing_events (risk: medium)
DROP INDEX IF EXISTS idx_billing_events_store_created;
CREATE INDEX idx_billing_events_store_created ON public.billing_events USING btree (store_id, created_at DESC);

-- [318/351] Recreate index idx_customers_last_activity on customers (risk: medium)
DROP INDEX IF EXISTS idx_customers_last_activity;
CREATE INDEX idx_customers_last_activity ON public.customers USING btree (last_activity_at) WHERE (last_activity_at IS NOT NULL);

-- [319/351] Recreate index idx_customers_last_order on customers (risk: medium)
DROP INDEX IF EXISTS idx_customers_last_order;
CREATE INDEX idx_customers_last_order ON public.customers USING btree (last_order_at) WHERE (last_order_at IS NOT NULL);

-- [320/351] Recreate index idx_events_type_occurred on events (risk: medium)
DROP INDEX IF EXISTS idx_events_type_occurred;
CREATE INDEX idx_events_type_occurred ON public.events USING btree (event_type, occurred_at DESC);

-- [321/351] Recreate index idx_invoices_store_created on invoices (risk: medium)
DROP INDEX IF EXISTS idx_invoices_store_created;
CREATE INDEX idx_invoices_store_created ON public.invoices USING btree (store_id, created_at DESC);

-- [322/351] Recreate index idx_invoices_store_status on invoices (risk: medium)
DROP INDEX IF EXISTS idx_invoices_store_status;
CREATE INDEX idx_invoices_store_status ON public.invoices USING btree (store_id, status, created_at DESC);

-- [323/351] Recreate index idx_messages_clicked_at on messages (risk: medium)
DROP INDEX IF EXISTS idx_messages_clicked_at;
CREATE INDEX idx_messages_clicked_at ON public.messages USING btree (clicked_at) WHERE (clicked_at IS NOT NULL);

-- [324/351] Recreate index idx_messages_customer_clicked on messages (risk: medium)
DROP INDEX IF EXISTS idx_messages_customer_clicked;
CREATE INDEX idx_messages_customer_clicked ON public.messages USING btree (customer_id, clicked_at DESC);

-- [325/351] Recreate index idx_messages_store_sent on messages (risk: medium)
DROP INDEX IF EXISTS idx_messages_store_sent;
CREATE INDEX idx_messages_store_sent ON public.messages USING btree (store_id, sent_at DESC);

-- [326/351] Create materialized view campaign_performance_daily (risk: medium)
CREATE MATERIALIZED VIEW campaign_performance_daily AS
 SELECT m.store_id,
    COALESCE(ad.campaign_type, 'default'::character varying) AS campaign_type,
    date(m.sent_at) AS date,
    count(*) AS emails_sent,
    count(DISTINCT ra.order_id) AS conversions,
    COALESCE(sum(ra.attributed_amount), 0::numeric) AS revenue_generated,
    count(DISTINCT
        CASE
            WHEN m.status::text = 'opened'::text THEN m.id
            ELSE NULL::uuid
        END) AS email_opens,
    count(DISTINCT
        CASE
            WHEN m.status::text = 'clicked'::text THEN m.id
            ELSE NULL::uuid
        END) AS email_clicks
   FROM messages m
     LEFT JOIN ai_decisions ad ON m.decision_id = ad.id
     LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
  WHERE m.sent_at >= (CURRENT_DATE - '90 days'::interval)
  GROUP BY m.store_id, (COALESCE(ad.campaign_type, 'default'::character varying)), (date(m.sent_at));;

-- [327/351] Create materialized view store_analytics_daily (risk: medium)
CREATE MATERIALIZED VIEW store_analytics_daily AS
 SELECT m.store_id,
    date(m.sent_at) AS date,
    count(*) AS messages_sent,
    count(DISTINCT
        CASE
            WHEN m.status::text = 'opened'::text THEN m.id
            ELSE NULL::uuid
        END) AS opens,
    count(DISTINCT
        CASE
            WHEN m.status::text = 'clicked'::text THEN m.id
            ELSE NULL::uuid
        END) AS clicks,
    COALESCE(sum(ra.attributed_amount), 0::numeric) AS revenue_attributed,
    count(DISTINCT ra.order_id) AS attributed_orders
   FROM messages m
     LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
  WHERE m.sent_at >= (CURRENT_DATE - '90 days'::interval)
  GROUP BY m.store_id, (date(m.sent_at));;

-- [328/351] Create materialized view store_revenue_analytics_daily (risk: medium)
CREATE MATERIALIZED VIEW store_revenue_analytics_daily AS
 WITH daily_metrics AS (
         SELECT m.store_id,
            date(m.sent_at) AS date,
            count(*) AS messages_sent,
            count(DISTINCT
                CASE
                    WHEN m.status::text = 'opened'::text THEN m.id
                    ELSE NULL::uuid
                END) AS opens,
            count(DISTINCT
                CASE
                    WHEN m.status::text = 'clicked'::text THEN m.id
                    ELSE NULL::uuid
                END) AS clicks,
            COALESCE(sum(ra.attributed_amount), 0::numeric) AS revenue_attributed,
            count(DISTINCT ra.order_id) AS attributed_orders
           FROM messages m
             LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
          WHERE m.sent_at >= (CURRENT_DATE - '90 days'::interval)
          GROUP BY m.store_id, (date(m.sent_at))
        ), campaign_metrics AS (
         SELECT m.store_id,
            date(ra.attributed_at) AS date,
            ad.campaign_type,
            sum(ra.attributed_amount) AS campaign_revenue,
            count(DISTINCT ra.order_id) AS campaign_orders
           FROM messages m
             JOIN revenue_attributions ra ON m.id = ra.message_id
             JOIN ai_decisions ad ON m.decision_id = ad.id
          WHERE ra.attributed_at >= (CURRENT_DATE - '90 days'::interval)
          GROUP BY m.store_id, (date(ra.attributed_at)), ad.campaign_type
        ), order_metrics AS (
         SELECT c.store_id,
            date(o.created_at) AS date,
            count(o.id) AS total_orders,
            sum(o.total_amount) AS total_revenue
           FROM orders o
             JOIN customers c ON o.customer_id = c.id
          WHERE o.created_at >= (CURRENT_DATE - '90 days'::interval)
          GROUP BY c.store_id, (date(o.created_at))
        )
 SELECT row_number() OVER (ORDER BY (COALESCE(dm.store_id, cm.store_id, om.store_id)), (COALESCE(dm.date, cm.date, om.date)), (COALESCE(cm.campaign_type, ''::character varying))) AS id,
    COALESCE(dm.store_id, cm.store_id, om.store_id) AS store_id,
    COALESCE(dm.date, cm.date, om.date) AS date,
    COALESCE(dm.messages_sent, 0::bigint) AS messages_sent,
    COALESCE(dm.opens, 0::bigint) AS opens,
    COALESCE(dm.clicks, 0::bigint) AS clicks,
    COALESCE(dm.revenue_attributed, 0::numeric) AS revenue_attributed,
    COALESCE(dm.attributed_orders, 0::bigint) AS attributed_orders,
    COALESCE(om.total_orders, 0::bigint) AS total_orders,
    COALESCE(om.total_revenue, 0::numeric) AS total_revenue,
    COALESCE(om.total_revenue, 0::numeric) - COALESCE(dm.revenue_attributed, 0::numeric) AS baseline_revenue,
    cm.campaign_type,
    COALESCE(cm.campaign_revenue, 0::numeric) AS campaign_revenue,
    COALESCE(cm.campaign_orders, 0::bigint) AS campaign_orders
   FROM daily_metrics dm
     FULL JOIN campaign_metrics cm ON dm.store_id = cm.store_id AND dm.date = cm.date
     FULL JOIN order_metrics om ON COALESCE(dm.store_id, cm.store_id) = om.store_id AND COALESCE(dm.date, cm.date) = om.date;;

-- [329/351] Recreate materialized view billing_dashboard_summary (risk: high)
DROP MATERIALIZED VIEW IF EXISTS billing_dashboard_summary;
CREATE MATERIALIZED VIEW billing_dashboard_summary AS
 SELECT store_id,
    date_trunc('month'::text, created_at) AS month,
    count(*) AS total_orders,
    sum(revenue_amount) AS total_revenue,
    sum(calculated_fee) AS total_fees,
    avg(fee_percentage) AS avg_fee_percentage,
    count(
        CASE
            WHEN billing_status::text = 'first_month_free'::text THEN 1
            ELSE NULL::integer
        END) AS free_tier_orders
   FROM billing_events
  GROUP BY store_id, (date_trunc('month'::text, created_at));;

-- [330/351] Create function create_summary_invoice_for_period(p_summary_id uuid) (risk: low)
CREATE OR REPLACE FUNCTION public.create_summary_invoice_for_period(p_summary_id uuid)
 RETURNS uuid
 LANGUAGE plpgsql
AS $function$
            DECLARE
                v_summary RECORD;
                v_subscription_id UUID;
                v_invoice_id UUID;
                v_invoice_number TEXT;
                v_store_short TEXT;
                v_today_seq INTEGER;
                v_fee_percentage NUMERIC;
                v_plan_id UUID;
            BEGIN
                SELECT * INTO v_summary FROM store_billing_summaries WHERE id = p_summary_id;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Summary not found';
                END IF;
                IF v_summary.invoice_id IS NOT NULL THEN
                    RETURN v_summary.invoice_id;
                END IF;
                IF v_summary.calculated_fee = 0 AND v_summary.total_recovered_revenue = 0 THEN
                    RETURN NULL;
                END IF;
                SELECT id, plan_id INTO v_subscription_id, v_plan_id
                FROM subscriptions
                WHERE store_id = v_summary.store_id AND status = 'active'
                ORDER BY created_at DESC LIMIT 1;
                SELECT revenue_share_percentage INTO v_fee_percentage
                FROM plans WHERE id = v_plan_id LIMIT 1;
                IF v_fee_percentage IS NULL THEN
                    v_fee_percentage := 2.50;
                END IF;
                v_store_short := UPPER(LEFT(v_summary.store_id::TEXT, 8));
                SELECT COALESCE(MAX(CAST(SUBSTRING(number FROM '[0-9]{4}$') AS INTEGER)), 0) + 1
                INTO v_today_seq
                FROM invoices WHERE store_id = v_summary.store_id AND DATE(created_at) = CURRENT_DATE;
                v_invoice_number := 'INV-SUM-' || v_store_short || '-' ||
                    TO_CHAR(CURRENT_DATE, 'YYYYMMDD') || '-' || LPAD(v_today_seq::TEXT, 4, '0');
                INSERT INTO invoices (
                    id, store_id, subscription_id, number, status, amount, currency,
                    description, recovered_amount, fee_percentage,
                    shopify_billing_period_end, invoice_type, created_at, updated_at
                ) VALUES (
                    gen_random_uuid(), v_summary.store_id, v_subscription_id,
                    v_invoice_number,
                    CASE WHEN v_summary.first_month_free_active THEN 'paid' ELSE 'pending' END,
                    v_summary.calculated_fee, 'USD',
                    'Summary invoice for billing period ' ||
                        TO_CHAR(v_summary.billing_period_start, 'YYYY-MM-DD') || ' to ' ||
                        TO_CHAR(v_summary.billing_period_end, 'YYYY-MM-DD'),
                    v_summary.total_recovered_revenue, v_fee_percentage,
                    v_summary.billing_period_end, 'summary', NOW(), NOW()
                ) RETURNING id INTO v_invoice_id;
                UPDATE store_billing_summaries
                SET invoice_id = v_invoice_id, updated_at = NOW()
                WHERE id = p_summary_id;
                RETURN v_invoice_id;
            END;
            $function$
;

-- [331/351] Create function recalculate_all_billing_summaries(p_store_id uuid) (risk: low)
CREATE OR REPLACE FUNCTION public.recalculate_all_billing_summaries(p_store_id uuid)
 RETURNS integer
 LANGUAGE plpgsql
AS $function$
DECLARE
    summary_record RECORD;
    count INTEGER := 0;
BEGIN
    FOR summary_record IN 
        SELECT id FROM store_billing_summaries 
        WHERE store_id = p_store_id
        ORDER BY billing_period_start
    LOOP
        PERFORM recalculate_billing_summary(summary_record.id);
        count := count + 1;
    END LOOP;
    
    RETURN count;
END;
$function$
;

-- [332/351] Create function recalculate_all_stores_billing_summaries() (risk: low)
CREATE OR REPLACE FUNCTION public.recalculate_all_stores_billing_summaries()
 RETURNS integer
 LANGUAGE plpgsql
AS $function$
DECLARE
    store_record RECORD;
    count INTEGER := 0;
BEGIN
    FOR store_record IN SELECT DISTINCT store_id FROM store_billing_summaries
    LOOP
        count := count + recalculate_all_billing_summaries(store_record.store_id);
    END LOOP;
    
    RETURN count;
END;
$function$
;

-- [333/351] Create function recalculate_billing_summary(p_summary_id uuid) (risk: low)
CREATE OR REPLACE FUNCTION public.recalculate_billing_summary(p_summary_id uuid)
 RETURNS void
 LANGUAGE plpgsql
AS $function$
            DECLARE
                v_store_id UUID;
                v_period_start TIMESTAMPTZ;
                v_period_end TIMESTAMPTZ;
                v_new_fee NUMERIC;
            BEGIN
                SELECT store_id, billing_period_start, billing_period_end
                INTO v_store_id, v_period_start, v_period_end
                FROM store_billing_summaries WHERE id = p_summary_id;

                IF v_store_id IS NULL THEN
                    RAISE EXCEPTION 'Summary not found';
                END IF;

                UPDATE store_billing_summaries SET
                    total_recovered_revenue = COALESCE((
                        SELECT SUM(revenue_amount) FROM billing_events
                        WHERE store_id = v_store_id
                        AND billing_status IN ('charged', 'billed', 'first_month_free')
                        AND ordered_at >= v_period_start
                        AND ordered_at < v_period_end
                    ), 0),
                    billable_revenue = COALESCE((
                        SELECT SUM(billable_revenue) FROM billing_events
                        WHERE store_id = v_store_id
                        AND billing_status IN ('charged', 'billed', 'first_month_free')
                        AND ordered_at >= v_period_start
                        AND ordered_at < v_period_end
                    ), 0),
                    calculated_fee = COALESCE((
                        SELECT SUM(calculated_fee) FROM billing_events
                        WHERE store_id = v_store_id
                        AND billing_status IN ('charged', 'billed', 'first_month_free')
                        AND ordered_at >= v_period_start
                        AND ordered_at < v_period_end
                    ), 0),
                    updated_at = NOW()
                WHERE id = p_summary_id
                RETURNING calculated_fee INTO v_new_fee;

                UPDATE invoices SET
                    amount = v_new_fee,
                    recovered_amount = (
                        SELECT total_recovered_revenue
                        FROM store_billing_summaries WHERE id = p_summary_id
                    ),
                    updated_at = NOW()
                WHERE id = (
                    SELECT invoice_id FROM store_billing_summaries WHERE id = p_summary_id
                )
                AND invoice_type = 'summary';
            END;
            $function$
;

-- [334/351] Create function refresh_analytics_materialized_views() (risk: low)
CREATE OR REPLACE FUNCTION public.refresh_analytics_materialized_views()
 RETURNS void
 LANGUAGE plpgsql
AS $function$
BEGIN
    -- Refresh concurrently to avoid locking
    REFRESH MATERIALIZED VIEW CONCURRENTLY store_analytics_daily;
    REFRESH MATERIALIZED VIEW CONCURRENTLY campaign_performance_daily;
END;
$function$
;

-- [335/351] Create function refresh_billing_summary() (risk: low)
CREATE OR REPLACE FUNCTION public.refresh_billing_summary()
 RETURNS void
 LANGUAGE plpgsql
AS $function$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY billing_dashboard_summary;
END;
$function$
;

-- [336/351] Create function refresh_revenue_analytics_materialized_view() (risk: low)
CREATE OR REPLACE FUNCTION public.refresh_revenue_analytics_materialized_view()
 RETURNS void
 LANGUAGE plpgsql
AS $function$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY store_revenue_analytics_daily;
END;
$function$
;

-- [337/351] Create function update_stores_updated_at() (risk: low)
CREATE OR REPLACE FUNCTION public.update_stores_updated_at()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
            BEGIN
                NEW.updated_at = NOW();
                RETURN NEW;
            END;
            $function$
;

-- [338/351] Create function update_updated_at_column() (risk: low)
CREATE OR REPLACE FUNCTION public.update_updated_at_column()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $function$
;

-- [339/351] Create function uuid_generate_v1() (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_generate_v1()
 RETURNS uuid
 LANGUAGE c
 PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_generate_v1$function$
;

-- [340/351] Create function uuid_generate_v1mc() (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_generate_v1mc()
 RETURNS uuid
 LANGUAGE c
 PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_generate_v1mc$function$
;

-- [341/351] Create function uuid_generate_v3(namespace uuid, name text) (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_generate_v3(namespace uuid, name text)
 RETURNS uuid
 LANGUAGE c
 IMMUTABLE PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_generate_v3$function$
;

-- [342/351] Create function uuid_generate_v4() (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_generate_v4()
 RETURNS uuid
 LANGUAGE c
 PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_generate_v4$function$
;

-- [343/351] Create function uuid_generate_v5(namespace uuid, name text) (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_generate_v5(namespace uuid, name text)
 RETURNS uuid
 LANGUAGE c
 IMMUTABLE PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_generate_v5$function$
;

-- [344/351] Create function uuid_nil() (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_nil()
 RETURNS uuid
 LANGUAGE c
 IMMUTABLE PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_nil$function$
;

-- [345/351] Create function uuid_ns_dns() (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_ns_dns()
 RETURNS uuid
 LANGUAGE c
 IMMUTABLE PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_ns_dns$function$
;

-- [346/351] Create function uuid_ns_oid() (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_ns_oid()
 RETURNS uuid
 LANGUAGE c
 IMMUTABLE PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_ns_oid$function$
;

-- [347/351] Create function uuid_ns_url() (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_ns_url()
 RETURNS uuid
 LANGUAGE c
 IMMUTABLE PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_ns_url$function$
;

-- [348/351] Create function uuid_ns_x500() (risk: low)
CREATE OR REPLACE FUNCTION public.uuid_ns_x500()
 RETURNS uuid
 LANGUAGE c
 IMMUTABLE PARALLEL SAFE STRICT
AS '$libdir/uuid-ossp', $function$uuid_ns_x500$function$
;

-- [349/351] Update function update_store_billing_summaries_updated_at() (risk: low)
CREATE OR REPLACE FUNCTION public.update_store_billing_summaries_updated_at()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
    BEGIN
        NEW.updated_at = NOW();
        RETURN NEW;
    END;
    $function$
;

-- [350/351] Create trigger trigger_stores_updated_at on stores (risk: low)
CREATE TRIGGER trigger_stores_updated_at BEFORE UPDATE ON public.stores FOR EACH ROW EXECUTE FUNCTION update_stores_updated_at();

-- [351/351] Create trigger update_users_updated_at on users (risk: low)
CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON public.users FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

