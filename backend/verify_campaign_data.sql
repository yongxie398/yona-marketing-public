-- ============================================================
-- Post-Purchase Campaign Database Verification Script
-- Decision ID: b7e469af-7b94-4563-851f-e5d816c47cc2
-- Message ID: a9aa842e-6cf6-4779-9118-5c05985bd024
-- Customer ID: 0c0aaf31-57ac-4e71-bca8-05820a31ec1c
-- ============================================================

-- 1. Check ai_decisions record
-- Expected: decision_type='send', campaign_type='post_purchase'
SELECT 
    'ai_decisions' as table_name,
    id,
    context_id,
    store_id,
    decision_type,
    campaign_type,
    channel,
    scheduled_at,
    decision_reason,
    created_at
FROM ai_decisions 
WHERE id = 'b7e469af-7b94-4563-851f-e5d816c47cc2';

-- 2. Check campaign_execution record
-- Expected: status='completed', message_id='a9aa842e-6cf6-4779-9118-5c05985bd024'
SELECT 
    'campaign_execution' as table_name,
    id,
    decision_id,
    store_id,
    customer_id,
    campaign_type,
    status,
    scheduled_at,
    executed_at,
    completed_at,
    error_message,
    message_id,
    context_id,
    created_at,
    updated_at
FROM campaign_execution 
WHERE decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2';

-- 3. Check ai_contexts record
-- Expected: context_payload with customer, store, order data
SELECT 
    'ai_contexts' as table_name,
    id,
    store_id,
    customer_id,
    trigger_event_id,
    context_payload,
    context_data,
    created_at
FROM ai_contexts 
WHERE id = (
    SELECT context_id FROM ai_decisions WHERE id = 'b7e469af-7b94-4563-851f-e5d816c47cc2'
);

-- 4. Check messages record
-- Expected: status='sent', decision_id matches, campaign_type='post_purchase'
SELECT 
    'messages' as table_name,
    id,
    store_id,
    customer_id,
    decision_id,
    channel,
    status,
    sent_at,
    delivered_at,
    opened_at,
    clicked_at,
    content_template_id,
    campaign_type,
    created_at
FROM messages 
WHERE id = 'a9aa842e-6cf6-4779-9118-5c05985bd024';

-- 5. Check customer record
-- Expected: valid email, matching store_id
SELECT 
    'customers' as table_name,
    id,
    store_id,
    email,
    first_name,
    last_name,
    phone,
    created_at,
    updated_at
FROM customers 
WHERE id = '0c0aaf31-57ac-4e71-bca8-05820a31ec1c';

-- 6. Check store record
-- Expected: valid tenant_id, platform_store_id, domain
SELECT 
    'stores' as table_name,
    id,
    tenant_id,
    platform,
    platform_store_id,
    domain,
    name,
    brand_tone,
    status,
    created_at
FROM stores 
WHERE id = (
    SELECT store_id FROM campaign_execution 
    WHERE decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2'
);

-- 7. Comprehensive join view
-- Shows all related records in one view
SELECT 
    'COMPREHENSIVE_VIEW' as view_type,
    ce.id as execution_id,
    ce.decision_id,
    ce.customer_id,
    ce.campaign_type,
    ce.status as execution_status,
    ce.scheduled_at,
    ce.executed_at,
    ce.completed_at,
    ce.message_id,
    ce.context_id,
    ce.store_id as execution_store_id,
    ad.decision_type,
    ad.decision_reason,
    ad.store_id as decision_store_id,
    ad.channel,
    m.status as message_status,
    m.sent_at,
    m.delivered_at,
    m.opened_at,
    m.clicked_at,
    m.campaign_type as message_campaign_type,
    c.email as customer_email,
    c.first_name as customer_first_name,
    s.domain as store_domain,
    s.tenant_id as store_tenant_id,
    s.platform_store_id
FROM campaign_execution ce
LEFT JOIN ai_decisions ad ON ce.decision_id = ad.id
LEFT JOIN messages m ON ce.message_id = m.id
LEFT JOIN customers c ON ce.customer_id = c.id
LEFT JOIN stores s ON ce.store_id = s.id
WHERE ce.decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2';

-- 8. Check for data consistency issues
-- Verify timestamp ordering
SELECT 
    'TIMESTAMP_CONSISTENCY_CHECK' as check_type,
    ce.decision_id,
    ce.scheduled_at,
    ce.executed_at,
    ce.completed_at,
    m.sent_at,
    CASE 
        WHEN ce.scheduled_at > ce.executed_at THEN 'ERROR: scheduled_at > executed_at'
        WHEN ce.executed_at > ce.completed_at THEN 'ERROR: executed_at > completed_at'
        WHEN ce.completed_at != m.sent_at THEN 'WARNING: completed_at != sent_at'
        ELSE 'OK'
    END as consistency_status
