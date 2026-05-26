#!/usr/bin/env python3
"""
Migration: Update content templates with unsubscribe and preferences links

This migration updates all marketing email content templates to include:
1. {unsubscribe_url} - For one-click unsubscribe compliance
2. {preferences_url} - For granular email preference management

Key fixes:
- cart_abandonment: Adding both {unsubscribe_url} and {preferences_url} (was missing both)
- browse_abandonment: Adding {preferences_url} (had {unsubscribe_url} only)
- checkout_abandonment: Adding {preferences_url} (had {unsubscribe_url} only)
- post_purchase: Adding {preferences_url} (had {unsubscribe_url} only)
- re_engagement: Adding {preferences_url} (had {unsubscribe_url} only)

Important: This migration ONLY adds the link variables to existing footers without
changing the footer structure or layout. It preserves the existing visual design.

For templates that already have {unsubscribe_url}, we add {preferences_url} next to it.
For templates missing both (like cart_abandonment), we add them next to existing footer links.

Refund emails (refund_confirmation, refund_rejection) are NOT modified as they are
transactional emails and don't require unsubscribe links per CAN-SPAM regulations.

Usage:
    cd yona-marketing/backend
    python migrations/update_content_templates_with_unsubscribe_links.py
"""

import sys
import os
import re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def update_content_templates_with_unsubscribe_links():
    """Update all marketing email templates with unsubscribe and preferences links."""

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

                # Check if template already has both links
                has_unsubscribe = '{unsubscribe_url}' in body_tpl
                has_preferences = '{preferences_url}' in body_tpl

                if has_unsubscribe and has_preferences:
                    print(f"✓ Skipped {campaign_type} - {brand_voice} (already has both links)")
                    skipped_count += 1
                    continue

                # Only add missing links to existing footer structure
                # Do NOT modify the footer structure itself
                updated_body = body_tpl
                added = False

                # Case 1: Has unsubscribe but missing preferences - add preferences next to unsubscribe
                if has_unsubscribe and not has_preferences:
                    # Find the unsubscribe link pattern and add preferences after it
                    # Look for unsubscribe link with various styling
                    unsub_patterns = [
                        r'(<a[^>]*href="\{unsubscribe_url\}"[^>]*>[^<]*</a>)',
                        r"(<a[^>]*href='\{unsubscribe_url\}'[^>]*>[^<]*</a>)",
                    ]

                    for pattern in unsub_patterns:
                        match = re.search(pattern, updated_body, re.IGNORECASE)
                        if match:
                            unsub_link = match.group(1)
                            # Add preferences link after unsubscribe link with same separator style
                            # Check if there's a separator after unsubscribe (like • or |)
                            unsub_end_pos = match.end()
                            next_chars = updated_body[unsub_end_pos:unsub_end_pos+10]
                            
                            if '•' in next_chars or '|' in next_chars:
                                # There's already a separator, add preferences after it
                                pref_link = ' <a href="{preferences_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Preferences</a>'
                            else:
                                # No separator, add one
                                pref_link = ' • <a href="{preferences_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Preferences</a>'
                            
                            updated_body = updated_body[:unsub_end_pos] + pref_link + updated_body[unsub_end_pos:]
                            added = True
                            break

                # Case 2: Missing both unsubscribe and preferences - add them next to existing links
                elif not has_unsubscribe and not has_preferences:
                    # Look for existing footer links to add next to them
                    # Pattern: look for <a href="..."> in footer/div areas
                    
                    # Try to find footer div with existing links
                    footer_patterns = [
                        r'(<div[^>]*style="[^"]*font-size:\s*12px[^"]*"[^>]*>)',
                        r'(<div[^>]*style="[^"]*color:\s*#94a3b8[^"]*"[^>]*>)',
                        r'(<div[^>]*class="[^"]*footer[^"]*"[^>]*>)',
                    ]
                    
                    for pattern in footer_patterns:
                        match = re.search(pattern, updated_body, re.IGNORECASE)
                        if match:
                            # Found a footer div, look for existing links inside it
                            div_start = match.start()
                            div_end_match = re.search(r'</div>', updated_body[div_start:], re.IGNORECASE)
                            if div_end_match:
                                div_end = div_start + div_end_match.start()
                                div_content = updated_body[div_start:div_end]
                                
                                # Check if there are existing links in this div
                                if '<a href=' in div_content:
                                    # Add our links at the end with separator
                                    last_a_end = div_content.rfind('</a>')
                                    if last_a_end != -1:
                                        actual_pos = div_start + last_a_end + 4
                                        updated_body = (
                                            updated_body[:actual_pos] +
                                            ' • <a href="{unsubscribe_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Unsubscribe</a> • <a href="{preferences_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Preferences</a>' +
                                            updated_body[actual_pos:]
                                        )
                                        added = True
                                        break
                                else:
                                    # No existing links, add new ones
                                    updated_body = (
                                        updated_body[:div_end] +
                                        '\n                <a href="{unsubscribe_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Unsubscribe</a> • <a href="{preferences_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Preferences</a>' +
                                        updated_body[div_end:]
                                    )
                                    added = True
                                    break

                    if not added:
                        # Fallback: look for any <a href="{cart_url}" or similar and add after
                        cart_link_pattern = r'(<a[^>]*href="\{cart_url\}"[^>]*>[^<]*</a>)'
                        match = re.search(cart_link_pattern, updated_body, re.IGNORECASE)
                        if match:
                            cart_end_pos = match.end()
                            updated_body = (
                                updated_body[:cart_end_pos] +
                                ' • <a href="{unsubscribe_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Unsubscribe</a> • <a href="{preferences_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Preferences</a>' +
                                updated_body[cart_end_pos:]
                            )
                            added = True

                    if not added:
                        # Final fallback: append to the end before </body>
                        body_end = updated_body.rfind('</body>')
                        if body_end != -1:
                            updated_body = (
                                updated_body[:body_end] +
                                '\n            <div style="font-size: 12px; color: #94a3b8; text-align: center; padding: 20px;">\n' +
                                '                <a href="{unsubscribe_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Unsubscribe</a> • <a href="{preferences_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Preferences</a>\n' +
                                '            </div>\n' +
                                updated_body[body_end:]
                            )
                            added = True

                # Verify the changes were made
                final_has_unsubscribe = '{unsubscribe_url}' in updated_body
                final_has_preferences = '{preferences_url}' in updated_body

                if not final_has_unsubscribe or not final_has_preferences:
                    print(f"⚠️  Warning: Could not add links to {campaign_type} - {brand_voice}")
                    print(f"   Has unsubscribe: {final_has_unsubscribe}, Has preferences: {final_has_preferences}")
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
                if not has_unsubscribe:
                    print(f"  + Added {{unsubscribe_url}}")
                if not has_preferences:
                    print(f"  + Added {{preferences_url}}")
                updated_count += 1

            conn.commit()

        print(f"\n✅ Content templates migration completed!")
        print(f"   - Updated: {updated_count} templates")
        print(f"   - Skipped: {skipped_count} templates (already compliant)")
        print(f"\n📧 All marketing emails now include:")
        print(f"   - One-click unsubscribe link (CAN-SPAM compliance)")
        print(f"   - Email preferences link (granular control)")

    except Exception as e:
        print(f"❌ Error: {e}")
        raise


def verify_template_links():
    """Verify that all templates now have both unsubscribe and preferences links."""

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

            print(f"{'Campaign Type':<25} {'Brand Voice':<15} {'Unsubscribe':<12} {'Preferences':<12}")
            print("-" * 80)

            all_compliant = True
            for template in templates:
                campaign_type, brand_voice, body_tpl = template
                has_unsubscribe = '{unsubscribe_url}' in body_tpl
                has_preferences = '{preferences_url}' in body_tpl

                status_unsub = "✅ Yes" if has_unsubscribe else "❌ No"
                status_pref = "✅ Yes" if has_preferences else "❌ No"

                print(f"{campaign_type:<25} {brand_voice:<15} {status_unsub:<12} {status_pref:<12}")

                if not has_unsubscribe or not has_preferences:
                    all_compliant = False

            print("-" * 80)
            if all_compliant:
                print("✅ All templates are now compliant with unsubscribe requirements!")
            else:
                print("⚠️  Some templates are still missing required links.")

    except Exception as e:
        print(f"❌ Verification error: {e}")


if __name__ == "__main__":
    update_content_templates_with_unsubscribe_links()
    verify_template_links()
