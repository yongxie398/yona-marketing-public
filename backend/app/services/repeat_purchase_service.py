"""Repeat Purchase Campaign Service (LTV Campaigns)

Implements 14-60 day repeat purchase campaigns.
Per PRD Section 7.3: "Repeat Purchase Campaign (14-60 days)"

Logic:
- Trigger: 14 days after purchase
- Condition: No purchase in last 14 days
- Goal: Increase customer LTV through repeat purchase incentives
- Content: Product recommendations, loyalty rewards, replenishment reminders
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import engine
import logging

logger = logging.getLogger(__name__)


class RepeatPurchaseService:
    """
    Repeat Purchase Campaign Service
    
    Manages LTV-focused campaigns to drive repeat purchases.
    """
    
    # Campaign timing configuration
    TRIGGER_DAYS_AFTER_PURCHASE = 14
    MIN_DAYS_SINCE_LAST_PURCHASE = 14
    MAX_DAYS_AFTER_PURCHASE = 60
    
    @staticmethod
    async def find_eligible_customers(store_id: UUID) -> List[Dict[str, Any]]:
        """
        Find customers eligible for repeat purchase campaign.
        
        Eligibility:
        - Made a purchase 14-60 days ago
        - No purchase in last 14 days
        - Not already sent repeat purchase message in this period
        """
        with Session(engine) as session:
            try:
                min_purchase_date = datetime.utcnow() - timedelta(
                    days=RepeatPurchaseService.MAX_DAYS_AFTER_PURCHASE
                )
                max_purchase_date = datetime.utcnow() - timedelta(
                    days=RepeatPurchaseService.TRIGGER_DAYS_AFTER_PURCHASE
                )
                recent_cutoff = datetime.utcnow() - timedelta(
                    days=RepeatPurchaseService.MIN_DAYS_SINCE_LAST_PURCHASE
                )
                
                result = session.execute(
                    text("""
                        SELECT DISTINCT
                            c.id as customer_id,
                            c.email,
                            c.first_name,
                            c.last_name,
                            o.id as last_order_id,
                            o.total_amount as last_order_amount,
                            o.ordered_at as last_order_date,
                            (
                                SELECT json_agg(json_build_object(
                                    'id', p.id,
                                    'title', p.title,
                                    'price', p.price
                                ))
                                FROM order_items oi
                                JOIN products p ON oi.product_id = p.id
                                WHERE oi.order_id = o.id
                                LIMIT 3
                            ) as purchased_products
                        FROM customers c
                        JOIN orders o ON c.id = o.customer_id
                        WHERE c.store_id = :store_id
                        AND o.ordered_at >= :min_purchase_date
                        AND o.ordered_at <= :max_purchase_date
                        -- No recent purchases
                        AND NOT EXISTS (
                            SELECT 1 FROM orders o2
                            WHERE o2.customer_id = c.id
                            AND o2.ordered_at > :recent_cutoff
                            AND o2.id != o.id
                        )
                        -- Not already sent repeat purchase message
                        AND NOT EXISTS (
                            SELECT 1 FROM messages m
                            WHERE m.customer_id = c.id
                            AND m.campaign_type = 'repeat_purchase'
                            AND m.created_at > o.ordered_at
                        )
                        ORDER BY o.ordered_at ASC
                        LIMIT 100
                    """),
                    {
                        "store_id": str(store_id),
                        "min_purchase_date": min_purchase_date,
                        "max_purchase_date": max_purchase_date,
                        "recent_cutoff": recent_cutoff
                    }
                )
                
                eligible = []
                for row in result.fetchall():
                    (
                        customer_id, email, first_name, last_name,
                        order_id, order_amount, order_date, products
                    ) = row
                    
                    days_since_purchase = (datetime.utcnow() - order_date).days
                    
                    eligible.append({
                        "customer_id": str(customer_id),
                        "email": email,
                        "first_name": first_name,
                        "last_name": last_name,
                        "last_order": {
                            "order_id": str(order_id),
                            "amount": float(order_amount),
                            "date": order_date.isoformat(),
                            "days_since": days_since_purchase,
                            "products": products or []
                        }
                    })
                
                return eligible
                
            except Exception as e:
                logger.error(f"Error finding eligible customers: {str(e)}")
                return []
    
    @staticmethod
    async def generate_repeat_purchase_content(
        customer: Dict[str, Any],
        store_settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Generate personalized repeat purchase message content.
        
        Includes:
        - Product recommendations based on previous purchase
        - Replenishment reminders (if applicable)
        - Loyalty incentives
        """
        first_name = customer.get("first_name", "there")
        last_order = customer.get("last_order", {})
        products = last_order.get("products", [])
        days_since = last_order.get("days_since", 14)
        
        # Determine message type based on purchase history
        if products and len(products) > 0:
            product_names = [p.get("title", "your items") for p in products[:2]]
            product_list = " and ".join(product_names)
            
            subject = f"Ready to restock {first_name}?"
            
            body = f"""Hi {first_name},

It's been {days_since} days since you purchased {product_list}.

We hope you're loving your purchase! Based on what you bought, we thought you might be running low or ready to try something new.

🛍️ **Recommended for you:**
- Similar products you might love
- Customer favorites in the same category
- Exclusive offer: 10% off your next order

[Shop Now →]

Miss you!
The team
"""
        else:
            subject = f"We miss you, {first_name}!"
            
            body = f"""Hi {first_name},

It's been {days_since} days since your last order with us.

We noticed you haven't been back lately and wanted to check in. Is there anything we can help you find?

As a thank you for being a valued customer, here's 10% off your next purchase:

**Code: COMEBACK10**

[Shop Now →]

We'd love to see you again!
"""
        
        return {
            "subject": subject,
            "body": body,
            "campaign_type": "repeat_purchase",
            "personalization": {
                "first_name": first_name,
                "days_since_purchase": days_since,
                "last_order_amount": last_order.get("amount"),
                "recommended_products": products
            }
        }
    
    @staticmethod
    async def process_repeat_purchase_campaign(store_id: UUID) -> Dict[str, Any]:
        """
        Process repeat purchase campaign for a store.
        
        Finds eligible customers and generates messages.
        """
        try:
            # Find eligible customers
            eligible = await RepeatPurchaseService.find_eligible_customers(store_id)
            
            if not eligible:
                return {
                    "status": "no_eligible_customers",
                    "message": "No customers eligible for repeat purchase campaign",
                    "store_id": str(store_id)
                }
            
            # Generate messages for each customer
            messages_created = []
            
            for customer in eligible:
                content = await RepeatPurchaseService.generate_repeat_purchase_content(
                    customer,
                    {}  # Store settings would come from DB
                )
                
                messages_created.append({
                    "customer_id": customer["customer_id"],
                    "email": customer["email"],
                    "content": content
                })
            
            return {
                "status": "success",
                "store_id": str(store_id),
                "eligible_customers": len(eligible),
                "messages_created": len(messages_created),
                "sample_messages": messages_created[:3]  # Return first 3 for preview
            }
            
        except Exception as e:
            logger.error(f"Error processing repeat purchase campaign: {str(e)}")
            return {
                "status": "error",
                "error": str(e),
                "store_id": str(store_id)
            }
    
    @staticmethod
    async def get_repeat_purchase_stats(store_id: UUID, days: int = 30) -> Dict[str, Any]:
        """
        Get statistics for repeat purchase campaigns.
        """
        with Session(engine) as session:
            try:
                start_date = datetime.utcnow() - timedelta(days=days)
                
                # Get message stats
                result = session.execute(
                    text("""
                        SELECT 
                            COUNT(*) as total_sent,
                            COUNT(CASE WHEN opened_at IS NOT NULL THEN 1 END) as opened,
                            COUNT(CASE WHEN clicked_at IS NOT NULL THEN 1 END) as clicked,
                            COUNT(CASE WHEN be.id IS NOT NULL THEN 1 END) as converted,
                            COALESCE(SUM(be.revenue_amount), 0) as total_revenue
                        FROM messages m
                        LEFT JOIN billing_events be ON m.id = be.message_id
                        WHERE m.store_id = :store_id
                        AND m.campaign_type = 'repeat_purchase'
                        AND m.created_at >= :start_date
                    """),
                    {
                        "store_id": str(store_id),
                        "start_date": start_date
                    }
                )
                
                row = result.fetchone()
                total, opened, clicked, converted, revenue = row
                
                # Calculate rates
                open_rate = (opened / total * 100) if total > 0 else 0
                click_rate = (clicked / total * 100) if total > 0 else 0
                conversion_rate = (converted / total * 100) if total > 0 else 0
                
                return {
                    "campaign_type": "repeat_purchase",
                    "period_days": days,
                    "total_messages": total,
                    "opened": opened,
                    "clicked": clicked,
                    "converted": converted,
                    "open_rate": round(open_rate, 2),
                    "click_rate": round(click_rate, 2),
                    "conversion_rate": round(conversion_rate, 2),
                    "total_revenue": round(float(revenue), 2),
                    "avg_revenue_per_message": round(float(revenue) / total, 2) if total > 0 else 0
                }
                
            except Exception as e:
                logger.error(f"Error getting repeat purchase stats: {str(e)}")
                return {"error": str(e)}