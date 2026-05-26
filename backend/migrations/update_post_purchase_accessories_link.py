#!/usr/bin/env python3
"""Update post_purchase content template to use accessories_collection_url variable"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def update_post_purchase_accessories_link():
    """Update post_purchase template to use accessories_collection_url instead of hardcoded URL"""
    
    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT id, brand_voice, body_tpl 
                FROM content_templates 
                WHERE campaign_type = 'post_purchase'
            """))
            
            rows = result.fetchall()
            if not rows:
                print("⚠️  No post_purchase content template found")
                return
            
            updated_count = 0
            for row in rows:
                template_id = row[0]
                brand_voice = row[1]
                body_tpl = row[2]
                
                if '{accessories_collection_url}' in body_tpl:
                    print(f"ℹ️  {brand_voice}: already uses {{accessories_collection_url}}")
                    continue
                
                if '{store_url}/collections/all' not in body_tpl:
                    print(f"ℹ️  {brand_voice}: no hardcoded URL found")
                    continue
                
                updated_body = body_tpl.replace(
                    'href="{store_url}/collections/all"',
                    'href="{accessories_collection_url}"',
                    1
                )
                
                if updated_body != body_tpl:
                    conn.execute(text("""
                        UPDATE content_templates 
                        SET body_tpl = :body_tpl
                        WHERE id = :id
                    """), {
                        "id": template_id,
                        "body_tpl": updated_body
                    })
                    
                    conn.commit()
                    print(f"✅ Updated {brand_voice} template (ID: {template_id})")
                    updated_count += 1
                else:
                    print(f"⚠️  {brand_voice}: replacement had no effect")
            
            print(f"\n✅ Updated {updated_count} template(s) successfully!")
                
    except Exception as e:
        print(f"❌ Error updating template: {e}")
        raise


if __name__ == "__main__":
    update_post_purchase_accessories_link()
