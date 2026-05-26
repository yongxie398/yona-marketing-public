import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

with Session(engine) as session:
    result = session.execute(
        text('''SELECT id, domain, access_token, name
                FROM stores
                WHERE id = :store_id'''),
        {'store_id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'}
    )
    row = result.fetchone()
    if row:
        print(f"Store ID: {row[0]}")
        print(f"Domain: {row[1]}")
        print(f"Access Token: {'Yes (length: ' + str(len(row[2])) + ')' if row[2] else 'No'}")
        print(f"Name: {row[3]}")
    else:
        print("Store not found")
