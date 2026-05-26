"""
Edge Case Handler Service
Handles duplicate events, retries, late purchases, and other edge cases
for the AI decision engine with production-grade reliability
"""

from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
import asyncio
import hashlib
import json

class EventDeduplicator:
    """Handles duplicate event detection and deduplication"""
    
    def __init__(self, db_service, cooldown_minutes: int = 30):
        self.db = db_service
        self.cooldown_period = timedelta(minutes=cooldown_minutes)
        self.event_signatures = {}  # In-memory cache for rapid duplicate detection
    
    async def is_duplicate_event(self, event_data: Dict[str, Any], customer_id: str) -> bool:
        """Check if event is a duplicate within cooldown period"""
        
        # Generate event signature
        event_signature = self._generate_event_signature(event_data, customer_id)
        
        # Check in-memory cache first (fast path)
        if event_signature in self.event_signatures:
            last_seen = self.event_signatures[event_signature]
            if datetime.utcnow() - last_seen < self.cooldown_period:
                return True
        
        # Check database for persistent duplicate detection
        event_type = event_data.get("verb", "").lower()
        last_event_time = await self.db.get_last_event_time(customer_id, event_type)
        
        if last_event_time and datetime.utcnow() - last_event_time < self.cooldown_period:
            # Update cache
            self.event_signatures[event_signature] = last_event_time
            return True
        
        # Not a duplicate - cache this event
        self.event_signatures[event_signature] = datetime.utcnow()
        return False
    
    def _generate_event_signature(self, event_data: Dict[str, Any], customer_id: str) -> str:
        """Generate unique signature for event deduplication"""
        # Include key identifying fields
        signature_data = {
            "customer_id": customer_id,
            "event_type": event_data.get("verb", ""),
            "timestamp": event_data.get("timestamp", ""),
            "product_ids": sorted(event_data.get("product_ids", [])),
            "cart_value": event_data.get("cart_value", 0)
        }
        
        # Create hash for fast comparison
        signature_string = json.dumps(signature_data, sort_keys=True)
        return hashlib.md5(signature_string.encode()).hexdigest()
    
    async def cleanup_old_signatures(self):
        """Clean up old signatures from memory cache"""
        cutoff_time = datetime.utcnow() - self.cooldown_period
        expired_signatures = [
            sig for sig, timestamp in self.event_signatures.items()
            if timestamp < cutoff_time
        ]
        for sig in expired_signatures:
            del self.event_signatures[sig]


class RetryHandler:
    """Handles event processing retries with exponential backoff"""
    
    def __init__(self, db_service, max_retries: int = 3):
        self.db = db_service
        self.max_retries = max_retries
        self.base_delay = 1  # seconds
        self.max_delay = 300  # 5 minutes maximum
    
    async def process_with_retry(self, event_data: Dict[str, Any], store_id: str, 
                               processor_func) -> Dict[str, Any]:
        """Process event with retry logic and exponential backoff"""
        
        # Check if already processed (idempotency)
        external_id = event_data.get("id")
        if external_id:
            existing_event = await self.db.get_event_by_external_id(external_id)
            if existing_event:
                return {
                    "success": True,
                    "message": "Event already processed",
                    "event_id": existing_event.get("id")
                }
        
        # Attempt processing with retries
        for attempt in range(self.max_retries):
            try:
                result = await processor_func(event_data, store_id)
                if result.get("success"):
                    return result
                    
            except Exception as e:
                if attempt == self.max_retries - 1:
                    # Final attempt failed
                    return {
                        "success": False,
                        "error": f"Failed after {self.max_retries} attempts: {str(e)}",
                        "attempts": attempt + 1
                    }
                
                # Calculate exponential backoff delay
                delay = min(
                    self.base_delay * (2 ** attempt),
                    self.max_delay
                )
                
                # Log retry attempt
                print(f"Retry attempt {attempt + 1}/{self.max_retries} for event {external_id}, "
                      f"delaying {delay}s due to: {str(e)}")
                
                # Wait before retry
                await asyncio.sleep(delay)
        
        return {"success": False, "error": "Max retries exceeded"}


class LatePurchaseHandler:
    """Handles late purchases that invalidate previous campaign triggers"""
    
    def __init__(self, db_service, email_service=None):
        self.db = db_service
        self.email_service = email_service
        self.cancellation_window = timedelta(hours=2)  # Window to check for late purchases
    
    async def handle_late_purchase(self, original_event: Dict[str, Any], 
                                 customer_id: str, store_id: str) -> Dict[str, Any]:
        """Check for and handle late purchases that make campaigns irrelevant"""
        
        # Get the original event time
        original_timestamp = original_event.get("timestamp")
        if not original_timestamp:
            return {"status": "no_original_timestamp", "action": "proceed"}
        
        # Check for purchases made after original event
        recent_purchases = await self.db.get_customer_orders_after_time(
            customer_id, store_id, original_timestamp
        )
        
        if not recent_purchases:
            return {"status": "no_late_purchase", "action": "proceed"}
        
        # Check if any purchase was made within reasonable time window
        latest_purchase = max(recent_purchases, key=lambda x: x.get("ordered_at", datetime.min))
        purchase_time = latest_purchase.get("ordered_at")
        
        if not purchase_time:
            return {"status": "invalid_purchase_time", "action": "proceed"}
        
        # If purchase happened very close to event, it's likely the same session
        time_diff = purchase_time - original_timestamp
        if time_diff < timedelta(minutes=30):
            return {
                "status": "likely_same_session",
                "action": "cancel_campaign",
                "reason": "Purchase likely occurred in same session as event"
            }
        
        # Check for pending campaigns that should be cancelled
        pending_campaigns = await self._get_pending_campaigns(customer_id, store_id, original_timestamp)
        
        cancelled_count = 0
        for campaign in pending_campaigns:
            campaign_created = campaign.get("created_at")
            if campaign_created and campaign_created > original_timestamp:
                # Cancel the campaign
                await self._cancel_campaign(campaign["id"])
                cancelled_count += 1
        
        return {
            "status": "late_purchase_handled",
            "action": "cancel_campaigns" if cancelled_count > 0 else "proceed",
            "cancelled_campaigns": cancelled_count,
            "purchase_time": purchase_time.isoformat(),
            "time_difference_minutes": time_diff.total_seconds() / 60
        }
    
    async def _get_pending_campaigns(self, customer_id: str, store_id: str, 
                                   since_time: datetime) -> List[Dict]:
        """Get campaigns scheduled after the original event"""
        # This would query for pending/scheduled campaigns
        # For now, return empty list - would integrate with campaign scheduler
        return []
    
    async def _cancel_campaign(self, campaign_id: str):
        """Cancel a scheduled campaign"""
        if self.email_service:
            await self.email_service.cancel_scheduled_email(campaign_id)
        # Also update campaign status in database
        await self.db.update_campaign_status(campaign_id, "cancelled", "late_purchase_detected")


