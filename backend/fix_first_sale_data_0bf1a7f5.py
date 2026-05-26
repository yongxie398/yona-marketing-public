"""Fix first sale data inconsistency for store 0bf1a7f5-41b2-411f-bbda-ccc53529b6d1

This script populates missing first_sale fields from the earliest revenue attribution
and resets the celebration_shown flag so the pop-up can trigger.

Connects to the Supabase production database.

Run: python fix_first_sale_data_0bf1a7f5.py
"""
import os
import sys

project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(project_root, 'yona-marketing', 'backend'))

from dotenv import load_dotenv
env_path = os.path.join(project_root, 'yona-marketing', 'backend', '.env')
load_dotenv(env_path)

os.environ['DB_CONNECTION_MODE'] = 'supabase-direct'

from app.core.config import settings
from sqlalchemy import create_engine, text

STORE_ID = "0bf1a7f5-41b2-411f-bbda-ccc53529b6d1"

db_url = (
    f"postgresql://{settings.SUPABASE_DB_USER}:{settings.SUPABASE_DB_PASSWORD}"
    f"@{settings.SUPABASE_DB_HOST}:5432/{settings.SUPABASE_DB_NAME}?sslmode=require"
)

engine = create_engine(db_url)


def fix_first_sale_data():
    print("=" * 60)
    print("FIX FIRST SALE DATA INCONSISTENCY")
    print(f"Store ID: {STORE_ID}")
    print(f"Database: {settings.SUPABASE_DB_HOST}/{settings.SUPABASE_DB_NAME}")
    print("=" * 60)

    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT first_sale_recovered, first_sale_celebration_shown,
                   first_sale_amount, first_sale_customer_name,
                   first_sale_recovery_time, first_sale_campaign,
                   first_sale_recovered_at, first_sale_celebration_shown_at
            FROM stores WHERE id = :id
        """), {"id": STORE_ID})
        row = result.fetchone()

        if not row:
            print(f"ERROR: Store {STORE_ID} not found!")
            return False

        print(f"\nCurrent state:")
        print(f"  first_sale_recovered: {row[0]}")
        print(f"  first_sale_celebration_shown: {row[1]}")
        print(f"  first_sale_amount: {row[2]}")
        print(f"  first_sale_customer_name: {row[3]}")
        print(f"  first_sale_recovery_time: {row[4]}")
        print(f"  first_sale_campaign: {row[5]}")
        print(f"  first_sale_recovered_at: {row[6]}")
        print(f"  first_sale_celebration_shown_at: {row[7]}")

        if row[0] is not True:
            print(f"\nWARNING: first_sale_recovered is not True. No fix needed.")
            return True

        if row[6] is not None and row[2] is not None:
            print(f"\nData looks consistent. Only resetting celebration_shown flag.")

            conn.execute(text("""
                UPDATE stores
                SET first_sale_celebration_shown = FALSE,
                    first_sale_celebration_shown_at = NULL
                WHERE id = :id
            """), {"id": STORE_ID})
            conn.commit()
            print("  -> Reset first_sale_celebration_shown to FALSE")
            return True

        attr_result = conn.execute(text("""
            SELECT ra.attributed_amount, ra.attributed_at, c.first_name
            FROM revenue_attributions ra
            JOIN orders o ON ra.order_id = o.id
            JOIN customers c ON o.customer_id = c.id
            WHERE ra.store_id = :id
            ORDER BY ra.attributed_at ASC
            LIMIT 1
        """), {"id": STORE_ID})
        attr_row = attr_result.fetchone()

        if not attr_row:
            print(f"\nERROR: No revenue attributions found for this store!")
            return False

        amount = float(attr_row[0])
        recovered_at = attr_row[1]
        customer_name = attr_row[2] or "Customer"

        print(f"\nPopulating from earliest attribution:")
        print(f"  amount: ${amount}")
        print(f"  recovered_at: {recovered_at}")
        print(f"  customer_name: {customer_name}")

        conn.execute(text("""
            UPDATE stores
            SET first_sale_amount = :amount,
                first_sale_customer_name = :customer_name,
                first_sale_campaign = 'Cart Recovery',
                first_sale_recovered_at = :recovered_at,
                first_sale_celebration_shown = FALSE,
                first_sale_celebration_shown_at = NULL
            WHERE id = :id
              AND first_sale_recovered = TRUE
              AND first_sale_recovered_at IS NULL
        """), {
            "id": STORE_ID,
            "amount": amount,
            "customer_name": customer_name,
            "recovered_at": recovered_at,
        })
        conn.commit()

        verify_result = conn.execute(text("""
            SELECT first_sale_recovered, first_sale_celebration_shown,
                   first_sale_amount, first_sale_customer_name,
                   first_sale_campaign, first_sale_recovered_at
            FROM stores WHERE id = :id
        """), {"id": STORE_ID})
        verify_row = verify_result.fetchone()

        print(f"\nUpdated state:")
        print(f"  first_sale_recovered: {verify_row[0]}")
        print(f"  first_sale_celebration_shown: {verify_row[1]}")
        print(f"  first_sale_amount: {verify_row[2]}")
        print(f"  first_sale_customer_name: {verify_row[3]}")
        print(f"  first_sale_campaign: {verify_row[4]}")
        print(f"  first_sale_recovered_at: {verify_row[5]}")

        print("\n" + "=" * 60)
        print("FIX COMPLETE")
        print("=" * 60)
        print("\nIMPORTANT: After running this script, the user must also:")
        print("1. Clear browser sessionStorage:")
        print("   sessionStorage.removeItem('celebration-shown-yona-prod-2.myshopify.com')")
        print("2. Hard refresh the dashboard page (Ctrl+Shift+R)")
        return True


if __name__ == "__main__":
    success = fix_first_sale_data()
    sys.exit(0 if success else 1)
