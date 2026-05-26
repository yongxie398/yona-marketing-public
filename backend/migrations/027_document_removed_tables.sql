-- Migration: 027_document_removed_tables.sql
-- Date: 2026-04-28
-- Description: Document that payments and usage_records tables were intentionally removed.
--              Payment tracking is done through invoices + billing_events.
--              Usage tracking is done through billing_events.
-- Fixes: GAP-4 — payments and usage_records tables defined in migration 001 don't exist in DB

-- NOTE: The payments and usage_records tables were originally defined in migration 001
-- but were removed in migration 004 (drop_unused_tables.sql).
-- The current billing architecture uses:
--   - invoices: For tracking payment records and Shopify billing
--   - billing_events: For tracking revenue attribution and usage metrics
--   - store_billing_summaries: For period-based billing aggregation
--
-- If granular payment tracking or usage records are needed in the future,
-- these tables can be recreated with updated schemas.

-- Add a comment to the database to document this decision
COMMENT ON TABLE invoices IS 'Tracks payment records and Shopify billing. Replaces the removed payments table.';
COMMENT ON TABLE billing_events IS 'Tracks revenue attribution and usage metrics. Replaces the removed usage_records table.';
