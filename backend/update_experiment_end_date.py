#!/usr/bin/env python3
"""
Update experiment end_date

Usage:
    python update_experiment_end_date.py <experiment_id> <new_end_date>
    
Example:
    python update_experiment_end_date.py 057d21d8-e3af-4116-90f5-497f05dd781f "2026-03-19 16:00:00"
"""

import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine


def update_experiment_end_date(experiment_id: str, new_end_date_str: str):
    """Update the end_date of an experiment"""
    
    from datetime import timezone
    
    # Parse the new end date - handle "2026/03/19 16:00" format
    try:
        # Try the specific format provided: 2026/03/19 16:00
        try:
            new_end_date = datetime.strptime(new_end_date_str, "%Y/%m/%d %H:%M")
            # Add timezone info (UTC)
            new_end_date = new_end_date.replace(tzinfo=timezone.utc)
        except ValueError:
            # Try other common formats
            for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S"]:
                try:
                    new_end_date = datetime.strptime(new_end_date_str, fmt)
                    new_end_date = new_end_date.replace(tzinfo=timezone.utc)
                    break
                except ValueError:
                    continue
            else:
                print(f"Error: Could not parse date '{new_end_date_str}'")
                print("Supported formats: YYYY/MM/DD HH:MM, YYYY-MM-DD HH:MM:SS")
                return False
    except Exception as e:
        print(f"Error parsing date: {e}")
        return False
    
    print(f"Updating experiment {experiment_id}")
    print(f"New end_date: {new_end_date}")
    
    with Session(engine) as session:
        # First, check if experiment exists and get current values
        result = session.execute(
            text("""
                SELECT id, name, status, end_date, start_date
                FROM experiments
                WHERE id = :experiment_id
            """),
            {"experiment_id": experiment_id}
        )
        row = result.fetchone()
        
        if not row:
            print(f"Error: Experiment with ID '{experiment_id}' not found")
            return False
        
        print(f"\nCurrent values:")
        print(f"  Name: {row[1]}")
        print(f"  Status: {row[2]}")
        print(f"  Current end_date: {row[3]}")
        print(f"  Start date: {row[4]}")
        
        # Update the end_date
        result = session.execute(
            text("""
                UPDATE experiments
                SET end_date = :new_end_date,
                    updated_at = NOW()
                WHERE id = :experiment_id
                RETURNING id, name, status, end_date, updated_at
            """),
            {
                "experiment_id": experiment_id,
                "new_end_date": new_end_date
            }
        )
        session.commit()
        
        row = result.fetchone()
        if row:
            print(f"\n✓ Successfully updated experiment:")
            print(f"  ID: {row[0]}")
            print(f"  Name: {row[1]}")
            print(f"  Status: {row[2]}")
            print(f"  New end_date: {row[3]}")
            print(f"  Updated at: {row[4]}")
            return True
        else:
            print("Error: Update failed")
            return False


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python update_experiment_end_date.py <experiment_id> <new_end_date>")
        print("Example: python update_experiment_end_date.py 057d21d8-e3af-4116-90f5-497f05dd781f '2026-03-19 16:00:00'")
        sys.exit(1)
    
    experiment_id = sys.argv[1]
    new_end_date = sys.argv[2]
    
    success = update_experiment_end_date(experiment_id, new_end_date)
    sys.exit(0 if success else 1)
