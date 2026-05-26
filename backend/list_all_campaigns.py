#!/usr/bin/env python3
"""
Script to list all campaigns in the system.
"""
import asyncio
import sys
import os
from datetime import datetime

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.database_service import db_service
from sqlalchemy import text
from sqlalchemy.orm import Session


async def list_all_campaigns():
    """List all campaigns from the campaign_execution table."""
    with Session(db_service.get_engine()) as session:
        # Query all campaigns with related information
        result = session.execute(
            text("""
                SELECT 
                    ce.id,
                    ce.campaign_type,
                    ce.status,
                    ce.scheduled_at,
                    ce.executed_at,
                    ce.completed_at,
                    ce.error_message,
                    ce.created_at,
                    ce.updated_at,
                    s.name as store_name,
                    s.id as store_id,
                    c.email as customer_email,
                    c.id as customer_id,
                    ad.decision_type
                FROM campaign_execution ce
                LEFT JOIN stores s ON ce.store_id = s.id
                LEFT JOIN customers c ON ce.customer_id = c.id
                LEFT JOIN ai_decisions ad ON ce.decision_id = ad.id
                ORDER BY ce.created_at DESC
            """)
        )
        
        rows = result.fetchall()
        
        if not rows:
            print("No campaigns found in the system.")
            return
        
        print("=" * 120)
        print(f"{'ID':<36} {'Type':<25} {'Status':<12} {'Store':<20} {'Customer':<25} {'Scheduled At'}")
        print("=" * 120)
        
        for row in rows:
            # row[0]=id, row[1]=campaign_type, row[2]=status, row[3]=scheduled_at
            # row[4]=executed_at, row[5]=completed_at, row[6]=error_message
            # row[7]=created_at, row[8]=updated_at, row[9]=store_name, row[10]=store_id
            # row[11]=customer_email, row[12]=customer_id, row[13]=decision_type
            campaign_id = str(row[0])[:36]
            campaign_type = row[1][:25] if row[1] else "N/A"
            status = row[2][:12] if row[2] else "N/A"
            store_name = (row[9][:20] if row[9] else "N/A") if len(row) > 9 else "N/A"
            customer_email = (row[11][:25] if row[11] else "N/A") if len(row) > 11 else "N/A"
            scheduled_at = row[3].strftime("%Y-%m-%d %H:%M") if row[3] else "N/A"
            
            print(f"{campaign_id:<36} {campaign_type:<25} {status:<12} {store_name:<20} {customer_email:<25} {scheduled_at}")
        
        print("=" * 120)
        print(f"\nTotal campaigns: {len(rows)}")
        
        # Print summary by status
        print("\n--- Campaign Summary by Status ---")
        status_result = session.execute(
            text("""
                SELECT status, COUNT(*) as count
                FROM campaign_execution
                GROUP BY status
                ORDER BY count DESC
            """)
        )
        status_rows = status_result.fetchall()
        for status_row in status_rows:
            print(f"  {status_row[0]}: {status_row[1]}")
        
        # Print summary by campaign type
        print("\n--- Campaign Summary by Type ---")
        type_result = session.execute(
            text("""
                SELECT campaign_type, COUNT(*) as count
                FROM campaign_execution
                GROUP BY campaign_type
                ORDER BY count DESC
            """)
        )
        type_rows = type_result.fetchall()
        for type_row in type_rows:
            print(f"  {type_row[0]}: {type_row[1]}")


if __name__ == "__main__":
    asyncio.run(list_all_campaigns())
