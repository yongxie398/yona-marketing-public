CREATE OR REPLACE FUNCTION public.recalculate_billing_summary(p_summary_id uuid)
RETURNS void
LANGUAGE plpgsql
AS $function$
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
    WHERE id = p_summary_id;
END;
$function$;
