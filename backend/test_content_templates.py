#!/usr/bin/env python3
"""
Test script to check content_templates in database.
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from app.db import engine

async def test_content_templates():
    with engine.connect() as conn:
        # Check content_templates for browse_abandonment
        result = conn.execute(text("""
            SELECT id, campaign_type, brand_voice, subject_tpl, body_tpl
            FROM content_templates
            WHERE campaign_type = 'browse_abandonment'
        """))
        
        print("Content templates for browse_abandonment:")
        for row in result:
            print(f"\n  ID: {row[0]}")
            print(f"  Campaign Type: {row[1]}")
            print(f"  Brand Voice: {row[2]}")
            print(f"  Subject Template: {row[3][:100] if row[3] else 'None'}...")
            print(f"  Body Template (first 200 chars): {row[4][:200] if row[4] else 'None'}...")

if __name__ == "__main__":
    asyncio.run(test_content_templates())