FROM campaign_execution ce
LEFT JOIN messages m ON ce.message_id = m.id
WHERE ce.decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2';

-- 9. Check for NULL values that should be populated
SELECT 
    'NULL_VALUE_CHECK' as check_type,
    'campaign_execution' as table_name,
    COUNT(*) as total_records,
    COUNT(*) FILTER (WHERE store_id IS NULL) as null_store_id,
    COUNT(*) FILTER (WHERE customer_id IS NULL) as null_customer_id,
    COUNT(*) FILTER (WHERE message_id IS NULL) as null_message_id,
    COUNT(*) FILTER (WHERE context_id IS NULL) as null_context_id,
    COUNT(*) FILTER (WHERE executed_at IS NULL) as null_executed_at,
    COUNT(*) FILTER (WHERE completed_at IS NULL) as null_completed_at,
    COUNT(*) FILTER (WHERE error_message IS NOT NULL) as has_error_message
FROM campaign_execution 
WHERE decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2';

-- 10. Check messages table NULL values
SELECT 
    'NULL_VALUE_CHECK' as check_type,
    'messages' as table_name,
    COUNT(*) as total_records,
    COUNT(*) FILTER (WHERE store_id IS NULL) as null_store_id,
    COUNT(*) FILTER (WHERE customer_id IS NULL) as null_customer_id,
    COUNT(*) FILTER (WHERE decision_id IS NULL) as null_decision_id,
    COUNT(*) FILTER (WHERE channel IS NULL) as null_channel,
    COUNT(*) FILTER (WHERE status IS NULL) as null_status,
    COUNT(*) FILTER (WHERE sent_at IS NULL) as null_sent_at,
    COUNT(*) FILTER (WHERE campaign_type IS NULL) as null_campaign_type
FROM messages 
WHERE id = 'a9aa842e-6cf6-4779-9118-5c05985bd024';

-- 11. Check ai_contexts payload structure
-- Extract key fields from JSON payload
SELECT 
    'CONTEXT_PAYLOAD_ANALYSIS' as check_type,
    id,
    context_payload->'customer'->>'id' as customer_id_from_payload,
    context_payload->'customer'->>'email' as customer_email_from_payload,
    context_payload->'store'->>'id' as store_id_from_payload,
    context_payload->'store'->>'domain' as store_domain_from_payload,
    context_payload->'store'->>'tenant_id' as tenant_id_from_payload,
    context_payload->'store'->>'platform_store_id' as platform_store_id_from_payload,
    context_payload->'trigger_event'->>'event_type' as trigger_event_type,
    context_payload->'decision'->>'decision_type' as decision_type_from_context
FROM ai_contexts 
WHERE id = (
    SELECT context_id FROM ai_decisions WHERE id = 'b7e469af-7b94-4563-851f-e5d816c47cc2'
);

-- 12. Verify foreign key relationships
SELECT 
    'FK_RELATIONSHIP_CHECK' as check_type,
    ce.decision_id,
    ce.store_id,
    ce.customer_id,
    ce.message_id,
    ce.context_id,
    CASE WHEN s.id IS NOT NULL THEN 'OK' ELSE 'MISSING' END as store_exists,
    CASE WHEN c.id IS NOT NULL THEN 'OK' ELSE 'MISSING' END as customer_exists,
    CASE WHEN m.id IS NOT NULL THEN 'OK' ELSE 'MISSING' END as message_exists,
    CASE WHEN ac.id IS NOT NULL THEN 'OK' ELSE 'MISSING' END as context_exists,
    CASE WHEN ad.id IS NOT NULL THEN 'OK' ELSE 'MISSING' END as decision_exists
FROM campaign_execution ce
LEFT JOIN stores s ON ce.store_id = s.id
LEFT JOIN customers c ON ce.customer_id = c.id
LEFT JOIN messages m ON ce.message_id = m.id
LEFT JOIN ai_contexts ac ON ce.context_id = ac.id
LEFT JOIN ai_decisions ad ON ce.decision_id = ad.id
WHERE ce.decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2';

-- ============================================================
-- BILLING TABLES VERIFICATION
-- ============================================================

-- 13. Check billing_events (if order was placed after message)
-- Note: This will only exist if customer placed an order after clicking the message
SELECT 
    'billing_events' as table_name,
    be.id,
    be.store_id,
    be.order_id,
    be.message_id,
    be.revenue_amount,
    be.fee_percentage,
    be.calculated_fee,
    be.plan_type,
    be.billing_status,
    be.invoice_id,
    be.shopify_usage_charge_id,
    be.created_at
