#!/usr/bin/env python3
"""Update re_engagement content templates to use {explore_all_url} variable instead of hardcoded {store_url}/collections/all"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def update_re_engagement_explore_url():
    old_href = '{store_url}/collections/all'
    new_href = '{explore_all_url}'

    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT id, brand_voice, body_tpl FROM content_templates
                WHERE campaign_type = 're_engagement'
            """))

            rows = result.fetchall()
            if not rows:
                print("No re_engagement templates found.")
                return

            updated = 0
            for row in rows:
                template_id, brand_voice, body_tpl = row
                if old_href in body_tpl and 'Explore the Collection' in body_tpl:
                    new_body = body_tpl.replace(
                        f'href="{old_href}"',
                        f'href="{new_href}"'
                    )
                    conn.execute(text("""
                        UPDATE content_templates
                        SET body_tpl = :body_tpl
                        WHERE id = :id
                    """), {
                        "id": template_id,
                        "body_tpl": new_body
                    })
                    print(f"Updated {brand_voice} template: replaced {old_href} with {new_href}")
                    updated += 1
                else:
                    print(f"Skipped {brand_voice} template: no hardcoded URL found or already updated")

            conn.commit()
            print(f"\nUpdated {updated} template(s) successfully!")

    except Exception as e:
        print(f"Error: {e}")
        raise


if __name__ == "__main__":
    update_re_engagement_explore_url()
