from app.db import engine
from sqlalchemy import text

with engine.connect() as conn:
    r = conn.execute(text("SELECT current_database()"))
    db = list(r.fetchall())
    print(f"app.db.engine database: {db}")

    r2 = conn.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'store_billing_summaries' ORDER BY ordinal_position"
    ))
    cols = [r[0] for r in r2.fetchall()]
    print(f"store_billing_summaries columns: {cols}")
    print(f"fee_percentage in columns: {'fee_percentage' in cols}")
