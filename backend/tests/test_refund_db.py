#!/usr/bin/env python3
"""
Phase 2: Refund System Tests (Database-Backed)

These tests use the local PostgreSQL database for realistic testing scenarios.
No mocks are used for database operations.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from datetime import datetime, timedelta
from uuid import uuid4

from tests.db_test_utils import test_data_manager, query_db, query_single
from app.services.refund_service import RefundService


class TestRefundServiceDB:
    """Test RefundService with real database operations."""
    
    def setup_method(self):
        """Set up before each test."""
        test_data_manager.cleanup_all()
        self.refund_service = RefundService()
    
    def teardown_method(self):
        """Clean up after each test."""
        test_data_manager.cleanup_all()
    
    def test_2_1_1_eligibility_checking_with_real_invoices(self):
        """Test 2.1.1: Eligibility checking with real invoices from database."""
        print("\n🧪 Test 2.1.1: Eligibility checking with real invoices")
        
        # Create test store
        store_id = test_data_manager.create_test_store()
        subscription_id = test_data_manager.create_test_subscription(store_id=store_id)
        
        # Test Case 1: Auto-eligible (within 14 days, under $100)
        invoice1_id = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=50.00,
            status="paid",
            days_ago=5
        )
        eligibility = asyncio.run(self.refund_service.check_eligibility(store_id, invoice1_id))
        assert eligibility['eligible'] is True
        assert eligibility['auto_eligible'] is True
        print("   ✅ Auto-eligible: Invoice within 14 days, under $100")
        
        # Test Case 2: Manual review (over 14 days)
        invoice2_id = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=50.00,
            status="paid",
            days_ago=20
        )
        eligibility = asyncio.run(self.refund_service.check_eligibility(store_id, invoice2_id))
        assert eligibility['eligible'] is True
        assert eligibility['auto_eligible'] is False
        print("   ✅ Manual review: Invoice over 14 days")
        
        # Test Case 3: Manual review (over $100)
        invoice3_id = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=150.00,
            status="paid",
            days_ago=5
        )
        eligibility = asyncio.run(self.refund_service.check_eligibility(store_id, invoice3_id))
        assert eligibility['eligible'] is True
        assert eligibility['auto_eligible'] is False
        print("   ✅ Manual review: Invoice over $100")
        
        # Test Case 4: Ineligible (already refunded)
        invoice4_id = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=50.00,
            status="refunded",
            days_ago=5
        )
        eligibility = asyncio.run(self.refund_service.check_eligibility(store_id, invoice4_id))
        assert eligibility['eligible'] is False
        print("   ✅ Ineligible: Already refunded invoice")
        
        # Test Case 5: Ineligible (unpaid)
        invoice5_id = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=50.00,
            status="unpaid",
            days_ago=5
        )
        eligibility = asyncio.run(self.refund_service.check_eligibility(store_id, invoice5_id))
        assert eligibility['eligible'] is False
        print("   ✅ Ineligible: Unpaid invoice")
    
    def test_2_1_2_refund_request_creation_with_database(self):
        """Test 2.1.2: Refund request creation with database verification."""
        print("\n🧪 Test 2.1.2: Refund request creation")
        
        # Create test data
        store_id = test_data_manager.create_test_store()
        subscription_id = test_data_manager.create_test_subscription(store_id=store_id)
        invoice_id = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=50.00,
            status="paid",
            days_ago=5
        )
        
        # Create refund request using asyncio.run for async method
        result = asyncio.run(self.refund_service.create_refund_request(
            store_id=store_id,
            invoice_id=invoice_id,
            reason_category="billing_error",
            reason_details="Test refund reason",
            requested_by=store_id  # Using store_id as requested_by for test
        ))
        
        assert result is not None
        refund_id = str(result.id)
        print("   ✅ Refund request created")
        
        # Query database to verify
        db_refund = query_single(
            "SELECT * FROM refund_requests WHERE id = :id",
            {"id": refund_id}
        )
        
        assert db_refund is not None
        assert db_refund['reason_category'] == "billing_error"
        print("   ✅ Refund request verified in database")
    
    def test_2_1_3_admin_approval_workflow(self):
        """Test 2.1.4: Admin approval workflow with database."""
        print("\n🧪 Test 2.1.4: Admin approval workflow")
        
        # Create test data
        store_id = test_data_manager.create_test_store()
        invoice_id = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=100.00,
            status="paid",
            days_ago=20  # Outside auto-eligible window
        )
        
        # Create refund request first
        refund_request = asyncio.run(self.refund_service.create_refund_request(
            store_id=store_id,
            invoice_id=invoice_id,
            reason_category="billing_error",
            reason_details="Test reason",
            requested_by=store_id
        ))
        refund_id = refund_request.id
        
        # Verify initial state
        db_refund = query_single(
            "SELECT * FROM refund_requests WHERE id = :id",
            {"id": refund_id}
        )
        assert db_refund['status'] == "pending"
        print("   ✅ Initial state: pending")
        
        # Approve refund (without Shopify credit for test)
        from decimal import Decimal
        admin_id = str(uuid4())
        result = asyncio.run(self.refund_service.approve_refund(
            refund_request_id=refund_id,
            approved_amount=Decimal("100.00"),
            reviewed_by=admin_id
        ))
        
        assert result is True
        print("   ✅ approve_refund() executed")
        
        # Verify database updated
        db_refund = query_single(
            "SELECT * FROM refund_requests WHERE id = :id",
            {"id": refund_id}
        )
        assert db_refund['status'] == "approved"
        print("   ✅ Database updated with approval details")
        
        # Test reject refund
        store_id2 = test_data_manager.create_test_store()
        invoice_id2 = test_data_manager.create_test_invoice(store_id=store_id2)
        refund_request2 = asyncio.run(self.refund_service.create_refund_request(
            store_id=store_id2,
            invoice_id=invoice_id2,
            reason_category="billing_error",
            reason_details="Test reason",
            requested_by=store_id2
        ))
        refund_id2 = refund_request2.id
        
        result = asyncio.run(self.refund_service.reject_refund(
            refund_request_id=refund_id2,
            rejection_reason="Rejected for testing",
            reviewed_by=admin_id
        ))
        
        assert result is True
        print("   ✅ reject_refund() executed")
        
        # Verify database updated
        db_refund = query_single(
            "SELECT * FROM refund_requests WHERE id = :id",
            {"id": refund_id2}
        )
        assert db_refund['status'] == "rejected"
        print("   ✅ Database updated with rejection details")


class TestRefundAPIEndpointsDB:
    """Test Refund API endpoints with real database."""
    
    def setup_method(self):
        """Set up before each test."""
        test_data_manager.cleanup_all()
        self.refund_service = RefundService()
    
    def teardown_method(self):
        """Clean up after each test."""
        test_data_manager.cleanup_all()
    
    def test_2_2_1_refund_eligibility_endpoint(self):
        """Test 2.2.1: GET /billing/invoices/{invoice_id}/refund-eligibility endpoint."""
        print("\n🧪 Test 2.2.1: Refund eligibility endpoint")
        
        # Create test data
        store_id = test_data_manager.create_test_store()
        
        # Eligible invoice
        eligible_invoice = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=50.00,
            status="paid",
            days_ago=5
        )
        
        # Test via service (simulating API call)
        eligibility = asyncio.run(self.refund_service.check_eligibility(store_id, eligible_invoice))
        
        assert eligibility['eligible'] is True
        assert 'auto_eligible' in eligibility
        print("   ✅ Eligible response verified")
        
        # Ineligible invoice
        ineligible_invoice = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=50.00,
            status="refunded"
        )
        
        eligibility = asyncio.run(self.refund_service.check_eligibility(store_id, ineligible_invoice))
        assert eligibility['eligible'] is False
        print("   ✅ Ineligible response verified")
    
    def test_2_2_2_create_refund_request_endpoint(self):
        """Test 2.2.2: POST /billing/refund-requests endpoint."""
        print("\n🧪 Test 2.2.2: Create refund request endpoint")
        
        # Create test data
        store_id = test_data_manager.create_test_store()
        invoice_id = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=50.00,
            status="paid"
        )
        
        # Simulate API call
        result = asyncio.run(self.refund_service.create_refund_request(
            store_id=store_id,
            invoice_id=invoice_id,
            reason_category="billing_error",
            reason_details="Test reason",
            requested_by=store_id
        ))
        
        assert result is not None
        refund_id = str(result.id)
        print("   ✅ Refund request created via service")
        
        # Verify in database
        db_refund = query_single(
            "SELECT * FROM refund_requests WHERE id = :id",
            {"id": refund_id}
        )
        assert db_refund is not None
        assert db_refund['reason_category'] == "billing_error"
        print("   ✅ Database record verified")
    
    def test_2_2_3_get_refund_request_endpoint(self):
        """Test 2.2.3: GET /billing/refund-requests/{id} endpoint."""
        print("\n🧪 Test 2.2.3: Get refund request endpoint")
        
        # Create test data - use an invoice outside auto-eligible window
        # to avoid automatic processing (which would change status from pending)
        store_id = test_data_manager.create_test_store()
        invoice_id = test_data_manager.create_test_invoice(
            store_id=store_id,
            amount=150.00,  # Over $100 to require manual review
            status="paid",
            days_ago=5
        )
        refund_request = asyncio.run(self.refund_service.create_refund_request(
            store_id=store_id,
            invoice_id=invoice_id,
            reason_category="billing_error",
            reason_details="Test",
            requested_by=store_id
        ))
        refund_id = str(refund_request.id)
        
        # Query database (simulating API retrieval)
        db_refund = query_single(
            "SELECT * FROM refund_requests WHERE id = :id",
            {"id": refund_id}
        )
        
        assert db_refund is not None
        assert str(db_refund['id']) == refund_id
        # Status could be "pending" or "pending_review" depending on eligibility
        assert db_refund['status'] in ["pending", "pending_review"]
        print("   ✅ Refund request retrieved from database")
    
    def test_2_2_4_cancel_refund_request_endpoint(self):
        """Test 2.2.4: POST /billing/refund-requests/{id}/cancel endpoint."""
        print("\n🧪 Test 2.2.4: Cancel refund request endpoint")
        
        # Create test data
        store_id = test_data_manager.create_test_store()
        invoice_id = test_data_manager.create_test_invoice(store_id=store_id)
        refund_request = asyncio.run(self.refund_service.create_refund_request(
            store_id=store_id,
            invoice_id=invoice_id,
            reason_category="billing_error",
            reason_details="Test",
            requested_by=store_id
        ))
        refund_id = refund_request.id
        
        # Cancel via service
        result = asyncio.run(self.refund_service.cancel_refund_request(refund_id, store_id))
        
        assert result is True
        print("   ✅ Cancel refund request executed")
        
        # Verify in database
        db_refund = query_single(
            "SELECT * FROM refund_requests WHERE id = :id",
            {"id": refund_id}
        )
        assert db_refund['status'] == "cancelled"
        print("   ✅ Status updated to cancelled in database")


def run_all_tests():
    """Run all Phase 2 tests."""
    print("\n" + "=" * 70)
    print("🚀 Phase 2: Refund System Tests (Database-Backed)")
    print("=" * 70)
    
    test_classes = [
        TestRefundServiceDB(),
        TestRefundAPIEndpointsDB()
    ]
    
    results = []
    
    for test_class in test_classes:
        class_name = test_class.__class__.__name__
        print(f"\n📦 Running {class_name}")
        print("-" * 70)
        
        test_methods = [m for m in dir(test_class) if m.startswith('test_')]
        
        for method_name in test_methods:
            try:
                if hasattr(test_class, 'setup_method'):
                    test_class.setup_method()
                
                method = getattr(test_class, method_name)
                method()
                results.append((method_name, True, None))
                print(f"   ✅ {method_name} PASSED")
                
                if hasattr(test_class, 'teardown_method'):
                    test_class.teardown_method()
                    
            except Exception as e:
                results.append((method_name, False, str(e)))
                print(f"   ❌ {method_name} FAILED: {e}")
                if hasattr(test_class, 'teardown_method'):
                    try:
                        test_class.teardown_method()
                    except:
                        pass
    
    # Summary
    print("\n" + "=" * 70)
    print("📊 Phase 2 Test Results Summary")
    print("=" * 70)
    
    passed = sum(1 for _, result, _ in results if result)
    total = len(results)
    
    for test_name, result, error in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{test_name:<50} {status}")
        if error:
            print(f"   Error: {error}")
    
    print("-" * 70)
    print(f"Total: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All Phase 2 tests passed!")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed.")
        return 1


if __name__ == "__main__":
    exit_code = run_all_tests()
    sys.exit(exit_code)
