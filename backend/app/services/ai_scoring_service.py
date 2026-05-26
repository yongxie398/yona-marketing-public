"""
AI Scoring Service - Phased Implementation
Implements incremental AI scoring for the state machine-based decision engine

Phase 1: Rule-Based Scoring (Current Implementation)
Phase 2: Behavioral Scoring (ML Model Integration)  
Phase 3: Predictive AI Scoring (Advanced Models)
Phase 4: Content Personalization (Full AI Integration)
"""

from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import json

class RuleBasedScoring:
    """Phase 1: Rule-Based Customer Scoring
    Basic scoring using RFM (Recency, Frequency, Monetary) principles
    """
    
    def __init__(self, db_service):
        self.db = db_service
    
    async def score_customer(self, customer_id: str, store_id: str) -> Dict[str, Any]:
        """Generate comprehensive customer score based on behavior metrics"""
        
        # Get customer data
        from uuid import UUID
        customer = await self.db.get_customer(UUID(customer_id))
        if not customer:
            return self._empty_score()
        
        # Get order history
        recent_orders = await self.db.get_customer_orders_after_time(
            UUID(customer_id), UUID(store_id), datetime.utcnow() - timedelta(days=90)
        )
        
        # Calculate individual scores
        recency_score = await self._calculate_recency_score(recent_orders)
        frequency_score = await self._calculate_frequency_score(recent_orders)
        monetary_score = await self._calculate_monetary_score(recent_orders)
        engagement_score = await self._calculate_engagement_score(customer_id, store_id)
        
        # Weighted composite score (0-100 scale)
        total_score = (
            0.3 * recency_score +      # Recency weight
            0.25 * frequency_score +   # Frequency weight  
            0.25 * monetary_score +    # Monetary weight
            0.2 * engagement_score     # Engagement weight
        )
        
        return {
            "customer_id": customer_id,
            "total_score": round(total_score, 2),
            "components": {
                "recency": round(recency_score, 2),
                "frequency": round(frequency_score, 2), 
                "monetary": round(monetary_score, 2),
                "engagement": round(engagement_score, 2)
            },
            "segment": self._determine_segment(total_score),
            "scoring_timestamp": datetime.utcnow().isoformat()
        }
    
    async def _calculate_recency_score(self, recent_orders: List[Dict]) -> float:
        """Calculate recency score based on days since last purchase"""
        if not recent_orders:
            return 0.0
        
        # Sort by date and get most recent
        recent_orders.sort(key=lambda x: x.get('ordered_at', ''), reverse=True)
        last_order_date = recent_orders[0].get('ordered_at')
        
        if not last_order_date:
            return 0.0
            
        days_since = (datetime.utcnow() - last_order_date).days
        
        # Exponential decay scoring (more recent = higher score)
        if days_since <= 7:
            return 100.0
        elif days_since <= 30:
            return 80.0 - (days_since - 7) * 1.5
        elif days_since <= 90:
            return 50.0 - (days_since - 30) * 0.5
        else:
            return max(0.0, 20.0 - days_since * 0.1)
    
    async def _calculate_frequency_score(self, recent_orders: List[Dict]) -> float:
        """Calculate frequency score based on order count in recent period"""
        if not recent_orders:
            return 0.0
        
        # Count orders in different time windows
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        ninety_days_ago = datetime.utcnow() - timedelta(days=90)
        
        orders_30d = len([o for o in recent_orders if o.get('ordered_at', datetime.min) > thirty_days_ago])
        orders_90d = len(recent_orders)
        
        # Normalize scores
        freq_30d_score = min(100.0, orders_30d * 25.0)  # Max 4 orders = 100
        freq_90d_score = min(100.0, orders_90d * 11.1)  # Max 9 orders = 100
        
        # Weighted average favoring recent activity
        return 0.7 * freq_30d_score + 0.3 * freq_90d_score
    
    async def _calculate_monetary_score(self, recent_orders: List[Dict]) -> float:
        """Calculate monetary score based on spending patterns"""
        if not recent_orders:
            return 0.0
        
        total_spent = sum(order.get('total_amount', 0) or 0 for order in recent_orders)
        avg_order_value = total_spent / len(recent_orders)
        
        # Score based on total spending (logarithmic scaling)
        spending_score = min(100.0, (total_spent / 100) * 10)  # $1000+ = 100
        
        # Bonus for high AOV
        aov_bonus = min(20.0, max(0.0, (avg_order_value - 50) * 0.4))
        
        return min(100.0, spending_score + aov_bonus)
    
    async def _calculate_engagement_score(self, customer_id: str, store_id: str) -> float:
        """Calculate engagement score based on non-purchase interactions"""
        # This would integrate with event tracking data
        # For now, use proxy metrics
        
        # Get customer journey state as engagement proxy
        journey_state = await self.db.get_customer_journey_state(UUID(customer_id), UUID(store_id))
        
        if not journey_state:
            return 50.0  # Neutral score if no state data
        
        state_scores = {
            "purchased": 90.0,      # Recently purchased = high engagement
            "checkout_active": 80.0, # Actively checking out
            "cart_active": 70.0,    # Engaged with cart
            "browsing": 60.0,       # Browsing products
            "cooldown": 40.0,       # Post-purchase cooldown
            "re_engaged": 75.0      # Re-engaged customer
        }
        
        return state_scores.get(journey_state.get("current_state", ""), 50.0)
    
    def _determine_segment(self, total_score: float) -> str:
        """Segment customers based on total score"""
        if total_score >= 80:
            return "high_value"
        elif total_score >= 60:
            return "medium_value" 
        elif total_score >= 40:
            return "low_value"
        else:
            return "at_risk"
    
    def _empty_score(self) -> Dict[str, Any]:
        """Return empty score for missing customers"""
        return {
            "customer_id": None,
            "total_score": 0.0,
            "components": {
                "recency": 0.0,
                "frequency": 0.0,
                "monetary": 0.0, 
                "engagement": 0.0
            },
            "segment": "unknown",
            "scoring_timestamp": datetime.utcnow().isoformat()
        }


