"""
Migration: Create experiments table for A/B Testing feature

This migration creates the experiments table with all necessary fields
for tracking A/B tests including control/treatment statistics.
"""

import asyncio
import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


async def create_experiments_table():
    """Create the experiments table"""
    
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS experiments (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
        
        -- Basic Info
        name VARCHAR(255) NOT NULL,
        description TEXT,
        status VARCHAR(20) DEFAULT 'draft',
        
        -- Experiment Configuration
        target_event VARCHAR(100) NOT NULL,
        traffic_allocation INTEGER DEFAULT 50 CHECK (traffic_allocation >= 0 AND traffic_allocation <= 100),
        primary_metric VARCHAR(20) DEFAULT 'conversion_rate',
        
        -- Dates
        start_date TIMESTAMP WITH TIME ZONE,
        end_date TIMESTAMP WITH TIME ZONE,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        
        -- Control Group Statistics
        control_users INTEGER DEFAULT 0,
        control_conversions INTEGER DEFAULT 0,
        control_revenue NUMERIC(12, 2) DEFAULT 0,
        
        -- Treatment Group Statistics
        treatment_users INTEGER DEFAULT 0,
        treatment_conversions INTEGER DEFAULT 0,
        treatment_revenue NUMERIC(12, 2) DEFAULT 0,
        
        -- Statistical Analysis
        lift_percentage NUMERIC(5, 2) DEFAULT 0,
        p_value NUMERIC(10, 6) DEFAULT 1.0,
        confidence_level NUMERIC(5, 2) DEFAULT 0,
        is_significant BOOLEAN DEFAULT FALSE
    );
    
    -- Create indexes for common queries
    CREATE INDEX IF NOT EXISTS idx_experiments_store_id ON experiments(store_id);
    CREATE INDEX IF NOT EXISTS idx_experiments_status ON experiments(status);
    CREATE INDEX IF NOT EXISTS idx_experiments_created_at ON experiments(created_at);
    CREATE INDEX IF NOT EXISTS idx_experiments_store_status ON experiments(store_id, status);
    """
    
    # Create trigger to update updated_at timestamp
    create_trigger_sql = """
    CREATE OR REPLACE FUNCTION update_experiments_updated_at()
    RETURNS TRIGGER AS $$
    BEGIN
        NEW.updated_at = NOW();
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    
    DROP TRIGGER IF EXISTS trigger_experiments_updated_at ON experiments;
    CREATE TRIGGER trigger_experiments_updated_at
        BEFORE UPDATE ON experiments
        FOR EACH ROW
        EXECUTE FUNCTION update_experiments_updated_at();
    """
    
    try:
        with engine.connect() as conn:
            # Create table
            conn.execute(text(create_table_sql))
            conn.commit()
            print("✓ Created experiments table")
            
            # Create trigger
            conn.execute(text(create_trigger_sql))
            conn.commit()
            print("✓ Created updated_at trigger")
            
            print("\n✅ Migration completed successfully!")
            
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        raise


async def drop_experiments_table():
    """Drop the experiments table (for rollback)"""
    
    drop_sql = """
    DROP TRIGGER IF EXISTS trigger_experiments_updated_at ON experiments;
    DROP FUNCTION IF EXISTS update_experiments_updated_at();
    DROP TABLE IF EXISTS experiments;
    """
    
    try:
        with engine.connect() as conn:
            conn.execute(text(drop_sql))
            conn.commit()
            print("✅ Rollback completed successfully!")
            
    except Exception as e:
        print(f"❌ Rollback failed: {e}")
        raise


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Manage experiments table migration")
    parser.add_argument(
        "action",
        choices=["up", "down"],
        help="'up' to create table, 'down' to drop table"
    )
    
    args = parser.parse_args()
    
    if args.action == "up":
        asyncio.run(create_experiments_table())
    else:
        asyncio.run(drop_experiments_table())
