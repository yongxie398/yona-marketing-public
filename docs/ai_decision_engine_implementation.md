# AI Decision Engine Implementation Guide

## Overview

The AI Decision Engine is the core component that makes autonomous decisions about when and what to message customers, based on behavioral events and business rules. This implementation follows the PRD requirements for safe automation, explainability, and revenue-first metrics.

## Architecture

```
Shopify Events → Event Processor → Context Assembler → AI Decision Engine → Message Generator → Message Executor
```

## Component Structure

### 1. Event Processor Service

Handles incoming Shopify events and categorizes them:

```python
# backend/app/services/event_processor.py
from enum import Enum
from datetime import datetime
from typing import Dict, Any, Optional
import uuid

class EventType(Enum):
    PRODUCT_VIEW = "product_view"
    ADD_TO_CART = "add_to_cart"
    CHECKOUT_STARTED = "checkout_started"
    PURCHASE_COMPLETED = "purchase_completed"
    EMAIL_OPENED = "email_opened"
    EMAIL_CLICKED = "email_clicked"

class EventProcessor:
    def __init__(self, db_service):
        self.db = db_service
    
    async def process_event(self, event_data: Dict[str, Any], store_id: str):
        """Process incoming Shopify event and store in unified events table"""
        
        # Validate event data
        validated_event = await self._validate_shopify_event(event_data)
        if not validated_event:
            return {"error": "Invalid event data"}
        
        # Normalize event structure
        normalized_event = self._normalize_event(validated_event, store_id)
        
        # Store event
        event_record = await self.db.create_event(normalized_event)
        
        # Trigger decision engine if relevant
        if self._should_trigger_decision_engine(event_record.event_type):
            await self._trigger_decision_engine(event_record)
        
        return {"success": True, "event_id": event_record.id}
    
    def _normalize_event(self, raw_event: Dict, store_id: str) -> Dict:
        """Normalize Shopify event to unified format"""
        return {
            "id": str(uuid.uuid4()),
            "store_id": store_id,
            "customer_id": raw_event.get("customer", {}).get("id"),
            "event_type": raw_event.get("verb", "").replace(" ", "_").lower(),
            "occurred_at": datetime.fromisoformat(raw_event.get("timestamp")),
            "payload": raw_event
        }
    
    def _should_trigger_decision_engine(self, event_type: str) -> bool:
        """Determine if event should trigger decision engine"""
        trigger_events = [
            EventType.ADD_TO_CART.value,
            EventType.CHECKOUT_STARTED.value,
            EventType.PURCHASE_COMPLETED.value,
            EventType.PRODUCT_VIEW.value
        ]
        return event_type in trigger_events
```

### 2. Context Assembler Service

Builds the context needed for AI decision making:

