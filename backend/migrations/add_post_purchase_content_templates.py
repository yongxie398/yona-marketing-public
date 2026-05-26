#!/usr/bin/env python3
"""Add post_purchase content templates to content_templates table"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_post_purchase_content_templates():
    """Add post_purchase content templates for different brand voices"""
    
    templates = [
        {
            "campaign_type": "post_purchase",
            "brand_voice": "friendly",
            "subject_tpl": "Thanks for your purchase, {customer_name}! 🎉",
            "body_tpl": """Hi {customer_name},

{ai_generated_body}

Thanks for being part of our community!

Best,
The {store_name} Team"""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "professional",
            "subject_tpl": "Thank you for your recent purchase",
            "body_tpl": """Dear {customer_name},

{ai_generated_body}

We appreciate your business.

Sincerely,
{store_name} Customer Service"""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "playful",
            "subject_tpl": "You rock, {customer_name}! 🎊",
            "body_tpl": """Hey {customer_name}! 👋

{ai_generated_body}

Stay awesome!

✌️ The {store_name} Crew"""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "minimal",
            "subject_tpl": "Thanks for your order",
            "body_tpl": """Hi {customer_name},

{ai_generated_body}

Thanks,
{store_name}"""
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
                    print(f"✓ Updated content template: {template['campaign_type']} - {template['brand_voice']}")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO content_templates
                        (id, campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES (gen_random_uuid(), :campaign_type, :brand_voice, :subject_tpl, :body_tpl)
                    """), template)
                    print(f"✓ Added content template: {template['campaign_type']} - {template['brand_voice']}")
                
                conn.commit()
        
        print("\n✅ Post-purchase content templates added successfully!")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    add_post_purchase_content_templates()
