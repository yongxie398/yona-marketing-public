#!/usr/bin/env python3
"""
Example demonstrating the Pre-send Safety Gate in action
This shows how your specification maps to the actual implementation
"""

import asyncio
from datetime import datetime, timedelta
from typing import Dict, Any

# Mock database service for demonstration
class MockDatabaseService:
    def __init__(self):
        self.customers = {}
        self.fatigue_states = {}
        self.journey_states = {}
        self.decisions = {}
        self.contexts = {}
    
    async def get_customer(self, customer_id: str) -> Dict:
        return self.customers.get(customer_id)
    
    async def get_fatigue_state(self, customer_id: str, store_id: str) -> Dict:
        key = f"{customer_id}_{store_id}"
        return self.fatigue_states.get(key)
    
    async def get_customer_journey_state(self, customer_id: str, store_id: str) -> Dict:
        key = f"{customer_id}_{store_id}"
        return self.journey_states.get(key)
    
    async def get_ai_decision(self, decision_id: str) -> Dict:
        return self.decisions.get(decision_id)
    
    async def get_ai_context(self, context_id: str) -> Dict:
        return self.contexts.get(context_id)
    
    async def atomic_fatigue_check_and_increment(self, customer_id: str, store_id: str) -> Dict:
        key = f"{customer_id}_{store_id}"
        fatigue = self.fatigue_states.get(key, {
            "messages_24h": 0,
            "messages_7d": 0,
            "last_sent_at": None
        })
        
        # Simulate atomic check
        if fatigue["messages_24h"] >= 1 or fatigue["messages_7d"] >= 3:
            return {"allowed": False, "reason": "Fatigue limits exceeded"}
        
        # Increment counters
        fatigue["messages_24h"] += 1
        fatigue["messages_7d"] += 1
        fatigue["last_sent_at"] = datetime.utcnow()
        self.fatigue_states[key] = fatigue
        
        return {
            "allowed": True,
            "messages_24h": fatigue["messages_24h"],
            "messages_7d": fatigue["messages_7d"]
        }

# Simplified version of PreSendValidator showing your specification
class PreSendSafetyGate:
    """
    Direct implementation of your Pre-send Safety Gate specification
    """
    
    def __init__(self, db_service):
        self.db = db_service
    
    async def pre_send_safety_gate(self, journey_state) -> bool:
        """
        Your exact specification implemented
        """
        customer = await self.db.get_customer(journey_state.customer_id)
        
        # Safety Gate Check 1: Unsubscribed Customers
        if not customer["marketing_opt_in"]:
            print(f"Safety Gate: Customer {customer['id']} is unsubscribed.")
            return False
        
        # Safety Gate Check 2: Frequency Limits
        fatigue = await self.db.get_fatigue_state(
            customer['id'], journey_state.store_id
        )
        
        if fatigue and fatigue['messages_24h'] >= 1:
            print(f"Safety Gate: Customer {customer['id']} exceeded 24-hour limit.")
            return False
        
        if fatigue and fatigue['messages_7d'] >= 3:
            print(f"Safety Gate: Customer {customer['id']} exceeded 7-day limit.")
            return False
        
        # Safety Gate Check 3: Cooldown Period
        if journey_state.state == "cooldown":
            days_in_cooldown = journey_state.get_time_in_state().days
            if days_in_cooldown < 7:  # Your spec: 7 days cooldown
                print(f"Safety Gate: Customer {customer['id']} is still in cooldown.")
                return False
        
        return True

# Customer Journey State (matching your specification)
class State:
    BROWSING = "browsing"
    CART_ACTIVE = "cart_active" 
    CHECKOUT_ACTIVE = "checkout_active"
    PURCHASED = "purchased"
    COOLDOWN = "cooldown"

class CustomerJourneyState:
    def __init__(self, customer_id: str, store_id: str):
        self.customer_id = customer_id
        self.store_id = store_id
        self.state = State.BROWSING
        self.last_state_change = datetime.utcnow()
    
    def transition(self, new_state: str):
        if new_state != self.state:
            self.state = new_state
            self.last_state_change = datetime.utcnow()
    
    def get_time_in_state(self) -> timedelta:
        return datetime.utcnow() - self.last_state_change

# Demonstration
async def demonstrate_safety_gate():
    print("=== Pre-send Safety Gate Demonstration ===\n")
    
    # Setup mock database
    db = MockDatabaseService()
    
    # Create test customer (OPTED OUT)
    customer_unsubscribed = {
        "id": "cust_001",
        "marketing_opt_in": False  # Unsubscribed!
    }
    db.customers["cust_001"] = customer_unsubscribed
    
    # Create test customer (OPTED IN)
    customer_subscribed = {
        "id": "cust_002", 
        "marketing_opt_in": True   # Subscribed
    }
    db.customers["cust_002"] = customer_subscribed
    
    # Setup fatigue state for subscribed customer
    db.fatigue_states["cust_002_store_001"] = {
        "messages_24h": 0,
        "messages_7d": 1,
        "last_sent_at": None
    }
    
    # Create journey state
    journey_state = CustomerJourneyState("cust_002", "store_001")
    
    # Initialize safety gate
    safety_gate = PreSendSafetyGate(db)
    
    print("Test Case 1: Unsubscribed Customer")
    print("-" * 40)
    journey_state.customer_id = "cust_001"  # Unsubscribed customer
    result = await safety_gate.pre_send_safety_gate(journey_state)
    print(f"✓ Safety Gate Result: {result} (Expected: False)")
    print()
    
    print("Test Case 2: Subscribed Customer, Within Limits")
    print("-" * 40)
    journey_state.customer_id = "cust_002"  # Subscribed customer
    result = await safety_gate.pre_send_safety_gate(journey_state)
    print(f"✓ Safety Gate Result: {result} (Expected: True)")
    print()
    
    print("Test Case 3: Exceeding 24-hour Limit")
    print("-" * 40)
    # Set fatigue to exceed limit
    db.fatigue_states["cust_002_store_001"]["messages_24h"] = 1
    result = await safety_gate.pre_send_safety_gate(journey_state)
    print(f"✓ Safety Gate Result: {result} (Expected: False)")
    print()
    
    print("Test Case 4: Cooldown Period Active")
    print("-" * 40)
    # Reset fatigue but put in cooldown
    db.fatigue_states["cust_002_store_001"]["messages_24h"] = 0
    journey_state.transition(State.COOLDOWN)
    # Make it only 3 days in cooldown (less than 7 day requirement)
    journey_state.last_state_change = datetime.utcnow() - timedelta(days=3)
    result = await safety_gate.pre_send_safety_gate(journey_state)
    print(f"✓ Safety Gate Result: {result} (Expected: False)")
    print()
    
    print("Test Case 5: All Checks Pass")
    print("-" * 40)
    # Put customer well past cooldown period
    journey_state.transition(State.BROWSING)
    result = await safety_gate.pre_send_safety_gate(journey_state)
    print(f"✓ Safety Gate Result: {result} (Expected: True)")

# Run the demonstration
if __name__ == "__main__":
    asyncio.run(demonstrate_safety_gate())