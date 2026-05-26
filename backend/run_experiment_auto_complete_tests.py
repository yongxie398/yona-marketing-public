#!/usr/bin/env python3
"""
Comprehensive Test Suite for Experiment Auto-Complete Service

This script implements all test cases from the test plan:
- TC-001 to TC-010: Functional tests
- TC-INT-001: Integration test
- TC-PERF-001: Performance test

Usage:
    python run_experiment_auto_complete_tests.py
    python run_experiment_auto_complete_tests.py --test-case TC-001  # Run specific test
    python run_experiment_auto_complete_tests.py --verbose  # Detailed output

Environment Variables:
    DATABASE_URL: PostgreSQL connection string
"""

import asyncio
import sys
import os
import argparse
import time
from datetime import datetime, timezone, timedelta
from uuid import uuid4, UUID
from typing import Dict, Any, List, Optional, Tuple

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import logging
from sqlalchemy import text
from sqlalchemy.orm import Session

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

from app.db import engine
from app.services.experiment_auto_complete_service import ExperimentAutoCompleteService
from app.services.database_service import DatabaseService
from app.models.experiment import ExperimentCreate

# Test configuration
TEST_STORE_ID = "00000000-0000-0000-0000-000000000001"


class TestResult:
    """Test result container"""
    def __init__(self, test_case: str, passed: bool, message: str = "", 
                 db_verification: str = "", details: Dict = None):
        self.test_case = test_case
        self.passed = passed
        self.message = message
        self.db_verification = db_verification
        self.details = details or {}
        self.timestamp = datetime.now().isoformat()
    
    def __str__(self):
        status = "✓ PASS" if self.passed else "✗ FAIL"
        return f"[{status}] {self.test_case}: {self.message}"


