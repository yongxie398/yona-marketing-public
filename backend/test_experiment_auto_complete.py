#!/usr/bin/env python3
"""
Test script for Experiment Auto-Complete Service

This script tests the experiment auto-complete functionality by:
1. Creating a test experiment with a past end_date
2. Running the auto-complete check
3. Verifying the experiment status is updated to 'completed'

Usage:
    python test_experiment_auto_complete.py

Environment Variables:
    DATABASE_URL: PostgreSQL connection string
"""

import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import uuid4, UUID

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

from app.services.experiment_auto_complete_service import experiment_auto_complete_service
from app.services.database_service import DatabaseService
from app.models.experiment import ExperimentCreate


async def create_test_experiment(store_id: str, name: str, end_date_offset_hours: int = -1) -> str:
    """Create a test experiment with specified end_date"""
    from datetime import datetime, timezone, timedelta
    
    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=7)  # Started 7 days ago
    end_date = now + timedelta(hours=end_date_offset_hours)  # End date relative to now
    
    experiment_data = ExperimentCreate(
        store_id=UUID(store_id),
        name=name,
        description=f"Test experiment for auto-complete (end_date: {end_date.isoformat()})",
        status="running",
        target_event="cart_abandonment",
        traffic_allocation=50,
        primary_metric="conversion_rate",
        start_date=start_date
    )
    
    # Create experiment directly with custom end_date
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    from app.db import engine
    
    with Session(engine) as session:
        result = session.execute(
            text("""
                INSERT INTO experiments 
                (store_id, name, description, status, target_event, traffic_allocation, 
                 primary_metric, start_date, end_date, created_at, updated_at)
                VALUES 
                (:store_id, :name, :description, :status, :target_event, :traffic_allocation,
                 :primary_metric, :start_date, :end_date, NOW(), NOW())
                RETURNING id
            """),
            {
                "store_id": str(store_id),
                "name": name,
                "description": experiment_data.description,
                "status": "running",
                "target_event": experiment_data.target_event,
                "traffic_allocation": experiment_data.traffic_allocation,
                "primary_metric": experiment_data.primary_metric,
                "start_date": start_date,
                "end_date": end_date
            }
        )
        session.commit()
        row = result.fetchone()
        experiment_id = str(row[0])
    
    logger.info(f"Created test experiment: {experiment_id}")
    logger.info(f"  Name: {name}")
    logger.info(f"  Status: running")
    logger.info(f"  End date: {end_date.isoformat()}")
    logger.info(f"  Should auto-complete: {end_date_offset_hours < 0}")
    
    return experiment_id


async def get_experiment_status(experiment_id: str) -> dict:
    """Get current experiment status"""
    experiment = await DatabaseService.get_experiment(experiment_id)
    if experiment:
        return {
            "id": str(experiment.id),
            "name": experiment.name,
            "status": experiment.status,
            "end_date": experiment.end_date.isoformat() if experiment.end_date else None,
            "start_date": experiment.start_date.isoformat() if experiment.start_date else None
        }
    return None


async def cleanup_test_experiment(experiment_id: str):
    """Delete test experiment"""
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    from app.db import engine
    
    with Session(engine) as session:
        session.execute(
            text("DELETE FROM experiments WHERE id = :experiment_id"),
            {"experiment_id": experiment_id}
        )
        session.commit()
    logger.info(f"Cleaned up test experiment: {experiment_id}")


async def run_tests():
    """Run all tests"""
    logger.info("=" * 60)
    logger.info("Experiment Auto-Complete Service Tests")
    logger.info("=" * 60)
    
    # Use a test store ID
    test_store_id = "00000000-0000-0000-0000-000000000001"
    test_experiments = []
    
    try:
        # Test 1: Create expired experiment (should be auto-completed)
        logger.info("\n[Test 1] Creating expired experiment (end_date 1 hour ago)...")
        expired_exp_id = await create_test_experiment(
            store_id=test_store_id,
            name="Test Expired Experiment",
            end_date_offset_hours=-1  # 1 hour ago
        )
        test_experiments.append(expired_exp_id)
        
        # Test 2: Create active experiment (should NOT be auto-completed)
        logger.info("\n[Test 2] Creating active experiment (end_date 1 hour from now)...")
        active_exp_id = await create_test_experiment(
            store_id=test_store_id,
            name="Test Active Experiment",
            end_date_offset_hours=1  # 1 hour from now
        )
        test_experiments.append(active_exp_id)
        
        # Check initial status
        logger.info("\n[Check] Initial experiment statuses:")
        for exp_id in test_experiments:
            status = await get_experiment_status(exp_id)
            logger.info(f"  {status['name']}: {status['status']} (end: {status['end_date']})")
        
        # Run auto-complete check
        logger.info("\n[Action] Running auto-complete check...")
        result = await experiment_auto_complete_service.check_and_complete_expired_experiments()
        
        logger.info(f"\n[Result] Auto-complete result: {result}")
        
        # Check final status
        logger.info("\n[Check] Final experiment statuses:")
        all_passed = True
        
        for exp_id in test_experiments:
            status = await get_experiment_status(exp_id)
            logger.info(f"  {status['name']}: {status['status']} (end: {status['end_date']})")
            
            if status['name'] == "Test Expired Experiment":
                if status['status'] == 'completed':
                    logger.info("  ✓ Expired experiment correctly auto-completed")
                else:
                    logger.error("  ✗ Expired experiment NOT auto-completed!")
                    all_passed = False
            
            elif status['name'] == "Test Active Experiment":
                if status['status'] == 'running':
                    logger.info("  ✓ Active experiment correctly kept running")
                else:
                    logger.error("  ✗ Active experiment incorrectly changed status!")
                    all_passed = False
        
        # Summary
        logger.info("\n" + "=" * 60)
        if all_passed:
            logger.info("✓ All tests PASSED")
        else:
            logger.error("✗ Some tests FAILED")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"Test error: {e}", exc_info=True)
        
    finally:
        # Cleanup
        logger.info("\n[Cleanup] Removing test experiments...")
        for exp_id in test_experiments:
            try:
                await cleanup_test_experiment(exp_id)
            except Exception as e:
                logger.warning(f"Failed to cleanup {exp_id}: {e}")


if __name__ == "__main__":
    asyncio.run(run_tests())
