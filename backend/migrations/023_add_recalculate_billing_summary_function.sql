-- Migration: 023_add_recalculate_billing_summary_function.sql
-- Date: 2026-04-28
-- Description: Add SQL function to recalculate billing summary statistics from billing_events
--              filtered by the summary's billing period. Also add a backfill function.
-- Fixes: GAP-2, GAP-8 — Summary statistics not scoped to billing period

-- Step 1: Create recalculate function for a single summary
CREATE OR REPLACE FUNCTION recalculate_billing_summary(p_summary_id UUID)
RETURNS void AS $$
DECLARE
    v_store_id UUID;
    v_period_start TIMESTAMPTZ;
    v_period_end TIMESTAMPTZ;
BEGIN
    SELECT store_id, billing_period_start, billing_period_end
    INTO v_store_id, v_period_start, v_period_end
    FROM store_billing_summaries WHERE id = p_summary_id;

    IF v_store_id IS NULL THEN
        RAISE EXCEPTION 'Summary % not found', p_summary_id;
    END IF;

    UPDATE store_billing_summaries SET
        total_recovered_revenue = COALESCE((
            SELECT SUM(revenue_amount) FROM billing_events
            WHERE store_id = v_store_id
            AND billing_status IN ('charged', 'billed', 'first_month_free')
            AND created_at >= v_period_start
            AND created_at < v_period_end
        ), 0),
        billable_revenue = COALESCE((
            SELECT SUM(billable_revenue) FROM billing_events
            WHERE store_id = v_store_id
            AND billing_status IN ('charged', 'billed', 'first_month_free')
            AND created_at >= v_period_start
            AND created_at < v_period_end
        ), 0),
        calculated_fee = COALESCE((
            SELECT SUM(calculated_fee) FROM billing_events
            WHERE store_id = v_store_id
            AND billing_status IN ('charged', 'billed', 'first_month_free')
            AND created_at >= v_period_start
            AND created_at < v_period_end
        ), 0),
        updated_at = NOW()
    WHERE id = p_summary_id;
END;
$$ LANGUAGE plpgsql;

-- Step 2: Create function to recalculate all summaries for a store
CREATE OR REPLACE FUNCTION recalculate_all_billing_summaries(p_store_id UUID)
RETURNS INTEGER AS $$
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
$$ LANGUAGE plpgsql;

-- Step 3: Create function to recalculate ALL summaries across all stores
CREATE OR REPLACE FUNCTION recalculate_all_stores_billing_summaries()
RETURNS INTEGER AS $$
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
$$ LANGUAGE plpgsql;

-- Verification
-- SELECT recalculate_all_billing_summaries('c0bd2655-f86e-4441-bf59-a7080e72f3e5');
