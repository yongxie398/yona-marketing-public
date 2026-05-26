#!/usr/bin/env python3
"""
Edge Case Simulation and Testing
Tests all edge case handling for the AI decision engine
"""

import asyncio
import unittest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Dict, Any

# Import our edge case handlers
from edge_case_handler import (
    EventDeduplicator, 
    RetryHandler, 
    LatePurchaseHandler, 
    EdgeCaseOrchestrator,
    EdgeCaseConfig
)

class MockDatabaseService:
    """Mock database service for testing"""
    
    def __init__(self):
        self.events = {}
        self.customers = {}
        self.orders = {}
        self.last_event_times = {}
    
    async def get_last_event_time(self, customer_id: str, event_type: str):
        key = f"{customer_id}_{event_type}"
        return self.last_event_times.get(key)
    
    async def get_event_by_external_id(self, external_id: str):
        return self.events.get(external_id)
    
    async def create_event(self, event_data: Dict[str, Any]):
        event_id = f"evt_{len(self.events) + 1}"
        event_record = {
            "id": event_id,
            "external_id": event_data.get("id"),
            "data": event_data,
            "created_at": datetime.utcnow()
        }
        self.events[event_data.get("id")] = event_record
        return event_record
    
    async def get_customer_orders_after_time(self, customer_id: str, store_id: str, since_time: datetime):
        orders = self.orders.get(customer_id, [])
        return [o for o in orders if o.get("ordered_at", datetime.min) > since_time]
    
    async def update_campaign_status(self, campaign_id: str, status: str, reason: str):
        # Mock implementation
        pass

class MockEmailService:
    """Mock email service for testing"""
    
    def __init__(self):
        self.cancelled_emails = []
    
    async def cancel_scheduled_email(self, campaign_id: str):
        self.cancelled_emails.append(campaign_id)

class TestEventDeduplicator(unittest.TestCase):
    """Test duplicate event detection"""
    
    def setUp(self):
        self.db_service = MockDatabaseService()
        self.deduplicator = EventDeduplicator(self.db_service, cooldown_minutes=30)
    
    def test_duplicate_detection_within_cooldown(self):
        """Test that duplicate events within cooldown are detected"""
        customer_id = "cust_001"
        event_data = {
            "id": "evt_123",
            "verb": "add_to_cart",
            "customer": {"id": customer_id},
            "timestamp": datetime.utcnow().isoformat(),
            "product_ids": ["prod_1", "prod_2"]
        }
        
        # First event should not be duplicate
        is_duplicate = asyncio.run(self.deduplicator.is_duplicate_event(event_data, customer_id))
        self.assertFalse(is_duplicate)
        
        # Second event within cooldown should be duplicate
        is_duplicate = asyncio.run(self.deduplicator.is_duplicate_event(event_data, customer_id))
        self.assertTrue(is_duplicate)
    
    def test_different_events_not_marked_duplicate(self):
        """Test that different events are not marked as duplicates"""
        customer_id = "cust_001"
        
        event1 = {
            "id": "evt_123",
            "verb": "add_to_cart",
            "customer": {"id": customer_id},
            "timestamp": datetime.utcnow().isoformat(),
            "product_ids": ["prod_1"]
        }
        
        event2 = {
            "id": "evt_124", 
            "verb": "add_to_cart",
            "customer": {"id": customer_id},
            "timestamp": (datetime.utcnow() + timedelta(minutes=5)).isoformat(),
            "product_ids": ["prod_2"]  # Different product
        }
        
        # Process first event
        asyncio.run(self.deduplicator.is_duplicate_event(event1, customer_id))
        
        # Second event should not be duplicate (different products)
        is_duplicate = asyncio.run(self.deduplicator.is_duplicate_event(event2, customer_id))
        self.assertFalse(is_duplicate)

