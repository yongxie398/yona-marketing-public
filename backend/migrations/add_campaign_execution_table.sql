-- Migration: Add campaign_execution table
-- This table tracks all scheduled campaign executions
-- When a campaign is scheduled, a record is created here
-- The scheduler retrieves from this table and updates the results

-- Create table
CREATE TABLE IF NOT EXISTS campaign_execution (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    decision_id UUID NOT NULL REFERENCES ai_decisions(id) ON DELETE CASCADE,
    store_id UUID REFERENCES stores(id) ON DELETE SET NULL,
    customer_id UUID REFERENCES customers(id) ON DELETE SET NULL,
    campaign_type VARCHAR(50) NOT NULL,
    
    -- Execution status: pending, processing, completed, failed
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    
    -- Scheduling
    scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL,
    executed_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    
    -- Result tracking
    error_message TEXT,
    message_id UUID REFERENCES messages(id) ON DELETE SET NULL,
    
    -- Context reference
    context_id UUID REFERENCES ai_contexts(id) ON DELETE SET NULL,
    
    -- Metadata
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for scheduler queries
CREATE INDEX IF NOT EXISTS idx_campaign_execution_status ON campaign_execution(status);
CREATE INDEX IF NOT EXISTS idx_campaign_execution_scheduled ON campaign_execution(scheduled_at) 
    WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_campaign_execution_store ON campaign_execution(store_id);
CREATE INDEX IF NOT EXISTS idx_campaign_execution_decision ON campaign_execution(decision_id);

-- Add comment
COMMENT ON TABLE campaign_execution IS 'Tracks all scheduled campaign executions. Scheduler retrieves pending records from this table.';
