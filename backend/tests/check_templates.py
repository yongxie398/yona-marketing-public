"""Check actual templates in database."""
import asyncio
import sys
sys.path.insert(0, '..')

from app.db import engine
from sqlalchemy import text

def check_templates():
    with engine.connect() as conn:
        # Check friendly cart abandonment template
        result = conn.execute(text("""
            SELECT subject_tpl, body_tpl FROM content_templates
            WHERE campaign_type = 'cart_abandonment' AND brand_voice = 'friendly'
        """))
        row = result.fetchone()
        print('=== CART ABANDONMENT - FRIENDLY ===')
        print('Subject:', row[0] if row else 'N/A')
        print()
        print('Body:')
        print(repr(row[1]) if row else 'N/A')
        print()
        
        # Check professional cart abandonment template
        result = conn.execute(text("""
            SELECT subject_tpl, body_tpl FROM content_templates
            WHERE campaign_type = 'cart_abandonment' AND brand_voice = 'professional'
        """))
        row = result.fetchone()
        print('=== CART ABANDONMENT - PROFESSIONAL ===')
        print('Subject:', row[0] if row else 'N/A')
        print()
        print('Body:')
        print(repr(row[1]) if row else 'N/A')

check_templates()
