"""Check all cart abandonment templates."""
import sys
sys.path.insert(0, '..')

from app.db import engine
from sqlalchemy import text

def check_templates():
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT campaign_type, brand_voice, subject_tpl, body_tpl 
            FROM content_templates
            WHERE campaign_type = 'cart_abandonment'
            ORDER BY brand_voice
        """))
        
        for row in result:
            campaign_type, brand_voice, subject_tpl, body_tpl = row
            print(f'=== {campaign_type.upper()} - {brand_voice.upper()} ===')
            print(f'Subject: {subject_tpl}')
            print()
            print(f'Body:')
            print(repr(body_tpl))
            print()
            print('-' * 80)
            print()

check_templates()
