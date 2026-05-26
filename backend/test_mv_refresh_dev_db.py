#!/usr/bin/env python3
"""
Test materialized view refresh with development database
Uses real database connection - no mocks
"""

import logging
import sys
import os
from datetime import datetime

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_unique_indexes_exist():
    """Test that unique indexes exist on materialized views"""
    logger.info("=" * 60)
    logger.info("Step 1: Checking unique indexes on materialized views...")
    logger.info("=" * 60)
    
    with Session(engine) as session:
        # Check for unique indexes on materialized views
        query = text("""
            SELECT 
                schemaname,
                tablename,
                indexname,
                indexdef
            FROM pg_indexes
            WHERE schemaname = 'public'
            AND tablename IN (
                'store_revenue_analytics_daily',
                'store_analytics_daily', 
                'campaign_performance_daily'
            )
            AND indexdef LIKE '%UNIQUE%'
            ORDER BY tablename, indexname;
        """)
        
        result = session.execute(query)
        indexes = result.fetchall()
        
        if not indexes:
            logger.error("No unique indexes found! Migration may not have been applied.")
            return False
        
        logger.info(f"Found {len(indexes)} unique index(es):")
        for idx in indexes:
            logger.info(f"  - {idx.indexname} on {idx.tablename}")
        
        return True


def test_concurrent_refresh():
    """Test REFRESH MATERIALIZED VIEW CONCURRENTLY"""
    logger.info("")
    logger.info("=" * 60)
    logger.info("Step 2: Testing CONCURRENTLY refresh...")
    logger.info("=" * 60)
    
    materialized_views = [
        'store_revenue_analytics_daily',
        'store_analytics_daily',
        'campaign_performance_daily'
    ]
    
    with Session(engine) as session:
        for view_name in materialized_views:
            try:
                logger.info(f"Refreshing {view_name} CONCURRENTLY...")
                start_time = datetime.now()
                
                session.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {view_name}"))
                session.commit()
                
                elapsed = (datetime.now() - start_time).total_seconds()
                logger.info(f"  SUCCESS - Refreshed in {elapsed:.2f}s")
                
            except Exception as e:
                logger.error(f"  FAILED - {e}")
                session.rollback()
                return False
    
    return True


def test_refresh_functions():
    """Test the refresh functions"""
    logger.info("")
    logger.info("=" * 60)
    logger.info("Step 3: Testing refresh functions...")
    logger.info("=" * 60)
    
    functions = [
        'refresh_revenue_analytics_materialized_view()',
        'refresh_analytics_materialized_views()',
        'refresh_billing_summary()'
    ]
    
    with Session(engine) as session:
        for func in functions:
            try:
                logger.info(f"Calling {func}...")
                start_time = datetime.now()
                
                session.execute(text(f"SELECT {func}"))
                session.commit()
                
                elapsed = (datetime.now() - start_time).total_seconds()
                logger.info(f"  SUCCESS - Executed in {elapsed:.2f}s")
                
            except Exception as e:
                logger.error(f"  FAILED - {e}")
                session.rollback()
                return False
    
    return True


def test_english_error_messages():
    """Test that PostgreSQL returns English error messages"""
    logger.info("")
    logger.info("=" * 60)
    logger.info("Step 4: Verifying English error messages...")
    logger.info("=" * 60)
    
    with Session(engine) as session:
        try:
            # Try to execute an invalid query to trigger an error
            session.execute(text("SELECT * FROM nonexistent_table_xyz"))
        except Exception as e:
            error_msg = str(e)
            logger.info(f"Error message received: {error_msg[:200]}...")
            
            # Check if the error message contains Chinese characters
            # Chinese characters typically fall in these Unicode ranges
            has_chinese = any('\u4e00' <= c <= '\u9fff' for c in error_msg)
            
            if has_chinese:
                logger.error("ERROR: Error message contains Chinese characters!")
                logger.error("The lc_messages setting may not be applied correctly.")
                return False
            else:
                logger.info("SUCCESS: Error message is in English (no Chinese characters detected)")
                return True
    
    return True


def run_all_tests():
    """Run all tests"""
    logger.info("Starting Materialized View Refresh Tests")
    logger.info(f"Database URL: {engine.url}")
    logger.info("")
    
    tests = [
        ("Unique Indexes", test_unique_indexes_exist),
        ("Concurrent Refresh", test_concurrent_refresh),
        ("Refresh Functions", test_refresh_functions),
        ("English Error Messages", test_english_error_messages),
    ]
    
    results = []
    for test_name, test_func in tests:
        try:
            success = test_func()
            results.append((test_name, success))
        except Exception as e:
            logger.error(f"Test '{test_name}' crashed: {e}", exc_info=True)
            results.append((test_name, False))
    
    # Print summary
    logger.info("")
    logger.info("=" * 60)
    logger.info("TEST SUMMARY")
    logger.info("=" * 60)
    
    for test_name, success in results:
        status = "PASS" if success else "FAIL"
        logger.info(f"  [{status}] {test_name}")
    
    all_passed = all(success for _, success in results)
    
    logger.info("")
    if all_passed:
        logger.info("All tests PASSED!")
        return 0
    else:
        logger.error("Some tests FAILED!")
        return 1


if __name__ == "__main__":
    exit_code = run_all_tests()
    sys.exit(exit_code)
