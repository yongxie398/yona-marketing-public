#!/usr/bin/env python3
"""Add re_engagement content templates with contact link in footer"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_re_engagement_content_templates():
    """Add re_engagement content templates with proper footer including contact link."""

    # Re-engagement templates for all brand voices
    templates = [
        {
            "campaign_type": "re_engagement",
            "brand_voice": "minimal",
            "subject_tpl": "New arrivals at {store_name}",
            "body_tpl": """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>New Arrivals from {store_name}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a;">
  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
  </div>

  <div style="padding: 0 20px;">
    <h2 style="font-size: 24px; margin-bottom: 10px; font-weight: 500;">A long time no see...</h2>
    <p style="font-size: 16px; font-weight: 600;">Hi {first_name},</p>
    <p style="font-size: 15px; color: #444; line-height: 1.6;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 20px; text-align: center;">Newly Curated for You</p>
    {new_arrivals_grid}
  </div>

  <div style="text-align: center; padding: 20px 0 40px 0;">
    <a href="{explore_all_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Explore the Collection
    </a>
  </div>

  <div style="text-align: center; font-size: 12px; color: #bbb; border-top: 1px solid #eee; padding: 20px;">
    <p style="margin: 0;">
      <a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a>
      •
      <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a>
      •
      <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a>
    </p>
  </div>
</div>
</body>
</html>"""
        },
        {
            "campaign_type": "re_engagement",
            "brand_voice": "friendly",
            "subject_tpl": "We've missed you, {first_name}! 💙",
            "body_tpl": """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>We've Missed You from {store_name}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a;">
  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
  </div>

  <div style="padding: 0 20px;">
    <h2 style="font-size: 24px; margin-bottom: 10px; font-weight: 500;">A long time no see...</h2>
    <p style="font-size: 16px; font-weight: 600;">Hi {first_name},</p>
    <p style="font-size: 15px; color: #444; line-height: 1.6;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 20px; text-align: center;">Newly Curated for You</p>
    {new_arrivals_grid}
  </div>

  <div style="text-align: center; padding: 20px 0 40px 0;">
    <a href="{explore_all_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Explore the Collection
    </a>
  </div>

  <div style="text-align: center; font-size: 12px; color: #bbb; border-top: 1px solid #eee; padding: 20px;">
    <p style="margin: 0;">
      <a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a>
      •
      <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a>
      •
      <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a>
    </p>
  </div>
</div>
</body>
</html>"""
        },
        {
            "campaign_type": "re_engagement",
            "brand_voice": "professional",
            "subject_tpl": "We Value Your Business - {store_name}",
            "body_tpl": """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Exclusive Collection from {store_name}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a;">
  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
  </div>

  <div style="padding: 0 20px;">
    <h2 style="font-size: 24px; margin-bottom: 10px; font-weight: 500;">A long time no see...</h2>
    <p style="font-size: 16px; font-weight: 600;">Hi {first_name},</p>
    <p style="font-size: 15px; color: #444; line-height: 1.6;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 20px; text-align: center;">Newly Curated for You</p>
    {new_arrivals_grid}
  </div>

  <div style="text-align: center; padding: 20px 0 40px 0;">
    <a href="{explore_all_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Explore the Collection
    </a>
  </div>

  <div style="text-align: center; font-size: 12px; color: #bbb; border-top: 1px solid #eee; padding: 20px;">
    <p style="margin: 0;">
      <a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a>
      •
      <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a>
      •
      <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a>
    </p>
  </div>
</div>
</body>
</html>"""
        },
        {
            "campaign_type": "re_engagement",
            "brand_voice": "playful",
            "subject_tpl": "Where have you been, {first_name}? 😢",
            "body_tpl": """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Come Back to {store_name}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a;">
  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
  </div>

  <div style="padding: 0 20px;">
    <h2 style="font-size: 24px; margin-bottom: 10px; font-weight: 500;">A long time no see...</h2>
    <p style="font-size: 16px; font-weight: 600;">Hi {first_name},</p>
    <p style="font-size: 15px; color: #444; line-height: 1.6;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 20px; text-align: center;">Newly Curated for You</p>
    {new_arrivals_grid}
  </div>

  <div style="text-align: center; padding: 20px 0 40px 0;">
    <a href="{explore_all_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Explore the Collection
    </a>
  </div>

  <div style="text-align: center; font-size: 12px; color: #bbb; border-top: 1px solid #eee; padding: 20px;">
    <p style="margin: 0;">
      <a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a>
      •
      <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a>
      •
      <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a>
    </p>
  </div>
</div>
</body>
</html>"""
        }
    ]

    try:
        with engine.connect() as conn:
            for template in templates:
                # Check if template already exists
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = :campaign_type
                    AND brand_voice = :brand_voice
                """), {
                    "campaign_type": template["campaign_type"],
                    "brand_voice": template["brand_voice"]
                })

                existing = result.fetchone()

                if existing:
                    # Update existing template
                    conn.execute(text("""
                        UPDATE content_templates
                        SET subject_tpl = :subject_tpl,
                            body_tpl = :body_tpl
                        WHERE id = :id
                    """), {
                        "id": existing[0],
                        "subject_tpl": template["subject_tpl"],
                        "body_tpl": template["body_tpl"]
                    })
                    print(f"✓ Updated {template['campaign_type']} - {template['brand_voice']}")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO content_templates
                        (id, campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES (gen_random_uuid(), :campaign_type, :brand_voice, :subject_tpl, :body_tpl)
                    """), template)
                    print(f"✓ Added {template['campaign_type']} - {template['brand_voice']}")

                conn.commit()

        print("\n✅ Re-engagement content templates added/updated successfully!")
        print("   - All 4 brand voices: Professional, Friendly, Minimal, Playful")
        print("   - Footer includes Contact, Help, and Unsubscribe links")

    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    add_re_engagement_content_templates()
