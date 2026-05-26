-- Migration: 038_add_summary_invoices.sql
-- Date: 2026-05-04
-- Description: Add invoice_type to invoices, add FK for summary invoice_id,
--   and create summary invoices for existing closed billing periods.
--
-- This addresses ISSUE 7: invoices should reflect summed-up amounts per billing period,
-- not individual billing event amounts.

-- Step 1: Add invoice_type column to invoices
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS invoice_type VARCHAR(20) DEFAULT 'event';

-- Update existing invoices to 'event' type
UPDATE invoices SET invoice_type = 'event' WHERE invoice_type IS NULL;

-- Step 2: Add FK constraint for store_billing_summaries.invoice_id
-- First check if the FK already exists
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE constraint_name = 'store_billing_summaries_invoice_id_fkey'
        AND table_name = 'store_billing_summaries'
    ) THEN
        ALTER TABLE store_billing_summaries
        ADD CONSTRAINT store_billing_summaries_invoice_id_fkey
        FOREIGN KEY (invoice_id) REFERENCES invoices(id);
    END IF;
END $$;

-- Step 3: Create a function to generate summary invoices for closed billing periods
CREATE OR REPLACE FUNCTION create_summary_invoice_for_period(
    p_summary_id UUID
) RETURNS UUID AS $$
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
        RAISE EXCEPTION 'Summary % not found', p_summary_id;
    END IF;

    IF v_summary.invoice_id IS NOT NULL THEN
        RETURN v_summary.invoice_id;
    END IF;

    IF v_summary.calculated_fee = 0 AND v_summary.total_recovered_revenue = 0 THEN
        RETURN NULL;
    END IF;

    SELECT id, plan_id INTO v_subscription_id, v_plan_id
    FROM subscriptions
    WHERE store_id = v_summary.store_id
    AND status = 'active'
    ORDER BY created_at DESC LIMIT 1;

    SELECT revenue_share_percentage INTO v_fee_percentage
    FROM plans WHERE id = v_plan_id LIMIT 1;

    IF v_fee_percentage IS NULL THEN
        v_fee_percentage := 8.00;
    END IF;

    v_store_short := UPPER(LEFT(v_summary.store_id::TEXT, 8));

    SELECT COALESCE(MAX(CAST(SUBSTRING(number FROM '[0-9]{4}$') AS INTEGER)), 0) + 1
    INTO v_today_seq
    FROM invoices
    WHERE store_id = v_summary.store_id
    AND DATE(created_at) = CURRENT_DATE;

    v_invoice_number := 'INV-SUM-' || v_store_short || '-' ||
        TO_CHAR(CURRENT_DATE, 'YYYYMMDD') || '-' || LPAD(v_today_seq::TEXT, 4, '0');

    INSERT INTO invoices (
        id, store_id, subscription_id, number, status, amount, currency,
        description, recovered_amount, fee_percentage,
        shopify_billing_period_end, invoice_type,
        created_at, updated_at
    ) VALUES (
        gen_random_uuid(),
        v_summary.store_id,
        v_subscription_id,
        v_invoice_number,
        CASE WHEN v_summary.first_month_free_active THEN 'paid' ELSE 'pending' END,
        v_summary.calculated_fee,
        'USD',
        'Summary invoice for billing period ' ||
            TO_CHAR(v_summary.billing_period_start, 'YYYY-MM-DD') || ' to ' ||
            TO_CHAR(v_summary.billing_period_end, 'YYYY-MM-DD'),
        v_summary.total_recovered_revenue,
        v_fee_percentage,
        v_summary.billing_period_end,
        'summary',
        NOW(), NOW()
    ) RETURNING id INTO v_invoice_id;

    UPDATE store_billing_summaries
    SET invoice_id = v_invoice_id, updated_at = NOW()
    WHERE id = p_summary_id;

    RETURN v_invoice_id;
END;
$$ LANGUAGE plpgsql;

-- Step 4: Create summary invoices for all closed billing periods with revenue but no invoice
DO $$
DECLARE
    summary_record RECORD;
    new_invoice_id UUID;
BEGIN
    FOR summary_record IN
        SELECT id FROM store_billing_summaries
        WHERE status = 'closed'
        AND invoice_id IS NULL
        AND (total_recovered_revenue > 0 OR calculated_fee > 0)
        ORDER BY billing_period_start
    LOOP
        BEGIN
            new_invoice_id := create_summary_invoice_for_period(summary_record.id);
            RAISE NOTICE 'Created summary invoice % for summary %', new_invoice_id, summary_record.id;
        EXCEPTION WHEN OTHERS THEN
            RAISE NOTICE 'Failed to create summary invoice for summary %: %', summary_record.id, SQLERRM;
        END;
    END LOOP;
END $$;