```python
# backend/app/services/context_assembler.py
from datetime import datetime, timedelta
from typing import Dict, List, Any
import json

class ContextAssembler:
    def __init__(self, db_service):
        self.db = db_service
    
    async def build_context(self, trigger_event_id: str) -> Dict[str, Any]:
        """Build comprehensive context for AI decision"""
        
        # Get the triggering event
        trigger_event = await self.db.get_event(trigger_event_id)
        
        # Build customer context
        customer_context = await self._build_customer_context(
            trigger_event.customer_id, 
            trigger_event.store_id
        )
        
        # Build product context (if relevant)
        product_context = await self._build_product_context(trigger_event.payload)
        
        # Build behavioral context
        behavioral_context = await self._build_behavioral_context(
            trigger_event.customer_id,
            trigger_event.store_id,
            trigger_event.occurred_at
        )
        
        # Build fatigue context
        fatigue_context = await self._build_fatigue_context(
            trigger_event.customer_id,
            trigger_event.store_id
        )
        
        # Build store context
        store_context = await self._build_store_context(trigger_event.store_id)
        
        return {
            "trigger_event": trigger_event,
            "customer": customer_context,
            "product": product_context,
            "behavioral": behavioral_context,
            "fatigue": fatigue_context,
            "store": store_context,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    async def _build_customer_context(self, customer_id: str, store_id: str) -> Dict:
        """Build customer-specific context"""
        customer = await self.db.get_customer(customer_id)
        
        # Get customer order history
        orders = await self.db.get_customer_orders(customer_id, limit=10)
        
        # Calculate customer metrics
        total_spent = sum(order.total_amount for order in orders)
        order_count = len(orders)
        days_since_last_order = 0
        
        if orders:
            last_order = min(orders, key=lambda x: x.ordered_at)
            days_since_last_order = (datetime.utcnow() - last_order.ordered_at).days
        
        return {
            "id": customer.id,
            "email": customer.email,
            "first_name": customer.first_name,
            "marketing_opt_in": customer.marketing_opt_in,
            "total_spent": total_spent,
            "order_count": order_count,
            "days_since_last_order": days_since_last_order
        }
    
    async def _build_product_context(self, event_payload: Dict) -> Dict:
        """Build product-specific context if relevant"""
        product_id = None
        
        # Extract product ID from various event types
        if "line_items" in event_payload:
            product_id = event_payload["line_items"][0].get("product_id")
        elif "product" in event_payload:
            product_id = event_payload["product"].get("id")
        elif "id" in event_payload.get("product", {}):
            product_id = event_payload["product"]["id"]
        
        if product_id:
            product = await self.db.get_product_by_external_id(str(product_id))
            if product:
                return {
                    "id": product.id,
                    "title": product.title,
                    "category": product.category,
                    "price": float(product.price),
                    "margin_estimate": float(product.margin_estimate) if product.margin_estimate else 50.0
                }
        
        return {}
    
    async def _build_behavioral_context(self, customer_id: str, store_id: str, current_time: datetime) -> Dict:
        """Build behavioral context for the last 7 days"""
        # Get recent events for this customer
        recent_events = await self.db.get_customer_events(
            customer_id, 
            start_time=current_time - timedelta(days=7),
            limit=50
        )
        
        # Categorize events by type
        event_types = {}
        for event in recent_events:
            event_type = event.event_type
            if event_type not in event_types:
                event_types[event_type] = []
            event_types[event_type].append({
                "timestamp": event.occurred_at.isoformat(),
                "payload": event.payload
            })
        
        # Calculate behavioral metrics
        cart_abandons = len(event_types.get(EventType.CHECKOUT_STARTED.value, [])) - \
                       len(event_types.get(EventType.PURCHASE_COMPLETED.value, []))
        
        return {
            "recent_events": event_types,
            "cart_abandons_7d": cart_abandons,
            "email_engagement": {
                "opens_7d": len(event_types.get(EventType.EMAIL_OPENED.value, [])),
                "clicks_7d": len(event_types.get(EventType.EMAIL_CLICKED.value, []))
            }
        }
    
    async def _build_fatigue_context(self, customer_id: str, store_id: str) -> Dict:
        """Build fatigue context with current message counts"""
        fatigue = await self.db.get_fatigue_state(customer_id, store_id)
        
        if not fatigue:
            # Create initial fatigue state
            fatigue = await self.db.create_fatigue_state(customer_id, store_id)
        
        return {
            "messages_24h": fatigue.messages_24h or 0,
            "messages_7d": fatigue.messages_7d or 0,
            "last_sent_at": fatigue.last_sent_at.isoformat() if fatigue.last_sent_at else None
        }
    
    async def _build_store_context(self, store_id: str) -> Dict:
        """Build store-specific context"""
        store = await self.db.get_store(store_id)
        
        return {
            "id": store.id,
            "domain": store.domain,
            "currency": store.currency,
            "brand_tone": store.brand_tone,
            "ai_status": store.ai_status
        }
```

### 3. AI Decision Engine Core

Makes autonomous decisions based on context:

