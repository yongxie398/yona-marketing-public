#!/usr/bin/env python3
"""
AI Scoring Phased Implementation Demo
Shows how rule-based scoring evolves to AI-powered predictions
"""

from datetime import datetime, timedelta
from typing import Dict, Any, List
import json

# Mock database service for demonstration
class MockDatabaseService:
    def __init__(self):
        self.customers = {
            "cust_high_value": {
                "id": "cust_high_value",
                "email": "vip@example.com",
                "created_at": datetime.utcnow() - timedelta(days=30)
            },
            "cust_medium_value": {
                "id": "cust_medium_value", 
                "email": "regular@example.com",
                "created_at": datetime.utcnow() - timedelta(days=60)
            },
            "cust_low_value": {
                "id": "cust_low_value",
                "email": "infrequent@example.com", 
                "created_at": datetime.utcnow() - timedelta(days=180)
            }
        }
        
        self.orders = {
            "cust_high_value": [
                {"id": "order_1", "total_amount": 299.99, "ordered_at": datetime.utcnow() - timedelta(days=2)},
                {"id": "order_2", "total_amount": 156.50, "ordered_at": datetime.utcnow() - timedelta(days=15)},
                {"id": "order_3", "total_amount": 89.99, "ordered_at": datetime.utcnow() - timedelta(days=45)}
            ],
            "cust_medium_value": [
                {"id": "order_4", "total_amount": 45.99, "ordered_at": datetime.utcnow() - timedelta(days=10)},
                {"id": "order_5", "total_amount": 67.25, "ordered_at": datetime.utcnow() - timedelta(days=35)}
            ],
            "cust_low_value": [
                {"id": "order_6", "total_amount": 25.50, "ordered_at": datetime.utcnow() - timedelta(days=120)}
            ]
        }
        
        self.events = {
            "cust_high_value": [
                {"event_type": "product_view", "timestamp": datetime.utcnow() - timedelta(hours=1)},
                {"event_type": "add_to_cart", "timestamp": datetime.utcnow() - timedelta(hours=2)},
                {"event_type": "product_view", "timestamp": datetime.utcnow() - timedelta(days=1)}
            ],
            "cust_medium_value": [
                {"event_type": "product_view", "timestamp": datetime.utcnow() - timedelta(days=3)}
            ],
            "cust_low_value": [
                {"event_type": "product_view", "timestamp": datetime.utcnow() - timedelta(days=30)}
            ]
        }
    
    async def get_customer(self, customer_id: str) -> Dict:
        return self.customers.get(customer_id)
    
    async def get_customer_orders_after_time(self, customer_id: str, store_id: str, since_time: datetime) -> List[Dict]:
        orders = self.orders.get(customer_id, [])
        return [o for o in orders if o["ordered_at"] > since_time]
    
    async def get_customer_events(self, customer_id: str, limit: int = 50) -> List[Dict]:
        return self.events.get(customer_id, [])[:limit]

# Simplified Rule-Based Scoring (Phase 1)
class RuleBasedScoringDemo:
    """Demonstrates Phase 1: Rule-Based Scoring"""
    
    def __init__(self, db_service):
        self.db = db_service
    
    async def score_customer(self, customer_id: str) -> Dict[str, Any]:
        """RFM-style scoring"""
        customer = await self.db.get_customer(customer_id)
        if not customer:
            return self._empty_score()
        
        # Get orders from last 90 days
        recent_orders = await self.db.get_customer_orders_after_time(
            customer_id, "store_001", datetime.utcnow() - timedelta(days=90)
        )
        
        # Calculate scores
        recency_score = await self._calculate_recency_score(recent_orders)
        frequency_score = await self._calculate_frequency_score(recent_orders)
        monetary_score = await self._calculate_monetary_score(recent_orders)
        
        # Composite score
        total_score = (
            0.4 * recency_score +
            0.3 * frequency_score + 
            0.3 * monetary_score
        )
        
        return {
            "customer_id": customer_id,
            "total_score": round(total_score, 2),
            "components": {
                "recency": round(recency_score, 2),
                "frequency": round(frequency_score, 2),
                "monetary": round(monetary_score, 2)
            },
            "segment": self._determine_segment(total_score)
        }
    
    async def _calculate_recency_score(self, orders: List[Dict]) -> float:
        if not orders:
            return 0.0
        
        orders.sort(key=lambda x: x["ordered_at"], reverse=True)
        days_since = (datetime.utcnow() - orders[0]["ordered_at"]).days
        
        if days_since <= 7:
            return 100.0
        elif days_since <= 30:
            return 80.0 - (days_since - 7) * 1.5
        else:
            return max(0.0, 50.0 - days_since * 0.3)
    
    async def _calculate_frequency_score(self, orders: List[Dict]) -> float:
        if not orders:
            return 0.0
        return min(100.0, len(orders) * 20.0)
    
    async def _calculate_monetary_score(self, orders: List[Dict]) -> float:
        if not orders:
            return 0.0
        total_spent = sum(order["total_amount"] for order in orders)
        return min(100.0, total_spent / 2.0)  # $200+ = 100 score
    
    def _determine_segment(self, score: float) -> str:
        if score >= 80:
            return "high_value"
        elif score >= 60:
            return "medium_value"
        elif score >= 40:
            return "low_value" 
        else:
            return "at_risk"
    
    def _empty_score(self) -> Dict[str, Any]:
        return {
            "customer_id": None,
            "total_score": 0.0,
            "components": {"recency": 0.0, "frequency": 0.0, "monetary": 0.0},
            "segment": "unknown"
        }

