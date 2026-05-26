#!/usr/bin/env python3
"""Check experiment status"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

experiment_id = "057d21d8-e3af-4116-90f5-497f05dd781f"

with Session(engine) as session:
    result = session.execute(
        text("SELECT id, name, status, end_date, start_date, updated_at FROM experiments WHERE id = :id"),
        {"id": experiment_id}
    )
    row = result.fetchone()
    if row:
        print("Experiment Details:")
        print(f"  ID: {row[0]}")
        print(f"  Name: {row[1]}")
        print(f"  Status: {row[2]}")
        print(f"  End Date: {row[3]}")
        print(f"  Start Date: {row[4]}")
        print(f"  Updated At: {row[5]}")
        
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        end_date = row[3]
        
        if end_date:
            is_expired = now > end_date
            print(f"\n  Current Time (UTC): {now}")
            print(f"  Is Expired: {is_expired}")
    else:
        print("Experiment not found")
