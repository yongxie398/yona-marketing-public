"""Control Group Service for A/B Testing and Attribution

Implements holdout groups to measure true incremental revenue lift.
Per PRD Section 10: "Control group (future)" - NOW IMPLEMENTED

Logic:
- 10% of customers randomly assigned to control group
- Control group receives NO AI messages
- Compare control vs treatment to calculate true lift
- Statistical significance tracking
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from sqlalchemy import text, func
from app.db import engine
import hashlib
import logging

logger = logging.getLogger(__name__)


class ControlGroupService:
    """
    Control Group Management Service
    
    Assigns customers to control/treatment groups and tracks performance.
    """
    
    # 10% holdout rate per PRD best practices
    CONTROL_GROUP_PERCENTAGE = 10
    
    @staticmethod
    def is_control_group(customer_id: str, store_id: str, traffic_allocation: int = None) -> bool:
        """
        Deterministically assign customer to control or treatment group.
        
        Uses hash-based assignment for consistency:
        - Same customer always gets same assignment
        - No database storage needed for assignment
        - Even distribution across stores
        
        Args:
            customer_id: The customer's unique ID
            store_id: The store's unique ID
            traffic_allocation: Percentage of traffic to TREATMENT group (0-100).
                                If None, uses default CONTROL_GROUP_PERCENTAGE for control.
                                Control group size = 100 - traffic_allocation.
            
        Returns:
            True if customer should be in control group (no AI messages)
        """
        hash_input = f"{store_id}:{customer_id}"
        hash_value = int(hashlib.md5(hash_input.encode()).hexdigest(), 16)
        
        if traffic_allocation is not None:
            control_percentage = 100 - traffic_allocation
        else:
            control_percentage = ControlGroupService.CONTROL_GROUP_PERCENTAGE
        
        return (hash_value % 100) < control_percentage
    
    @staticmethod
    async def get_customer_assignment(customer_id: UUID, store_id: UUID, traffic_allocation: int = None) -> Dict[str, Any]:
        """
        Get full assignment details for a customer.
        
        Returns:
            Dictionary with assignment info and metadata
        """
        is_control = ControlGroupService.is_control_group(str(customer_id), str(store_id), traffic_allocation=traffic_allocation)
        
        if traffic_allocation is not None:
            control_pct = 100 - traffic_allocation
        else:
            control_pct = ControlGroupService.CONTROL_GROUP_PERCENTAGE
        
        return {
            "customer_id": str(customer_id),
            "store_id": str(store_id),
            "is_control_group": is_control,
            "group": "control" if is_control else "treatment",
            "assigned_at": datetime.now(timezone.utc).isoformat(),
            "percentage": control_pct
        }
    
    @staticmethod
    async def should_send_message(customer_id: UUID, store_id: UUID, traffic_allocation: int = None) -> bool:
        """
        Check if AI should send message to this customer.
        
        Returns False if customer is in control group.
        
        Args:
            customer_id: The customer to check
            store_id: The store context
            traffic_allocation: Percentage of traffic to treatment group (0-100)
            
        Returns:
            True if message should be sent (treatment group)
        """
        is_control = ControlGroupService.is_control_group(str(customer_id), str(store_id), traffic_allocation=traffic_allocation)
        
        if is_control:
            logger.info(f"Customer {customer_id} in control group - skipping message")
            return False
        
        return True
    
    @staticmethod
    async def get_control_group_stats(store_id: UUID, days: int = 30) -> Dict[str, Any]:
        """
        Get statistics comparing control vs treatment groups.
        
        This calculates the true incremental lift from AI messages.
        Uses the traffic_allocation from the running experiment if available,
        otherwise falls back to the default CONTROL_GROUP_PERCENTAGE.
        
        Args:
            store_id: The store to analyze
            days: Number of days to look back
            
        Returns:
            Statistics including lift percentage and significance
        """
        with Session(engine) as session:
            try:
                from datetime import timezone
                end_date = datetime.now(timezone.utc)
                start_date = end_date - timedelta(days=days)
                
                traffic_allocation = None
                experiment_result = session.execute(
                    text("""
                        SELECT traffic_allocation FROM experiments
                        WHERE store_id = :store_id AND status = 'running'
                        LIMIT 1
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()
                if experiment_result:
                    traffic_allocation = experiment_result[0]
                
                logger.info(f"A/B Testing date range: {start_date} to {end_date}")
                logger.info(f"Querying store_id: {store_id}")
                
                orders_result = session.execute(
                    text("""
                        SELECT 
                            o.id,
                            o.customer_id,
                            o.total_amount,
                            o.ordered_at,
                            be.id as billing_event_id,
                            be.message_id
                        FROM orders o
                        LEFT JOIN billing_events be ON o.id = be.order_id
                        WHERE o.store_id = :store_id
                        AND o.ordered_at >= :start_date
                        AND o.ordered_at <= :end_date
                    """),
                    {
                        "store_id": str(store_id),
                        "start_date": start_date,
                        "end_date": end_date
                    }
                )
                
                orders = orders_result.fetchall()
                
                logger.info(f"Found {len(orders)} orders in date range")
                
                control_orders = []
                treatment_orders = []
                control_customers = set()
                treatment_customers = set()
                
                for order in orders:
                    order_id, customer_id, total_amount, ordered_at, billing_event_id, message_id = order
                    
                    is_control = ControlGroupService.is_control_group(
                        str(customer_id), str(store_id),
                        traffic_allocation=traffic_allocation
                    )
                    
                    order_data = {
                        "order_id": str(order_id),
                        "customer_id": str(customer_id),
                        "amount": float(total_amount),
                        "date": ordered_at.isoformat(),
                        "attributed": billing_event_id is not None
                    }
                    
                    if is_control:
                        control_orders.append(order_data)
                        control_customers.add(str(customer_id))
                    else:
                        treatment_orders.append(order_data)
                        treatment_customers.add(str(customer_id))
                
                control_revenue = sum(o["amount"] for o in control_orders)
                treatment_revenue = sum(o["amount"] for o in treatment_orders)
                
                control_count = len(control_orders)
                treatment_count = len(treatment_orders)
                control_user_count = len(control_customers)
                treatment_user_count = len(treatment_customers)
                
                ctrl_rpu = (control_revenue / control_user_count) if control_user_count > 0 else 0
                treat_rpu = (treatment_revenue / treatment_user_count) if treatment_user_count > 0 else 0
                lift_percentage = ((treat_rpu - ctrl_rpu) / ctrl_rpu * 100) if ctrl_rpu > 0 else 0
                
                attributed_revenue = sum(
                    o["amount"] for o in treatment_orders if o["attributed"]
                )
                
                if traffic_allocation is not None:
                    control_pct = 100 - traffic_allocation
                else:
                    control_pct = ControlGroupService.CONTROL_GROUP_PERCENTAGE
                
                treatment_pct = 100 - control_pct
                incremental_revenue = round(treatment_revenue - (control_revenue * (treatment_pct / control_pct)), 2) if control_pct > 0 else round(treatment_revenue - control_revenue, 2)

                logger.info(f"A/B Testing results: Control={control_count} orders (${control_revenue}), "
                           f"Treatment={treatment_count} orders (${treatment_revenue}), "
                           f"Attributed=${attributed_revenue}")
                
                return {
                    "period_days": days,
                    "control_group": {
                        "orders": control_count,
                        "users": control_user_count,
                        "revenue": round(control_revenue, 2),
                        "revenue_per_user": round(ctrl_rpu, 2),
                        "percentage": control_pct
                    },
                    "treatment_group": {
                        "orders": treatment_count,
                        "users": treatment_user_count,
                        "revenue": round(treatment_revenue, 2),
                        "revenue_per_user": round(treat_rpu, 2),
                        "attributed_revenue": round(attributed_revenue, 2),
                        "percentage": 100 - control_pct
                    },
                    "lift": {
                        "absolute": round(treatment_revenue - control_revenue, 2),
                        "percentage": round(lift_percentage, 2),
                        "incremental_revenue": incremental_revenue,
                        "metric": "revenue_per_user",
                        "interpretation": f"AI generated {lift_percentage:.1f}% more revenue per user than control group"
                    },
                    "statistical_significance": {
                        "note": "For true statistical significance, use larger sample sizes (min 100 orders per group)",
                        "control_sample_size": control_count,
                        "treatment_sample_size": treatment_count
                    }
                }
                
            except Exception as e:
                logger.error(f"Error calculating control group stats: {str(e)}")
                return {
                    "error": str(e),
                    "period_days": days
                }
    
    @staticmethod
    async def record_control_group_decision(
        customer_id: UUID,
        store_id: UUID,
        decision_type: str,
        campaign_type: str,
        reason: str
    ) -> None:
        """
        Record that a decision was made due to control group assignment.
        
        This helps track what messages were suppressed for control group.
        """
        with Session(engine) as session:
            try:
                session.execute(
                    text("""
                        INSERT INTO ai_decisions 
                        (id, store_id, customer_id, decision_type, campaign_type, 
                         decision_reason, created_at)
                        VALUES 
                        (gen_random_uuid(), :store_id, :customer_id, :decision_type, 
                         :campaign_type, :reason, NOW())
                    """),
                    {
                        "store_id": str(store_id),
                        "customer_id": str(customer_id),
                        "decision_type": "skip_control_group",
                        "campaign_type": campaign_type,
                        "reason": f"Control group: {reason}",
                    }
                )
                session.commit()
                
            except Exception as e:
                logger.error(f"Error recording control group decision: {str(e)}")
                session.rollback()


# Import json for context serialization
import json