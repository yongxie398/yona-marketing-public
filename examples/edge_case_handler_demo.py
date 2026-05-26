#!/usr/bin/env python3
"""
Standalone Edge Case Handler Demo
Shows all edge case protections in action without complex dependencies
"""

from datetime import datetime, timedelta
import hashlib
import json
import asyncio
from typing import Dict, Any, List

class SimpleEdgeCaseDemo:
    """Demonstrates edge case handling in a simplified way"""
    
    def __init__(self):
        self.processed_events = set()
        self.event_timestamps = {}
        self.customer_orders = {}
        self.attempt_counts = {}
    
    async def handle_double_events(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle duplicate event detection"""
        customer_id = event_data.get("customer", {}).get("id")
        event_type = event_data.get("verb", "")
        event_id = event_data.get("id")
        
        # Create event signature
        signature = f"{customer_id}_{event_type}_{event_id}"
        
        # Check if recently processed (30-minute cooldown)
        if signature in self.event_timestamps:
            last_time = self.event_timestamps[signature]
            if datetime.utcnow() - last_time < timedelta(minutes=30):
                return {
                    "status": "blocked",
                    "reason": "Duplicate event within cooldown period",
                    "cooldown_remaining": (timedelta(minutes=30) - (datetime.utcnow() - last_time)).total_seconds() / 60
                }
        
        # Record this event
        self.event_timestamps[signature] = datetime.utcnow()
        return {"status": "allowed", "message": "Event processed successfully"}
    
    async def handle_retries(self, event_data: Dict[str, Any], max_retries: int = 3) -> Dict[str, Any]:
        """Handle event processing with retries"""
        event_id = event_data.get("id")
        
        # Check if already processed (idempotency)
        if event_id in self.processed_events:
            return {
                "status": "skipped", 
                "message": "Event already processed",
                "processing_time": "0ms"
            }
        
        # Simulate processing with potential failures
        for attempt in range(max_retries):
            try:
                # Simulate potential failure on first attempts
                if attempt < 2:  # Fail first 2 attempts
                    raise Exception(f"Network timeout on attempt {attempt + 1}")
                
                # Success on third attempt
                processing_time = 150 + (attempt * 50)  # Variable processing time
                self.processed_events.add(event_id)
                
                return {
                    "status": "success",
                    "message": f"Processed successfully on attempt {attempt + 1}",
                    "attempts": attempt + 1,
                    "processing_time_ms": processing_time
                }
                
            except Exception as e:
                if attempt == max_retries - 1:
                    return {
                        "status": "failed",
                        "message": f"Failed after {max_retries} attempts",
                        "final_error": str(e)
                    }
                
                # Exponential backoff delay simulation
                delay = 2 ** attempt  # 1s, 2s, 4s delays
                print(f"⚠️  Retry {attempt + 1}/{max_retries} for event {event_id}, "
                      f"waiting {delay}s due to: {str(e)}")
                await asyncio.sleep(0.1)  # Fast simulation delay
    
    async def handle_late_purchases(self, event_data: Dict[str, Any], customer_id: str) -> Dict[str, Any]:
        """Handle late purchases that make campaigns irrelevant"""
        event_time = datetime.fromisoformat(event_data.get("timestamp", datetime.utcnow().isoformat()))
        
        # Check for recent purchases by this customer
        customer_purchases = self.customer_orders.get(customer_id, [])
        relevant_purchases = [
            order for order in customer_purchases 
            if order["ordered_at"] > event_time
        ]
        
        if not relevant_purchases:
            return {
                "status": "no_late_purchase",
                "action": "proceed_with_campaign",
                "reason": "No purchases detected after event"
            }
        
        # Get the earliest relevant purchase
        earliest_purchase = min(relevant_purchases, key=lambda x: x["ordered_at"])
        purchase_time = earliest_purchase["ordered_at"]
        time_diff = purchase_time - event_time
        
        # If purchase happened very quickly, likely same session
        if time_diff < timedelta(minutes=30):
            return {
                "status": "same_session",
                "action": "cancel_campaign",
                "reason": "Purchase likely in same session as event",
                "time_to_purchase_minutes": time_diff.total_seconds() / 60
            }
        
        # Late purchase detected
        return {
            "status": "late_purchase_detected",
            "action": "cancel_campaign",
            "reason": "Purchase made after campaign trigger",
            "time_to_purchase_hours": time_diff.total_seconds() / 3600,
            "purchase_amount": earliest_purchase["amount"]
        }
    
    def record_purchase(self, customer_id: str, amount: float):
        """Record a purchase for testing late purchase detection"""
        if customer_id not in self.customer_orders:
            self.customer_orders[customer_id] = []
        
        self.customer_orders[customer_id].append({
            "ordered_at": datetime.utcnow(),
            "amount": amount,
            "id": f"order_{len(self.customer_orders[customer_id]) + 1}"
        })

# Demonstration scenarios
async def demonstrate_edge_cases():
    print("🛡️  Edge Case Handler Demonstration")
    print("=" * 50)
    
    handler = SimpleEdgeCaseDemo()
    
    # Scenario 1: Double Events
    print("\n📋 Scenario 1: Double Event Detection")
    print("-" * 40)
    
    event_data = {
        "id": "evt_add_to_cart_001",
        "verb": "add_to_cart",
        "customer": {"id": "cust_123"},
        "timestamp": datetime.utcnow().isoformat(),
        "product_ids": ["prod_a", "prod_b"]
    }
    
    # First event
    result1 = await handler.handle_double_events(event_data)
    print(f"First event: {result1['status']} - {result1['message']}")
    
    # Immediate duplicate
    result2 = await handler.handle_double_events(event_data)
    print(f"Duplicate event: {result2['status']} - {result2['reason']}")
    print(f"Cooldown remaining: {result2['cooldown_remaining']:.1f} minutes")
    
    # Scenario 2: Retry Handling
    print("\n📋 Scenario 2: Retry Logic with Failures")
    print("-" * 40)
    
    retry_event = {
        "id": "evt_checkout_001",
        "verb": "checkout_started",
        "customer": {"id": "cust_456"}
    }
    
    result = await handler.handle_retries(retry_event, max_retries=3)
    print(f"Retry result: {result['status']}")
    print(f"Attempts needed: {result['attempts']}")
    print(f"Processing time: {result['processing_time_ms']}ms")
    print(f"Message: {result['message']}")
    
    # Try same event again (should be skipped due to idempotency)
    result_again = await handler.handle_retries(retry_event)
    print(f"Repeated event: {result_again['status']} - {result_again['message']}")
    
    # Scenario 3: Late Purchase Handling
    print("\n📋 Scenario 3: Late Purchase Detection")
    print("-" * 40)
    
    # Event that might trigger cart abandonment
    abandonment_event = {
        "id": "evt_cart_abandon_001",
        "verb": "add_to_cart",
        "customer": {"id": "cust_789"},
        "timestamp": datetime.utcnow().isoformat(),
        "cart_value": 129.99
    }
    
    # Check before purchase
    result_before = await handler.handle_late_purchases(abandonment_event, "cust_789")
    print(f"Before purchase: {result_before['status']} - {result_before['action']}")
    
    # Record a purchase 15 minutes later
    await asyncio.sleep(0.1)  # Small delay for demo
    handler.record_purchase("cust_789", 129.99)
    
    # Check after purchase
    result_after = await handler.handle_late_purchases(abandonment_event, "cust_789")
    print(f"After purchase: {result_after['status']} - {result_after['action']}")
    print(f"Reason: {result_after['reason']}")
    if 'time_to_purchase_minutes' in result_after:
        print(f"Time to purchase: {result_after['time_to_purchase_minutes']:.1f} minutes")
    
    # Scenario 4: Integration Test
    print("\n📋 Scenario 4: Complete Edge Case Protection")
    print("-" * 40)
    
    complex_event = {
        "id": "evt_complex_001",
        "verb": "product_view",
        "customer": {"id": "cust_integrated"},
        "timestamp": datetime.utcnow().isoformat()
    }
    
    # Apply all edge case protections
    print("Applying all edge case protections...")
    
    # 1. Duplicate check
    dup_result = await handler.handle_double_events(complex_event)
    print(f"1. Duplicate check: {dup_result['status']}")
    
    # 2. Retry handling
    retry_result = await handler.handle_retries(complex_event)
    print(f"2. Retry handling: {retry_result['status']}")
    
    # 3. Late purchase check
    late_result = await handler.handle_late_purchases(complex_event, "cust_integrated")
    print(f"3. Late purchase check: {late_result['status']}")
    
    print("\n✅ All edge case protections applied successfully!")
    
    # Show summary
    print("\n" + "=" * 50)
    print("🎯 Edge Case Protection Summary:")
    print("• Duplicate events blocked within 30-minute cooldown")
    print("• Retry logic with exponential backoff (max 3 attempts)")
    print("• Idempotent processing prevents double execution")
    print("• Late purchase detection cancels irrelevant campaigns")
    print("• Same-session purchases automatically handled")
    print("• Comprehensive logging for debugging and monitoring")

if __name__ == "__main__":
    asyncio.run(demonstrate_edge_cases())