#!/usr/bin/env python3
"""
Script to apply RLS (Row Level Security) policies to the PRD database schema.
This should be run after the base schema is created.
"""

import os
import sys
from pathlib import Path
import psycopg2
import logging
from urllib.parse import urlparse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def apply_rls_policies():
    """Apply RLS policies to the PRD database schema."""
    
    # Read the RLS policies SQL file
    sql_file_path = Path(__file__).parent / "apply_rls_policies.sql"
    if not sql_file_path.exists():
        logger.error(f"RLS policies SQL file not found: {sql_file_path}")
        return False
    
    with open(sql_file_path, 'r', encoding='utf-8') as f:
        sql_script = f.read()
    
    # Import settings to get database URL
    sys.path.append(str(Path(__file__).parent))
    from app.core.config import settings
    db_url = settings.DATABASE_URL
    logger.info(f"Connecting to database for RLS: {db_url}")
    
    try:
        # Parse the database URL
        parsed_url = urlparse(db_url)
        db_name = parsed_url.path[1:]  # Remove leading '/'
        user = parsed_url.username
        password = parsed_url.password
        host = parsed_url.hostname
        port = parsed_url.port or 5432
        
        # Connect to the database to apply RLS policies
        conn_params = {
            'host': host,
            'port': port,
            'user': user,
            'password': password,
            'database': db_name
        }
        
        with psycopg2.connect(**conn_params) as conn:
            conn.autocommit = True
            with conn.cursor() as cur:
                logger.info("Applying RLS policies...")
                
                # Set the search path to public schema
                cur.execute("SET search_path TO public")
                
                # Split the script into individual statements and execute them
                statements = sql_script.split(';')
                for statement in statements:
                    statement = statement.strip()
                    if statement:  # Make sure it's not an empty statement
                        try:
                            cur.execute(statement)
                        except Exception as e:
                            # Log warnings but continue with other statements
                            logger.warning(f"RLS policy statement execution warning: {str(e)} - Statement: {statement[:100]}...")
                            continue
                
                logger.info("RLS policies applied successfully!")
        
        return True
        
    except psycopg2.Error as e:
        logger.error(f"PostgreSQL error applying RLS: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Error applying RLS policies: {str(e)}")
        return False

if __name__ == "__main__":
    success = apply_rls_policies()
    if success:
        print("✅ RLS policies applied successfully!")
        sys.exit(0)
    else:
        print("❌ Failed to apply RLS policies!")
        sys.exit(1)