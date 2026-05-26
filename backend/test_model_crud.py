#!/usr/bin/env python3
"""Test 2: SQLAlchemy Model CRUD Operations"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from datetime import date
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.models.store_metrics_daily_sqlalchemy import StoreMetricsDailySQL

def test_model_crud():
    print("=" * 60)
    print("TEST 2: SQLAlchemy Model CRUD Operations")
    print("=" * 60)
    
    # Get a real store_id from database
    with Session(engine) as session:
        result = session.execute(text("SELECT id FROM stores LIMIT 1"))
        store_id = result.scalar()
        print(f"\nUsing store_id: {store_id}")
    
    test_date = date.today()
    
    # CREATE
    print("\n--- CREATE ---")
    with Session(engine) as session:
        metrics = StoreMetricsDailySQL(
            store_id=store_id,
            date=test_date,
            messages_sent=100,
            emails_sent=50,
            ai_messages_sent=25,
            revenue_attributed=Decimal("500.00"),
            billable_revenue=Decimal("450.00"),
            calculated_fee=Decimal("50.00"),
            ai_cost_incurred=Decimal("10.00"),
            product_views=200,
            cart_adds=30
        )
        session.add(metrics)
        session.commit()
        print(f"✓ Created record for store {store_id} on {test_date}")
    
    # READ
    print("\n--- READ ---")
    with Session(engine) as session:
        result = session.query(StoreMetricsDailySQL).filter_by(
            store_id=store_id, date=test_date
        ).first()
        
        assert result is not None, "Record not found"
        assert result.messages_sent == 100, f"messages_sent mismatch: {result.messages_sent}"
        assert result.revenue_attributed == Decimal("500.00"), f"revenue mismatch: {result.revenue_attributed}"
        print(f"✓ Read successful")
        print(f"  - messages_sent: {result.messages_sent}")
        print(f"  - revenue_attributed: {result.revenue_attributed}")
        print(f"  - ai_cost_incurred: {result.ai_cost_incurred}")
    
    # UPDATE
    print("\n--- UPDATE ---")
    with Session(engine) as session:
        result = session.query(StoreMetricsDailySQL).filter_by(
            store_id=store_id, date=test_date
        ).first()
        
        result.messages_sent = 200
        result.revenue_attributed = Decimal("1000.00")
        session.commit()
        
        # Verify update
        updated = session.query(StoreMetricsDailySQL).filter_by(
            store_id=store_id, date=test_date
        ).first()
        
        assert updated.messages_sent == 200, "Update failed for messages_sent"
        assert updated.revenue_attributed == Decimal("1000.00"), "Update failed for revenue"
        print(f"✓ Update successful")
        print(f"  - messages_sent: {updated.messages_sent}")
        print(f"  - revenue_attributed: {updated.revenue_attributed}")
    
    # Test helper properties
    print("\n--- HELPER PROPERTIES ---")
    with Session(engine) as session:
        result = session.query(StoreMetricsDailySQL).filter_by(
            store_id=store_id, date=test_date
        ).first()
        
        print(f"  - roi: {result.roi}")
        print(f"  - conversion_rate: {result.conversion_rate}")
        print(f"✓ Helper properties work")
    
    # DELETE (cleanup)
    print("\n--- DELETE (Cleanup) ---")
    with Session(engine) as session:
        result = session.query(StoreMetricsDailySQL).filter_by(
            store_id=store_id, date=test_date
        ).first()
        
        session.delete(result)
        session.commit()
        
        # Verify deletion
        deleted = session.query(StoreMetricsDailySQL).filter_by(
            store_id=store_id, date=test_date
        ).first()
        
        assert deleted is None, "Delete failed - record still exists"
        print(f"✓ Delete successful")
    
    print("\n" + "=" * 60)
    print("TEST 2 PASSED: All CRUD operations work correctly")
    print("=" * 60)
    
    return True

if __name__ == "__main__":
    try:
        success = test_model_crud()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ TEST 2 FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