class ExperimentAutoCompleteTestSuite:
    """Test suite for experiment auto-complete service"""
    
    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.test_experiments = []
        self.results = []
        
    async def setup(self):
        """Setup test environment"""
        logger.info("=" * 80)
        logger.info("Experiment Auto-Complete Service Test Suite")
        logger.info("=" * 80)
        logger.info(f"Test Store ID: {TEST_STORE_ID}")
        logger.info(f"Database: {engine.url}")
        logger.info("=" * 80)
        
        # Clean up any existing test data
        await self.cleanup_all_test_data()
    
    async def teardown(self):
        """Cleanup after all tests"""
        logger.info("\n" + "=" * 80)
        logger.info("Cleaning up test data...")
        await self.cleanup_all_test_data()
        logger.info("Cleanup complete")
        logger.info("=" * 80)
    
    async def cleanup_all_test_data(self):
        """Delete all test experiments"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    DELETE FROM experiments 
                    WHERE name LIKE 'TC-%' 
                       OR name LIKE 'Exp-%'
                       OR name LIKE 'TC-PERF-%'
                       OR name LIKE 'TC-INT-%'
                    RETURNING id
                """)
            )
            deleted = result.fetchall()
            session.commit()
            if deleted:
                logger.info(f"Cleaned up {len(deleted)} test experiments")
    
    async def cleanup_test_experiment(self, experiment_id: str):
        """Delete a specific test experiment"""
        with Session(engine) as session:
            session.execute(
                text("DELETE FROM experiments WHERE id = :experiment_id"),
                {"experiment_id": experiment_id}
            )
            session.commit()
    
    async def create_test_experiment(self, name: str, status: str = "running",
                                    end_date_offset_hours: int = 0,
                                    custom_end_date: datetime = None) -> str:
        """Create a test experiment with specified parameters"""
        now = datetime.now(timezone.utc)
        start_date = now - timedelta(days=7)
        
        if custom_end_date:
            end_date = custom_end_date
        else:
            end_date = now + timedelta(hours=end_date_offset_hours)
        
        with Session(engine) as session:
            result = session.execute(
                text("""
                    INSERT INTO experiments 
                    (store_id, name, description, status, target_event, traffic_allocation, 
                     primary_metric, start_date, end_date, created_at, updated_at)
                    VALUES 
                    (:store_id, :name, :description, :status, :target_event, :traffic_allocation,
                     :primary_metric, :start_date, :end_date, NOW(), NOW())
                    RETURNING id, created_at, updated_at
                """),
                {
                    "store_id": TEST_STORE_ID,
                    "name": name,
                    "description": f"Test experiment: {name}",
                    "status": status,
                    "target_event": "cart_abandonment",
                    "traffic_allocation": 50,
                    "primary_metric": "conversion_rate",
                    "start_date": start_date,
                    "end_date": end_date
                }
            )
            session.commit()
            row = result.fetchone()
            experiment_id = str(row[0])
            
        self.test_experiments.append(experiment_id)
        return experiment_id
    
    async def get_experiment_from_db(self, experiment_id: str) -> Optional[Dict]:
        """Retrieve experiment directly from database"""
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, name, status, end_date, start_date, created_at, updated_at
                    FROM experiments 
                    WHERE id = :experiment_id
                """),
                {"experiment_id": experiment_id}
            )
            row = result.fetchone()
            if row:
                return {
                    "id": str(row[0]),
                    "name": row[1],
                    "status": row[2],
                    "end_date": row[3],
                    "start_date": row[4],
                    "created_at": row[5],
                    "updated_at": row[6]
                }
        return None
    
    def log_test_start(self, test_case: str, description: str):
        """Log test case start"""
        logger.info(f"\n{'='*80}")
        logger.info(f"[{test_case}] {description}")
        logger.info("="*80)
    
    def log_step(self, step_num: int, description: str):
        """Log test step"""
        if self.verbose:
            logger.info(f"  Step {step_num}: {description}")
    
    def log_db_state(self, experiment: Dict, label: str = "DB State"):
        """Log database state"""
        if self.verbose:
            logger.info(f"  {label}:")
            logger.info(f"    - ID: {experiment['id']}")
            logger.info(f"    - Name: {experiment['name']}")
            logger.info(f"    - Status: {experiment['status']}")
            logger.info(f"    - End Date: {experiment['end_date']}")
            logger.info(f"    - Updated At: {experiment['updated_at']}")
    
    # ==================== TEST CASES ====================
    
    async def test_tc001_basic_auto_completion(self) -> TestResult:
        """TC-001: Basic Auto-Completion - Expired Experiment"""
        self.log_test_start("TC-001", "Basic Auto-Completion - Expired Experiment")
        
        try:
            # Step 1: Create expired experiment
            self.log_step(1, "Creating expired experiment (end_date 1 hour ago)")
            exp_id = await self.create_test_experiment(
                name="TC-001 Expired Experiment",
                end_date_offset_hours=-1
            )
            
            # Step 2: Query initial DB state
            self.log_step(2, "Querying database for initial state")
            initial = await self.get_experiment_from_db(exp_id)
            self.log_db_state(initial, "Initial DB State")
            
            if initial['status'] != 'running':
                return TestResult("TC-001", False, f"Initial status should be 'running', got '{initial['status']}'")
            
            original_updated_at = initial['updated_at']
            
            # Step 3: Run auto-complete service
            self.log_step(3, "Running auto-complete service")
            service = ExperimentAutoCompleteService()
            result = await service.check_and_complete_expired_experiments()
            
            logger.info(f"  Service result: {result}")
            
            # Step 4: Query final DB state
            self.log_step(4, "Querying database for final state")
            final = await self.get_experiment_from_db(exp_id)
            self.log_db_state(final, "Final DB State")
            
            # Step 5: Verify results
            self.log_step(5, "Verifying results")
            
            # Check service return values
            if result['checked_count'] != 1:
                return TestResult("TC-001", False, f"Expected checked_count=1, got {result['checked_count']}")
            
            if result['completed_count'] != 1:
                return TestResult("TC-001", False, f"Expected completed_count=1, got {result['completed_count']}")
            
            if exp_id not in result['completed_ids']:
                return TestResult("TC-001", False, f"Expected {exp_id} in completed_ids")
            
            # Check database state
            if final['status'] != 'completed':
                return TestResult("TC-001", False, f"Final status should be 'completed', got '{final['status']}'")
            
            if final['updated_at'] <= original_updated_at:
                return TestResult("TC-001", False, "updated_at should have changed")
            
            # Cleanup
            await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-001", True, "Expired experiment correctly auto-completed", 
                            db_verification=f"Status: {final['status']}, End Date: {final['end_date']}")
            
        except Exception as e:
            logger.error(f"TC-001 Error: {e}", exc_info=True)
            return TestResult("TC-001", False, f"Exception: {str(e)}")
    
    async def test_tc002_non_expired_experiment(self) -> TestResult:
        """TC-002: Non-Expired Experiment - Should NOT Auto-Complete"""
        self.log_test_start("TC-002", "Non-Expired Experiment - Should NOT Auto-Complete")
        
        try:
            # Step 1: Create active experiment
            self.log_step(1, "Creating active experiment (end_date 1 hour from now)")
            exp_id = await self.create_test_experiment(
                name="TC-002 Active Experiment",
                end_date_offset_hours=1
            )
            
            # Step 2: Query initial DB state
            self.log_step(2, "Querying database for initial state")
            initial = await self.get_experiment_from_db(exp_id)
            self.log_db_state(initial, "Initial DB State")
            
            original_end_date = initial['end_date']
            
            # Step 3: Run auto-complete service
            self.log_step(3, "Running auto-complete service")
            service = ExperimentAutoCompleteService()
            result = await service.check_and_complete_expired_experiments()
            
            logger.info(f"  Service result: {result}")
            
            # Step 4: Query final DB state
            self.log_step(4, "Querying database for final state")
            final = await self.get_experiment_from_db(exp_id)
            self.log_db_state(final, "Final DB State")
            
            # Step 5: Verify results
            self.log_step(5, "Verifying results")
            
            # Check service return values
            if result['checked_count'] != 0:
                return TestResult("TC-002", False, f"Expected checked_count=0, got {result['checked_count']}")
            
            if result['completed_count'] != 0:
                return TestResult("TC-002", False, f"Expected completed_count=0, got {result['completed_count']}")
            
            # Check database state
            if final['status'] != 'running':
                return TestResult("TC-002", False, f"Status should remain 'running', got '{final['status']}'")
            
            if final['end_date'] != original_end_date:
                return TestResult("TC-002", False, "end_date should not have changed")
            
            # Cleanup
            await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-002", True, "Active experiment correctly kept running",
                            db_verification=f"Status: {final['status']}, End Date unchanged")
            
        except Exception as e:
            logger.error(f"TC-002 Error: {e}", exc_info=True)
            return TestResult("TC-002", False, f"Exception: {str(e)}")
    
    async def test_tc003_already_completed(self) -> TestResult:
        """TC-003: Already Completed Experiment - Should NOT Change"""
        self.log_test_start("TC-003", "Already Completed Experiment - Should NOT Change")
        
        try:
            # Step 1: Create already completed experiment
            self.log_step(1, "Creating already completed experiment")
            exp_id = await self.create_test_experiment(
                name="TC-003 Already Completed",
                status="completed",
                custom_end_date=datetime.now(timezone.utc) - timedelta(days=7)
            )
            
            # Step 2: Query initial DB state
            self.log_step(2, "Querying database for initial state")
            initial = await self.get_experiment_from_db(exp_id)
            self.log_db_state(initial, "Initial DB State")
            
            original_end_date = initial['end_date']
            
            # Step 3: Run auto-complete service
            self.log_step(3, "Running auto-complete service")
            service = ExperimentAutoCompleteService()
            result = await service.check_and_complete_expired_experiments()
            
            logger.info(f"  Service result: {result}")
            
            # Step 4: Query final DB state
            self.log_step(4, "Querying database for final state")
            final = await self.get_experiment_from_db(exp_id)
            self.log_db_state(final, "Final DB State")
            
            # Step 5: Verify results
            self.log_step(5, "Verifying results")
            
            # Check service return values - should not be checked because status != 'running'
            if result['checked_count'] != 0:
                return TestResult("TC-003", False, f"Expected checked_count=0, got {result['checked_count']}")
            
            # Check database state
            if final['status'] != 'completed':
                return TestResult("TC-003", False, f"Status should remain 'completed', got '{final['status']}'")
            
            if final['end_date'] != original_end_date:
                return TestResult("TC-003", False, "end_date should not have changed")
            
            # Cleanup
            await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-003", True, "Already completed experiment unchanged",
                            db_verification=f"Status: {final['status']}, End Date unchanged")
            
        except Exception as e:
            logger.error(f"TC-003 Error: {e}", exc_info=True)
            return TestResult("TC-003", False, f"Exception: {str(e)}")
    
    async def test_tc004_multiple_expired(self) -> TestResult:
        """TC-004: Multiple Expired Experiments - Batch Processing"""
        self.log_test_start("TC-004", "Multiple Expired Experiments - Batch Processing")
        
        try:
            # Step 1: Create 3 expired experiments
            self.log_step(1, "Creating 3 expired experiments")
            exp_ids = []
            for i in range(1, 4):
                exp_id = await self.create_test_experiment(
                    name=f"TC-004-{i}",
                    end_date_offset_hours=-2
                )
                exp_ids.append(exp_id)
            
            logger.info(f"  Created experiments: {exp_ids}")
            
            # Step 2: Count running experiments
            self.log_step(2, "Counting running experiments in database")
            with Session(engine) as session:
                result = session.execute(
                    text("SELECT COUNT(*) FROM experiments WHERE status = 'running' AND name LIKE 'TC-004-%'")
                )
                initial_count = result.fetchone()[0]
            
            logger.info(f"  Initial running count: {initial_count}")
            
            if initial_count != 3:
                return TestResult("TC-004", False, f"Expected 3 running experiments, got {initial_count}")
            
            # Step 3: Run auto-complete service
            self.log_step(3, "Running auto-complete service")
            service = ExperimentAutoCompleteService()
            result = await service.check_and_complete_expired_experiments()
            
            logger.info(f"  Service result: {result}")
            
            # Step 4: Count completed experiments
            self.log_step(4, "Counting completed experiments in database")
            with Session(engine) as session:
                result_db = session.execute(
                    text("SELECT id, name, status FROM experiments WHERE name LIKE 'TC-004-%' ORDER BY name")
                )
                rows = result_db.fetchall()
                for row in rows:
                    logger.info(f"    {row[1]}: {row[2]}")
            
            # Step 5: Verify results
            self.log_step(5, "Verifying results")
            
            if result['checked_count'] != 3:
                return TestResult("TC-004", False, f"Expected checked_count=3, got {result['checked_count']}")
            
            if result['completed_count'] != 3:
                return TestResult("TC-004", False, f"Expected completed_count=3, got {result['completed_count']}")
            
            # Verify all are completed
            for exp_id in exp_ids:
                exp = await self.get_experiment_from_db(exp_id)
                if exp['status'] != 'completed':
                    return TestResult("TC-004", False, f"Experiment {exp_id} should be 'completed', got '{exp['status']}'")
            
            # Cleanup
            for exp_id in exp_ids:
                await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-004", True, f"All 3 expired experiments auto-completed",
                            db_verification=f"All 3 experiments status: completed")
            
        except Exception as e:
            logger.error(f"TC-004 Error: {e}", exc_info=True)
            return TestResult("TC-004", False, f"Exception: {str(e)}")
    
    async def test_tc005_mixed_scenarios(self) -> TestResult:
        """TC-005: Mixed Scenarios - Expired and Non-Expired"""
        self.log_test_start("TC-005", "Mixed Scenarios - Expired and Non-Expired")
        
        try:
            # Step 1: Create 4 experiments with different states
            self.log_step(1, "Creating 4 experiments (2 expired, 2 active)")
            
            exp1_id = await self.create_test_experiment(
                name="Exp-1-Expired",
                end_date_offset_hours=-2
            )
            exp2_id = await self.create_test_experiment(
                name="Exp-2-Expired",
                end_date_offset_hours=-1
            )
            exp3_id = await self.create_test_experiment(
                name="Exp-3-Active",
                end_date_offset_hours=2
            )
            exp4_id = await self.create_test_experiment(
                name="Exp-4-Active",
                end_date_offset_hours=24
            )
            
            logger.info(f"  Created: {exp1_id}, {exp2_id}, {exp3_id}, {exp4_id}")
            
            # Step 2: Run auto-complete service
            self.log_step(2, "Running auto-complete service")
            service = ExperimentAutoCompleteService()
            result = await service.check_and_complete_expired_experiments()
            
            logger.info(f"  Service result: {result}")
            
            # Step 3: Verify results
            self.log_step(3, "Verifying results")
            
            if result['checked_count'] != 2:
                return TestResult("TC-005", False, f"Expected checked_count=2, got {result['checked_count']}")
            
            if result['completed_count'] != 2:
                return TestResult("TC-005", False, f"Expected completed_count=2, got {result['completed_count']}")
            
            # Check individual experiments
            exp1 = await self.get_experiment_from_db(exp1_id)
            exp2 = await self.get_experiment_from_db(exp2_id)
            exp3 = await self.get_experiment_from_db(exp3_id)
            exp4 = await self.get_experiment_from_db(exp4_id)
            
            logger.info(f"  Exp-1: {exp1['status']}")
            logger.info(f"  Exp-2: {exp2['status']}")
            logger.info(f"  Exp-3: {exp3['status']}")
            logger.info(f"  Exp-4: {exp4['status']}")
            
            if exp1['status'] != 'completed':
                return TestResult("TC-005", False, f"Exp-1 should be 'completed', got '{exp1['status']}'")
            
            if exp2['status'] != 'completed':
                return TestResult("TC-005", False, f"Exp-2 should be 'completed', got '{exp2['status']}'")
            
            if exp3['status'] != 'running':
                return TestResult("TC-005", False, f"Exp-3 should be 'running', got '{exp3['status']}'")
            
            if exp4['status'] != 'running':
                return TestResult("TC-005", False, f"Exp-4 should be 'running', got '{exp4['status']}'")
            
            # Cleanup
            for exp_id in [exp1_id, exp2_id, exp3_id, exp4_id]:
                await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-005", True, "Mixed scenarios handled correctly",
                            db_verification="Expired: completed, Active: running")
            
        except Exception as e:
            logger.error(f"TC-005 Error: {e}", exc_info=True)
            return TestResult("TC-005", False, f"Exception: {str(e)}")
    
    async def test_tc006_paused_experiment(self) -> TestResult:
        """TC-006: Paused Experiment - Should NOT Auto-Complete"""
        self.log_test_start("TC-006", "Paused Experiment - Should NOT Auto-Complete")
        
        try:
            # Step 1: Create paused expired experiment
            self.log_step(1, "Creating paused expired experiment")
            exp_id = await self.create_test_experiment(
                name="TC-006 Paused Expired",
                status="paused",
                end_date_offset_hours=-1
            )
            
            # Step 2: Query initial DB state
            self.log_step(2, "Querying database for initial state")
            initial = await self.get_experiment_from_db(exp_id)
            self.log_db_state(initial, "Initial DB State")
            
            # Step 3: Run auto-complete service
            self.log_step(3, "Running auto-complete service")
            service = ExperimentAutoCompleteService()
            result = await service.check_and_complete_expired_experiments()
            
            logger.info(f"  Service result: {result}")
            
            # Step 4: Query final DB state
            self.log_step(4, "Querying database for final state")
            final = await self.get_experiment_from_db(exp_id)
            self.log_db_state(final, "Final DB State")
            
            # Step 5: Verify results
            self.log_step(5, "Verifying results")
            
            if result['checked_count'] != 0:
                return TestResult("TC-006", False, f"Expected checked_count=0, got {result['checked_count']}")
            
            if final['status'] != 'paused':
                return TestResult("TC-006", False, f"Status should remain 'paused', got '{final['status']}'")
            
            # Cleanup
            await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-006", True, "Paused experiment correctly not auto-completed",
                            db_verification=f"Status: {final['status']}")
            
        except Exception as e:
            logger.error(f"TC-006 Error: {e}", exc_info=True)
            return TestResult("TC-006", False, f"Exception: {str(e)}")
    
    async def test_tc007_null_end_date(self) -> TestResult:
        """TC-007: Null End Date - Should NOT Auto-Complete"""
        self.log_test_start("TC-007", "Null End Date - Should NOT Auto-Complete")
        
        try:
            # Step 1: Create experiment with null end_date
            self.log_step(1, "Creating experiment with null end_date")
            
            now = datetime.now(timezone.utc)
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        INSERT INTO experiments 
                        (store_id, name, description, status, target_event, traffic_allocation, 
                         primary_metric, start_date, end_date, created_at, updated_at)
                        VALUES 
                        (:store_id, :name, :description, :status, :target_event, :traffic_allocation,
                         :primary_metric, :start_date, NULL, NOW(), NOW())
                        RETURNING id
                    """),
                    {
                        "store_id": TEST_STORE_ID,
                        "name": "TC-007 Null End Date",
                        "description": "Test experiment with null end_date",
                        "status": "running",
                        "target_event": "cart_abandonment",
                        "traffic_allocation": 50,
                        "primary_metric": "conversion_rate",
                        "start_date": now - timedelta(days=7)
                    }
                )
                session.commit()
                row = result.fetchone()
                exp_id = str(row[0])
            
            self.test_experiments.append(exp_id)
            
            # Step 2: Query initial DB state
            self.log_step(2, "Querying database for initial state")
            initial = await self.get_experiment_from_db(exp_id)
            self.log_db_state(initial, "Initial DB State")
            
            if initial['end_date'] is not None:
                return TestResult("TC-007", False, f"Initial end_date should be NULL, got {initial['end_date']}")
            
            # Step 3: Run auto-complete service
            self.log_step(3, "Running auto-complete service")
            service = ExperimentAutoCompleteService()
            result = await service.check_and_complete_expired_experiments()
            
            logger.info(f"  Service result: {result}")
            
            # Step 4: Query final DB state
            self.log_step(4, "Querying database for final state")
            final = await self.get_experiment_from_db(exp_id)
            self.log_db_state(final, "Final DB State")
            
            # Step 5: Verify results
            self.log_step(5, "Verifying results")
            
            if result['checked_count'] != 0:
                return TestResult("TC-007", False, f"Expected checked_count=0, got {result['checked_count']}")
            
            if final['status'] != 'running':
                return TestResult("TC-007", False, f"Status should remain 'running', got '{final['status']}'")
            
            if final['end_date'] is not None:
                return TestResult("TC-007", False, f"end_date should remain NULL, got {final['end_date']}")
            
            # Cleanup
            await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-007", True, "Null end_date experiment correctly not auto-completed",
                            db_verification=f"Status: {final['status']}, End Date: NULL")
            
        except Exception as e:
            logger.error(f"TC-007 Error: {e}", exc_info=True)
            return TestResult("TC-007", False, f"Exception: {str(e)}")
    
    async def test_tc008_continuous_loop(self) -> TestResult:
        """TC-008: Continuous Runner Loop Test"""
        self.log_test_start("TC-008", "Continuous Runner Loop Test")
        
        try:
            # Step 1: Create shutdown event
            self.log_step(1, "Creating shutdown event")
            shutdown_event = asyncio.Event()
            
            # Step 2: Start continuous service
            self.log_step(2, "Starting continuous service")
            service = ExperimentAutoCompleteService()
            service.interval_seconds = 2  # Short interval for testing
            
            task = asyncio.create_task(
                service.run_continuous(shutdown_event),
                name="experiment_auto_complete"
            )
            
            # Step 3: Wait for first cycle
            self.log_step(3, "Waiting for first check cycle (2 seconds)")
            await asyncio.sleep(2)
            
            # Step 4: Create expired experiment
            self.log_step(4, "Creating expired experiment")
            exp_id = await self.create_test_experiment(
                name="TC-008 Loop Test",
                end_date_offset_hours=-1
            )
            
            # Step 5: Wait for auto-completion
            self.log_step(5, "Waiting for auto-completion (3 seconds)")
            await asyncio.sleep(3)
            
            # Step 6: Query database
            self.log_step(6, "Querying database")
            exp = await self.get_experiment_from_db(exp_id)
            self.log_db_state(exp, "DB State")
            
            if exp['status'] != 'completed':
                shutdown_event.set()
                await task
                return TestResult("TC-008", False, f"Experiment should be 'completed', got '{exp['status']}'")
            
            # Step 7: Shutdown
            self.log_step(7, "Signaling shutdown")
            shutdown_event.set()
            
            # Wait for task to complete with timeout
            try:
                await asyncio.wait_for(task, timeout=5.0)
                logger.info("  Task completed successfully")
            except asyncio.TimeoutError:
                task.cancel()
                return TestResult("TC-008", False, "Task did not stop within timeout")
            
            # Cleanup
            await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-008", True, "Continuous loop works correctly",
                            db_verification=f"Status: {exp['status']}")
            
        except Exception as e:
            logger.error(f"TC-008 Error: {e}", exc_info=True)
            return TestResult("TC-008", False, f"Exception: {str(e)}")
    
    async def test_tc009_disabled_config(self) -> TestResult:
        """TC-009: Service Disabled Configuration"""
        self.log_test_start("TC-009", "Service Disabled Configuration")
        
        try:
            # Step 1: Create service with disabled config
            self.log_step(1, "Creating service with EXPERIMENT_AUTO_COMPLETE_ENABLED=false")
            
            # Temporarily set env var
            original_env = os.environ.get('EXPERIMENT_AUTO_COMPLETE_ENABLED')
            os.environ['EXPERIMENT_AUTO_COMPLETE_ENABLED'] = 'false'
            
            service = ExperimentAutoCompleteService()
            
            # Step 2: Create expired experiment
            self.log_step(2, "Creating expired experiment")
            exp_id = await self.create_test_experiment(
                name="TC-009 Disabled Test",
                end_date_offset_hours=-1
            )
            
            # Step 3: Run service
            self.log_step(3, "Running disabled service")
            result = await service.check_and_complete_expired_experiments()
            
            logger.info(f"  Service result: {result}")
            
            # Step 4: Query database
            self.log_step(4, "Querying database")
            exp = await self.get_experiment_from_db(exp_id)
            self.log_db_state(exp, "DB State")
            
            # Step 5: Verify results
            self.log_step(5, "Verifying results")
            
            if result['checked_count'] != 0:
                # Restore env var
                if original_env is not None:
                    os.environ['EXPERIMENT_AUTO_COMPLETE_ENABLED'] = original_env
                else:
                    del os.environ['EXPERIMENT_AUTO_COMPLETE_ENABLED']
                return TestResult("TC-009", False, f"Expected checked_count=0, got {result['checked_count']}")
            
            if exp['status'] != 'running':
                # Restore env var
                if original_env is not None:
                    os.environ['EXPERIMENT_AUTO_COMPLETE_ENABLED'] = original_env
                else:
                    del os.environ['EXPERIMENT_AUTO_COMPLETE_ENABLED']
                return TestResult("TC-009", False, f"Status should remain 'running', got '{exp['status']}'")
            
            # Restore env var
            if original_env is not None:
                os.environ['EXPERIMENT_AUTO_COMPLETE_ENABLED'] = original_env
            else:
                del os.environ['EXPERIMENT_AUTO_COMPLETE_ENABLED']
            
            # Cleanup
            await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-009", True, "Disabled service correctly does nothing",
                            db_verification=f"Status: {exp['status']}")
            
        except Exception as e:
            logger.error(f"TC-009 Error: {e}", exc_info=True)
            return TestResult("TC-009", False, f"Exception: {str(e)}")
    
    async def test_tc010_concurrent_access(self) -> TestResult:
        """TC-010: Concurrent Access - Race Condition"""
        self.log_test_start("TC-010", "Concurrent Access - Race Condition")
        
        try:
            # Step 1: Create expired experiment
            self.log_step(1, "Creating expired experiment")
            exp_id = await self.create_test_experiment(
                name="TC-010 Concurrent Test",
                end_date_offset_hours=-1
            )
            
            # Step 2: Define concurrent tasks
            self.log_step(2, "Setting up concurrent tasks")
            
            async def task_a():
                """Auto-complete task"""
                service = ExperimentAutoCompleteService()
                result = await service.check_and_complete_expired_experiments()
                return ('auto_complete', result)
            
            async def task_b():
                """Pause experiment task"""
                await asyncio.sleep(0.1)  # Small delay to create race condition
                with Session(engine) as session:
                    session.execute(
                        text("""
                            UPDATE experiments 
                            SET status = 'paused', updated_at = NOW()
                            WHERE id = :experiment_id
                            AND status = 'running'
                        """),
                        {"experiment_id": exp_id}
                    )
                    session.commit()
                return ('pause', None)
            
            # Step 3: Run tasks concurrently
            self.log_step(3, "Running tasks concurrently")
            results = await asyncio.gather(task_a(), task_b(), return_exceptions=True)
            
            logger.info(f"  Task results: {results}")
            
            # Step 4: Query final state
            self.log_step(4, "Querying final database state")
            exp = await self.get_experiment_from_db(exp_id)
            self.log_db_state(exp, "Final DB State")
            
            # Step 5: Verify results
            self.log_step(5, "Verifying results")
            
            # Check no exceptions
            for result in results:
                if isinstance(result, Exception):
                    return TestResult("TC-010", False, f"Exception in concurrent task: {result}")
            
            # Check experiment is in valid state
            if exp['status'] not in ['completed', 'paused']:
                return TestResult("TC-010", False, f"Invalid final status: {exp['status']}")
            
            # Cleanup
            await self.cleanup_test_experiment(exp_id)
            
            return TestResult("TC-010", True, f"Concurrent access handled safely (final status: {exp['status']})",
                            db_verification=f"Status: {exp['status']}")
            
        except Exception as e:
            logger.error(f"TC-010 Error: {e}", exc_info=True)
            return TestResult("TC-010", False, f"Exception: {str(e)}")
    
    async def test_tcint001_scheduler_integration(self) -> TestResult:
        """TC-INT-001: Scheduler Runner Integration"""
        self.log_test_start("TC-INT-001", "Scheduler Runner Integration")
        
        try:
            # This test verifies the scheduler_runner.py integration
            # We'll check that both services can be imported and initialized
            
            self.log_step(1, "Importing scheduler_runner module")
            from scheduler_runner import SchedulerRunner
            
            self.log_step(2, "Creating SchedulerRunner instance")
            runner = SchedulerRunner()
            
            # Verify both services are present
            if not hasattr(runner, 'scheduler'):
                return TestResult("TC-INT-001", False, "SchedulerRunner missing 'scheduler' attribute")
            
            if not hasattr(runner, 'experiment_service'):
                return TestResult("TC-INT-001", False, "SchedulerRunner missing 'experiment_service' attribute")
            
            self.log_step(3, "Verifying service configuration")
            logger.info(f"  Campaign scheduler interval: {runner.scheduler.interval_seconds}s")
            logger.info(f"  Experiment service interval: {runner.experiment_service.interval_seconds}s")
            logger.info(f"  Experiment service enabled: {runner.experiment_service.enabled}")
            
            return TestResult("TC-INT-001", True, "Scheduler runner integration verified",
                            db_verification="N/A - Integration test")
            
        except Exception as e:
            logger.error(f"TC-INT-001 Error: {e}", exc_info=True)
            return TestResult("TC-INT-001", False, f"Exception: {str(e)}")
    
    async def test_tcperf001_large_batch(self) -> TestResult:
        """TC-PERF-001: Large Batch Processing (100+ Experiments)"""
        self.log_test_start("TC-PERF-001", "Large Batch Processing (100+ Experiments)")
        
        try:
            # Step 1: Create 100 expired experiments
            self.log_step(1, "Creating 100 expired experiments")
            exp_ids = []
            
            now = datetime.now(timezone.utc)
            start_time = time.time()
            
            with Session(engine) as session:
                for i in range(100):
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
                            "store_id": TEST_STORE_ID,
                            "name": f"TC-PERF-001-{i:03d}",
                            "description": f"Performance test experiment {i}",
                            "status": "running",
                            "target_event": "cart_abandonment",
                            "traffic_allocation": 50,
                            "primary_metric": "conversion_rate",
                            "start_date": now - timedelta(days=7),
                            "end_date": now - timedelta(hours=2)
                        }
                    )
                    row = result.fetchone()
                    exp_ids.append(str(row[0]))
                session.commit()
            
            create_time = time.time() - start_time
            logger.info(f"  Created 100 experiments in {create_time:.2f}s")
            
            # Step 2: Run auto-complete service
            self.log_step(2, "Running auto-complete service")
            service = ExperimentAutoCompleteService()
            
            start_time = time.time()
            result = await service.check_and_complete_expired_experiments()
            process_time = time.time() - start_time
            
            logger.info(f"  Service result: {result}")
            logger.info(f"  Processing time: {process_time:.2f}s")
            
            # Step 3: Verify results
            self.log_step(3, "Verifying results")
            
            if result['checked_count'] != 100:
                return TestResult("TC-PERF-001", False, f"Expected checked_count=100, got {result['checked_count']}")
            
            if result['completed_count'] != 100:
                return TestResult("TC-PERF-001", False, f"Expected completed_count=100, got {result['completed_count']}")
            
            if process_time > 30:
                return TestResult("TC-PERF-001", False, f"Processing time {process_time:.2f}s exceeds 30s limit")
            
            # Step 4: Verify in database
            self.log_step(4, "Verifying in database")
            with Session(engine) as session:
                result_db = session.execute(
                    text("""
                        SELECT COUNT(*) as completed_count 
                        FROM experiments 
                        WHERE name LIKE 'TC-PERF-001-%' 
                        AND status = 'completed'
                    """)
                )
                completed_count = result_db.fetchone()[0]
            
            logger.info(f"  Database shows {completed_count} completed experiments")
            
            if completed_count != 100:
                return TestResult("TC-PERF-001", False, f"Database shows {completed_count} completed, expected 100")
            
            # Cleanup
            with Session(engine) as session:
                session.execute(
                    text("DELETE FROM experiments WHERE name LIKE 'TC-PERF-001-%'")
                )
                session.commit()
            
            return TestResult("TC-PERF-001", True, 
                            f"100 experiments processed in {process_time:.2f}s",
                            db_verification=f"All 100 experiments: completed")
            
        except Exception as e:
            logger.error(f"TC-PERF-001 Error: {e}", exc_info=True)
            return TestResult("TC-PERF-001", False, f"Exception: {str(e)}")
    
    async def run_all_tests(self, specific_test: str = None) -> List[TestResult]:
        """Run all or specific test cases"""
        await self.setup()
        
        tests = [
            ("TC-001", self.test_tc001_basic_auto_completion),
            ("TC-002", self.test_tc002_non_expired_experiment),
            ("TC-003", self.test_tc003_already_completed),
            ("TC-004", self.test_tc004_multiple_expired),
            ("TC-005", self.test_tc005_mixed_scenarios),
            ("TC-006", self.test_tc006_paused_experiment),
            ("TC-007", self.test_tc007_null_end_date),
            ("TC-008", self.test_tc008_continuous_loop),
            ("TC-009", self.test_tc009_disabled_config),
            ("TC-010", self.test_tc010_concurrent_access),
            ("TC-INT-001", self.test_tcint001_scheduler_integration),
            ("TC-PERF-001", self.test_tcperf001_large_batch),
        ]
        
        results = []
        
        for test_name, test_func in tests:
            if specific_test and test_name != specific_test:
                continue
            
            try:
                result = await test_func()
                results.append(result)
                logger.info(f"\n{result}")
            except Exception as e:
                error_result = TestResult(test_name, False, f"Unhandled exception: {str(e)}")
                results.append(error_result)
                logger.error(f"\n{error_result}")
        
        await self.teardown()
        return results
    
    def print_summary(self, results: List[TestResult]):
        """Print test execution summary"""
        logger.info("\n" + "=" * 80)
        logger.info("TEST EXECUTION SUMMARY")
        logger.info("=" * 80)
        
        passed = sum(1 for r in results if r.passed)
        failed = sum(1 for r in results if not r.passed)
        total = len(results)
        
        logger.info(f"\nTotal Tests: {total}")
        logger.info(f"Passed: {passed}")
        logger.info(f"Failed: {failed}")
        logger.info(f"Success Rate: {passed/total*100:.1f}%")
        
        logger.info("\n" + "-" * 80)
        logger.info("Detailed Results:")
        logger.info("-" * 80)
        
        for result in results:
            status = "✓ PASS" if result.passed else "✗ FAIL"
            logger.info(f"{status} | {result.test_case}: {result.message}")
        
        logger.info("\n" + "=" * 80)
        
        if failed == 0:
            logger.info("✓ ALL TESTS PASSED")
        else:
            logger.info(f"✗ {failed} TEST(S) FAILED")
        
        logger.info("=" * 80)


async def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description="Experiment Auto-Complete Service Test Suite")
    parser.add_argument("--test-case", help="Run specific test case (e.g., TC-001)")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose output")
    args = parser.parse_args()
    
    suite = ExperimentAutoCompleteTestSuite(verbose=args.verbose)
    results = await suite.run_all_tests(specific_test=args.test_case)
    suite.print_summary(results)
    
    # Exit with appropriate code
    failed_count = sum(1 for r in results if not r.passed)
    sys.exit(0 if failed_count == 0 else 1)


if __name__ == "__main__":
    asyncio.run(main())