# Behavioral Prediction (Phase 2)
class BehavioralScoringDemo:
    """Demonstrates Phase 2: ML-Based Predictions"""
    
    async def predict_cart_abandonment(self, customer_id: str, context: Dict) -> Dict[str, Any]:
        """Mock ML prediction - in reality would use trained model"""
        # Simulate model prediction based on features
        cart_value = context.get("cart_value", 0)
        time_since_last_action = context.get("hours_since_last_action", 24)
        items_in_cart = context.get("items_in_cart", 0)
        
        # Simple heuristic mimicking ML model
        base_prob = 0.3  # Base abandonment probability
        
        # Higher cart value might mean more commitment (lower abandonment)
        value_factor = max(0.1, 1 - (cart_value / 500))
        
        # Longer time since action increases abandonment risk
        time_factor = min(1.0, time_since_last_action / 48)
        
        # More items might indicate stronger intent (lower abandonment)  
        items_factor = max(0.2, 1 - (items_in_cart / 10))
        
        probability = base_prob * value_factor * time_factor / items_factor
        probability = max(0.05, min(0.95, probability))  # Clamp between 5-95%
        
        return {
            "probability": round(probability, 3),
            "confidence": round(1 - abs(0.5 - probability) * 2, 3),  # Confidence based on certainty
            "risk_level": "high" if probability > 0.7 else "medium" if probability > 0.4 else "low"
        }
    
    async def predict_purchase_likelihood(self, customer_id: str, context: Dict) -> Dict[str, Any]:
        """Mock purchase likelihood prediction"""
        rfm_score = context.get("rfm_score", 50)
        engagement_score = context.get("engagement_score", 50)
        cart_value = context.get("cart_value", 0)
        
        # Combine factors
        score = (
            0.4 * (rfm_score / 100) +
            0.3 * (engagement_score / 100) + 
            0.3 * min(1.0, cart_value / 200)
        )
        
        probability = max(0.1, min(0.9, score))
        
        return {
            "probability": round(probability, 3),
            "confidence": round(probability * 0.8 + 0.2, 3),  # Higher for extreme probabilities
            "recommendation": "send_campaign" if probability > 0.6 else "observe"
        }

