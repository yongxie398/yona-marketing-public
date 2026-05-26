#!/usr/bin/env python3
"""
Run all V2 migrations in the correct order.

This is the ONLY script that should be used for template migrations.
It runs the V2 migrations that contain the correct "Gilded Pen" aesthetic templates.

Usage:
    cd yona-marketing/backend
    python migrations/run_v2_migrations.py
"""

import subprocess
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

migrations = [
    # Cart abandonment - AI prompts first, then content templates
    ("Cart Abandonment AI Prompts", "migrations/update_cart_abandonment_ai_prompts_v2.py"),
    ("Cart Abandonment Content Templates", "migrations/update_cart_abandonment_content_templates_v2.py"),
    # Browse abandonment - AI prompts first, then content templates
    ("Browse Abandonment AI Prompts", "migrations/update_browse_abandonment_ai_prompts_v2.py"),
    ("Browse Abandonment Content Templates", "migrations/update_browse_abandonment_content_templates_v2.py"),
]


def run_migration(name: str, path: str) -> bool:
    """Run a single migration and return success status."""
    print(f"\n{'='*70}")
    print(f"Running: {name}")
    print(f"File: {path}")
    print('='*70)

    try:
        result = subprocess.run(
            [sys.executable, path],
            capture_output=False,
            text=True,
            check=False
        )

        if result.returncode != 0:
            print(f"❌ Migration failed: {name}")
            return False

        print(f"✅ {name} completed successfully")
        return True

    except Exception as e:
        print(f"❌ Error running {name}: {e}")
        return False


def main():
    """Run all V2 migrations."""
    print("="*70)
    print("V2 TEMPLATE MIGRATIONS")
    print("="*70)
    print("\nThis script runs all V2 migrations in the correct order.")
    print("These migrations contain the 'Gilded Pen' aesthetic templates.")
    print("\nOld conflicting migrations have been archived to prevent overwriting.")
    print("="*70)

    failed = []

    for name, path in migrations:
        if not run_migration(name, path):
            failed.append(name)

    print("\n" + "="*70)
    print("MIGRATION SUMMARY")
    print("="*70)

    if failed:
        print(f"\n❌ {len(failed)} migration(s) failed:")
        for name in failed:
            print(f"   - {name}")
        print("\nPlease check the errors above and try again.")
        sys.exit(1)
    else:
        print(f"\n✅ All {len(migrations)} migrations completed successfully!")
        print("\nTemplates updated:")
        print("   - Cart abandonment: AI prompts + HTML content templates")
        print("   - Browse abandonment: AI prompts + HTML content templates")
        print("\nKey features:")
        print("   - 'Hi {first_name}' personalized greeting")
        print("   - 'Gilded Pen' aesthetic with light-grey dashed-border card")
        print("   - Pill-shaped black CTA buttons")
        print("   - Goal-oriented AI prompts (no greetings/closings)")
        print("\n" + "="*70)


if __name__ == "__main__":
    main()
