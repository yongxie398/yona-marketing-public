"""
Test script to verify ai_messages_limit fix.
Uses local development database - no mocking.
"""
import asyncio
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from uuid import UUID
from app.models.billing import Plan
from app.services.cost_control_service import CostControlService
from app.db import engine
from sqlalchemy.orm import Session


async def test_plan_model():
    """Test that Plan model has ai_messages_limit attribute"""
    print("=" * 60)
    print("Test 1: Verify Plan SQLAlchemy model has ai_messages_limit")
    print("=" * 60)
    
    # Check if attribute exists on model
    has_attr = hasattr(Plan, 'ai_messages_limit')
    print(f"Plan model has ai_messages_limit attribute: {has_attr}")
    
    if has_attr:
        print("✅ PASS: ai_messages_limit field exists in Plan model")
    else:
        print("❌ FAIL: ai_messages_limit field missing from Plan model")
    
    return has_attr


async def test_database_query():
    """Test querying plan from database and accessing ai_messages_limit"""
    print("\n" + "=" * 60)
    print("Test 2: Query plan from database and access ai_messages_limit")
    print("=" * 60)
    
    try:
        with Session(engine) as session:
            # Get first plan
            plan = session.query(Plan).first()
            
            if not plan:
                print("❌ FAIL: No plans found in database")
                return False
            
            print(f"Found plan: {plan.name} (slug: {plan.slug})")
            print(f"Plan attributes:")
            print(f"  - price_monthly: {plan.price_monthly}")
            print(f"  - price_annually: {plan.price_annually}")
            print(f"  - ai_budget_monthly: {plan.ai_budget_monthly}")
            print(f"  - ai_messages_limit: {plan.ai_messages_limit}")
            
            # Try to access ai_messages_limit
            limit = plan.ai_messages_limit
            print(f"\n✅ PASS: Successfully accessed ai_messages_limit = {limit}")
            return True
            
    except AttributeError as e:
        print(f"❌ FAIL: AttributeError - {e}")
        return False
    except Exception as e:
        print(f"❌ FAIL: Unexpected error - {e}")
        return False


async def test_cost_control_service():
    """Test CostControlService.get_ai_message_limit()"""
    print("\n" + "=" * 60)
    print("Test 3: Test CostControlService.get_ai_message_limit()")
    print("=" * 60)
    
    # Use the store_id from the error log
    store_id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    
    try:
        result = await CostControlService.get_ai_message_limit(store_id)
        print(f"Result: {result}")
        
        if "error" in result and result["error"]:
            print(f"❌ FAIL: Service returned error - {result['error']}")
            return False
        
        print(f"\n✅ PASS: get_ai_message_limit() executed successfully")
        print(f"  - Plan: {result.get('plan')}")
        print(f"  - Limit: {result.get('limit')}")
        print(f"  - Messages sent: {result.get('messages_sent')}")
        print(f"  - Can send AI: {result.get('can_send_ai')}")
        return True
        
    except AttributeError as e:
        print(f"❌ FAIL: AttributeError - {e}")
        return False
    except Exception as e:
        print(f"❌ FAIL: Unexpected error - {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_check_ai_message_cap():
    """Test CostControlService.check_ai_message_cap()"""
    print("\n" + "=" * 60)
    print("Test 4: Test CostControlService.check_ai_message_cap()")
    print("=" * 60)
    
    store_id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    
    try:
        result = await CostControlService.check_ai_message_cap(store_id)
        print(f"Result: {result}")
        
        print(f"\n✅ PASS: check_ai_message_cap() executed successfully")
        print(f"  - Can send: {result.get('can_send')}")
        print(f"  - Use template: {result.get('use_template')}")
        print(f"  - Remaining: {result.get('remaining')}")
        return True
        
    except AttributeError as e:
        print(f"❌ FAIL: AttributeError - {e}")
        return False
    except Exception as e:
        print(f"❌ FAIL: Unexpected error - {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tests"""
    print("\n" + "=" * 60)
    print("Testing ai_messages_limit fix")
    print("Using local development database")
    print("=" * 60)
    
    results = []
    
    # Test 1: Model attribute check
    results.append(("Plan model attribute", await test_plan_model()))
    
    # Test 2: Database query
    results.append(("Database query", await test_database_query()))
    
    # Test 3: CostControlService.get_ai_message_limit
    results.append(("get_ai_message_limit()", await test_cost_control_service()))
    
    # Test 4: CostControlService.check_ai_message_cap
    results.append(("check_ai_message_cap()", await test_check_ai_message_cap()))
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status}: {name}")
    
    all_passed = all(r[1] for r in results)
    
    print("\n" + "=" * 60)
    if all_passed:
        print("🎉 All tests passed! ai_messages_limit fix is working correctly.")
    else:
        print("⚠️ Some tests failed. Please review the errors above.")
    print("=" * 60)
    
    return all_passed


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
