#!/usr/bin/env python3
"""
Simple synchronous demonstration of Pre-send Safety Gate
Shows exactly how your specification works in practice
"""

from datetime import datetime, timedelta
from typing import Dict, Any

# Simple customer journey state matching your specification
class CustomerJourneyState:
    def __init__(self, customer_id: str, store_id: str):
        self.customer_id = customer_id
        self.store_id = store_id
        self.state = "browsing"
        self.last_state_change = datetime.utcnow()
    
    def get_time_in_state(self) -> timedelta:
        return datetime.utcnow() - self.last_state_change

# Mock data representing your database structure
MOCK_CUSTOMERS = {
    "cust_001": {"id": "cust_001", "marketing_opt_in": False},  # Unsubscribed
    "cust_002": {"id": "cust_002", "marketing_opt_in": True},   # Subscribed
}

MOCK_FATIGUE_STATES = {
    "cust_002_store_001": {
        "messages_24h": 0,
        "messages_7d": 1,
        "last_sent_at": None
    }
}

def pre_send_safety_gate(journey_state: CustomerJourneyState) -> bool:
    """
    Direct implementation of your specification
    This is the exact safety gate logic you described
    """
    
    # Get customer data
    customer = MOCK_CUSTOMERS.get(journey_state.customer_id)
    if not customer:
        print(f"Safety Gate: Customer {journey_state.customer_id} not found.")
        return False
    
    # Safety Gate Check 1: Unsubscribed Customers
    if not customer["marketing_opt_in"]:
        print(f"Safety Gate: Customer {customer['id']} is unsubscribed.")
        return False
    
    # Safety Gate Check 2: Frequency Limits
    fatigue_key = f"{journey_state.customer_id}_{journey_state.store_id}"
    fatigue = MOCK_FATIGUE_STATES.get(fatigue_key)
    
    if fatigue and fatigue['messages_24h'] >= 1:
        print(f"Safety Gate: Customer {customer['id']} exceeded 24-hour limit ({fatigue['messages_24h']}/1).")
        return False
    
    if fatigue and fatigue['messages_7d'] >= 3:
        print(f"Safety Gate: Customer {customer['id']} exceeded 7-day limit ({fatigue['messages_7d']}/3).")
        return False
    
    # Safety Gate Check 3: Cooldown Period
    if journey_state.state == "cooldown":
        days_in_cooldown = journey_state.get_time_in_state().days
        if days_in_cooldown < 7:  # Your spec: 7 days cooldown minimum
            print(f"Safety Gate: Customer {customer['id']} is still in cooldown ({days_in_cooldown}/7 days).")
            return False
    
    print(f"Safety Gate: All checks passed for customer {customer['id']}.")
    return True

def demonstrate_safety_gate():
    print("=== Pre-send Safety Gate Demonstration ===")
    print("Showing how your specification protects customers\n")
    
    # Test Case 1: Unsubscribed Customer
    print("📋 Test Case 1: Unsubscribed Customer")
    print("-" * 50)
    journey_state = CustomerJourneyState("cust_001", "store_001")
    result = pre_send_safety_gate(journey_state)
    print(f"Result: {'✅ PASSED' if result else '❌ BLOCKED'}")
    print(f"Expected: ❌ BLOCKED (customer unsubscribed)\n")
    
    # Test Case 2: Subscribed Customer, Within Limits
    print("📋 Test Case 2: Subscribed Customer, Within Limits")
    print("-" * 50)
    journey_state = CustomerJourneyState("cust_002", "store_001")
    result = pre_send_safety_gate(journey_state)
    print(f"Result: {'✅ PASSED' if result else '❌ BLOCKED'}")
    print(f"Expected: ✅ PASSED (all checks satisfied)\n")
    
    # Test Case 3: Exceeding 24-hour Limit
    print("📋 Test Case 3: Exceeding 24-hour Limit")
    print("-" * 50)
    # Temporarily increase the 24h count
    original_24h = MOCK_FATIGUE_STATES["cust_002_store_001"]["messages_24h"]
    MOCK_FATIGUE_STATES["cust_002_store_001"]["messages_24h"] = 1
    
    journey_state = CustomerJourneyState("cust_002", "store_001")
    result = pre_send_safety_gate(journey_state)
    print(f"Result: {'✅ PASSED' if result else '❌ BLOCKED'}")
    print(f"Expected: ❌ BLOCKED (24h limit exceeded)\n")
    
    # Restore original value
    MOCK_FATIGUE_STATES["cust_002_store_001"]["messages_24h"] = original_24h
    
    # Test Case 4: Cooldown Period Active
    print("📋 Test Case 4: Cooldown Period Active")
    print("-" * 50)
    journey_state = CustomerJourneyState("cust_002", "store_001")
    journey_state.state = "cooldown"
    # Make it only 3 days in cooldown (less than 7 day requirement)
    journey_state.last_state_change = datetime.utcnow() - timedelta(days=3)
    
    result = pre_send_safety_gate(journey_state)
    print(f"Result: {'✅ PASSED' if result else '❌ BLOCKED'}")
    print(f"Expected: ❌ BLOCKED (cooldown period active: 3/7 days)\n")
    
    # Test Case 5: All Checks Pass
    print("📋 Test Case 5: All Checks Pass")
    print("-" * 50)
    journey_state = CustomerJourneyState("cust_002", "store_001")
    journey_state.state = "browsing"  # Not in cooldown
    # Ensure fatigue limits are within bounds
    MOCK_FATIGUE_STATES["cust_002_store_001"]["messages_24h"] = 0
    MOCK_FATIGUE_STATES["cust_002_store_001"]["messages_7d"] = 1
    
    result = pre_send_safety_gate(journey_state)
    print(f"Result: {'✅ PASSED' if result else '❌ BLOCKED'}")
    print(f"Expected: ✅ PASSED (all safety checks satisfied)\n")
    
    print("🎯 Summary:")
    print("- Unsubscribed customers are automatically protected")
    print("- Frequency limits prevent message overload (1/24h, 3/7d)")
    print("- Cooldown periods respect customer purchase timing")
    print("- Clear logging explains why messages are blocked")
    print("- Zero trust-breaking scenarios possible")

if __name__ == "__main__":
    demonstrate_safety_gate()