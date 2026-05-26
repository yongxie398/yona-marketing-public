"""
Check ai_contexts table schema
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

with Session(engine) as session:
    # Get column names
    result = session.execute(
        text("""
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_name = 'ai_contexts'
            ORDER BY ordinal_position
        """)
    )
    
    print("ai_contexts table columns:")
    print("=" * 60)
    for row in result:
        print(f"{row[0]}: {row[1]}")
    
    # Get sample data
    print("\n" + "=" * 60)
    print("Sample data (first row):")
    print("=" * 60)
    
    result = session.execute(
        text("SELECT * FROM ai_contexts LIMIT 1")
    )
    
    row = result.fetchone()
    if row:
        columns = result.keys()
        for col, val in zip(columns, row):
            print(f"{col}: {val}")
    else:
        print("No data in table")
