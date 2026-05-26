#!/usr/bin/env python3
"""
Script to check the fatigue_state table schema.
"""

import sys
from pathlib import Path

# Add the app directory to the path so we can import settings
sys.path.append(str(Path(__file__).parent))

from app.core.config import settings
from sqlalchemy import create_engine, text
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def check_fatigue_schema():
    """Check the schema of the fatigue_state table."""
    
    # Extract database connection parameters from the DATABASE_URL
    db_url = settings.DATABASE_URL
    logger.info(f"Connecting to database: {db_url}")
    
    try:
        # Connect to the target database and check the schema
        engine = create_engine(db_url)
        with engine.connect() as conn:
            # Query the information_schema to get column details for the fatigue_state table
            result = conn.execute(text("""
                SELECT 
                    column_name, 
                    data_type, 
                    is_nullable,
                    character_maximum_length
                FROM information_schema.columns 
                WHERE table_name = 'fatigue_state' 
                ORDER BY ordinal_position
            """))
            
            logger.info("Columns in 'fatigue_state' table:")
            for row in result.fetchall():
                logger.info(f"  {row[0]}: {row[1]} (nullable: {row[2]}, max_len: {row[3]})")
        
        engine.dispose()
        return True
        
    except Exception as e:
        logger.error(f"Error checking schema: {str(e)}")
        return False

if __name__ == "__main__":
    success = check_fatigue_schema()
    if success:
        print("✅ Fatigue state schema check completed successfully!")
        sys.exit(0)
    else:
        print("❌ Failed to check fatigue state schema!")
        sys.exit(1)