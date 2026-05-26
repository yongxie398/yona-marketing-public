"""
Optimized Database Service Methods
Contains optimized versions of slow methods using single CTE queries
"""

from typing import Dict, Any, List
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session


class OptimizedDatabaseService:
    """Optimized database methods for better performance"""
    
    @staticmethod
    def _get_store_revenue_analytics_sync_optimized(store_id: str, time_range: str = "30days") -> Dict[str, Any]:
        """
        OPTIMIZED: Uses single CTE query instead of 7 separate queries.
        
        This reduces database round trips from 7 to 1, significantly improving
        cold start performance (target: <500ms instead of 2,539ms).
        """
        from app.services.database_service import DatabaseService
        
        with Session(DatabaseService.get_engine()) as session:
            # Calculate date range
            now = datetime.now()
            today = now.replace(hour=0, minute=0, second=0, microsecond=0)
            if time_range == "today":
                start_date = today
            elif time_range == "7days":
                start_date = today - timedelta(days=7)
            else:  # 30days
                start_date = today - timedelta(days=30)
            
            period_duration = now - start_date
            prev_start_date = start_date - period_duration
            
            # OPTIMIZED: Single CTE query that gets all metrics in one database round trip
            result = session.execute(
                text("""
                    WITH current_period_revenue AS (
                        SELECT 
                            COALESCE(SUM(ra.attributed_amount), 0) as total_attribution,
                            COUNT(DISTINCT ra.order_id) as attributed_orders
                        FROM revenue_attributions ra
                        JOIN messages m ON ra.message_id = m.id
                        WHERE m.store_id = :store_id
                        AND ra.attributed_at >= :start_date
                    ),
                    current_period_messages AS (
                        SELECT COUNT(*) as total_messages
                        FROM messages
                        WHERE store_id = :store_id
                        AND sent_at >= :start_date
                    ),
                    top_campaigns AS (
                        SELECT 
                            ad.campaign_type as campaign_id,
                            SUM(ra.attributed_amount) as revenue,
                            COUNT(ra.order_id) as attributed_orders
                        FROM revenue_attributions ra
                        JOIN messages m ON ra.message_id = m.id
                        JOIN ai_decisions ad ON m.decision_id = ad.id
                        WHERE m.store_id = :store_id
                        AND ra.attributed_at >= :start_date
                        GROUP BY ad.campaign_type
                        ORDER BY SUM(ra.attributed_amount) DESC
                        LIMIT 5
                    ),
                    current_period_orders AS (
                        SELECT 
                            COUNT(o.id) as total_orders,
                            COALESCE(SUM(o.total_amount), 0) as total_revenue
                        FROM orders o
                        JOIN customers c ON o.customer_id = c.id
                        WHERE c.store_id = :store_id
                        AND o.created_at >= :start_date
                    ),
                    previous_period_revenue AS (
                        SELECT COALESCE(SUM(ra.attributed_amount), 0) as prev_revenue
                        FROM revenue_attributions ra
                        JOIN messages m ON ra.message_id = m.id
                        WHERE m.store_id = :store_id
                        AND ra.attributed_at >= :prev_start_date
                        AND ra.attributed_at < :start_date
                    ),
                    previous_period_messages AS (
                        SELECT COUNT(*) as prev_messages
                        FROM messages
                        WHERE store_id = :store_id
                        AND sent_at >= :prev_start_date
                        AND sent_at < :start_date
                    ),
                    previous_period_orders AS (
                        SELECT COUNT(DISTINCT ra.order_id) as prev_orders
                        FROM revenue_attributions ra
                        JOIN messages m ON ra.message_id = m.id
                        WHERE m.store_id = :store_id
                        AND ra.attributed_at >= :prev_start_date
                        AND ra.attributed_at < :start_date
                    )
                    SELECT 
                        cpr.total_attribution,
                        cpr.attributed_orders,
                        cpm.total_messages,
                        cpo.total_orders,
                        cpo.total_revenue,
                        ppr.prev_revenue,
                        ppm.prev_messages,
                        ppo.prev_orders,
                        tc.campaign_id,
                        tc.revenue as campaign_revenue,
                        tc.attributed_orders as campaign_orders
                    FROM current_period_revenue cpr
                    CROSS JOIN current_period_messages cpm
                    CROSS JOIN current_period_orders cpo
                    CROSS JOIN previous_period_revenue ppr
                    CROSS JOIN previous_period_messages ppm
                    CROSS JOIN previous_period_orders ppo
                    LEFT JOIN top_campaigns tc ON true
                """),
                {
                    "store_id": str(store_id),
                    "start_date": start_date,
                    "prev_start_date": prev_start_date
                }
            )
            
            rows = result.fetchall()
            
            # Extract data from first row (metrics)
            if rows:
                first_row = rows[0]
                total_attribution = float(first_row[0] or 0.0)
                attributed_orders = int(first_row[1] or 0)
                total_messages = int(first_row[2] or 0)
                total_orders = int(first_row[3] or 0)
                total_revenue = float(first_row[4] or 0.0)
                prev_revenue = float(first_row[5] or 0.0)
                prev_messages = int(first_row[6] or 0)
                prev_orders = int(first_row[7] or 0)
            else:
                total_attribution = attributed_orders = total_messages = 0
                total_orders = total_revenue = prev_revenue = 0
                prev_messages = prev_orders = 0
            
            # Extract top campaigns from all rows
            top_performing_campaigns = []
            for row in rows:
                if row[8]:  # campaign_id is not null
                    top_performing_campaigns.append({
                        "campaign_id": row[8],
                        "revenue": float(row[9] or 0.0),
                        "attributed_orders": int(row[10] or 0)
                    })
            
            # Calculate derived metrics
            baseline_revenue = total_revenue - total_attribution
            revenue_lift = total_attribution
            attribution_rate = (total_attribution / total_revenue * 100) if total_revenue > 0 else 0
            estimated_cost = total_messages * 0.01
            roi = (total_attribution / estimated_cost) if estimated_cost > 0 else 0
            
            # Previous period metrics
            prev_conversion_rate = (prev_orders / prev_messages * 100) if prev_messages > 0 else 0
            prev_revenue_per_recipient = prev_revenue / prev_messages if prev_messages > 0 else 0
            prev_estimated_cost = prev_messages * 0.01
            prev_roi = (prev_revenue / prev_estimated_cost) if prev_estimated_cost > 0 else 0
            
            # Current period metrics
            conversion_rate = (attributed_orders / total_messages * 100) if total_messages > 0 else 0
            revenue_per_recipient = total_attribution / total_messages if total_messages > 0 else 0
            
            # Calculate change percentages
            revenue_change = round(((total_attribution - prev_revenue) / prev_revenue * 100), 1) if prev_revenue > 0 else None
            roi_change = round(((roi - prev_roi) / prev_roi * 100), 1) if prev_roi > 0 else None
            conversion_rate_change = round(((conversion_rate - prev_conversion_rate) / prev_conversion_rate * 100), 1) if prev_conversion_rate > 0 else None
            revenue_per_recipient_change = round(((revenue_per_recipient - prev_revenue_per_recipient) / prev_revenue_per_recipient * 100), 1) if prev_revenue_per_recipient > 0 else None
            
            return {
                "store_id": store_id,
                "period": time_range,
                "total_revenue": total_revenue,
                "attributed_revenue": total_attribution,
                "revenue_change": revenue_change,
                "baseline_revenue": baseline_revenue,
                "revenue_lift": revenue_lift,
                "attribution_rate": round(attribution_rate, 2),
                "total_messages_sent": total_messages,
                "attributed_orders": attributed_orders,
                "roi": round(roi, 1),
                "roi_change": roi_change,
                "conversion_rate": round(conversion_rate, 1),
                "conversion_rate_change": conversion_rate_change,
                "revenue_per_recipient": round(revenue_per_recipient, 2),
                "revenue_per_recipient_change": revenue_per_recipient_change,
                "top_performing_campaigns": top_performing_campaigns,
                "generated_at": datetime.now(timezone.utc).isoformat()
            }
