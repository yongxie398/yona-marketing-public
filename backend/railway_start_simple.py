#!/usr/bin/env python3
"""
Railway Deployment Startup Script - API Only (Debug Version)

This script starts only the FastAPI application for Railway deployment.
Use this to debug if the scheduler is causing issues.
"""

import os
import sys
import logging
from pathlib import Path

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

if __name__ == "__main__":
    try:
        import uvicorn
        from app.core.config import settings
        
        port = int(os.getenv("PORT", 8000))
        
        logger.info("=" * 60)
        logger.info("Yona Marketing - Railway Deployment (API Only)")
        logger.info("=" * 60)
        logger.info(f"Environment: {settings.ENVIRONMENT}")
        logger.info(f"Database: {'Supabase' if settings.USE_SUPABASE else 'Local PostgreSQL'}")
        logger.info(f"Starting API server on port {port}")
        
        uvicorn.run(
            "app.main:app",
            host="0.0.0.0",
            port=port,
            log_level="info",
            reload=False
        )
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
