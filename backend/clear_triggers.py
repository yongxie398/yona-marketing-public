"""
Clear campaign triggers for testing
"""

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


def clear_triggers():
    """Clear campaign triggers for the customer"""
    print("Clearing campaign triggers...")
    
    with Session(engine) as session:
        result = session.execute(
            text("""
                DELETE FROM campaign_triggers
                WHERE customer_id = :customer_id
                AND store_id = :store_id
            """),
            {"customer_id": CUSTOMER_ID, "store_id": STORE_ID}
        )
        session.commit()
        print(f"✅ Deleted {result.rowcount} campaign triggers")


if __name__ == "__main__":
    clear_triggers()
