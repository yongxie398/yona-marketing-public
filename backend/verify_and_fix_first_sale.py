"""Verify and fix first sale celebration database state"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db import engine
from sqlalchemy import text

def verify_and_fix_database():
    """Verify database columns and fix any issues"""
    
    print("=" * 60)
    print("FIRST SALE CELEBRATION - DATABASE VERIFICATION")
    print("=" * 60)
    
    try:
        with engine.connect() as conn:
            # 1. Check if columns exist
            print("\n1. Checking if first sale columns exist...")
            result = conn.execute(text("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = 'stores' 
                AND column_name LIKE 'first_sale%'
                ORDER BY column_name
            """))
            columns = [row[0] for row in result.fetchall()]
            
            expected_columns = [
                'first_sale_recovered',
                'first_sale_celebration_shown',
                'first_sale_amount',
                'first_sale_customer_name',
                'first_sale_recovery_time',
                'first_sale_campaign',
                'first_sale_recovered_at',
                'first_sale_celebration_shown_at'
            ]
            
            missing_columns = [col for col in expected_columns if col not in columns]
            
            if missing_columns:
                print(f"   ❌ Missing columns: {missing_columns}")
                print("\n   Adding missing columns...")
                
                # Add missing columns
                for col in missing_columns:
                    if col == 'first_sale_recovered':
                        conn.execute(text("ALTER TABLE stores ADD COLUMN IF NOT EXISTS first_sale_recovered BOOLEAN DEFAULT FALSE"))
                    elif col == 'first_sale_celebration_shown':
                        conn.execute(text("ALTER TABLE stores ADD COLUMN IF NOT EXISTS first_sale_celebration_shown BOOLEAN DEFAULT FALSE"))
                    elif col == 'first_sale_amount':
                        conn.execute(text("ALTER TABLE stores ADD COLUMN IF NOT EXISTS first_sale_amount DECIMAL(10, 2) DEFAULT 0"))
                    elif col == 'first_sale_customer_name':
                        conn.execute(text("ALTER TABLE stores ADD COLUMN IF NOT EXISTS first_sale_customer_name VARCHAR(255) DEFAULT 'Customer'"))
                    elif col == 'first_sale_recovery_time':
                        conn.execute(text("ALTER TABLE stores ADD COLUMN IF NOT EXISTS first_sale_recovery_time VARCHAR(100) DEFAULT 'Just now'"))
                    elif col == 'first_sale_campaign':
                        conn.execute(text("ALTER TABLE stores ADD COLUMN IF NOT EXISTS first_sale_campaign VARCHAR(100) DEFAULT 'Cart Recovery'"))
                    elif col == 'first_sale_recovered_at':
                        conn.execute(text("ALTER TABLE stores ADD COLUMN IF NOT EXISTS first_sale_recovered_at TIMESTAMP"))
                    elif col == 'first_sale_celebration_shown_at':
                        conn.execute(text("ALTER TABLE stores ADD COLUMN IF NOT EXISTS first_sale_celebration_shown_at TIMESTAMP"))
                
                conn.commit()
                print("   ✅ Missing columns added successfully!")
            else:
                print(f"   ✅ All {len(expected_columns)} columns exist")
            
            # 2. Check for NULL values and fix them
            print("\n2. Checking for NULL values in first sale columns...")
            
            inconsistent_stores = conn.execute(text("""
                SELECT id, domain
                FROM stores
                WHERE first_sale_recovered = TRUE
                  AND (first_sale_recovered_at IS NULL OR first_sale_amount IS NULL
                       OR first_sale_customer_name IS NULL OR first_sale_campaign IS NULL)
            """)).fetchall()
            
            if inconsistent_stores:
                print(f"   ⚠️  Found {len(inconsistent_stores)} stores with first_sale_recovered=TRUE but missing fields")
                for store_row in inconsistent_stores:
                    store_id, domain = store_row
                    attr_row = conn.execute(text("""
                        SELECT ra.attributed_amount, ra.attributed_at, c.first_name
                        FROM revenue_attributions ra
                        JOIN orders o ON ra.order_id = o.id
                        JOIN customers c ON o.customer_id = c.id
                        WHERE ra.store_id = :sid
                        ORDER BY ra.attributed_at ASC
                        LIMIT 1
                    """), {"sid": str(store_id)}).fetchone()
                    
                    if attr_row:
                        amount, recovered_at, customer_name = attr_row
                        conn.execute(text("""
                            UPDATE stores
                            SET first_sale_amount = :amount,
                                first_sale_customer_name = COALESCE(first_sale_customer_name, :cname),
                                first_sale_campaign = COALESCE(first_sale_campaign, 'Cart Recovery'),
                                first_sale_recovery_time = COALESCE(first_sale_recovery_time, 'Just now'),
                                first_sale_recovered_at = :recovered_at
                            WHERE id = :sid
                        """), {
                            "sid": str(store_id),
                            "amount": float(amount) if amount else 0,
                            "cname": customer_name or "Customer",
                            "recovered_at": recovered_at,
                        })
                        print(f"   ✅ Fixed {domain}: amount=${amount}, recovered_at={recovered_at}")
                    else:
                        conn.execute(text("""
                            UPDATE stores
                            SET first_sale_amount = COALESCE(first_sale_amount, 0),
                                first_sale_customer_name = COALESCE(first_sale_customer_name, 'Customer'),
                                first_sale_campaign = COALESCE(first_sale_campaign, 'Cart Recovery'),
                                first_sale_recovery_time = COALESCE(first_sale_recovery_time, 'Just now')
                            WHERE id = :sid
                        """), {"sid": str(store_id)})
                        print(f"   ⚠️  Fixed {domain} with defaults (no attribution found)")
                conn.commit()
            
            result = conn.execute(text("""
                SELECT domain, first_sale_recovered, first_sale_celebration_shown
                FROM stores 
                WHERE first_sale_recovered IS NULL 
                   OR first_sale_celebration_shown IS NULL
                LIMIT 5
            """))
            null_stores = result.fetchall()
            
            if null_stores:
                print(f"   ⚠️  Found {len(null_stores)} stores with NULL values")
                print("   Fixing NULL values...")
                
                conn.execute(text("""
                    UPDATE stores 
                    SET first_sale_recovered = FALSE 
                    WHERE first_sale_recovered IS NULL
                """))
                conn.execute(text("""
                    UPDATE stores 
                    SET first_sale_celebration_shown = FALSE 
                    WHERE first_sale_celebration_shown IS NULL
                """))
                conn.execute(text("""
                    UPDATE stores 
                    SET first_sale_amount = 0 
                    WHERE first_sale_amount IS NULL
                """))
                conn.execute(text("""
                    UPDATE stores 
                    SET first_sale_customer_name = 'Customer' 
                    WHERE first_sale_customer_name IS NULL
                """))
                conn.execute(text("""
                    UPDATE stores 
                    SET first_sale_recovery_time = 'Just now' 
                    WHERE first_sale_recovery_time IS NULL
                """))
                conn.execute(text("""
                    UPDATE stores 
                    SET first_sale_campaign = 'Cart Recovery' 
                    WHERE first_sale_campaign IS NULL
                """))
                
                conn.commit()
                print("   ✅ NULL values fixed!")
            else:
                print("   ✅ No NULL values found")
            
            # 3. Create index if not exists
            print("\n3. Checking for index...")
            result = conn.execute(text("""
                SELECT indexname 
                FROM pg_indexes 
                WHERE tablename = 'stores' 
                AND indexname = 'idx_stores_first_sale'
            """))
            if not result.fetchone():
                print("   Creating index...")
                conn.execute(text("""
                    CREATE INDEX idx_stores_first_sale 
                    ON stores(first_sale_recovered, first_sale_celebration_shown)
                """))
                conn.commit()
                print("   ✅ Index created!")
            else:
                print("   ✅ Index exists")
            
            # 4. Show current state
            print("\n4. Current database state:")
            result = conn.execute(text("""
                SELECT 
                    COUNT(*) as total_stores,
                    COUNT(CASE WHEN first_sale_recovered = TRUE THEN 1 END) as recovered,
                    COUNT(CASE WHEN first_sale_celebration_shown = TRUE THEN 1 END) as shown
                FROM stores
            """))
            row = result.fetchone()
            print(f"   Total stores: {row[0]}")
            print(f"   First sale recovered: {row[1]}")
            print(f"   Celebration shown: {row[2]}")
            
            # 5. List stores with first sale data
            print("\n5. Stores with first sale data:")
            result = conn.execute(text("""
                SELECT domain, first_sale_recovered, first_sale_celebration_shown, first_sale_amount
                FROM stores
                WHERE first_sale_recovered = TRUE
                LIMIT 10
            """))
            stores = result.fetchall()
            if stores:
                for store in stores:
                    print(f"   - {store[0]}: recovered={store[1]}, shown={store[2]}, amount=${store[3]}")
            else:
                print("   (No stores with first sale recovered)")
            
            print("\n" + "=" * 60)
            print("✅ DATABASE VERIFICATION COMPLETE")
            print("=" * 60)
            
            return True
            
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = verify_and_fix_database()
    sys.exit(0 if success else 1)
