import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

with Session(engine) as session:
    # Get recent campaign executions
    result = session.execute(
        text('''SELECT id, status, scheduled_at, executed_at, campaign_type, error_message
                FROM campaign_execution
                WHERE store_id = :store_id
                ORDER BY created_at DESC
                LIMIT 5'''),
        {'store_id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'}
    )
    rows = result.fetchall()
    print("Recent campaign executions:")
    for row in rows:
        print(f"  ID: {row[0]}")
        print(f"  Status: {row[1]}")
        print(f"  Scheduled At: {row[2]}")
        print(f"  Executed At: {row[3]}")
        print(f"  Campaign Type: {row[4]}")
        print(f"  Error: {row[5]}")
        print()