class BehavioralScoring:
    """Phase 2: ML-Based Behavioral Scoring
    Integrates trained models for predicting specific behaviors
    """
    
    def __init__(self, db_service, model_loader=None):
        self.db = db_service
        self.model_loader = model_loader or self._default_model_loader
        self.models = {}  # Cache loaded models
    
    async def load_models(self):
        """Load pre-trained models for different predictions"""
        # In production, these would be loaded from model registry
        model_configs = {
            "cart_abandonment": {
                "path": "models/cart_abandonment_model.pkl",
                "type": "classification"
            },
            "purchase_likelihood": {
                "path": "models/purchase_likelihood_model.pkl", 
                "type": "classification"
            },
            "churn_risk": {
                "path": "models/churn_risk_model.pkl",
                "type": "classification"
            }
        }
        
        for model_name, config in model_configs.items():
            try:
                self.models[model_name] = await self.model_loader(config["path"])
            except Exception as e:
                print(f"Warning: Could not load model {model_name}: {e}")
                self.models[model_name] = None
    
    async def predict_cart_abandonment(self, customer_id: str, context: Dict) -> Dict[str, Any]:
        """Predict likelihood of cart abandonment"""
        model = self.models.get("cart_abandonment")
        if not model:
            return {"probability": 0.5, "confidence": 0.0, "fallback": True}
        
        # Extract features for prediction
        features = await self._extract_cart_abandonment_features(customer_id, context)
        
        try:
            # Get prediction probability
            probability = model.predict_proba([features])[0][1]  # Probability of class 1
            confidence = max(model.predict_proba([features])[0])   # Max class probability
            
            return {
                "probability": float(probability),
                "confidence": float(confidence),
                "features_used": len(features),
                "model_version": "1.0"
            }
        except Exception as e:
            print(f"Prediction error: {e}")
            return {"probability": 0.5, "confidence": 0.0, "error": str(e)}
    
    async def predict_purchase_likelihood(self, customer_id: str, context: Dict) -> Dict[str, Any]:
        """Predict likelihood of making a purchase"""
        model = self.models.get("purchase_likelihood")
        if not model:
            return {"probability": 0.3, "confidence": 0.0, "fallback": True}
        
        features = await self._extract_purchase_likelihood_features(customer_id, context)
        
        try:
            probability = model.predict_proba([features])[0][1]
            confidence = max(model.predict_proba([features])[0])
            
            return {
                "probability": float(probability),
                "confidence": float(confidence),
                "features_used": len(features)
            }
        except Exception as e:
            return {"probability": 0.3, "confidence": 0.0, "error": str(e)}
    
    async def _extract_cart_abandonment_features(self, customer_id: str, context: Dict) -> List[float]:
        """Extract features for cart abandonment prediction"""
        features = []
        
        # Customer behavior features
        from uuid import UUID
        customer_events = await self.db.get_customer_events(UUID(customer_id), limit=50)
        
        # Product view count
        product_views = len([e for e in customer_events if e.get("event_type") == "product_view"])
        features.append(min(product_views, 20))  # Cap at 20
        
        # Cart additions
        cart_adds = len([e for e in customer_events if e.get("event_type") == "add_to_cart"])
        features.append(min(cart_adds, 10))  # Cap at 10
        
        # Previous purchases
        orders = await self.db.get_customer_orders_after_time(
            UUID(customer_id), UUID(context.get("store_id", "")), datetime.min
        )
        features.append(len(orders))
        
        # Current cart value
        cart_value = context.get("cart_value", 0)
        features.append(cart_value)
        
        # Time since last action (hours)
        last_action_time = context.get("last_event_timestamp")
        if last_action_time:
            hours_since = (datetime.utcnow() - last_action_time).total_seconds() / 3600
            features.append(min(hours_since, 168))  # Cap at 1 week
        else:
            features.append(24.0)  # Default 24 hours
        
        # Session count
        session_count = len(set(e.get("session_id") for e in customer_events if e.get("session_id")))
        features.append(min(session_count, 10))
        
        return features
    
    async def _extract_purchase_likelihood_features(self, customer_id: str, context: Dict) -> List[float]:
        """Extract features for purchase likelihood prediction"""
        features = []
        
        # Recency, frequency, monetary from rule-based scoring
        rfm_score = await self.db.get_customer_rfm_score(UUID(customer_id))
        if rfm_score:
            features.extend([
                rfm_score.get("recency", 0),
                rfm_score.get("frequency", 0), 
                rfm_score.get("monetary", 0)
            ])
        else:
            features.extend([50.0, 50.0, 50.0])  # Default values
        
        # Current context features
        features.append(context.get("cart_value", 0))
        features.append(context.get("product_count", 0))
        
        # Engagement metrics
        features.append(context.get("email_opens_7d", 0))
        features.append(context.get("email_clicks_7d", 0))
        
        return features
    
    async def _default_model_loader(self, model_path: str):
        """Default model loader - in production use proper ML framework"""
        # This is a placeholder - would integrate with scikit-learn, TensorFlow, etc.
        print(f"Loading model from: {model_path}")
        # Return mock model for demonstration
        return MockModel()


