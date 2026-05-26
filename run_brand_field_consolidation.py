#!/usr/bin/env python
"""
Script to consolidate brand_tone and brand_voice fields in stores table
This removes the brand_voice field and preserves only brand_tone
"""

import os
import sys
from pathlib import Path

# Add backend to path
backend_path = Path(__file__).parent / "backend"
sys.path.insert(0, str(backend_path))

# Set environment to development
os.environ.setdefault('ENVIRONMENT', 'development')

def run_migration():
    """Run the migration to consolidate brand fields"""
    try:
        import psycopg2
        from app.core.config import settings
        
        # Connect to database
        conn = psycopg2.connect(
            host=getattr(settings, 'POSTGRES_SERVER', 'localhost'),
            port=getattr(settings, 'POSTGRES_PORT', 5432),
            database=getattr(settings, 'POSTGRES_DB', 'intelligent_sales_marketing'),
            user=getattr(settings, 'POSTGRES_USER', 'postgres'),
            password=getattr(settings, 'POSTGRES_PASSWORD', 'postgres')
        )
        
        cursor = conn.cursor()
        print("Connected to database successfully")

        # Check if brand_voice column exists
        cursor.execute("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='stores' AND column_name='brand_voice';
        """)
        brand_voice_exists = cursor.fetchone() is not None
        
        if brand_voice_exists:
            # First, update brand_tone values where brand_tone is default ('friendly') but brand_voice has a different value
            cursor.execute('''
                UPDATE stores 
                SET brand_tone = brand_voice
                WHERE brand_tone = 'friendly' AND brand_voice IS NOT NULL AND brand_voice != 'friendly' AND brand_voice != '';
            ''')
            print(f"Updated {cursor.rowcount} rows with brand_voice values")
            
            # Drop the brand_voice column
            cursor.execute("ALTER TABLE stores DROP COLUMN brand_voice;")
            print("brand_voice column dropped successfully")
        else:
            print("brand_voice column does not exist, skipping migration steps")
            
        # Verify the stores table structure
        cursor.execute("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name='stores' AND column_name='brand_tone';
        """)
        brand_tone_exists = cursor.fetchone() is not None
        if brand_tone_exists:
            print("brand_tone column exists and is available")
        else:
            print("WARNING: brand_tone column does not exist!")

        # Commit the changes
        conn.commit()
        cursor.close()
        conn.close()
        
        print("Migration 003_consolidate_brand_fields.sql executed successfully!")
        print("Consolidated brand_tone and brand_voice fields, keeping only brand_tone")
        
    except ImportError as e:
        print(f"Import error: {e}")
        print("Trying alternative connection method...")
        # If config import fails, try direct connection with defaults
        run_migration_direct()
    except Exception as e:
        print(f"Error running migration: {e}")

def run_migration_direct():
    """Run migration with direct connection parameters"""
    import psycopg2
    
    # Use default PostgreSQL connection parameters
    conn_params = {
        'host': os.getenv('POSTGRES_SERVER', 'localhost'),
        'port': int(os.getenv('POSTGRES_PORT', 5432)),
        'database': os.getenv('POSTGRES_DB', 'intelligent_sales_marketing'),
        'user': os.getenv('POSTGRES_USER', 'postgres'),
        'password': os.getenv('POSTGRES_PASSWORD', 'postgres')
    }
    
    try:
        conn = psycopg2.connect(**conn_params)
        cursor = conn.cursor()
        print("Connected to database successfully using environment variables or defaults")

        # Check if brand_voice column exists in the stores table
        cursor.execute("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='stores' AND column_name='brand_voice';
        """)
        brand_voice_exists = cursor.fetchone() is not None
        
        if brand_voice_exists:
            # First, update brand_tone values where brand_tone is default ('friendly') but brand_voice has a different value
            cursor.execute("""
                UPDATE stores 
                SET brand_tone = brand_voice
                WHERE brand_tone = 'friendly' AND brand_voice IS NOT NULL AND brand_voice != 'friendly' AND brand_voice != '';
            """)
            print(f"Updated {cursor.rowcount} rows with brand_voice values")

            # Drop the brand_voice column
            cursor.execute("ALTER TABLE stores DROP COLUMN brand_voice;")
            print("brand_voice column dropped successfully")
        else:
            print("brand_voice column does not exist, skipping migration steps")
            
        # Verify the stores table structure
        cursor.execute("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name='stores' AND column_name='brand_tone';
        """)
        brand_tone_exists = cursor.fetchone() is not None
        if brand_tone_exists:
            print("brand_tone column exists and is available")
        else:
            print("WARNING: brand_tone column does not exist!")

        # Commit the changes
        conn.commit()
        cursor.close()
        conn.close()
        
        print("Migration 003_consolidate_brand_fields.sql executed successfully!")
        print("Consolidated brand_tone and brand_voice fields, keeping only brand_tone")
        
    except Exception as e:
        print(f"Error running migration with direct connection: {e}")
        print("Make sure PostgreSQL is running and connection parameters are correct.")
        print("You can set environment variables: POSTGRES_SERVER, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD")
        print("\nTrying Shopify app database connection...")
        
        # Try connecting to the Shopify app database
        shopify_conn_params = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', 5432)),
            'database': os.getenv('DB_NAME', 'yona_marketing'),
            'user': os.getenv('DB_USER', 'postgres'),
            'password': os.getenv('DB_PASSWORD', 'postgres')
        }
        
        try:
            conn = psycopg2.connect(**shopify_conn_params)
            cursor = conn.cursor()
            print("Connected to Shopify app database successfully")

            # Check if brand_voice column exists in the stores table for Shopify app
            cursor.execute("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name='stores' AND column_name='brand_voice';
            """)
            brand_voice_exists = cursor.fetchone() is not None
            
            if brand_voice_exists:
                # First, update brand_tone values where brand_tone is default ('friendly') but brand_voice has a different value
                cursor.execute("""
                    UPDATE stores 
                    SET brand_tone = brand_voice
                    WHERE brand_tone = 'friendly' AND brand_voice IS NOT NULL AND brand_voice != 'friendly' AND brand_voice != '';
                """)
                print(f"Updated {cursor.rowcount} rows with brand_voice values")

                # Drop the brand_voice column
                cursor.execute("ALTER TABLE stores DROP COLUMN brand_voice;")
                print("brand_voice column dropped successfully from Shopify app database")
            else:
                print("brand_voice column does not exist in Shopify app database, skipping migration steps")
                
            # Verify the stores table structure
            cursor.execute("""
                SELECT column_name, data_type 
                FROM information_schema.columns 
                WHERE table_name='stores' AND column_name='brand_tone';
            """)
            brand_tone_exists = cursor.fetchone() is not None
            if brand_tone_exists:
                print("brand_tone column exists and is available in Shopify app database")
            else:
                print("WARNING: brand_tone column does not exist in Shopify app database!")

            # Commit the changes
            conn.commit()
            cursor.close()
            conn.close()
            
            print("Shopify app database migration executed successfully!")
            print("Consolidated brand_tone and brand_voice fields in Shopify app, keeping only brand_tone")
            
        except Exception as shopify_error:
            print(f"Error running migration on Shopify app database: {shopify_error}")
            print("This is expected if the Shopify app database doesn't exist yet.")

if __name__ == "__main__":
    print("Starting brand field consolidation migration...")
    print("This will:")
    print("1. Copy brand_voice values to brand_tone where brand_tone is default ('friendly')")
    print("2. Remove the brand_voice column entirely")
    print("3. Preserve only the brand_tone field")
    print()
    
    run_migration()