```python
# backend/app/services/ai_decision_engine.py
from enum import Enum
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
import uuid

class DecisionType(Enum):
    SEND = "send"
    SKIP = "skip"

class CampaignType(Enum):
    CART_ABANDONMENT = "cart_abandonment"
    BROWSE_ABANDONMENT = "browse_abandonment"
    RE_ENGAGEMENT = "re_engagement"
    POST_PURCHASE = "post_purchase"

class AIDecisionEngine:
    def __init__(self, db_service, ai_service):
        self.db = db_service
        self.ai = ai_service
    
    async def make_decision(self, context: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Make autonomous decision based on context"""
        
        # Check if AI is enabled for this store
        store_context = context.get("store", {})
        if store_context.get("ai_status") != "active":
            return None
        
        # Determine campaign type based on trigger event
        campaign_type = await self._determine_campaign_type(context)
        if not campaign_type:
            return None
        
        # Check fatigue limits
        fatigue_ok = await self._check_fatigue_limits(context)
        if not fatigue_ok:
            return self._create_skip_decision(
                context, 
                campaign_type, 
                "Customer fatigue limits exceeded"
            )
        
        # Apply business rules
        should_send = await self._apply_business_rules(context, campaign_type)
        if not should_send:
            return self._create_skip_decision(
                context, 
                campaign_type, 
                "Business rules indicate not to send"
            )
        
        # Create send decision
        return self._create_send_decision(context, campaign_type)
    
    async def _determine_campaign_type(self, context: Dict) -> Optional[CampaignType]:
        """Determine which campaign type to trigger"""
        trigger_event = context.get("trigger_event", {})
        event_type = trigger_event.get("event_type")
        
        # Get customer's recent behavior to inform decision
        behavioral = context.get("behavioral", {})
        recent_events = behavioral.get("recent_events", {})
        
        if event_type == "add_to_cart":
            # Check if they proceeded to checkout
            checkout_events = recent_events.get("checkout_started", [])
            purchase_events = recent_events.get("purchase_completed", [])
            
            if len(checkout_events) > len(purchase_events):
                # Started checkout but didn't complete - cart abandonment
                return CampaignType.CART_ABANDONMENT
            else:
                # Added to cart but didn't start checkout - browse abandonment
                return CampaignType.BROWSE_ABANDONMENT
        
        elif event_type == "checkout_started":
            # Check if purchase was completed
            purchase_events = recent_events.get("purchase_completed", [])
            checkout_events = recent_events.get("checkout_started", [])
            
            if len(checkout_events) > len(purchase_events):
                # Started checkout but didn't complete - cart abandonment
                return CampaignType.CART_ABANDONMENT
        
        elif event_type == "purchase_completed":
            # Post-purchase follow-up
            return CampaignType.POST_PURCHASE
        
        elif event_type == "product_view":
            # Check if added to cart recently
            cart_events = recent_events.get("add_to_cart", [])
            if cart_events:
                # Recently viewed product after adding to cart - possibly re-engagement
                return CampaignType.RE_ENGAGEMENT
            else:
                return CampaignType.BROWSE_ABANDONMENT
        
        return None
    
    async def _check_fatigue_limits(self, context: Dict) -> bool:
        """Check if customer is within fatigue limits"""
        fatigue = context.get("fatigue", {})
        store = context.get("store", {})
        
        # Default limits (can be configured per store)
        max_24h = 1  # Max 1 message per 24 hours
        max_7d = 3   # Max 3 messages per 7 days
        
        return (fatigue.get("messages_24h", 0) < max_24h and 
                fatigue.get("messages_7d", 0) < max_7d)
    
    async def _apply_business_rules(self, context: Dict, campaign_type: CampaignType) -> bool:
        """Apply business rules to determine if message should be sent"""
        customer = context.get("customer", {})
        trigger_event = context.get("trigger_event", {})
        
        # Rule 1: Customer must have marketing consent
        if not customer.get("marketing_opt_in", False):
            return False
        
        # Rule 2: For cart abandonment, check cart value threshold
        if campaign_type == CampaignType.CART_ABANDONMENT:
            # Extract cart value from event payload
            cart_value = 0
            payload = trigger_event.get("payload", {})
            
            if "line_items" in payload:
                for item in payload["line_items"]:
                    cart_value += float(item.get("price", 0)) * int(item.get("quantity", 1))
            
            # Minimum threshold of $10 for cart abandonment
            if cart_value < 10:
                return False
        
        # Rule 3: Don't send to customers who made recent purchase
        days_since_order = customer.get("days_since_last_order", 0)
        if days_since_order <= 3 and campaign_type in [CampaignType.CART_ABANDONMENT, CampaignType.BROWSE_ABANDONMENT]:
            # Customer purchased recently, likely not interested in reminders
            return False
        
        # Rule 4: Don't send if customer has engaged with recent emails
        behavioral = context.get("behavioral", {})
        email_engagement = behavioral.get("email_engagement", {})
        
        recent_opens = email_engagement.get("opens_7d", 0)
        recent_clicks = email_engagement.get("clicks_7d", 0)
        
        # If customer is actively engaging with emails, don't send too many
        if recent_opens + recent_clicks > 5:
            return False
        
        return True
    
    def _create_send_decision(self, context: Dict, campaign_type: CampaignType) -> Dict:
        """Create a send decision"""
        return {
            "decision_type": DecisionType.SEND.value,
            "campaign_type": campaign_type.value,
            "channel": "email",
            "scheduled_at": datetime.utcnow() + timedelta(minutes=5),  # Small delay
            "decision_reason": self._generate_decision_reason(context, campaign_type),
            "context_snapshot": {
                "customer_id": context.get("customer", {}).get("id"),
                "trigger_event": context.get("trigger_event", {}).get("event_type"),
                "timestamp": context.get("timestamp")
            }
        }
    
    def _create_skip_decision(self, context: Dict, campaign_type: CampaignType, reason: str) -> Dict:
        """Create a skip decision"""
        return {
            "decision_type": DecisionType.SKIP.value,
            "campaign_type": campaign_type.value,
            "channel": "email",
            "scheduled_at": None,
            "decision_reason": f"SKIP: {reason}",
            "context_snapshot": {
                "customer_id": context.get("customer", {}).get("id"),
                "trigger_event": context.get("trigger_event", {}).get("event_type"),
                "timestamp": context.get("timestamp")
            }
        }
    
    def _generate_decision_reason(self, context: Dict, campaign_type: CampaignType) -> str:
        """Generate explainable decision reason"""
        trigger_event = context.get("trigger_event", {})
        customer = context.get("customer", {})
        
        reasons = []
        
        if campaign_type == CampaignType.CART_ABANDONMENT:
            reasons.append("Detected cart abandonment based on add_to_cart followed by no purchase")
        elif campaign_type == CampaignType.BROWSE_ABANDONMENT:
            reasons.append("Detected browse abandonment based on product view without purchase")
        elif campaign_type == CampaignType.POST_PURCHASE:
            reasons.append("Post-purchase follow-up triggered")
        elif campaign_type == CampaignType.RE_ENGAGEMENT:
            reasons.append("Customer re-engagement opportunity detected")
        
        reasons.append(f"Customer {customer.get('first_name', 'Unknown')} has marketing consent")
        
        return "; ".join(reasons)
```

