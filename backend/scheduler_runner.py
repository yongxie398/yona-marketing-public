#!/usr/bin/env python3
"""
Standalone Campaign Scheduler Runner

This script runs the campaign scheduler as a standalone process,
independent of the main API server. This allows for better scalability
and separation of concerns.

It also runs the experiment auto-completion service to automatically
mark experiments as 'completed' when their end_date has been exceeded.

Usage:
    python scheduler_runner.py

Environment Variables:
    CAMPAIGN_SCHEDULER_INTERVAL: How often to check for due campaigns (seconds, default: 60)
    POST_PURCHASE_DELAY_DAYS: Delay for post-purchase campaigns (default: 7)
    CART_ABANDONMENT_DELAY_HOURS: Delay for cart abandonment (default: 1)
    BROWSE_ABANDONMENT_DELAY_HOURS: Delay for browse abandonment (default: 4)
    RE_ENGAGEMENT_DELAY_DAYS: Delay for re-engagement (default: 30)
    EXPERIMENT_AUTO_COMPLETE_INTERVAL: How often to check for expired experiments (seconds, default: 300)
    EXPERIMENT_AUTO_COMPLETE_ENABLED: Whether auto-completion is enabled (default: true)
    BILLING_CYCLE_RESET_ENABLED: Whether billing cycle reset is enabled (default: true)
    CANCELLATION_SYNC_ENABLED: Whether cancellation sync is enabled (default: true)
    CANCELLATION_SYNC_INTERVAL: How often to check for expired cancellations (seconds, default: 3600)
    SUBSCRIPTION_SYNC_INTERVAL: How often to sync subscriptions with Shopify (seconds, default: 300)
    MATERIALIZED_VIEW_REFRESH_INTERVAL: How often to refresh materialized views (seconds, default: 3600)
    LOG_LEVEL: Logging level (default: INFO)
"""

import asyncio
import logging
import signal
import sys
import os
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from aiohttp import web

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.campaign_scheduler import campaign_scheduler
from app.services.experiment_auto_complete_service import experiment_auto_complete_service
from app.services.re_engagement_trigger_service import re_engagement_trigger_service
from app.services.billing_retry_service import billing_retry_service
from app.services.cancellation_sync_service import cancellation_sync_service
from app.services.subscription_resume_service import subscription_resume_service
from app.services.subscription_sync_scheduler import subscription_sync_scheduler
from app.services.materialized_view_refresh_service import materialized_view_refresh_service
from app.services.gdpr_retry_service import gdpr_retry_service
from app.services.webhook_retry_service import webhook_retry_service
from app.services.billing_cycle_manager import BillingCycleManager
from app.services.token_refresh_scheduler import token_refresh_scheduler
from app.core.config import settings

# Configure logging
log_level = os.getenv('LOG_LEVEL', 'INFO').upper()
log_dir = os.getenv('SCHEDULER_LOG_DIR')
handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]

# Only add file handler if SCHEDULER_LOG_DIR is explicitly set (avoid filling container disk)
if log_dir:
    os.makedirs(log_dir, exist_ok=True)
    handlers.append(
        RotatingFileHandler(
            os.path.join(log_dir, 'scheduler.log'),
            maxBytes=50 * 1024 * 1024,
            backupCount=5
        )
    )

