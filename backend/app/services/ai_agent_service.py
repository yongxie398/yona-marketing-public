from app.services.event_processor import EventProcessor
from app.services.context_assembler import ContextAssembler
from app.services.ai_decision_engine import AIDecisionEngine
from app.services.decision_persistence import DecisionPersistence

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
        # This would integrate with the messaging service to send the actual message
        # For now, we'll just log that a message should be queued
        pass