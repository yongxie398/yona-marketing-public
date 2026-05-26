"""
Migration: Update checkout_abandonment subject lines to be distinct from cart_abandonment

This migration updates only the subject_tpl for checkout_abandonment content templates
to ensure they are clearly distinguishable from cart_abandonment subjects.

Before (problematic overlaps):
  - minimal:      "Complete your order"  vs cart "Your cart is waiting"
  - friendly:     "You're almost there! Complete your order 💙"  vs cart "You left something behind, {first_name}!"
  - playful:      "Don't leave your items behind! 🛒✨"  vs cart "{first_name}, your cart misses you!"
  - professional: "Complete Your Order - Secure Checkout"  vs cart "Complete Your Order - {first_name}"

After (clearly distinct):
  - minimal:      "Your checkout is incomplete"
  - friendly:     "You're almost there, {first_name}! 💙"
  - playful:      "So close! Finish checking out? 🛒✨"
  - professional: "Your Checkout Awaits - Items Reserved"

Usage:
    cd yona-marketing/backend
    python migrations/update_checkout_abandonment_subjects.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text


def get_subject_templates() -> dict:
    return {
        "minimal": "Your checkout is incomplete",
        "friendly": "You're almost there, {first_name}! 💙",
        "playful": "So close! Finish checking out? 🛒✨",
        "professional": "Your Checkout Awaits - Items Reserved"
    }


def update_subject_templates():
    subject_templates = get_subject_templates()

    with engine.connect() as conn:
        print("Updating checkout_abandonment subject templates...")

        for brand_voice, subject_tpl in subject_templates.items():
            try:
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = 'checkout_abandonment'
                    AND brand_voice = :brand_voice
                """), {"brand_voice": brand_voice})

                existing = result.fetchone()

                if existing:
                    conn.execute(text("""
                        UPDATE content_templates
                        SET subject_tpl = :subject_tpl
                        WHERE campaign_type = 'checkout_abandonment'
                        AND brand_voice = :brand_voice
                    """), {
                        "subject_tpl": subject_tpl,
                        "brand_voice": brand_voice
                    })
                    print(f"  ✓ Updated checkout_abandonment/{brand_voice}: {subject_tpl}")
                else:
                    print(f"  ⚠ No checkout_abandonment/{brand_voice} template found — skipping")

                conn.commit()

            except Exception as e:
                print(f"  ✗ Error with checkout_abandonment/{brand_voice}: {e}")
                conn.rollback()

    print("\n✓ Subject templates updated successfully!")


if __name__ == "__main__":
    update_subject_templates()

    print("\n" + "="*60)
    print("Checkout Abandonment Subject Migration Completed!")
    print("="*60)
    print("\nNew subjects:")
    for brand_voice, subject in get_subject_templates().items():
        print(f"  {brand_voice}: {subject}")