# Enhanced Decision Engine
class AIDecisionEngineDemo:
    """Demonstrates how AI scoring enhances decisions"""
    
    def __init__(self):
        self.db = MockDatabaseService()
        self.rule_scoring = RuleBasedScoringDemo(self.db)
        self.behavioral_scoring = BehavioralScoringDemo()
    
    async def make_decision(self, customer_id: str, state: str, context: Dict) -> Dict[str, Any]:
        """Make AI-enhanced decision"""
        
        # Phase 1: Get rule-based score
        rfm_score = await self.rule_scoring.score_customer(customer_id)
        
        # Add scores to context for behavioral predictions
        context["rfm_score"] = rfm_score["total_score"]
        context["engagement_score"] = rfm_score["components"]["recency"]  # Proxy for engagement
        
        # Phase 2: Get behavioral predictions
        abandonment_pred = await self.behavioral_scoring.predict_cart_abandonment(customer_id, context)
        purchase_pred = await self.behavioral_scoring.predict_purchase_likelihood(customer_id, context)
        
        # Enhanced decision logic
        decision = await self._enhanced_decision_logic(
            state, rfm_score, abandonment_pred, purchase_pred
        )
        
        # Add AI context
        decision["ai_context"] = {
            "rfm_score": rfm_score,
            "predictions": {
                "cart_abandonment": abandonment_pred,
                "purchase_likelihood": purchase_pred
            }
        }
        
        return decision
    
    async def _enhanced_decision_logic(self, state: str, rfm_score: Dict,
                                     abandonment_pred: Dict, purchase_pred: Dict) -> Dict[str, Any]:
        """Enhanced decision logic using AI scores"""
        
        segment = rfm_score["segment"]
        abandonment_risk = abandonment_pred["probability"]
        purchase_prob = purchase_pred["probability"]
        
        if state == "cart_active":
            # Adjust threshold based on customer value
            base_threshold = 0.7
            segment_multiplier = {"high_value": 0.8, "medium_value": 0.85, "low_value": 0.9}
            adjusted_threshold = base_threshold * segment_multiplier.get(segment, 1.0)
            
            if abandonment_risk >= adjusted_threshold:
                return {
                    "decision": "SEND_CART_ABANDONMENT",
                    "reason": f"High abandonment risk ({abandonment_risk:.1%}) for {segment} customer",
                    "confidence": abandonment_pred["confidence"],
                    "personalization_level": "high" if segment == "high_value" else "standard"
                }
            else:
                return {
                    "decision": "WAIT", 
                    "reason": f"Abandonment risk ({abandonment_risk:.1%}) below threshold ({adjusted_threshold:.1%})",
                    "wait_hours": 2
                }
                
        elif state == "browsing":
            if purchase_prob >= 0.6 and segment in ["high_value", "medium_value"]:
                return {
                    "decision": "SEND_BROWSE_ABANDONMENT",
                    "reason": f"High purchase intent ({purchase_prob:.1%}) for engaged customer",
                    "confidence": purchase_pred["confidence"]
                }
            else:
                return {
                    "decision": "MONITOR",
                    "reason": f"Purchase probability ({purchase_prob:.1%}) not compelling enough"
                }
                
        elif state == "purchased":
            if segment in ["high_value", "medium_value"]:
                return {
                    "decision": "SEND_POST_PURCHASE",
                    "reason": f"Valuable {segment} customer deserves follow-up",
                    "timing": "24_hours"
                }
            else:
                return {
                    "decision": "SKIP",
                    "reason": f"Low-value customer ({segment}), save resources"
                }
        
        return {
            "decision": "NO_ACTION",
            "reason": "No applicable campaign for current state"
        }

# Demonstration
async def demonstrate_ai_phases():
    print("🚀 AI Scoring Phased Implementation Demo")
    print("=" * 60)
    
    engine = AIDecisionEngineDemo()
    
    # Test customers with different profiles
    test_cases = [
        {
            "customer": "cust_high_value",
            "state": "cart_active", 
            "context": {
                "cart_value": 299.99,
                "items_in_cart": 3,
                "hours_since_last_action": 6
            },
            "description": "High-value customer with expensive cart"
        },
        {
            "customer": "cust_medium_value",
            "state": "cart_active",
            "context": {
                "cart_value": 45.99,
                "items_in_cart": 1, 
                "hours_since_last_action": 12
            },
            "description": "Medium-value customer with modest cart"
        },
        {
            "customer": "cust_low_value",
            "state": "browsing",
            "context": {
                "cart_value": 0,
                "items_in_cart": 0,
                "hours_since_last_action": 72
            },
            "description": "Low-value customer just browsing"
        }
    ]
    
    for i, case in enumerate(test_cases, 1):
        print(f"\n📋 Test Case {i}: {case['description']}")
        print("-" * 50)
        
        print(f"👤 Customer: {case['customer']}")
        print(f"🔄 State: {case['state']}")
        print(f"📊 Context: {case['context']}")
        
        # Get decision
        decision = await engine.make_decision(
            case["customer"], case["state"], case["context"]
        )
        
        print(f"🎯 Decision: {decision['decision']}")
        print(f"📝 Reason: {decision['reason']}")
        if 'confidence' in decision:
            print(f"📈 Confidence: {decision['confidence']:.1%}")
        if 'personalization_level' in decision:
            print(f"🎨 Personalization: {decision['personalization_level']}")
        
        # Show AI scoring context
        ai_ctx = decision["ai_context"]
        print(f"📊 RFM Score: {ai_ctx['rfm_score']['total_score']:.1f} ({ai_ctx['rfm_score']['segment']})")
        print(f"🤖 Abandonment Risk: {ai_ctx['predictions']['cart_abandonment']['probability']:.1%}")
        print(f"🤖 Purchase Probability: {ai_ctx['predictions']['purchase_likelihood']['probability']:.1%}")
    
    print("\n" + "=" * 60)
    print("🎯 Key Benefits Demonstrated:")
    print("• Different treatment for customers based on value segments")
    print("• Dynamic thresholds that adapt to customer profiles") 
    print("• Behavioral predictions that refine decision timing")
    print("• Confidence scores for decision quality assessment")
    print("• Resource optimization by skipping low-value targets")

if __name__ == "__main__":
    import asyncio
    asyncio.run(demonstrate_ai_phases())