FROM billing_events be
WHERE be.message_id = 'a9aa842e-6cf6-4779-9118-5c05985bd024';

-- 14. Check revenue_attributions
SELECT 
    'revenue_attributions' as table_name,
    ra.id,
    ra.order_id,
    ra.message_id,
    ra.customer_id,
    ra.store_id,
    ra.attributed_amount,
    ra.attribution_model,
    ra.is_billable,
    ra.attributed_at
FROM revenue_attributions ra
WHERE ra.message_id = 'a9aa842e-6cf6-4779-9118-5c05985bd024';

-- 15. Check invoices related to this message
SELECT 
    'invoices' as table_name,
    i.id,
    i.store_id,
    i.subscription_id,
    i.number,
    i.status,
    i.amount,
    i.order_reference,
    i.recovered_amount,
    i.fee_percentage,
    i.shopify_usage_charge_id,
    i.created_at
FROM invoices i
JOIN billing_events be ON i.id = be.invoice_id
WHERE be.message_id = 'a9aa842e-6cf6-4779-9118-5c05985bd024';

-- 16. Check store_billing_quotas for the store
SELECT 
    'store_billing_quotas' as table_name,
    sbq.id,
    sbq.store_id,
    sbq.monthly_budget,
    sbq.current_monthly_spent,
    sbq.current_monthly_recovered,
    sbq.reset_date,
    sbq.created_at,
    sbq.updated_at
FROM store_billing_quotas sbq
WHERE sbq.store_id = (
    SELECT store_id FROM campaign_execution 
    WHERE decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2'
);

-- 17. Check store_billing_summaries for the store (current period)
SELECT 
    'store_billing_summaries' as table_name,
    sbs.id,
    sbs.store_id,
    sbs.billing_period_start,
    sbs.billing_period_end,
    sbs.total_recovered_revenue,
    sbs.free_tier_remaining,
    sbs.billable_revenue,
    sbs.calculated_fee,
    sbs.ai_messages_sent,
    sbs.ai_cost_incurred,
    sbs.emails_sent,
    sbs.status
FROM store_billing_summaries sbs
WHERE sbs.store_id = (
    SELECT store_id FROM campaign_execution 
    WHERE decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2'
)
AND sbs.billing_period_start <= CURRENT_DATE
AND sbs.billing_period_end >= CURRENT_DATE;

-- 18. Check subscriptions for the store
SELECT 
    'subscriptions' as table_name,
    sub.id,
    sub.store_id,
    sub.plan_id,
    sub.shopify_subscription_id,
    sub.shopify_line_item_id,
    sub.status,
    sub.billing_cycle,
    sub.current_period_start,
    sub.current_period_end,
    sub.cancelled_at,
    sub.pause_start,
    sub.pause_end,
    sub.created_at
FROM subscriptions sub
WHERE sub.store_id = (
    SELECT store_id FROM campaign_execution 
    WHERE decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2'
);

-- 19. Check plans (via subscription)
SELECT 
    'plans' as table_name,
    p.id,
    p.name,
    p.slug,
    p.price_monthly,
    p.revenue_share_percentage,
    p.first_month_free,
    p.is_active,
    p.ai_budget_monthly,
    p.ai_messages_limit,
    p.free_tier_amount
FROM plans p
JOIN subscriptions sub ON p.id = sub.plan_id
WHERE sub.store_id = (
    SELECT store_id FROM campaign_execution 
    WHERE decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2'
);

-- 20. Billing consistency check
-- Verify calculated_fee matches revenue * fee_percentage
SELECT 
    'BILLING_CONSISTENCY_CHECK' as check_type,
    be.id as billing_event_id,
    be.revenue_amount,
    be.fee_percentage,
    be.calculated_fee,
    ROUND(be.revenue_amount * (be.fee_percentage / 100), 2) as expected_fee,
    CASE 
        WHEN ABS(be.calculated_fee - ROUND(be.revenue_amount * (be.fee_percentage / 100), 2)) < 0.01 
        THEN 'OK' 
        ELSE 'MISMATCH' 
    END as fee_calculation_status,
    i.status as invoice_status,
    be.billing_status,
    CASE 
        WHEN be.billing_status = 'billed' AND i.status = 'paid' THEN 'OK'
        WHEN be.billing_status = 'first_month_free' AND i.status = 'paid' THEN 'OK'
        WHEN be.billing_status = 'pending' AND i.status = 'pending' THEN 'OK'
        WHEN be.billing_status = 'failed' AND i.status = 'failed' THEN 'OK'
        ELSE 'STATUS_MISMATCH'
    END as status_consistency
FROM billing_events be
LEFT JOIN invoices i ON be.invoice_id = i.id
WHERE be.message_id = 'a9aa842e-6cf6-4779-9118-5c05985bd024';
