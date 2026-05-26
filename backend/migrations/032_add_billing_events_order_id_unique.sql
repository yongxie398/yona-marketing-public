-- Migration: Add unique constraint on billing_events.order_id to prevent duplicate billing
-- This prevents race conditions when concurrent purchase events create duplicate billing records

-- First, clean up any potential duplicates (should be none, but defensive)
DELETE FROM billing_events a USING billing_events b
WHERE a.id < b.id AND a.order_id = b.order_id AND a.order_id IS NOT NULL;

-- Add unique constraint
ALTER TABLE billing_events ADD CONSTRAINT uq_billing_events_order_id UNIQUE (order_id);
