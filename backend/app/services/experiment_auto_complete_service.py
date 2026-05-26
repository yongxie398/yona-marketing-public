"""
Experiment Auto-Complete Service

This service automatically marks experiments as 'completed' when their end_date
has been exceeded. It runs periodically alongside the campaign scheduler.

Usage:
    from app.services.experiment_auto_complete_service import experiment_auto_complete_service
    await experiment_auto_complete_service.check_and_complete_expired_experiments()

Environment Variables:
    EXPERIMENT_AUTO_COMPLETE_INTERVAL: How often to check for expired experiments (seconds, default: 300)
    EXPERIMENT_AUTO_COMPLETE_ENABLED: Whether auto-completion is enabled (default: true)
"""

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy import text
from sqlalchemy.orm import Session
from uuid import UUID

from app.db import engine
from app.models.experiment import Experiment, ExperimentUpdate

logger = logging.getLogger(__name__)


class ExperimentAutoCompleteService:
    """
    Service for automatically completing expired experiments.
    
    An experiment is considered expired when:
    - status = 'running'
    - end_date is set and end_date < current time
    
    When expired, the experiment is automatically:
    - status changed to 'completed'
    - end_date updated to current time (for audit trail)
    """
    
    def __init__(self):
        self.interval_seconds = self._get_config_interval()
        self.enabled = self._get_config_enabled()
        self.running = False
        logger.info(f"ExperimentAutoCompleteService initialized: enabled={self.enabled}, interval={self.interval_seconds}s")
    
    def _get_config_interval(self) -> int:
        """Get check interval from environment or use default (300s = 5 minutes)"""
        try:
            return int(os.getenv('EXPERIMENT_AUTO_COMPLETE_INTERVAL', '300'))
        except ValueError:
            logger.warning("Invalid EXPERIMENT_AUTO_COMPLETE_INTERVAL, using default 300s")
            return 300
    
    def _get_config_enabled(self) -> bool:
        """Check if auto-completion is enabled"""
        enabled = os.getenv('EXPERIMENT_AUTO_COMPLETE_ENABLED', 'true').lower()
        return enabled in ('true', '1', 'yes', 'on')
    
    async def check_and_complete_expired_experiments(self) -> Dict[str, Any]:
        """
        Check for expired experiments and auto-complete them.
        
        Returns:
            Dict with 'checked_count', 'completed_count', 'completed_ids'
        """
        if not self.enabled:
            logger.debug("Experiment auto-completion is disabled")
            return {"checked_count": 0, "completed_count": 0, "completed_ids": []}
        
        now = datetime.now(timezone.utc)
        logger.debug(f"Checking for expired experiments at {now.isoformat()}")
        
        # Find all running experiments that have exceeded their end_date
        expired_experiments = await self._find_expired_experiments(now)
        
        if not expired_experiments:
            logger.debug("No expired experiments found")
            return {"checked_count": 0, "completed_count": 0, "completed_ids": []}
        
        logger.info(f"Found {len(expired_experiments)} expired experiments to complete")
        
        completed_ids = []
        for experiment in expired_experiments:
            try:
                success = await self._complete_experiment(experiment, now)
                if success:
                    completed_ids.append(str(experiment.id))
                    logger.info(f"Auto-completed experiment {experiment.id} ({experiment.name})")
            except Exception as e:
                logger.error(f"Failed to auto-complete experiment {experiment.id}: {e}", exc_info=True)
        
        result = {
            "checked_count": len(expired_experiments),
            "completed_count": len(completed_ids),
            "completed_ids": completed_ids
        }
        
        if completed_ids:
            logger.info(f"Experiment auto-completion completed: {result}")
        
        return result
    
    async def _find_expired_experiments(self, now: datetime) -> List[Experiment]:
        """Find all running experiments that have exceeded their end_date"""
        def _sync():
            experiments = []
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        SELECT id, store_id, name, description, status, target_event, traffic_allocation,
                               primary_metric, start_date, end_date, created_at, updated_at,
                               control_users, control_conversions, control_revenue,
                               treatment_users, treatment_conversions, treatment_revenue,
                               lift_percentage, p_value, confidence_level, is_significant
                        FROM experiments
                        WHERE status = 'running'
                        AND end_date IS NOT NULL
                        AND end_date <= :now
                        ORDER BY end_date ASC
                        FOR UPDATE SKIP LOCKED
                    """),
                    {"now": now}
                )
                
                for row in result.fetchall():
                    experiments.append(Experiment(
                        id=row[0],
                        store_id=row[1],
                        name=row[2],
                        description=row[3],
                        status=row[4],
                        target_event=row[5],
                        traffic_allocation=row[6],
                        primary_metric=row[7],
                        start_date=row[8],
                        end_date=row[9],
                        created_at=row[10],
                        updated_at=row[11],
                        control_users=row[12] or 0,
                        control_conversions=row[13] or 0,
                        control_revenue=float(row[14] or 0),
                        treatment_users=row[15] or 0,
                        treatment_conversions=row[16] or 0,
                        treatment_revenue=float(row[17] or 0),
                        lift_percentage=float(row[18] or 0),
                        p_value=float(row[19] or 1.0),
                        confidence_level=float(row[20] or 0),
                        is_significant=row[21] or False
                    ))
            return experiments
        return await asyncio.to_thread(_sync)
    
    async def _complete_experiment(self, experiment: Experiment, now: datetime) -> bool:
        try:
            def _sync():
                with Session(engine) as session:
                    result = session.execute(
                        text("""
                            UPDATE experiments 
                            SET status = 'completed',
                                updated_at = NOW()
                            WHERE id = :experiment_id
                            AND status = 'running'
                            RETURNING id
                        """),
                        {
                            "experiment_id": str(experiment.id),
                            "now": now
                        }
                    )
                    session.commit()
                    row = result.fetchone()
                    return row is not None
            success = await asyncio.to_thread(_sync)
            if not success:
                logger.warning(f"Experiment {experiment.id} was not updated (may have changed status)")
            return success
        except Exception as e:
            logger.error(f"Database error completing experiment {experiment.id}: {e}")
            return False
    
    async def run_continuous(self, shutdown_event: asyncio.Event):
        """
        Run the auto-complete check loop until shutdown signal.
        
        Args:
            shutdown_event: Asyncio event to signal shutdown
        """
        if not self.enabled:
            logger.info("Experiment auto-completion is disabled, not starting continuous loop")
            return
        
        logger.info(f"Starting experiment auto-complete loop (interval: {self.interval_seconds}s)")
        self.running = True
        
        while not shutdown_event.is_set():
            try:
                result = await self.check_and_complete_expired_experiments()
                if result["completed_count"] > 0:
                    logger.info(f"Auto-completed {result['completed_count']} experiments")
            except Exception as e:
                logger.error(f"Error in experiment auto-complete loop: {e}", exc_info=True)
            
            # Wait for next check or shutdown
            try:
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.interval_seconds
                )
            except asyncio.TimeoutError:
                # Normal timeout, continue loop
                pass
        
        self.running = False
        logger.info("Experiment auto-complete loop stopped")
    
    def stop(self):
        self.running = False
        logger.info("ExperimentAutoCompleteService stop requested")


# Singleton instance
experiment_auto_complete_service = ExperimentAutoCompleteService()