class MockModel:
    """Mock model for demonstration purposes"""
    def predict_proba(self, features):
        # Simple mock prediction based on feature sum
        feature_sum = sum(features[0]) if features else 0
        prob = min(0.95, max(0.05, feature_sum / 100))
        return [[1-prob, prob]]  # Return [prob_class_0, prob_class_1]
    
    def predict(self, features):
        probs = self.predict_proba(features)
        return [0 if p[0] > p[1] else 1 for p in probs]


# Integration with State Machine Decision Engine
class AIScoringDecisionEngine:
    """Enhanced decision engine that incorporates AI scoring"""
    
    def __init__(self, db_service, rule_based_scoring=None, behavioral_scoring=None):
        self.db = db_service
        self.rule_scoring = rule_based_scoring or RuleBasedScoring(db_service)
        self.behavioral_scoring = behavioral_scoring or BehavioralScoring(db_service)
    
    async def make_ai_enhanced_decision(self, context: Dict) -> Dict[str, Any]:
        """Make decision enhanced with AI scoring"""
        
        customer_id = context.get("customer", {}).get("id")
        store_id = context.get("store", {}).get("id")
        
        if not customer_id or not store_id:
            return {"decision_type": "skip", "reason": "missing_customer_info"}
        
        # Phase 1: Get rule-based score
        rfm_score = await self.rule_scoring.score_customer(customer_id, store_id)
        
        # Phase 2: Get behavioral predictions (if models loaded)
        await self.behavioral_scoring.load_models()
        
        cart_abandonment_pred = await self.behavioral_scoring.predict_cart_abandonment(
            customer_id, context
        )
        
        purchase_likelihood_pred = await self.behavioral_scoring.predict_purchase_likelihood(
            customer_id, context
        )
        
        # Enhanced decision logic using AI scores
        decision = await self._make_enhanced_decision(
            context, rfm_score, cart_abandonment_pred, purchase_likelihood_pred
        )
        
        # Add AI scoring metadata to decision
        decision["ai_scoring"] = {
            "rfm_score": rfm_score,
            "behavioral_predictions": {
                "cart_abandonment": cart_abandonment_pred,
                "purchase_likelihood": purchase_likelihood_pred
            },
            "scoring_timestamp": datetime.utcnow().isoformat()
        }
        
        return decision
    
    async def _make_enhanced_decision(self, context: Dict, rfm_score: Dict, 
                                   cart_pred: Dict, purchase_pred: Dict) -> Dict[str, Any]:
        """Enhanced decision logic incorporating AI scores"""
        
        current_state = context.get("journey_state", {}).get("current_state")
        cart_value = context.get("cart_value", 0)
        
        # Enhanced thresholds using AI predictions
        if current_state == "cart_active":
            # Use behavioral prediction to adjust threshold
            abandonment_prob = cart_pred.get("probability", 0.5)
            base_threshold = 0.7
            
            # Lower threshold for high-risk customers
            adjusted_threshold = base_threshold - (abandonment_prob * 0.3)
            
            if abandonment_prob >= adjusted_threshold:
                return {
                    "decision_type": "send",
                    "campaign_type": "cart_abandonment",
                    "confidence": cart_pred.get("confidence", 0.5),
                    "reason": f"High abandonment risk: {abandonment_prob:.2f}",
                    "personalization_score": rfm_score["total_score"]
                }
        
        elif current_state == "browsing":
            purchase_prob = purchase_pred.get("probability", 0.3)
            if purchase_prob >= 0.6 and rfm_score["total_score"] >= 70:
                return {
                    "decision_type": "send", 
                    "campaign_type": "browse_abandonment",
                    "confidence": purchase_pred.get("confidence", 0.5),
                    "reason": f"High purchase intent: {purchase_prob:.2f}",
                    "personalization_score": rfm_score["total_score"]
                }
        
        elif current_state == "purchased":
            # High-value customers get special treatment
            if rfm_score["segment"] in ["high_value", "medium_value"]:
                return {
                    "decision_type": "send",
                    "campaign_type": "post_purchase_followup",
                    "confidence": 0.9,
                    "reason": f"Valuable customer: {rfm_score['segment']}",
                    "personalization_score": rfm_score["total_score"]
                }
        
        return {
            "decision_type": "skip",
            "reason": "No compelling AI-driven trigger",
            "rfm_segment": rfm_score["segment"],
            "behavioral_scores": {
                "cart_abandonment_risk": cart_pred.get("probability"),
                "purchase_likelihood": purchase_pred.get("probability")
            }
        }


# Factory functions for easy integration
def create_ai_scoring_service(db_service):
    """Factory function to create AI scoring service"""
    return AIScoringDecisionEngine(db_service)

def create_rule_based_scoring(db_service):
    """Factory function for rule-based scoring"""
    return RuleBasedScoring(db_service)

def create_behavioral_scoring(db_service):
    """Factory function for behavioral scoring"""
    return BehavioralScoring(db_service)