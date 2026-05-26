#!/usr/bin/env python3
"""
Check if store_revenue_analytics_daily has duplicate rows for (store_id, date)
"""

import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def check_duplicates():
    """Check for duplicate rows in the materialized view"""
    logger.info("Checking for duplicates in store_revenue_analytics_daily...")
    
    with Session(engine) as session:
        # Check if (store_id, date) has duplicates
        query = text("""
            SELECT store_id, date, COUNT(*) as cnt
            FROM store_revenue_analytics_daily
            GROUP BY store_id, date
            HAVING COUNT(*) > 1
            LIMIT 10;
        """)
        
        result = session.execute(query)
        duplicates = result.fetchall()
        
        if duplicates:
            logger.info(f"Found {len(duplicates)} store_id/date combinations with duplicates:")
            for row in duplicates:
                logger.info(f"  store_id={row.store_id}, date={row.date}, count={row.cnt}")
        else:
            logger.info("No duplicates found for (store_id, date) combination")
        
        # Check total row count
        count_query = text("SELECT COUNT(*) FROM store_revenue_analytics_daily")
        total = session.execute(count_query).scalar()
        logger.info(f"Total rows in view: {total}")
        
        # Check distinct store_id/date count
        distinct_query = text("""
            SELECT COUNT(DISTINCT (store_id, date)) 
            FROM store_revenue_analytics_daily
        """)
        distinct_count = session.execute(distinct_query).scalar()
        logger.info(f"Distinct (store_id, date) combinations: {distinct_count}")
        
        if total != distinct_count:
            logger.warning(f"Difference: {total - distinct_count} rows are duplicates")
        
        return len(duplicates) == 0


if __name__ == "__main__":
    success = check_duplicates()
    sys.exit(0 if success else 1)
