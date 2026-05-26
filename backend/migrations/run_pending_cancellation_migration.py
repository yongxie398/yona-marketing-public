#!/usr/bin/env python3
"""
Migration script to add pending cancellation columns to subscriptions table.
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import create_engine, text
from app.core.config import settings

def run_migration():
    """Run the pending cancellation columns migration."""
    print(f"Connecting to database: {settings.DATABASE_URL.split('@')[-1]}")
    
    engine = create_engine(settings.DATABASE_URL)
    
    with engine.connect() as conn:
        # Check if columns already exist
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'subscriptions' 
            AND column_name IN ('pending_cancellation', 'pending_cancellation_created_at')
        """))
        existing_columns = [row[0] for row in result]
        
        if 'pending_cancellation' in existing_columns:
            print("Column 'pending_cancellation' already exists, skipping...")
        else:
            print("Adding column 'pending_cancellation'...")
            conn.execute(text("""
                ALTER TABLE subscriptions
                ADD COLUMN pending_cancellation BOOLEAN DEFAULT FALSE
            """))
            conn.execute(text("""
                COMMENT ON COLUMN subscriptions.pending_cancellation IS 
                'True when a scheduled plan change cancellation is pending merchant approval in Shopify'
            """))
            print("Column 'pending_cancellation' added successfully.")
        
        if 'pending_cancellation_created_at' in existing_columns:
            print("Column 'pending_cancellation_created_at' already exists, skipping...")
        else:
            print("Adding column 'pending_cancellation_created_at'...")
            conn.execute(text("""
                ALTER TABLE subscriptions
                ADD COLUMN pending_cancellation_created_at TIMESTAMP WITH TIME ZONE
            """))
            conn.execute(text("""
                COMMENT ON COLUMN subscriptions.pending_cancellation_created_at IS 
                'When the cancellation was requested (used for tracking/timeout purposes)'
            """))
            print("Column 'pending_cancellation_created_at' added successfully.")
        
        # Create index if not exists
        result = conn.execute(text("""
            SELECT indexname 
            FROM pg_indexes 
            WHERE tablename = 'subscriptions' 
            AND indexname = 'idx_subscriptions_pending_cancellation'
        """))
        if result.fetchone():
            print("Index 'idx_subscriptions_pending_cancellation' already exists, skipping...")
        else:
            print("Creating index 'idx_subscriptions_pending_cancellation'...")
            conn.execute(text("""
                CREATE INDEX idx_subscriptions_pending_cancellation 
                ON subscriptions(pending_cancellation) 
                WHERE pending_cancellation = TRUE
            """))
            print("Index created successfully.")
        
        conn.commit()
        print("\nMigration completed successfully!")

if __name__ == "__main__":
    run_migration()