logging.basicConfig(
    level=getattr(logging, log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=handlers
)
logger = logging.getLogger(__name__)


class SchedulerRunner:
    """Standalone scheduler runner with graceful shutdown"""
    
    def __init__(self):
        self.shutdown_event = asyncio.Event()
        self.scheduler = campaign_scheduler
        self.experiment_service = experiment_auto_complete_service
        self.re_engagement_service = re_engagement_trigger_service
        self.billing_retry_service = billing_retry_service
        self.cancellation_sync_service = cancellation_sync_service
        self.subscription_resume_service = subscription_resume_service
        self.subscription_sync_scheduler = subscription_sync_scheduler
        self.materialized_view_service = materialized_view_refresh_service
        self.gdpr_retry_service = gdpr_retry_service
        self.webhook_retry_service = webhook_retry_service
        self.token_refresh_scheduler = token_refresh_scheduler
        self.tasks = []
        self.started_at = None
        self.service_last_run = {}
        self.service_error_counts = {}
        self.health_port = int(os.getenv('PORT', os.getenv('SCHEDULER_HEALTH_PORT', '8081')))
        
        self.billing_cycle_reset_enabled = settings.BILLING_CYCLE_RESET_ENABLED
        
        # Configure billing retry service
        billing_retry_enabled = os.getenv('BILLING_RETRY_ENABLED', 'true').lower() == 'true'
        self.billing_retry_service.enabled = billing_retry_enabled
        
        # Configure cancellation sync service
        cancellation_sync_enabled = os.getenv('CANCELLATION_SYNC_ENABLED', 'true').lower() == 'true'
        self.cancellation_sync_service.enabled = cancellation_sync_enabled
        
        # Configure materialized view refresh service
        materialized_view_interval = int(os.getenv('MATERIALIZED_VIEW_REFRESH_INTERVAL', '3600'))
        self.materialized_view_service.set_interval(materialized_view_interval)
        
    def _record_service_run(self, service_name: str, success: bool = True):
        """Record a service run for health tracking"""
        self.service_last_run[service_name] = datetime.now(timezone.utc).isoformat()
        if not success:
            self.service_error_counts[service_name] = self.service_error_counts.get(service_name, 0) + 1
        else:
            self.service_error_counts[service_name] = 0

    async def _health_handler(self, request):
        """Health check endpoint"""
        now = datetime.now(timezone.utc)
        uptime_seconds = (now - self.started_at).total_seconds() if self.started_at else 0

        services = {}
        all_healthy = True
        for name, last_run in self.service_last_run.items():
            error_count = self.service_error_counts.get(name, 0)
            healthy = error_count < 5
            if not healthy:
                all_healthy = False
            services[name] = {
                "last_run": last_run,
                "consecutive_errors": error_count,
                "healthy": healthy
            }

        status_code = 200 if all_healthy and not self.shutdown_event.is_set() else 503
        response = {
            "status": "healthy" if status_code == 200 else "unhealthy",
            "uptime_seconds": uptime_seconds,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "shutdown_in_progress": self.shutdown_event.is_set(),
            "services": services
        }
        return web.json_response(response, status=status_code)

    async def _readiness_handler(self, request):
        """Readiness probe - is the scheduler ready to accept work?"""
        if self.shutdown_event.is_set():
            return web.json_response({"status": "not_ready", "reason": "shutdown_in_progress"}, status=503)
        return web.json_response({"status": "ready"})

    async def _start_health_server(self):
        """Start a lightweight HTTP server for health checks"""
        app = web.Application()
        app.router.add_get('/health', self._health_handler)
        app.router.add_get('/ready', self._readiness_handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, '0.0.0.0', self.health_port)
        try:
            await site.start()
            logger.info(f"Health check server started on port {self.health_port}")
        except Exception as e:
            logger.warning(f"Could not start health check server on port {self.health_port}: {e}")

    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown using asyncio-safe approach"""
        loop = asyncio.get_running_loop()
        
        def _shutdown_handler():
            logger.info("Received shutdown signal, initiating graceful shutdown...")
            self.shutdown_event.set()
        
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _shutdown_handler)
            except NotImplementedError:
                signal.signal(sig, lambda s, f: _shutdown_handler())
        
        if hasattr(signal, 'SIGBREAK'):
            try:
                loop.add_signal_handler(signal.SIGBREAK, _shutdown_handler)
            except NotImplementedError:
                signal.signal(signal.SIGBREAK, lambda s, f: _shutdown_handler())
    
    async def run(self):
        """Run the scheduler until shutdown signal received"""
        self.started_at = datetime.now(timezone.utc)
        logger.info("=" * 60)
        logger.info("Standalone Campaign Scheduler Starting")
        logger.info("=" * 60)
        logger.info(f"Campaign check interval: {self.scheduler.interval_seconds}s")
        logger.info(f"Experiment auto-complete interval: {self.experiment_service.interval_seconds}s")
        logger.info(f"Experiment auto-complete enabled: {self.experiment_service.enabled}")
        logger.info(f"Re-engagement check interval: {self.re_engagement_service.interval_hours}h")
        logger.info(f"Re-engagement inactivity threshold: {self.re_engagement_service.inactivity_days}d")
        logger.info(f"Billing cycle reset enabled: {self.billing_cycle_reset_enabled}")
        logger.info(f"Billing retry enabled: {self.billing_retry_service.enabled}")
        logger.info(f"Cancellation sync enabled: {self.cancellation_sync_service.enabled}")
        logger.info(f"Cancellation sync interval: {self.cancellation_sync_service.interval_seconds}s")
        logger.info(f"Subscription resume enabled: {self.subscription_resume_service.enabled}")
        logger.info(f"Subscription resume interval: {self.subscription_resume_service.interval_seconds}s")
        logger.info(f"Subscription sync interval: {self.subscription_sync_scheduler.interval_seconds}s")
        logger.info(f"Materialized view refresh interval: {self.materialized_view_service.interval_seconds}s")
        logger.info(f"GDPR retry enabled: {self.gdpr_retry_service.enabled}")
        logger.info(f"GDPR retry interval: {self.gdpr_retry_service.interval_seconds}s")
        logger.info(f"Webhook retry enabled: {self.webhook_retry_service.enabled}")
        logger.info(f"Webhook retry interval: {self.webhook_retry_service.interval_seconds}s")
        logger.info(f"Token refresh interval: {self.token_refresh_scheduler.interval_seconds}s")
        logger.info(f"Delay config: {self.scheduler.delay_config}")
        logger.info(f"Log level: {log_level}")
        logger.info("Press Ctrl+C to stop")
        logger.info("=" * 60)
        
        # Setup signal handlers
        self._setup_signal_handlers()
        
        # Start health check server
        await self._start_health_server()
        
        # Create tasks for all services
        # Task 1: Campaign scheduler
        scheduler_task = asyncio.create_task(
            self._run_scheduler(),
            name="campaign_scheduler"
        )
        self.tasks.append(scheduler_task)
        
        # Task 2: Experiment auto-completion service
        experiment_task = asyncio.create_task(
            self.experiment_service.run_continuous(self.shutdown_event),
            name="experiment_auto_complete"
        )
        self.tasks.append(experiment_task)
        
        # Task 3: Re-engagement trigger service
        re_engagement_task = asyncio.create_task(
            self.re_engagement_service.run(self.shutdown_event),
            name="re_engagement_trigger"
        )
        self.tasks.append(re_engagement_task)
        
        # Task 4: Billing cycle reset service
        if self.billing_cycle_reset_enabled:
            billing_cycle_reset_task = asyncio.create_task(
                self._run_billing_cycle_reset(),
                name="billing_cycle_reset"
            )
            self.tasks.append(billing_cycle_reset_task)
        
        # Task 5: Billing retry service
        if self.billing_retry_service.enabled:
            billing_retry_task = asyncio.create_task(
                self.billing_retry_service.run_continuous(self.shutdown_event),
                name="billing_retry"
            )
            self.tasks.append(billing_retry_task)
        
        # Task 6: Cancellation sync service
        if self.cancellation_sync_service.enabled:
            cancellation_sync_task = asyncio.create_task(
                self.cancellation_sync_service.run_continuous(self.shutdown_event),
                name="cancellation_sync"
            )
            self.tasks.append(cancellation_sync_task)
        
        # Task 7: Subscription resume service
        if self.subscription_resume_service.enabled:
            subscription_resume_task = asyncio.create_task(
                self.subscription_resume_service.run_continuous(self.shutdown_event),
                name="subscription_resume"
            )
            self.tasks.append(subscription_resume_task)
        
        # Task 8: Subscription sync scheduler
        subscription_sync_task = asyncio.create_task(
            self.subscription_sync_scheduler.run_continuous(self.shutdown_event),
            name="subscription_sync"
        )
        self.tasks.append(subscription_sync_task)
        
        # Task 9: Materialized view refresh service
        materialized_view_task = asyncio.create_task(
            self.materialized_view_service.run_continuous(self.shutdown_event),
            name="materialized_view_refresh"
        )
        self.tasks.append(materialized_view_task)
        
        # Task 10: GDPR retry service
        if self.gdpr_retry_service.enabled:
            gdpr_retry_task = asyncio.create_task(
                self.gdpr_retry_service.run_continuous(self.shutdown_event),
                name="gdpr_retry"
            )
            self.tasks.append(gdpr_retry_task)
        
        # Task 11: Webhook retry service
        if self.webhook_retry_service.enabled:
            webhook_retry_task = asyncio.create_task(
                self.webhook_retry_service.run_continuous(self.shutdown_event),
                name="webhook_retry"
            )
            self.tasks.append(webhook_retry_task)

        # Task 12: Token refresh scheduler
        token_refresh_task = asyncio.create_task(
            self.token_refresh_scheduler.run_continuous(self.shutdown_event),
            name="token_refresh"
        )
        self.tasks.append(token_refresh_task)

        # Task 13: Stuck processing campaign recovery
        stuck_recovery_task = asyncio.create_task(
            self._run_stuck_processing_recovery(),
            name="stuck_processing_recovery"
        )
        self.tasks.append(stuck_recovery_task)

        logger.info("All scheduler tasks started successfully")
        
        # Wait for shutdown signal
        try:
            await self.shutdown_event.wait()
        except asyncio.CancelledError:
            logger.info("Scheduler task cancelled")
        
        # Stop all tasks
        logger.info("Stopping all scheduler tasks...")
        await self._stop_all_tasks()
        
        logger.info("=" * 60)
        logger.info("Standalone Campaign Scheduler Shutdown Complete")
        logger.info("=" * 60)
    
    async def _run_scheduler(self):
        """Run the campaign scheduler loop with retry logic"""
        max_consecutive_errors = 10
        consecutive_errors = 0
        base_delay = 5
        max_delay = 300

        while not self.shutdown_event.is_set():
            try:
                await self.scheduler._process_scheduled_campaigns()
                consecutive_errors = 0
                self._record_service_run("campaign_scheduler", success=True)
            except Exception as e:
                consecutive_errors += 1
                self._record_service_run("campaign_scheduler", success=False)
                logger.error(
                    f"Campaign scheduler error (attempt {consecutive_errors}/{max_consecutive_errors}): {e}",
                    exc_info=True
                )
                if consecutive_errors >= max_consecutive_errors:
                    logger.critical(
                        f"Campaign scheduler failed {max_consecutive_errors} consecutive times, "
                        f"giving up for this cycle"
                    )
                    consecutive_errors = 0

                backoff = min(base_delay * (2 ** (consecutive_errors - 1)), max_delay)
                logger.info(f"Campaign scheduler backing off for {backoff}s before retry")

            try:
                await asyncio.wait_for(
                    self.shutdown_event.wait(),
                    timeout=self.scheduler.interval_seconds if consecutive_errors == 0 else backoff
                )
                break
            except asyncio.TimeoutError:
                continue
    
    async def _run_billing_cycle_reset(self):
        """Run billing cycle reset check hourly using BillingCycleManager"""
        logger.info("Billing cycle reset task started (using BillingCycleManager)")
        while not self.shutdown_event.is_set():
            try:
                logger.info("Running billing cycle reset check...")
                # Run synchronous method in thread pool
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(
                    None, 
                    BillingCycleManager.reset_all_expired_cycles
                )
                logger.info(
                    f"Billing cycle reset completed: "
                    f"processed={result['processed']}, "
                    f"reset={result['reset']}, "
                    f"errors={len(result['errors'])}"
                )
                if result['errors']:
                    logger.warning(f"Billing cycle reset errors: {result['errors']}")
                
                self._record_service_run("billing_cycle_reset", success=len(result['errors']) == 0)
                
                # Check every hour (GAP-006)
                await asyncio.wait_for(
                    self.shutdown_event.wait(),
                    timeout=3600  # 1 hour
                )
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Billing cycle reset error: {e}", exc_info=True)
                self._record_service_run("billing_cycle_reset", success=False)
                await asyncio.sleep(3600)  # Retry in 1 hour on error
        
        logger.info("Billing cycle reset task stopped")

    async def _run_stuck_processing_recovery(self):
        """Periodically detect and recover campaigns stuck in 'processing' status"""
        interval_seconds = int(os.getenv('STUCK_PROCESSING_RECOVERY_INTERVAL', '300'))
        stuck_threshold_minutes = int(os.getenv('STUCK_PROCESSING_THRESHOLD_MINUTES', '30'))
        logger.info(
            f"Stuck processing recovery task started "
            f"(interval: {interval_seconds}s, threshold: {stuck_threshold_minutes}min)"
        )

        while not self.shutdown_event.is_set():
            try:
                result = await self.scheduler.recover_stuck_processing_campaigns(
                    stuck_threshold_minutes=stuck_threshold_minutes
                )
                if result.get("stuck_found", 0) > 0:
                    logger.info(
                        f"Stuck processing recovery: found={result['stuck_found']}, "
                        f"completed={result.get('recovered_completed', 0)}, "
                        f"failed={result.get('recovered_failed', 0)}, "
                        f"errors={result.get('errors', 0)}"
                    )
                self._record_service_run("stuck_processing_recovery", success=True)
            except Exception as e:
                logger.error(f"Stuck processing recovery error: {e}", exc_info=True)
                self._record_service_run("stuck_processing_recovery", success=False)

            try:
                await asyncio.wait_for(
                    self.shutdown_event.wait(),
                    timeout=interval_seconds
                )
                break
            except asyncio.TimeoutError:
                continue

        logger.info("Stuck processing recovery task stopped")

    async def _stop_all_tasks(self):
        """Stop all running tasks gracefully"""
        # Cancel all tasks
        for task in self.tasks:
            if not task.done():
                task.cancel()
        
        # Wait for tasks to complete with timeout
        if self.tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*self.tasks, return_exceptions=True),
                    timeout=10.0
                )
            except asyncio.TimeoutError:
                logger.warning("Some tasks did not stop within timeout")
        
        # Stop all services
        try:
            self.scheduler.stop()
            logger.info("Campaign scheduler stopped")
        except Exception as e:
            logger.error(f"Error stopping campaign scheduler: {e}")
        
        try:
            self.re_engagement_service.stop()
            logger.info("Re-engagement trigger service stopped")
        except Exception as e:
            logger.error(f"Error stopping re-engagement trigger service: {e}")
        
        try:
            self.cancellation_sync_service.stop()
            logger.info("Cancellation sync service stopped")
        except Exception as e:
            logger.error(f"Error stopping cancellation sync service: {e}")
        
        try:
            self.subscription_resume_service.stop()
            logger.info("Subscription resume service stopped")
        except Exception as e:
            logger.error(f"Error stopping subscription resume service: {e}")
        
        try:
            self.subscription_sync_scheduler.stop()
            logger.info("Subscription sync scheduler stopped")
        except Exception as e:
            logger.error(f"Error stopping subscription sync scheduler: {e}")
        
        try:
            self.materialized_view_service.stop()
            logger.info("Materialized view refresh service stopped")
        except Exception as e:
            logger.error(f"Error stopping materialized view refresh service: {e}")
        
        try:
            self.gdpr_retry_service.stop()
            logger.info("GDPR retry service stopped")
        except Exception as e:
            logger.error(f"Error stopping GDPR retry service: {e}")
        
        try:
            self.webhook_retry_service.stop()
            logger.info("Webhook retry service stopped")
        except Exception as e:
            logger.error(f"Error stopping webhook retry service: {e}")
        
        try:
            self.experiment_service.stop()
            logger.info("Experiment auto-complete service stopped")
        except Exception as e:
            logger.error(f"Error stopping experiment auto-complete service: {e}")
        
        try:
            self.billing_retry_service.stop()
            logger.info("Billing retry service stopped")
        except Exception as e:
            logger.error(f"Error stopping billing retry service: {e}")

        try:
            await self.token_refresh_scheduler.stop()
            logger.info("Token refresh scheduler stopped")
        except Exception as e:
            logger.error(f"Error stopping token refresh scheduler: {e}")
        
        logger.info("All tasks stopped")


async def main():
    """Main entry point"""
    runner = SchedulerRunner()
    await runner.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received, exiting...")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
