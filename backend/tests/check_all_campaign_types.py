"""Check all campaign types in database."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text

def check_campaign_types():
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT DISTINCT campaign_type, COUNT(*) as count
            FROM content_templates
            GROUP BY campaign_type
            ORDER BY campaign_type
        """))
        
        print("Campaign types in database:")
        print("-" * 40)
        for row in result:
            campaign_type, count = row
            print(f"  {campaign_type}: {count} templates")

check_campaign_types()