class TestRetryHandler(unittest.TestCase):
    """Test retry logic with exponential backoff"""
    
    def setUp(self):
        self.db_service = MockDatabaseService()
        self.retry_handler = RetryHandler(self.db_service, max_retries=3)
    
    def test_successful_first_attempt(self):
        """Test successful processing on first attempt"""
        async def mock_processor(event_data, store_id):
            return {"success": True, "event_id": "evt_001"}
        
        event_data = {"id": "test_event_1", "verb": "add_to_cart"}
        result = asyncio.run(self.retry_handler.process_with_retry(
            event_data, "store_001", mock_processor
        ))
        
        self.assertTrue(result["success"])
        self.assertEqual(result["event_id"], "evt_001")
    
    def test_idempotent_processing(self):
        """Test that already processed events are skipped"""
        # Pre-populate database with existing event
        existing_event = {"id": "existing_evt_123", "external_id": "ext_123"}
        self.db_service.events["ext_123"] = existing_event
        
        async def mock_processor(event_data, store_id):
            return {"success": True}
        
        event_data = {"id": "ext_123", "verb": "add_to_cart"}  # Same external ID
        result = asyncio.run(self.retry_handler.process_with_retry(
            event_data, "store_001", mock_processor
        ))
        
        self.assertTrue(result["success"])
        self.assertEqual(result["message"], "Event already processed")
    
    def test_retry_on_failure(self):
        """Test retry logic when processing fails initially"""
        attempt_count = 0
        
        async def failing_then_success_processor(event_data, store_id):
            nonlocal attempt_count
            attempt_count += 1
            if attempt_count < 2:  # Fail first attempt
                raise Exception("Temporary failure")
            return {"success": True, "event_id": "evt_002"}
        
        event_data = {"id": "test_event_2", "verb": "add_to_cart"}
        
        with patch('asyncio.sleep', new_callable=AsyncMock):  # Mock sleep to avoid delays
            result = asyncio.run(self.retry_handler.process_with_retry(
                event_data, "store_001", failing_then_success_processor
            ))
        
        self.assertTrue(result["success"])
        self.assertEqual(result["event_id"], "evt_002")
        self.assertEqual(attempt_count, 2)  # Should have retried once

class TestLatePurchaseHandler(unittest.TestCase):
    """Test late purchase detection and handling"""
    
    def setUp(self):
        self.db_service = MockDatabaseService()
        self.email_service = MockEmailService()
        self.late_handler = LatePurchaseHandler(self.db_service, self.email_service)
    
    def test_late_purchase_detection(self):
        """Test detection of purchases after event triggering"""
        customer_id = "cust_001"
        store_id = "store_001"
        
        # Original event
        original_event = {
            "id": "evt_123",
            "verb": "add_to_cart",
            "timestamp": datetime.utcnow() - timedelta(hours=1)
        }
        
        # Purchase made after event
        purchase_time = datetime.utcnow() - timedelta(minutes=30)
        self.db_service.orders[customer_id] = [{
            "id": "order_1",
            "ordered_at": purchase_time,
            "total_amount": 99.99
        }]
        
        result = asyncio.run(self.late_handler.handle_late_purchase(
            original_event, customer_id, store_id
        ))
        
        self.assertEqual(result["status"], "late_purchase_handled")
        self.assertEqual(result["action"], "proceed")  # No campaigns to cancel in mock
    
    def test_same_session_purchase(self):
        """Test that very close purchases are treated as same session"""
        customer_id = "cust_002"
        store_id = "store_001"
        
        event_time = datetime.utcnow()
        original_event = {
            "id": "evt_124",
            "verb": "add_to_cart", 
            "timestamp": event_time
        }
        
        # Purchase made 15 minutes later (same session)
        purchase_time = event_time + timedelta(minutes=15)
        self.db_service.orders[customer_id] = [{
            "id": "order_2",
            "ordered_at": purchase_time,
            "total_amount": 149.99
        }]
        
        result = asyncio.run(self.late_handler.handle_late_purchase(
            original_event, customer_id, store_id
        ))
        
        self.assertEqual(result["status"], "likely_same_session")
        self.assertEqual(result["action"], "cancel_campaign")

