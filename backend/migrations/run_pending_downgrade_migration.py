#!/usr/bin/env python3
"""
Migration script to add pending downgrade columns to subscriptions table.
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import create_engine, text
from app.core.config import settings

def run_migration():
    """Run the pending downgrade columns migration."""
    print(f"Connecting to database: {settings.DATABASE_URL.split('@')[-1]}")
    
    engine = create_engine(settings.DATABASE_URL)
    
    with engine.connect() as conn:
        # Check if columns already exist
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'subscriptions' 
            AND column_name IN ('pending_downgrade', 'pending_downgrade_plan_id', 'pending_downgrade_created_at')
        """))
        existing_columns = [row[0] for row in result]
        
        if 'pending_downgrade' in existing_columns:
            print("Column 'pending_downgrade' already exists, skipping...")
        else:
            print("Adding column 'pending_downgrade'...")
            conn.execute(text("""
                ALTER TABLE subscriptions
                ADD COLUMN pending_downgrade BOOLEAN DEFAULT FALSE
            """))
            conn.execute(text("""
                COMMENT ON COLUMN subscriptions.pending_downgrade IS 
                'True when a plan downgrade is pending merchant approval in Shopify'
            """))
            print("Column 'pending_downgrade' added successfully.")
        
        if 'pending_downgrade_plan_id' in existing_columns:
            print("Column 'pending_downgrade_plan_id' already exists, skipping...")
        else:
            print("Adding column 'pending_downgrade_plan_id'...")
            conn.execute(text("""
                ALTER TABLE subscriptions
                ADD COLUMN pending_downgrade_plan_id UUID
            """))
            conn.execute(text("""
                COMMENT ON COLUMN subscriptions.pending_downgrade_plan_id IS 
                'The plan ID to downgrade to (set when downgrade is pending approval)'
            """))
            print("Column 'pending_downgrade_plan_id' added successfully.")
        
        if 'pending_downgrade_created_at' in existing_columns:
            print("Column 'pending_downgrade_created_at' already exists, skipping...")
        else:
            print("Adding column 'pending_downgrade_created_at'...")
            conn.execute(text("""
                ALTER TABLE subscriptions
                ADD COLUMN pending_downgrade_created_at TIMESTAMP WITH TIME ZONE
            """))
            conn.execute(text("""
                COMMENT ON COLUMN subscriptions.pending_downgrade_created_at IS 
                'When the downgrade was requested (used for tracking/timeout purposes)'
            """))
            print("Column 'pending_downgrade_created_at' added successfully.")
        
        # Create index if not exists
        result = conn.execute(text("""
            SELECT indexname 
            FROM pg_indexes 
            WHERE tablename = 'subscriptions' 
            AND indexname = 'idx_subscriptions_pending_downgrade'
        """))
        if result.fetchone():
            print("Index 'idx_subscriptions_pending_downgrade' already exists, skipping...")
        else:
            print("Creating index 'idx_subscriptions_pending_downgrade'...")
            conn.execute(text("""
                CREATE INDEX idx_subscriptions_pending_downgrade 
                ON subscriptions(pending_downgrade) 
                WHERE pending_downgrade = TRUE
            """))
            print("Index created successfully.")
        
        conn.commit()
        print("\nMigration completed successfully!")

if __name__ == "__main__":
    run_migration()
