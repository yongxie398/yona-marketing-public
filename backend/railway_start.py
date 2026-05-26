#!/usr/bin/env python3
"""
Railway Deployment Startup Script

This script starts both the FastAPI application and the campaign scheduler
in a single process for Railway deployment.
"""

import os
import sys
import asyncio
import logging
import signal
from pathlib import Path
from datetime import datetime

# Add the app directory to the Python path
app_path = Path(__file__).parent / "app"
if str(app_path.parent) not in sys.path:
    sys.path.insert(0, str(app_path.parent))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Global flag for graceful shutdown
shutdown_requested = False


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully"""
    global shutdown_requested
    logger.info(f"Received signal {signum}, initiating graceful shutdown...")
    shutdown_requested = True


async def run_scheduler():
    """Run the campaign scheduler loop"""
    try:
        from app.services.campaign_scheduler import campaign_scheduler
        from app.core.config import settings
        
        logger.info("Starting campaign scheduler...")
        
        # Get scheduler interval from environment or use default
        interval = int(os.getenv('CAMPAIGN_SCHEDULER_INTERVAL', '60'))
        logger.info(f"Scheduler will check for due campaigns every {interval} seconds")
        
        while not shutdown_requested:
            try:
                # Process due campaigns
                await campaign_scheduler.process_due_campaigns()
                logger.debug("Scheduler cycle completed")
            except Exception as e:
                logger.error(f"Error in scheduler cycle: {e}", exc_info=True)
            
            # Wait for next cycle with shutdown check
            for _ in range(interval):
                if shutdown_requested:
                    break
                await asyncio.sleep(1)
        
        logger.info("Scheduler stopped gracefully")
        
    except Exception as e:
        logger.error(f"Fatal error in scheduler: {e}", exc_info=True)


async def run_api_server():
    """Run the FastAPI/uvicorn server"""
    try:
        import uvicorn
        from app.main import app
        
        port = int(os.getenv("PORT", 8000))
        logger.info(f"Starting API server on port {port}")
        
        # Configure uvicorn with graceful shutdown
        config = uvicorn.Config(
            "app.main:app",
            host="0.0.0.0",
            port=port,
            log_level="info",
            reload=False
        )
        server = uvicorn.Server(config)
        
        # Run server until shutdown is requested
        await server.serve()
        
    except Exception as e:
        logger.error(f"Fatal error in API server: {e}", exc_info=True)


async def main():
    """Main entry point - starts both API and scheduler"""
    logger.info("=" * 60)
    logger.info("Yona Marketing - Railway Deployment")
    logger.info("Starting API Server + Campaign Scheduler")
    logger.info("=" * 60)
    
    # Register signal handlers
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    # Check configuration
    try:
        from app.core.config import settings
        logger.info(f"Environment: {settings.ENVIRONMENT}")
        logger.info(f"Database: {'Supabase' if settings.USE_SUPABASE else 'Local PostgreSQL'}")
    except Exception as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    
    # Start both services concurrently
    try:
        await asyncio.gather(
            run_api_server(),
            run_scheduler(),
            return_exceptions=True
        )
    except Exception as e:
        logger.error(f"Error running services: {e}", exc_info=True)
        sys.exit(1)
    
    logger.info("All services stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutdown requested by user")
        sys.exit(0)
