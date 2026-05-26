WITH ordered_summaries AS (
    SELECT id, store_id, billing_period_start, billing_period_end, status,
           LEAD(billing_period_start) OVER (PARTITION BY store_id ORDER BY billing_period_start) AS next_period_start
    FROM store_billing_summaries
)
UPDATE store_billing_summaries sbs
SET billing_period_end = os.next_period_start,
    updated_at = NOW()
FROM ordered_summaries os
WHERE sbs.id = os.id
AND os.next_period_start IS NOT NULL
AND sbs.billing_period_end > os.next_period_start;

SELECT recalculate_all_stores_billing_summaries();
