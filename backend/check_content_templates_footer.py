#!/usr/bin/env python3
"""
Script to check which content_templates include {preferences_url} and {unsubscribe_url} in their footers
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'yona-marketing', 'backend'))

from sqlalchemy import text
from app.db import engine


def check_content_templates():
    """Query content_templates table and analyze footer links"""
    
    try:
        with engine.connect() as conn:
            # Get all content_templates
            result = conn.execute(text("""
                SELECT id, campaign_type, brand_voice, subject_tpl, body_tpl
                FROM content_templates
                ORDER BY campaign_type, brand_voice
            """))
            
            templates = result.fetchall()
            
            print("=" * 100)
            print("CONTENT TEMPLATES - FOOTER LINKS ANALYSIS")
            print("=" * 100)
            print(f"\nTotal templates found: {len(templates)}\n")
            
            # Group by campaign_type
            campaign_types = {}
            for row in templates:
                template_id, campaign_type, brand_voice, subject_tpl, body_tpl = row
                if campaign_type not in campaign_types:
                    campaign_types[campaign_type] = []
                campaign_types[campaign_type].append({
                    'id': template_id,
                    'brand_voice': brand_voice,
                    'subject_tpl': subject_tpl,
                    'body_tpl': body_tpl
                })
            
            # Analyze each campaign type
            print("-" * 100)
            for campaign_type, templates_list in sorted(campaign_types.items()):
                print(f"\n📧 CAMPAIGN TYPE: {campaign_type}")
                print("-" * 100)
                
                for template in templates_list:
                    body = template['body_tpl'] or ''
                    subject = template['subject_tpl'] or ''
                    
                    # Check for various footer link patterns
                    has_preferences_url = '{preferences_url}' in body or '{{preferences_url}}' in body
                    has_unsubscribe_url = '{unsubscribe_url}' in body or '{{unsubscribe_url}}' in body
                    has_unsubscribe_link = 'unsubscribe' in body.lower()
                    
                    # Look for footer section
                    footer_section = ""
                    if '<footer' in body.lower():
                        footer_start = body.lower().find('<footer')
                        footer_section = body[footer_start:footer_start+500]
                    elif 'footer:' in body.lower():
                        footer_start = body.lower().find('footer:')
                        footer_section = body[footer_start:footer_start+500]
                    elif 'unsubscribe' in body.lower():
                        unsub_start = body.lower().find('unsubscribe')
                        footer_section = body[max(0, unsub_start-200):unsub_start+300]
                    
                    print(f"\n  Brand Voice: {template['brand_voice']}")
                    print(f"  Subject: {subject[:60]}...")
                    print(f"  Has {{preferences_url}}: {'✅ Yes' if has_preferences_url else '❌ No'}")
                    print(f"  Has {{unsubscribe_url}}: {'✅ Yes' if has_unsubscribe_url else '❌ No'}")
                    print(f"  Has 'unsubscribe' text: {'✅ Yes' if has_unsubscribe_link else '❌ No'}")
                    
                    if footer_section:
                        print(f"  Footer snippet: {footer_section[:200]}...")
            
            # Summary
            print("\n" + "=" * 100)
            print("SUMMARY")
            print("=" * 100)
            
            total_with_preferences = 0
            total_with_unsubscribe = 0
            
            for campaign_type, templates_list in campaign_types.items():
                for template in templates_list:
                    body = template['body_tpl'] or ''
                    if '{preferences_url}' in body or '{{preferences_url}}' in body:
                        total_with_preferences += 1
                    if '{unsubscribe_url}' in body or '{{unsubscribe_url}}' in body:
                        total_with_unsubscribe += 1
            
            print(f"\nTemplates with {{preferences_url}}: {total_with_preferences}/{len(templates)}")
            print(f"Templates with {{unsubscribe_url}}: {total_with_unsubscribe}/{len(templates)}")
            
            # List campaign types that DON'T have these links
            print("\nCampaign types MISSING {{preferences_url}}:")
            for campaign_type, templates_list in sorted(campaign_types.items()):
                has_pref = any('{preferences_url}' in (t['body_tpl'] or '') or '{{preferences_url}}' in (t['body_tpl'] or '') for t in templates_list)
                if not has_pref:
                    print(f"  - {campaign_type}")
            
            print("\nCampaign types MISSING {{unsubscribe_url}}:")
            for campaign_type, templates_list in sorted(campaign_types.items()):
                has_unsub = any('{unsubscribe_url}' in (t['body_tpl'] or '') or '{{unsubscribe_url}}' in (t['body_tpl'] or '') for t in templates_list)
                if not has_unsub:
                    print(f"  - {campaign_type}")
            
            conn.close()
            
    except Exception as e:
        print(f"\n❌ Error querying database: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    check_content_templates()
