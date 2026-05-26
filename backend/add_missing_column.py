"""
Add missing days_since_last_order column to customers table
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session


def add_column():
    """Add the missing column"""
    print("Adding days_since_last_order column to customers table...")
    
    with Session(engine) as session:
        try:
            # Check if column exists
            result = session.execute(
                text("""
                    SELECT column_name 
                    FROM information_schema.columns 
                    WHERE table_name = 'customers' 
                    AND column_name = 'days_since_last_order'
                """)
            )
            if result.fetchone():
                print("Column already exists!")
            else:
                # Add the column
                session.execute(
                    text("""
                        ALTER TABLE customers 
                        ADD COLUMN days_since_last_order INTEGER DEFAULT 999
                    """)
                )
                session.commit()
                print("✅ Column added successfully!")
            
            # Update the test customer to have a high value (no recent purchase)
            session.execute(
                text("""
                    UPDATE customers 
                    SET days_since_last_order = 999 
                    WHERE id = '0c0aaf31-57ac-4e71-bca8-05820a31ec1c'
                """)
            )
            session.commit()
            print("✅ Test customer updated with days_since_last_order = 999")
            
        except Exception as e:
            print(f"❌ Error: {e}")
            session.rollback()
            raise


if __name__ == "__main__":
    add_column()
