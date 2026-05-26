"""
Migration Script: Cancel All Pending Campaigns Before Simplified Deduplication Deployment

This script cancels all pending campaigns to ensure a clean slate for the new
simplified deduplication logic. Run this before deploying the simplified deduplication.

Usage:
    python -m migrations.cancel_pending_campaigns_before_migration

Or from the backend directory:
    python migrations/cancel_pending_campaigns_before_migration.py
"""

import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import settings
from app.services.database_service import db_service

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def cancel_all_pending_campaigns():
    """
    Cancel all campaigns with 'pending' status.
    This ensures a clean slate for the simplified deduplication deployment.
    """
    logger.info("=" * 80)
    logger.info("CANCEL ALL PENDING CAMPAIGNS - MIGRATION SCRIPT")
    logger.info("=" * 80)
    logger.info(f"Started at: {datetime.utcnow().isoformat()}")
    logger.info("")
    
    try:
        # Get count of pending campaigns before cancellation
        count_query = """
            SELECT COUNT(*) as count
            FROM campaign_execution
            WHERE status = 'pending'
        """
        
        count_result = await db_service.execute_raw_query(count_query)
        pending_count = count_result[0]['count'] if count_result else 0
        
        logger.info(f"Found {pending_count} pending campaigns to cancel")
        
        if pending_count == 0:
            logger.info("No pending campaigns found. Nothing to cancel.")
            return
        
        # Get breakdown by campaign type
        breakdown_query = """
            SELECT campaign_type, COUNT(*) as count
            FROM campaign_execution
            WHERE status = 'pending'
            GROUP BY campaign_type
            ORDER BY count DESC
        """
        
        breakdown = await db_service.execute_raw_query(breakdown_query)
        logger.info("\nBreakdown by campaign type:")
        for row in breakdown:
            logger.info(f"  - {row['campaign_type']}: {row['count']}")
        
        # Confirm cancellation
        logger.info("\n" + "=" * 80)
        logger.info("ABOUT TO CANCEL ALL PENDING CAMPAIGNS")
        logger.info("This action cannot be undone!")
        logger.info("=" * 80)
        
        # In production, you might want to add a confirmation prompt here
        # For now, we'll proceed with the cancellation
        
        # Cancel all pending campaigns
        cancel_query = """
            UPDATE campaign_execution
            SET 
                status = 'cancelled',
                updated_at = NOW(),
                metadata = COALESCE(metadata, '{}'::jsonb) || jsonb_build_object(
                    'cancellation_reason', 'Migration: Simplified deduplication deployment',
                    'cancelled_at', NOW(),
                    'cancelled_by', 'migration_script'
                )
            WHERE status = 'pending'
        """
        
        await db_service.execute_raw_query(cancel_query)
        
        logger.info(f"\n✅ Successfully cancelled {pending_count} pending campaigns")
        logger.info(f"Completed at: {datetime.utcnow().isoformat()}")
        logger.info("\nYou can now safely deploy the simplified deduplication logic.")
        
    except Exception as e:
        logger.error(f"❌ Error cancelling pending campaigns: {e}")
        raise


async def main():
    """Main entry point"""
    try:
        await cancel_all_pending_campaigns()
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
