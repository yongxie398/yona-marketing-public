#!/usr/bin/env python3
"""
Test script to check the actual template content.
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from app.db import engine

async def test_template_content():
    with engine.connect() as conn:
        # Get all templates for browse_abandonment
        result = conn.execute(text("""
            SELECT id, campaign_type, brand_voice, subject_tpl, body_tpl
            FROM content_templates
            WHERE campaign_type = 'browse_abandonment'
            ORDER BY brand_voice
        """))
        
        print("Content templates for browse_abandonment:")
        print("=" * 60)
        
        for row in result:
            print(f"\nBrand Voice: {row[2].upper()}")
            print("-" * 40)
            print(f"Subject: {row[3]}")
            print(f"\nBody:\n{row[4]}")
            print("=" * 60)

if __name__ == "__main__":
    asyncio.run(test_template_content())
