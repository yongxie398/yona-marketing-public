import sys
import traceback
from uuid import UUID
from decimal import Decimal

print("=" * 70)
print("  REVERT: Restore stores.plan_display_name for store 0756ef74")
print("=" * 70)

import os
import json

os.environ["DB_CONNECTION_MODE"] = "supabase-direct"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))

from app.core.config import settings
from sqlalchemy import create_engine, text

STORE_ID = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'

db_url = f"postgresql://{settings.SUPABASE_DB_USER}:{settings.SUPABASE_DB_PASSWORD}@{settings.SUPABASE_DB_HOST}:5432/{settings.SUPABASE_DB_NAME}?sslmode=require"
engine = create_engine(db_url, connect_args={"sslmode": "require", "connect_timeout": 10})

def ser(row):
    r = {}
    for k, v in row._mapping.items():
        if v is None:
            r[k] = None
        elif isinstance(v, UUID):
            r[k] = str(v)
        elif isinstance(v, Decimal):
            r[k] = float(v)
        elif hasattr(v, 'isoformat'):
            r[k] = v.isoformat()
        elif isinstance(v, (bytes, memoryview)):
            r[k] = '<bin>'
        else:
            r[k] = v
    return r

print("\n=== BEFORE REVERT ===")

with engine.connect() as conn:
    print("\n--- STORES ---")
    rows = conn.execute(text(f"SELECT id,domain,paused,status,plan_display_name FROM stores WHERE id = '{STORE_ID}'")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

print("\n\n=== EXECUTING REVERT ===")

with engine.begin() as conn:
    print("\n[1] Revert plan_display_name back to 'basic'...")
    result = conn.execute(text(f"""
        UPDATE stores
        SET plan_display_name = 'basic', updated_at = NOW()
        WHERE id = '{STORE_ID}'
    """))
    print(f"  Rows affected: {result.rowcount}")
    print("\n*** REVERT COMMITTED ***")

print("\n\n=== AFTER REVERT ===")

with engine.connect() as conn:
    print("\n--- STORES ---")
    rows = conn.execute(text(f"SELECT id,domain,paused,status,plan_display_name FROM stores WHERE id = '{STORE_ID}'")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

print("\n=== DONE ===")
