from datetime import datetime
from typing import Dict, Any, Optional
import uuid
from app.models.ai_engine import AIContextCreate, AIContextCreateInternal

class DecisionPersistence:
    def __init__(self, db_service):
        self.db = db_service
    
    async def save_decision(self, context_id: str, decision_data: Dict[str, Any]) -> str:
        """Save decision to database with full context"""
        from app.models.ai_engine import AIDecisionCreate
        
        # Create the proper AIDecisionCreate model object
        # Handle potential None values for optional fields
        decision_record = AIDecisionCreate(
            context_id=context_id,
            decision_type=decision_data["decision_type"],
            campaign_type=decision_data.get("campaign_type") or "unknown",  # Provide default for skip decisions
            channel=decision_data.get("channel") or "email",  # Provide default
            scheduled_at=decision_data.get("scheduled_at"),
            decision_reason=decision_data["decision_reason"]
        )
        
        # Save to database
        saved_decision = await self.db.create_ai_decision(decision_record)
        
        return saved_decision.id
    
    async def save_context(self, context_data: Dict[str, Any], trigger_event_id: str) -> str:
        """Save decision context for explainability"""
        
        from uuid import UUID
        
        # Extract store_id and customer_id from context data
        store_id_val = context_data.get("store", {}).get("id")
        customer_id_val = context_data.get("customer", {}).get("id")
        
        # Only convert to UUID if the value exists and is not None or 'None'
        try:
            store_id = UUID(str(store_id_val)) if store_id_val and str(store_id_val).lower() != 'none' else None
        except (ValueError, TypeError):
            store_id = None
        
        try:
            customer_id = UUID(str(customer_id_val)) if customer_id_val and str(customer_id_val).lower() != 'none' else None
        except (ValueError, TypeError):
            customer_id = None
        
        # Get the original event
        original_event = await self.db.get_event(trigger_event_id)
        
        # Create the proper AIContextCreate model object
        # Pass the original context_data dict, and let the database service handle JSON conversion
        # Normalize trigger_event_id to UUID
        if isinstance(trigger_event_id, uuid.UUID):
            normalized_trigger_event_id = trigger_event_id
        else:
            normalized_trigger_event_id = UUID(str(trigger_event_id))
        
        context_record = AIContextCreateInternal(
            store_id=store_id,
            customer_id=customer_id,
            trigger_event_id=normalized_trigger_event_id,
            context_payload=context_data,  # Full context for explainability (as dict)
        )
        
        # Save to database
        saved_context = await self.db.create_ai_context(context_record)
        
        return saved_context.id
    
    async def get_decision(self, decision_id) -> Optional[Any]:
        """Get decision from database by ID"""
        from uuid import UUID
        try:
            if isinstance(decision_id, UUID):
                decision_uuid = decision_id
            else:
                decision_uuid = UUID(str(decision_id))
            
            return await self.db.get_ai_decision(decision_uuid)
        except (ValueError, TypeError):
            return None