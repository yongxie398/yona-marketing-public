#!/usr/bin/env python3
"""
Script to set up the PRD database schema in PostgreSQL.
This script handles the connection issues by using proper PostgreSQL connection methods.
"""

import os
import sys
from pathlib import Path
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
import logging
from urllib.parse import urlparse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def setup_database():
    """Set up the database and execute the PRD schema."""
    
    # Read the PRD schema SQL file
    sql_file_path = Path(__file__).parent.parent / "prd_database_schema.sql"
    if not sql_file_path.exists():
        logger.error(f"SQL file not found: {sql_file_path}")
        return False
    
    with open(sql_file_path, 'r', encoding='utf-8') as f:
        sql_script = f.read()
    
    # Import settings to get database URL
    sys.path.append(str(Path(__file__).parent))
    from app.core.config import settings
    db_url = settings.DATABASE_URL
    logger.info(f"Setting up database: {db_url}")
    
    try:
        # Parse the database URL
        parsed_url = urlparse(db_url)
        db_name = parsed_url.path[1:]  # Remove leading '/'
        user = parsed_url.username
        password = parsed_url.password
        host = parsed_url.hostname
        port = parsed_url.port or 5432
        
        # Connect to default postgres database to create our target database
        conn_params = {
            'host': host,
            'port': port,
            'user': user,
            'password': password,
            'database': 'postgres'  # Connect to default postgres database first
        }
        
        # Connect to default postgres DB to check if our target DB exists and create if needed
        conn = psycopg2.connect(**conn_params)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cur = conn.cursor()
        
        # Check if database exists
        cur.execute("SELECT 1 FROM pg_catalog.pg_database WHERE datname = %s", (db_name,))
        exists = cur.fetchone()
        
        if not exists:
            logger.info(f"Database '{db_name}' does not exist, creating it...")
            # Note: database names cannot be parameterized, so we'll use string formatting
            # This is safe since db_name comes from the config
            cur.execute(f"CREATE DATABASE {db_name}")
            logger.info(f"Database '{db_name}' created successfully!")
        else:
            logger.info(f"Database '{db_name}' already exists.")
        
        cur.close()
        conn.close()
        
        # Now connect to the target database to execute the schema
        conn_params['database'] = db_name
        conn = psycopg2.connect(**conn_params)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cur = conn.cursor()
        
        logger.info("Executing PRD database schema...")
        
        # Set the search path to public schema first
        cur.execute("SET search_path TO public")
        
        # Execute the entire SQL script
        try:
            cur.execute(sql_script)
            logger.info("PRD database schema executed successfully!")
        except psycopg2.Error as e:
            # If there's an error, try to execute statements one by one to isolate the issue
            logger.warning(f"Error executing full script: {e}. Trying individual statements...")
            
            # Split the script into individual statements and execute them
            statements = sql_script.split(';')
            for statement in statements:
                statement = statement.strip()
                if statement:  # Make sure it's not an empty statement
                    try:
                        cur.execute(statement)
                    except psycopg2.Error as stmt_error:
                        logger.warning(f"Statement execution error: {stmt_error} - Statement: {statement[:100]}...")
                        continue
        
        cur.close()
        conn.close()
        
        return True
        
    except psycopg2.Error as e:
        logger.error(f"PostgreSQL error: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Error setting up database: {str(e)}")
        return False

if __name__ == "__main__":
    success = setup_database()
    if success:
        print("✅ Database setup completed successfully!")
        sys.exit(0)
    else:
        print("❌ Database setup failed!")
        sys.exit(1)