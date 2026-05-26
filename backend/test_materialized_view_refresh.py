#!/usr/bin/env python3
"""
Test script to verify materialized view refresh service
"""

import asyncio
import logging
import sys
import os

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.materialized_view_refresh_service import materialized_view_refresh_service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def test_refresh():
    """Test materialized view refresh"""
    logger.info("Testing materialized view refresh...")
    
    # Create shutdown event
    shutdown_event = asyncio.Event()
    
    # Run refresh service for a short time
    refresh_task = asyncio.create_task(
        materialized_view_refresh_service.run_continuous(shutdown_event)
    )
    
    # Wait for refresh to complete
    await asyncio.sleep(10)
    
    # Signal shutdown
    shutdown_event.set()
    
    # Wait for task to complete
    await refresh_task
    
    logger.info("Materialized view refresh test completed")

if __name__ == "__main__":
    try:
        asyncio.run(test_refresh())
        logger.info("Test succeeded!")
    except Exception as e:
        logger.error(f"Test failed: {e}", exc_info=True)
        sys.exit(1)