class EdgeCaseOrchestrator:
    """Orchestrates all edge case handling for the decision engine"""
    
    def __init__(self, db_service, email_service=None):
        self.deduplicator = EventDeduplicator(db_service)
        self.retry_handler = RetryHandler(db_service)
        self.late_purchase_handler = LatePurchaseHandler(db_service, email_service)
        self.db = db_service
    
    async def process_event_safely(self, event_data: Dict[str, Any], store_id: str,
                                 decision_processor) -> Dict[str, Any]:
        """Safely process event with all edge case protections"""
        
        customer_id = event_data.get("customer", {}).get("id")
        if not customer_id:
            return {"success": False, "error": "Missing customer ID"}
        
        # Edge Case 1: Duplicate Event Detection
        if await self.deduplicator.is_duplicate_event(event_data, customer_id):
            return {
                "success": False,
                "error": "Duplicate event detected",
                "reason": "Event processed within cooldown period"
            }
        
        # Edge Case 2: Retry with Idempotency
        result = await self.retry_handler.process_with_retry(
            event_data, store_id, decision_processor
        )
        
        if not result.get("success"):
            return result
        
        # Edge Case 3: Late Purchase Handling
        late_purchase_result = await self.late_purchase_handler.handle_late_purchase(
            event_data, customer_id, store_id
        )
        
        if late_purchase_result["action"] == "cancel_campaign":
            return {
                "success": True,
                "message": "Campaign cancelled due to late purchase",
                "late_purchase_detected": True,
                "details": late_purchase_result
            }
        
        return {
            "success": True,
            "event_processed": result.get("event_id"),
            "edge_case_checks": {
                "duplicate_detection": "passed",
                "retry_handling": "successful",
                "late_purchase_check": late_purchase_result["status"]
            }
        }
    
    async def cleanup_resources(self):
        """Cleanup temporary resources"""
        await self.deduplicator.cleanup_old_signatures()


# Integration with State Machine Decision Engine
class EdgeCaseAwareStateMachine:
    """State machine that incorporates edge case handling"""
    
    def __init__(self, db_service, email_service=None):
        self.edge_orchestrator = EdgeCaseOrchestrator(db_service, email_service)
        self.db = db_service
    
    async def process_event_with_edge_cases(self, event_data: Dict[str, Any], 
                                          store_id: str) -> Dict[str, Any]:
        """Process event through state machine with edge case protections"""
        
        # Safe event processing with all edge case handling
        result = await self.edge_orchestrator.process_event_safely(
            event_data, store_id, self._process_decision
        )
        
        return result
    
    async def _process_decision(self, event_data: Dict[str, Any], store_id: str) -> Dict[str, Any]:
        """Core decision processing logic (called by retry handler)"""
        
        # This would integrate with your existing state machine logic
        # For demonstration, showing the integration points:
        
        customer_id = event_data.get("customer", {}).get("id")
        
        # Get current journey state
        journey_state = await self.db.get_customer_journey_state(customer_id, store_id)
        
        # Apply business logic based on state and event
        # ... your existing state machine logic here ...
        
        # Create event record
        event_record = await self.db.create_event(event_data)
        
        return {
            "success": True,
            "event_id": event_record.get("id") if event_record else "generated_id"
        }


# Factory functions for easy integration
def create_edge_case_handler(db_service, email_service=None):
    """Factory function to create edge case handler"""
    return EdgeCaseOrchestrator(db_service, email_service)

def create_edge_case_aware_state_machine(db_service, email_service=None):
    """Factory function to create edge case aware state machine"""
    return EdgeCaseAwareStateMachine(db_service, email_service)


# Configuration class for edge case parameters
class EdgeCaseConfig:
    """Configuration for edge case handling parameters"""
    
    def __init__(self):
        self.event_cooldown_minutes = 30
        self.max_retries = 3
        self.retry_base_delay_seconds = 1
        self.retry_max_delay_seconds = 300
        self.late_purchase_window_hours = 2
        self.duplicate_signature_cache_size = 10000
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_cooldown_minutes": self.event_cooldown_minutes,
            "max_retries": self.max_retries,
            "retry_base_delay_seconds": self.retry_base_delay_seconds,
            "retry_max_delay_seconds": self.retry_max_delay_seconds,
            "late_purchase_window_hours": self.late_purchase_window_hours,
            "duplicate_signature_cache_size": self.duplicate_signature_cache_size
        }