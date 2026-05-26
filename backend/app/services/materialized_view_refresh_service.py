"""
Materialized View Refresh Service

This service refreshes all materialized views periodically to ensure data freshness.

Materialized views that will be refreshed:
1. store_revenue_analytics_daily - Revenue analytics data
2. store_analytics_daily - General store analytics
3. campaign_performance_daily - Campaign performance metrics
4. billing_dashboard_summary - Billing summary data
"""

import logging
import asyncio
from datetime import datetime
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine

logger = logging.getLogger(__name__)


class MaterializedViewRefreshService:
    """
    Service to refresh materialized views at regular intervals.
    """
    
    def __init__(self):
        self.running = False
        self.interval_seconds = 3600  # Default: 1 hour
        logger.info(f"MaterializedViewRefreshService initialized with interval: {self.interval_seconds}s")
    
    def set_interval(self, seconds: int):
        """Set the refresh interval in seconds"""
        self.interval_seconds = seconds
        logger.info(f"MaterializedViewRefreshService interval set to: {self.interval_seconds}s")
    
    async def run_continuous(self, shutdown_event):
        """
        Run the refresh service continuously until shutdown event is set.
        
        Args:
            shutdown_event: asyncio.Event that signals when to stop
        """
        logger.info("MaterializedViewRefreshService started")
        self.running = True
        
        while not shutdown_event.is_set():
            try:
                logger.info("Running materialized view refresh...")
                # Run refresh in thread pool to avoid blocking async loop
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self._refresh_all_materialized_views)
                logger.info("Materialized view refresh completed")
                
            except Exception as e:
                logger.error(f"Error refreshing materialized views: {e}", exc_info=True)
            
            # Wait for next interval or shutdown
            try:
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.interval_seconds
                )
            except asyncio.TimeoutError:
                continue
        
        logger.info("MaterializedViewRefreshService stopped")
        self.running = False
    
    def _refresh_all_materialized_views(self):
        """
        Refresh all materialized views using the appropriate refresh functions.
        """
        start_time = datetime.now()
        
        with Session(engine) as session:
            try:
                # Refresh revenue analytics materialized view
                logger.info("Refreshing store_revenue_analytics_daily...")
                session.execute(text("SELECT refresh_revenue_analytics_materialized_view();"))
                session.commit()
                logger.info("store_revenue_analytics_daily refreshed")
                
            except Exception as e:
                logger.error(f"Error refreshing store_revenue_analytics_daily: {e}")
                session.rollback()
            
            try:
                # Refresh general analytics materialized views
                logger.info("Refreshing store_analytics_daily and campaign_performance_daily...")
                session.execute(text("SELECT refresh_analytics_materialized_views();"))
                session.commit()
                logger.info("store_analytics_daily and campaign_performance_daily refreshed")
                
            except Exception as e:
                logger.error(f"Error refreshing store_analytics_daily and campaign_performance_daily: {e}")
                session.rollback()
            
            try:
                # Refresh billing summary materialized view
                logger.info("Refreshing billing_dashboard_summary...")
                session.execute(text("SELECT refresh_billing_summary();"))
                session.commit()
                logger.info("billing_dashboard_summary refreshed")
                
            except Exception as e:
                logger.error(f"Error refreshing billing_dashboard_summary: {e}")
                session.rollback()
        
        total_time = (datetime.now() - start_time).total_seconds()
        logger.info(f"All materialized views refreshed in {total_time:.2f} seconds")
    
    def stop(self):
        """Stop the service"""
        self.running = False
        logger.info("MaterializedViewRefreshService stopping...")


# Singleton instance
materialized_view_refresh_service = MaterializedViewRefreshService()