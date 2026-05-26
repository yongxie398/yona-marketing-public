#!/usr/bin/env python3
"""Check content_templates for unsubscribe links"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ''))

from app.db import engine
from sqlalchemy import text

with engine.connect() as conn:
    result = conn.execute(text('''
        SELECT campaign_type, brand_voice, body_tpl
        FROM content_templates
        WHERE campaign_type = 'checkout_abandonment'
        ORDER BY brand_voice
    '''))

    for row in result:
        campaign_type, brand_voice, body_tpl = row
        print(f'=== {campaign_type} - {brand_voice} ===')
        has_unsub = '{unsubscribe_url}' in body_tpl
        has_pref = '{preferences_url}' in body_tpl
        print(f'Has unsubscribe_url: {has_unsub}')
        print(f'Has preferences_url: {has_pref}')
        # Print footer section only (last 800 chars)
        print('\nFooter section (last 800 chars):')
        print(body_tpl[-800:])
        print('\n' + '='*60 + '\n')
