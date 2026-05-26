"""Apply first sale celebration migration to Supabase database"""
import os
import sys

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.config import settings
from sqlalchemy import create_engine, text

def apply_migration():
    """Apply the first sale fields migration to Supabase"""
    
    # Get database URL from settings
    database_url = settings.DATABASE_URL
    
    if not database_url:
        print("❌ DATABASE_URL not configured")
        print("\nPlease set one of the following in your .env file:")
        print("1. DATABASE_URL - Direct PostgreSQL connection string")
        print("2. SUPABASE_DB_USER, SUPABASE_DB_PASSWORD, SUPABASE_DB_HOST - For Supabase pooler")
        print("3. Set DB_CONNECTION_MODE='supabase-pooler' with Supabase credentials")
        return False
    
    print(f"Connecting to database...")
    print(f"Connection mode: {settings.DB_CONNECTION_MODE}")
    
    try:
        # Create engine
        engine = create_engine(database_url, connect_args={"connect_timeout": 10})
        
        migration_sql = """
        -- Add first sale tracking fields
        ALTER TABLE stores 
        ADD COLUMN IF NOT EXISTS first_sale_recovered BOOLEAN DEFAULT FALSE,
        ADD COLUMN IF NOT EXISTS first_sale_celebration_shown BOOLEAN DEFAULT FALSE,
        ADD COLUMN IF NOT EXISTS first_sale_amount DECIMAL(10, 2) DEFAULT 0,
        ADD COLUMN IF NOT EXISTS first_sale_customer_name VARCHAR(255) DEFAULT 'Customer',
        ADD COLUMN IF NOT EXISTS first_sale_recovery_time VARCHAR(100) DEFAULT 'Just now',
        ADD COLUMN IF NOT EXISTS first_sale_campaign VARCHAR(100) DEFAULT 'Cart Recovery',
        ADD COLUMN IF NOT EXISTS first_sale_recovered_at TIMESTAMP,
        ADD COLUMN IF NOT EXISTS first_sale_celebration_shown_at TIMESTAMP;

        -- Create index for first sale queries
        CREATE INDEX IF NOT EXISTS idx_stores_first_sale ON stores(first_sale_recovered, first_sale_celebration_shown);
        """
        
        print("\nApplying first sale migration...")
        with engine.begin() as conn:
            conn.execute(text(migration_sql))
        print("✅ Migration applied successfully!")
        
        # Verify columns were added
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = 'stores' 
                AND column_name LIKE 'first_sale%'
                ORDER BY column_name
            """))
            columns = result.fetchall()
            print(f"\n📋 Added/Verified columns ({len(columns)}):")
            for col in columns:
                print(f"   - {col[0]}")
        
        return True
        
    except Exception as e:
        print(f"\n❌ Error applying migration: {e}")
        print("\nTroubleshooting tips:")
        print("1. Check your database credentials in .env file")
        print("2. Ensure your IP is whitelisted in Supabase dashboard")
        print("3. For Supabase, use the connection pooler (port 6543)")
        print("4. Make sure SSL mode is configured correctly")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = apply_migration()
    sys.exit(0 if success else 1)
