import asyncio
from app.services.database_service import DatabaseService
from app.db import engine
from sqlalchemy import text

async def test():
    with engine.connect() as conn:
        r = conn.execute(text("SELECT domain FROM stores WHERE domain LIKE 'test-gdpr-%' LIMIT 1"))
        row = r.fetchone()
        if row:
            print(f"Found test store: {row[0]}")
            try:
                await DatabaseService.redact_customer_data(row[0], None, None)
            except Exception as e:
                print(f"Error: {e}")
        else:
            print("No test stores found")

asyncio.run(test())