### 4. Decision Persistence Service

Stores decisions for auditability and revenue tracking:

```python
# backend/app/services/decision_persistence.py
from datetime import datetime
from typing import Dict, Any
import uuid

class DecisionPersistence:
    def __init__(self, db_service):
        self.db = db_service
    
    async def save_decision(self, context_id: str, decision_data: Dict[str, Any]) -> str:
        """Save decision to database with full context"""
        
        decision_record = {
            "id": str(uuid.uuid4()),
            "context_id": context_id,
            "decision_type": decision_data["decision_type"],
            "campaign_type": decision_data["campaign_type"],
            "channel": decision_data["channel"],
            "scheduled_at": decision_data.get("scheduled_at"),
            "decision_reason": decision_data["decision_reason"],
            "created_at": datetime.utcnow()
        }
        
        # Save to database
        saved_decision = await self.db.create_ai_decision(decision_record)
        
        return saved_decision.id
    
    async def save_context(self, context_data: Dict[str, Any], trigger_event_id: str) -> str:
        """Save decision context for explainability"""
        
        context_record = {
            "id": str(uuid.uuid4()),
            "store_id": context_data.get("store", {}).get("id"),
            "customer_id": context_data.get("customer", {}).get("id"),
            "trigger_event_id": trigger_event_id,
            "context_payload": context_data,  # Full context for explainability
            "created_at": datetime.utcnow()
        }
        
        saved_context = await self.db.create_ai_context(context_record)
        
        return saved_context.id
```

### 5. Integration with Main Service

```python
# backend/app/services/ai_agent_service.py
class AIAgentService:
    def __init__(self, db_service, ai_client):
        self.event_processor = EventProcessor(db_service)
        self.context_assembler = ContextAssembler(db_service)
        self.decision_engine = AIDecisionEngine(db_service, ai_client)
        self.decision_persistence = DecisionPersistence(db_service)
    
    async def process_shopify_event(self, event_data: Dict[str, Any], store_id: str):
        """Main entry point for processing Shopify events"""
        
        # 1. Process the event
        event_result = await self.event_processor.process_event(event_data, store_id)
        if "error" in event_result:
            return event_result
        
        event_id = event_result["event_id"]
        
        # 2. Build context
        context = await self.context_assembler.build_context(event_id)
        
        # 3. Save context for auditability
        context_id = await self.decision_persistence.save_context(context, event_id)
        
        # 4. Make decision
        decision = await self.decision_engine.make_decision(context)
        
        if decision:
            # 5. Save decision
            decision_id = await self.decision_persistence.save_decision(context_id, decision)
            
            # 6. If decision is to send, queue for execution
            if decision["decision_type"] == "send":
                await self._queue_message_for_execution(decision_id, context)
        
        return {
            "success": True,
            "event_processed": event_id,
            "decision_made": decision is not None
        }
    
    async def _queue_message_for_execution(self, decision_id: str, context: Dict):
        """Queue message for execution based on decision"""
        # Implementation would depend on your message execution service
        pass
```

## API Endpoint

```python
# backend/app/api/api_v1/endpoints/events.py
from fastapi import APIRouter, HTTPException
from app.services.ai_agent_service import AIAgentService

router = APIRouter()

@router.post("/webhooks/shopify")
async def receive_shopify_webhook(webhook_data: dict, store_id: str):
    """Receive Shopify webhook events"""
    try:
        ai_agent = AIAgentService(db_service, ai_client)
        result = await ai_agent.process_shopify_event(webhook_data, store_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

## Key Features Implemented

1. **Safe Automation**: Business rules and fatigue limits prevent over-messaging
2. **Explainability**: Every decision is logged with clear reasoning
3. **Revenue Focus**: Decisions prioritize revenue-generating actions
4. **Zero-Config**: Works automatically without manual setup
5. **Shopify Integration**: Seamless event processing from Shopify
6. **Autonomous Operation**: Runs without human intervention

This implementation provides the foundation for the autonomous AI revenue agent that aligns with all PRD requirements.