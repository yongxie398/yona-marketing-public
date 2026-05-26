"""
Run the Shopify expiring token schema migration on local and/or Supabase databases.

Adds 3 new columns to the stores table:
- shopify_access_token_expires_at TIMESTAMP WITH TIME ZONE
- shopify_refresh_token VARCHAR(500)
- shopify_refresh_token_expires_at TIMESTAMP WITH TIME ZONE

Usage:
    # Run on local database only
    python migrations/run_expiring_token_migration.py --target local

    # Run on Supabase production database only
    python migrations/run_expiring_token_migration.py --target supabase

    # Run on both
    python migrations/run_expiring_token_migration.py --target both

    # Verify only (no changes)
    python migrations/run_expiring_token_migration.py --target local --verify-only
"""

import os
import sys
import argparse
import logging

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

MIGRATION_SQL = """
ALTER TABLE stores
ADD COLUMN IF NOT EXISTS shopify_access_token_expires_at TIMESTAMP WITH TIME ZONE,
ADD COLUMN IF NOT EXISTS shopify_refresh_token VARCHAR(500),
ADD COLUMN IF NOT EXISTS shopify_refresh_token_expires_at TIMESTAMP WITH TIME ZONE;
"""

COMMENT_SQL = """
COMMENT ON COLUMN stores.shopify_access_token_expires_at IS 'Expiration time of the Shopify expiring offline access token';
COMMENT ON COLUMN stores.shopify_refresh_token IS 'Refresh token for obtaining new Shopify expiring offline access tokens';
COMMENT ON COLUMN stores.shopify_refresh_token_expires_at IS 'Expiration time of the Shopify refresh token (90 days from issuance)';
"""

VERIFY_SQL = """
SELECT column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_name = 'stores'
AND column_name IN ('shopify_access_token_expires_at', 'shopify_refresh_token', 'shopify_refresh_token_expires_at')
ORDER BY column_name;
"""

LEGACY_STORES_SQL = """
SELECT COUNT(*) as total_stores,
       COUNT(access_token) as stores_with_token,
       COUNT(CASE WHEN shopify_refresh_token IS NULL AND access_token IS NOT NULL THEN 1 END) as legacy_stores,
       COUNT(CASE WHEN shopify_refresh_token IS NOT NULL THEN 1 END) as migrated_stores
FROM stores;
"""


def run_migration(db_mode: str, verify_only: bool = False):
    os.environ['DB_CONNECTION_MODE'] = db_mode
    from app.db import engine

    logger.info(f"Connecting to database (mode: {db_mode})...")
    logger.info(f"Database URL: {engine.url}")

    with engine.connect() as conn:
        if verify_only:
            logger.info("=== VERIFY ONLY MODE (no changes) ===")
        else:
            logger.info("Running migration...")
            conn.execute(text(MIGRATION_SQL))
            conn.execute(text(COMMENT_SQL))
            conn.commit()
            logger.info("Migration applied successfully!")

        logger.info("\n=== Verification ===")
        result = conn.execute(text(VERIFY_SQL))
        rows = result.fetchall()
        if len(rows) == 0:
            logger.error("❌ No new columns found! Migration may not have been applied.")
        else:
            for row in rows:
                logger.info(f"  ✅ Column: {row[0]}, Type: {row[1]}, Nullable: {row[2]}")

        logger.info("\n=== Store Token Status ===")
        result = conn.execute(text(LEGACY_STORES_SQL))
        row = result.fetchone()
        logger.info(f"  Total stores: {row[0]}")
        logger.info(f"  Stores with access token: {row[1]}")
        logger.info(f"  Legacy stores (need migration): {row[2]}")
        logger.info(f"  Already migrated stores: {row[3]}")

        if row[2] > 0 and not verify_only:
            logger.info(f"\n⚠️  {row[2]} stores still have legacy non-expiring tokens.")
            logger.info("   Run the token migration script to convert them:")
            logger.info("   python -m scripts.migrate_shopify_tokens --dry-run")
            logger.info("   python -m scripts.migrate_shopify_tokens")


def main():
    parser = argparse.ArgumentParser(description="Run Shopify expiring token schema migration")
    parser.add_argument(
        "--target",
        choices=["local", "supabase", "both"],
        default="local",
        help="Which database to migrate (default: local)"
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only verify the migration status, don't make changes"
    )
    args = parser.parse_args()

    if args.target in ("local", "both"):
        logger.info("=" * 60)
        logger.info("MIGRATING LOCAL DATABASE")
        logger.info("=" * 60)
        run_migration("local", args.verify_only)

    if args.target in ("supabase", "both"):
        logger.info("\n" + "=" * 60)
        logger.info("MIGRATING SUPABASE PRODUCTION DATABASE")
        logger.info("=" * 60)
        run_migration("supabase-pooler", args.verify_only)

    logger.info("\n" + "=" * 60)
    logger.info("DONE")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
