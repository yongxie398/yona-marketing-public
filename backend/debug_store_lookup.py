"""Debug store lookup"""
from app.db import engine
from sqlalchemy import text

conn = engine.connect()

# Check if store exists
result = conn.execute(text("""
    SELECT id, name, domain, platform_store_id, status
    FROM stores
    WHERE domain = 'yona-prod.myshopify.com'
"""))

print("Store lookup by domain 'yona-prod.myshopify.com':")
for row in result:
    print(f"  ID: {row.id}")
    print(f"  Name: {row.name}")
    print(f"  Domain: {row.domain}")
    print(f"  Platform Store ID: {row.platform_store_id}")
    print(f"  Status: {row.status}")

# Check all stores
print("\nAll stores:")
result = conn.execute(text("SELECT id, name, domain FROM stores"))
for row in result:
    print(f"  {row.id}: {row.name} ({row.domain})")
