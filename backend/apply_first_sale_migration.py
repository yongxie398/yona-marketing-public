"""Apply first sale celebration migration to database"""
import os
import sys

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from app.db import engine
    from sqlalchemy import text
    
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
    
    print("Applying first sale migration...")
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
        """))
        columns = result.fetchall()
        print(f"\nAdded columns: {[col[0] for col in columns]}")
        
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()
