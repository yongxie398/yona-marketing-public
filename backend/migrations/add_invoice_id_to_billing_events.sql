-- Migration: Add invoice_id to billing_events table
-- Date: 2026-04-07
-- Description: Links billing events to invoices for merchant refund support

-- Add invoice_id column to billing_events table
ALTER TABLE billing_events
ADD COLUMN IF NOT EXISTS invoice_id UUID REFERENCES invoices(id);

-- Create index for faster lookups
CREATE INDEX IF NOT EXISTS idx_billing_events_invoice_id ON billing_events(invoice_id);

-- Migration complete
