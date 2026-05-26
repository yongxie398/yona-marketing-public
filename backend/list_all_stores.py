import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

with Session(engine) as session:
    result = session.execute(
        text('''SELECT id, domain, status, name, created_at
                FROM stores
                ORDER BY created_at DESC''')
    )
    
    rows = result.fetchall()
    
    print(f"Found {len(rows)} store(s):")
    print("-" * 80)
    
    for row in rows:
        print(f"  ID: {row[0]}")
        print(f"  Domain: {row[1]}")
        print(f"  Status: {row[2]}")
        print(f"  Name: {row[3]}")
        print(f"  Created: {row[4]}")
        print("-" * 80)
