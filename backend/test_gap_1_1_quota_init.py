#!/usr/bin/env python3
"""Test 1: Proactive Quota Initialization (Gap 1.1)"""

import sys
import asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.cost_control_service import CostControlService

def test_quota_initialization():
    print("=" * 60)
    print("TEST 1: Proactive Quota Initialization (Gap 1.1)")
    print("=" * 60)
    
    # Get a store
    with Session(engine) as session:
        result = session.execute(text("SELECT id FROM stores LIMIT 1"))
        store_id = result.scalar()
        print(f"\nUsing store_id: {store_id}")
    
    # Test 1: Initialize quota with default budget
    print("\n--- Test 1.1: Default Budget ---")
    result = asyncio.run(CostControlService.initialize_store_billing_quota(store_id))
    print(f"Result: {result}")
    
    assert result['success'] is True, f"Failed: {result.get('error')}"
    assert 'quota_id' in result, "Missing quota_id"
    
    if result.get('created'):
        assert result['monthly_budget'] == 10.00, f"Expected 10.00, got {result['monthly_budget']}"
        print(f"✓ Quota created with default budget: ${result['monthly_budget']}")
    else:
        print(f"✓ Quota already exists: {result['quota_id']}")
    
    # Test 2: Try to create duplicate (should return existing)
    print("\n--- Test 1.2: Duplicate Prevention ---")
    result2 = asyncio.run(CostControlService.initialize_store_billing_quota(store_id))
    print(f"Result: {result2}")
    
    assert result2['success'] is True
    assert result2.get('created') is False, "Should not create duplicate"
    assert result2['quota_id'] == result['quota_id'], "Should return same quota"
    print("✓ Duplicate prevention works")
    
    # Test 3: Custom budget
    print("\n--- Test 1.3: Custom Budget ---")
    # Get a different store for custom budget test
    with Session(engine) as session:
        result = session.execute(text("SELECT id FROM stores OFFSET 1 LIMIT 1"))
        store_id_2 = result.scalar()
    
    if store_id_2:
        result3 = asyncio.run(CostControlService.initialize_store_billing_quota(
            store_id_2, monthly_budget=25.00
        ))
        print(f"Result: {result3}")
        
        if result3.get('created'):
            assert result3['monthly_budget'] == 25.00, f"Expected 25.00, got {result3['monthly_budget']}"
            print(f"✓ Custom budget set: ${result3['monthly_budget']}")
        else:
            print(f"✓ Quota already exists")
    
    print("\n" + "=" * 60)
    print("TEST 1 PASSED: Quota initialization works correctly")
    print("=" * 60)
    
    return True

if __name__ == "__main__":
    try:
        success = test_quota_initialization()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ TEST 1 FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
