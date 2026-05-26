#!/usr/bin/env python3
"""
Migration: Add help links to email footers

This migration adds help center links to all marketing email content templates.
The help link is added to the existing footer structure alongside unsubscribe
and preferences links.

Usage:
    cd yona-marketing/backend
    python migrations/add_help_links_to_email_footers.py
"""

import sys
import os
import re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_help_links_to_email_footers():
    """Add help center links to all marketing email templates."""

    try:
        with engine.connect() as conn:
            # Get all marketing email templates (excluding refund emails)
            result = conn.execute(text("""
                SELECT id, campaign_type, brand_voice, body_tpl
                FROM content_templates
                WHERE campaign_type IN (
                    'cart_abandonment',
                    'browse_abandonment',
                    'checkout_abandonment',
                    'post_purchase',
                    're_engagement'
                )
                ORDER BY campaign_type, brand_voice
            """))

            templates = result.fetchall()
            updated_count = 0
            skipped_count = 0

            for template in templates:
                template_id, campaign_type, brand_voice, body_tpl = template

                # Check if template already has help link
                has_help_link = '{help_url}' in body_tpl or 'help' in body_tpl.lower() and 'href=' in body_tpl.lower()

                if has_help_link:
                    print(f"✓ Skipped {campaign_type} - {brand_voice} (already has help link)")
                    skipped_count += 1
                    continue

                # Only add help link to existing footer structure
                updated_body = body_tpl
                added = False

                # Look for the footer div with existing links
                # Pattern: Find div with font-size: 12px and color: #94a3b8 (footer styling)
                footer_patterns = [
                    r'(<div[^>]*style="[^"]*font-size:\s*12px[^"]*"[^>]*>)',
                    r'(<div[^>]*style="[^"]*color:\s*#94a3b8[^"]*"[^>]*>)',
                ]

                for pattern in footer_patterns:
                    match = re.search(pattern, updated_body, re.IGNORECASE)
                    if match:
                        # Found footer div, now find the last </a> tag in it
                        div_start = match.start()
                        div_end_match = re.search(r'</div>', updated_body[div_start:], re.IGNORECASE)
                        if div_end_match:
                            div_end = div_start + div_end_match.start()
                            div_content = updated_body[div_start:div_end]

                            # Check if there are existing links
                            if '<a href=' in div_content:
                                # Add help link after the last link
                                last_a_end = div_content.rfind('</a>')
                                if last_a_end != -1:
                                    actual_pos = div_start + last_a_end + 4
                                    # Check if there's already a separator
                                    next_chars = updated_body[actual_pos:actual_pos+10]
                                    if '•' in next_chars or '|' in next_chars:
                                        help_link = ' <a href="{help_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Help</a>'
                                    else:
                                        help_link = ' • <a href="{help_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Help</a>'

                                    updated_body = (
                                        updated_body[:actual_pos] +
                                        help_link +
                                        updated_body[actual_pos:]
                                    )
                                    added = True
                                    break

                if not added:
                    # Fallback: look for unsubscribe link and add help before it
                    unsub_pattern = r'(<a[^>]*href="\{unsubscribe_url\}"[^>]*>[^<]*</a>)'
                    match = re.search(unsub_pattern, updated_body, re.IGNORECASE)
                    if match:
                        unsub_start = match.start()
                        help_link = '<a href="{help_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Help</a> • '
                        updated_body = updated_body[:unsub_start] + help_link + updated_body[unsub_start:]
                        added = True

                # Verify the change was made
                final_has_help = '{help_url}' in updated_body

                if not final_has_help:
                    print(f"⚠️  Warning: Could not add help link to {campaign_type} - {brand_voice}")
                    continue

                # Update the template
                conn.execute(text("""
                    UPDATE content_templates
                    SET body_tpl = :body_tpl
                    WHERE id = :id
                """), {
                    "id": template_id,
                    "body_tpl": updated_body
                })

                print(f"✓ Updated {campaign_type} - {brand_voice}")
                print(f"  + Added {{help_url}} link")
                updated_count += 1

            conn.commit()

        print(f"\n✅ Help links migration completed!")
        print(f"   - Updated: {updated_count} templates")
        print(f"   - Skipped: {skipped_count} templates (already had help link)")
        print(f"\n📧 All marketing emails now include help center links!")

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        raise


def verify_help_links():
    """Verify that all templates now have help links."""

    print("\n🔍 Verification Report:")
    print("-" * 80)

    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT campaign_type, brand_voice, body_tpl
                FROM content_templates
                WHERE campaign_type IN (
                    'cart_abandonment',
                    'browse_abandonment',
                    'checkout_abandonment',
                    'post_purchase',
                    're_engagement'
                )
                ORDER BY campaign_type, brand_voice
            """))

            templates = result.fetchall()

            print(f"{'Campaign Type':<25} {'Brand Voice':<15} {'Help Link':<12}")
            print("-" * 80)

            all_have_help = True
            for template in templates:
                campaign_type, brand_voice, body_tpl = template
                has_help = '{help_url}' in body_tpl

                status = "✅ Yes" if has_help else "❌ No"
                print(f"{campaign_type:<25} {brand_voice:<15} {status:<12}")

                if not has_help:
                    all_have_help = False

            print("-" * 80)
            if all_have_help:
                print("✅ All templates now have help center links!")
            else:
                print("⚠️  Some templates are still missing help links.")

    except Exception as e:
        print(f"❌ Verification error: {e}")


if __name__ == "__main__":
    add_help_links_to_email_footers()
    verify_help_links()