class TestEdgeCaseOrchestrator(unittest.TestCase):
    """Test integrated edge case handling"""
    
    def setUp(self):
        self.db_service = MockDatabaseService()
        self.email_service = MockEmailService()
        self.orchestrator = EdgeCaseOrchestrator(self.db_service, self.email_service)
    
    def test_complete_edge_case_protection(self):
        """Test complete edge case protection workflow"""
        async def mock_decision_processor(event_data, store_id):
            return {"success": True, "event_id": "processed_evt_1"}
        
        event_data = {
            "id": "unique_event_1",
            "verb": "add_to_cart",
            "customer": {"id": "cust_123"},
            "timestamp": datetime.utcnow().isoformat()
        }
        
        result = asyncio.run(self.orchestrator.process_event_safely(
            event_data, "store_001", mock_decision_processor
        ))
        
        self.assertTrue(result["success"])
        self.assertIn("edge_case_checks", result)
        
        # Verify all checks passed
        checks = result["edge_case_checks"]
        self.assertEqual(checks["duplicate_detection"], "passed")
        self.assertEqual(checks["retry_handling"], "successful")
    
    def test_duplicate_event_blocked(self):
        """Test that duplicate events are properly blocked"""
        customer_id = "cust_456"
        event_data = {
            "id": "duplicate_test_1",
            "verb": "add_to_cart",
            "customer": {"id": customer_id},
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Process first event
        async def mock_processor(event_data, store_id):
            return {"success": True}
        
        asyncio.run(self.orchestrator.process_event_safely(
            event_data, "store_001", mock_processor
        ))
        
        # Try to process duplicate
        result = asyncio.run(self.orchestrator.process_event_safely(
            event_data, "store_001", mock_processor
        ))
        
        self.assertFalse(result["success"])
        self.assertIn("duplicate", result["error"].lower())

class TestIntegrationScenarios(unittest.TestCase):
    """Test real-world integration scenarios"""
    
    def setUp(self):
        self.db_service = MockDatabaseService()
        self.email_service = MockEmailService()
        self.orchestrator = EdgeCaseOrchestrator(self.db_service, self.email_service)
    
    def test_concurrent_similar_events(self):
        """Test handling of concurrent similar events"""
        customer_id = "cust_concurrent"
        
        # Two very similar events arriving almost simultaneously
        event1 = {
            "id": "concurrent_1",
            "verb": "product_view",
            "customer": {"id": customer_id},
            "timestamp": datetime.utcnow().isoformat(),
            "product_ids": ["prod_a"]
        }
        
        event2 = {
            "id": "concurrent_2", 
            "verb": "product_view",
            "customer": {"id": customer_id},
            "timestamp": (datetime.utcnow() + timedelta(seconds=2)).isoformat(),
            "product_ids": ["prod_a"]  # Same product
        }
        
        processed_events = []
        
        async def mock_processor(event_data, store_id):
            processed_events.append(event_data["id"])
            return {"success": True, "event_id": f"proc_{event_data['id']}"}
        
        # Process both events
        result1 = asyncio.run(self.orchestrator.process_event_safely(
            event1, "store_001", mock_processor
        ))
        
        result2 = asyncio.run(self.orchestrator.process_event_safely(
            event2, "store_001", mock_processor
        ))
        
        # First should succeed, second should be blocked as duplicate
        self.assertTrue(result1["success"])
        self.assertFalse(result2["success"])
        self.assertIn("duplicate", result2["error"].lower())
        
        # Only first event should be processed
        self.assertEqual(len(processed_events), 1)
        self.assertEqual(processed_events[0], "concurrent_1")

def run_all_tests():
    """Run all edge case tests"""
    print("🧪 Running Edge Case Handler Tests")
    print("=" * 50)
    
    test_classes = [
        TestEventDeduplicator,
        TestRetryHandler, 
        TestLatePurchaseHandler,
        TestEdgeCaseOrchestrator,
        TestIntegrationScenarios
    ]
    
    total_tests = 0
    passed_tests = 0
    
    for test_class in test_classes:
        print(f"\n📋 {test_class.__name__}")
        print("-" * 30)
        
        suite = unittest.TestLoader().loadTestsFromTestCase(test_class)
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        
        total_tests += result.testsRun
        passed_tests += result.testsRun - len(result.failures) - len(result.errors)
        
        if result.failures:
            print(f"❌ {len(result.failures)} failures")
        if result.errors:
            print(f"💥 {len(result.errors)} errors")
        print(f"✅ {result.testsRun - len(result.failures) - len(result.errors)}/{result.testsRun} passed")
    
    print("\n" + "=" * 50)
    print(f"📊 Overall Results: {passed_tests}/{total_tests} tests passed")
    print("🎯 Edge case handling validation complete!")

if __name__ == "__main__":
    run_all_tests()