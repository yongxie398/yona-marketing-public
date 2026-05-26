"""Service for calculating upgrade savings using existing billing data"""
from decimal import Decimal
from uuid import UUID
from sqlalchemy.orm import Session
from datetime import datetime

from app.db import engine
from app.models.billing import StoreBillingSummary, Subscription
from app.core.billing_constants import (
    STARTER_REVENUE_SHARE,
    STARTER_FREE_TIER_AMOUNT,
    GROWTH_PRICE_MONTHLY,
    GROWTH_REVENUE_SHARE,
    UPGRADE_NUDGE_THRESHOLD
)


class UpgradeCalculatorService:
    """Calculate savings from upgrading to Growth"""
    
    @staticmethod
    async def calculate_savings(store_id: UUID) -> dict:
        """Calculate how much user would save by upgrading
        
        Uses existing store_billing_summaries table data
        
        Args:
            store_id: The store UUID
            
        Returns:
            dict with savings info
        """
        with Session(engine) as session:
            # GAP-021: Use subscription period instead of calendar month
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status == 'active'
            ).first()
            
            if subscription:
                period_start = subscription.current_period_start
            else:
                # Fallback to calendar month if no subscription
                period_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            
            summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == store_id,
                StoreBillingSummary.billing_period_start == period_start
            ).first()
            
            if not summary:
                return {
                    "show_banner": False,
                    "message": "No billing data available"
                }
            
            recovered_revenue = Decimal(str(summary.total_recovered_revenue or 0))
            
            # Don't show if below threshold
            if recovered_revenue < UPGRADE_NUDGE_THRESHOLD:
                return {"show_banner": False}
            
            # Calculate Starter cost
            free_tier = Decimal(str(STARTER_FREE_TIER_AMOUNT))
            if recovered_revenue <= free_tier:
                starter_cost = Decimal('0')
            else:
                billable = recovered_revenue - free_tier
                starter_cost = billable * (Decimal(str(STARTER_REVENUE_SHARE)) / 100)
            
            # Calculate Growth cost
            growth_cost = Decimal(str(GROWTH_PRICE_MONTHLY)) + (
                recovered_revenue * (Decimal(str(GROWTH_REVENUE_SHARE)) / 100)
            )
            
            # Calculate savings
            savings = starter_cost - growth_cost
            
            return {
                "recovered_revenue": float(recovered_revenue),
                "starter_cost": float(starter_cost),
                "growth_cost": float(growth_cost),
                "monthly_savings": float(savings) if savings > 0 else 0,
                "would_save": savings > 0,
                "break_even": 3400.00,
                "show_banner": savings > 0 and recovered_revenue >= UPGRADE_NUDGE_THRESHOLD,
                "message": f"You would have saved ${savings:.2f} this month by switching to Growth!"
            }
    
    @staticmethod
    async def get_upgrade_recommendation(store_id: UUID) -> dict:
        """Get personalized upgrade recommendation
        
        Args:
            store_id: The store UUID
            
        Returns:
            dict with recommendation
        """
        savings_data = await UpgradeCalculatorService.calculate_savings(store_id)
        
        if not savings_data.get("show_banner"):
            return {
                "should_upgrade": False,
                "reason": "Not yet at break-even point"
            }
        
        return {
            "should_upgrade": True,
            "monthly_savings": savings_data["monthly_savings"],
            "recovered_revenue": savings_data["recovered_revenue"],
            "message": savings_data["message"],
            "break_even": savings_data["break_even"],
            "cta": "Upgrade to Growth - $29/month"
        }
