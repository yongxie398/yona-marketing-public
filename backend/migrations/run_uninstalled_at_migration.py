#!/usr/bin/env python3
"""
Migration script to add uninstalled_at column to stores table
"""
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import create_engine, text
from app.core.config import settings

def run_migration():
    """Run the migration to add uninstalled_at column"""
    print(f"Connecting to database: {settings.DATABASE_URL.split('@')[-1]}")
    
    engine = create_engine(settings.DATABASE_URL)
    
    with engine.connect() as conn:
        # Check if column already exists
        check_result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'stores' AND column_name = 'uninstalled_at'
        """))
        
        if check_result.fetchone():
            print("✓ Column 'uninstalled_at' already exists in stores table")
        else:
            # Add the column
            print("Adding 'uninstalled_at' column to stores table...")
            conn.execute(text("""
                ALTER TABLE stores
                ADD COLUMN uninstalled_at TIMESTAMP WITH TIME ZONE
            """))
            conn.commit()
            print("✓ Column 'uninstalled_at' added successfully")
        
        # Check if index exists
        index_result = conn.execute(text("""
            SELECT indexname 
            FROM pg_indexes 
            WHERE tablename = 'stores' AND indexname = 'idx_stores_uninstalled_at'
        """))
        
        if index_result.fetchone():
            print("✓ Index 'idx_stores_uninstalled_at' already exists")
        else:
            # Create the index
            print("Creating index 'idx_stores_uninstalled_at'...")
            conn.execute(text("""
                CREATE INDEX idx_stores_uninstalled_at ON stores(uninstalled_at)
                WHERE uninstalled_at IS NOT NULL
            """))
            conn.commit()
            print("✓ Index created successfully")
    
    print("\n✅ Migration completed successfully!")
    print("The 'uninstalled_at' column is now ready to track store uninstall timestamps.")

if __name__ == "__main__":
    try:
        run_migration()
    except Exception as e:
        print(f"\n❌ Migration failed: {e}")
        sys.exit(1)
