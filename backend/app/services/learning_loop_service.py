"""Learning Loop Service for AI Optimization

Implements continuous learning from message performance.
Per PRD: "Learns from results" and "Improves revenue continuously"

Logic:
- Track message performance (open rates, click rates, conversion rates)
- Analyze which content variants perform best
- Auto-adjust send timing based on customer behavior
- Improve targeting based on successful conversions
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import text, func
from app.db import engine
import logging

logger = logging.getLogger(__name__)


class LearningLoopService:
    """
    Learning Loop Service
    
    Analyzes message performance and provides recommendations
    for improving AI decision-making.
    """
    
    @staticmethod
    async def analyze_campaign_performance(
        store_id: UUID,
        campaign_type: str,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Analyze performance of a specific campaign type.
        
        Returns metrics like open rate, click rate, conversion rate.
        """
        with Session(engine) as session:
            try:
                start_date = datetime.utcnow() - timedelta(days=days)
                
                # Get message stats
                result = session.execute(
                    text("""
                        SELECT 
                            COUNT(*) as total_sent,
                            COUNT(CASE WHEN m.opened_at IS NOT NULL THEN 1 END) as opened,
                            COUNT(CASE WHEN m.clicked_at IS NOT NULL THEN 1 END) as clicked,
                            COUNT(CASE WHEN ra.id IS NOT NULL THEN 1 END) as converted,
                            COALESCE(AVG(ra.attributed_amount), 0) as avg_revenue
                        FROM messages m
                        LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                        WHERE m.store_id = :store_id
                        AND m.campaign_type = :campaign_type
                        AND m.sent_at >= :start_date
                    """),
                    {
                        "store_id": str(store_id),
                        "campaign_type": campaign_type,
                        "start_date": start_date
                    }
                )
                
                row = result.fetchone()
                total, opened, clicked, converted, avg_revenue = row
                
                # Calculate rates
                open_rate = (opened / total * 100) if total > 0 else 0
                click_rate = (clicked / total * 100) if total > 0 else 0
                conversion_rate = (converted / total * 100) if total > 0 else 0
                
                return {
                    "campaign_type": campaign_type,
                    "period_days": days,
                    "total_messages": total,
                    "opened": opened,
                    "clicked": clicked,
                    "converted": converted,
                    "open_rate": round(open_rate, 2),
                    "click_rate": round(click_rate, 2),
                    "conversion_rate": round(conversion_rate, 2),
                    "avg_revenue_per_message": round(float(avg_revenue), 2) if avg_revenue else 0
                }
                
            except Exception as e:
                logger.error(f"Error analyzing campaign performance: {str(e)}")
                return {"error": str(e)}
    
    @staticmethod
    async def get_best_performing_content(
        store_id: UUID,
        campaign_type: str,
        days: int = 30
    ) -> List[Dict[str, Any]]:
        """
        Find best performing content variants.
        
        Returns content templates ranked by conversion rate.
        """
        with Session(engine) as session:
            try:
                start_date = datetime.utcnow() - timedelta(days=days)
                
                result = session.execute(
                    text("""
                        SELECT 
                            m.content_template_id,
                            ct.name as template_name,
                            COUNT(*) as total_sent,
                            COUNT(CASE WHEN ra.id IS NOT NULL THEN 1 END) as conversions,
                            COALESCE(SUM(ra.attributed_amount), 0) as total_revenue
                        FROM messages m
                        LEFT JOIN content_templates ct ON m.content_template_id = ct.id
                        LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                        WHERE m.store_id = :store_id
                        AND m.campaign_type = :campaign_type
                        AND m.sent_at >= :start_date
                        GROUP BY m.content_template_id, ct.name
                        HAVING COUNT(*) >= 10
                        ORDER BY (COUNT(CASE WHEN ra.id IS NOT NULL THEN 1 END)::float / COUNT(*)) DESC
                        LIMIT 5
                    """),
                    {
                        "store_id": str(store_id),
                        "campaign_type": campaign_type,
                        "start_date": start_date
                    }
                )
                
                templates = []
                for row in result.fetchall():
                    template_id, name, total, conversions, revenue = row
                    conversion_rate = (conversions / total * 100) if total > 0 else 0
                    
                    templates.append({
                        "template_id": str(template_id) if template_id else None,
                        "template_name": name or "Unknown",
                        "total_sent": total,
                        "conversions": conversions,
                        "conversion_rate": round(conversion_rate, 2),
                        "total_revenue": round(float(revenue), 2)
                    })
                
                return templates
                
            except Exception as e:
                logger.error(f"Error getting best content: {str(e)}")
                return []
    
    @staticmethod
    async def get_optimal_send_times(
        store_id: UUID,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Analyze which times of day have best conversion rates.
        
        Returns recommended send hours based on historical performance.
        """
        with Session(engine) as session:
            try:
                start_date = datetime.utcnow() - timedelta(days=days)
                
                result = session.execute(
                    text("""
                        SELECT 
                            EXTRACT(HOUR FROM m.sent_at) as send_hour,
                            COUNT(*) as total_sent,
                            COUNT(CASE WHEN ra.id IS NOT NULL THEN 1 END) as conversions,
                            COALESCE(SUM(ra.attributed_amount), 0) as total_revenue
                        FROM messages m
                        LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
                        WHERE m.store_id = :store_id
                        AND m.sent_at >= :start_date
                        GROUP BY EXTRACT(HOUR FROM m.sent_at)
                        HAVING COUNT(*) >= 5
                        ORDER BY (COUNT(CASE WHEN ra.id IS NOT NULL THEN 1 END)::float / COUNT(*)) DESC
                    """),
                    {
                        "store_id": str(store_id),
                        "start_date": start_date
                    }
                )
                
                hours = []
                for row in result.fetchall():
                    hour, total, conversions, revenue = row
                    conversion_rate = (conversions / total * 100) if total > 0 else 0
                    
                    hours.append({
                        "hour": int(hour),
                        "time_range": f"{int(hour):02d}:00 - {int(hour):02d}:59",
                        "total_sent": total,
                        "conversions": conversions,
                        "conversion_rate": round(conversion_rate, 2),
                        "total_revenue": round(float(revenue), 2)
                    })
                
                # Get top 3 performing hours
                top_hours = hours[:3] if len(hours) >= 3 else hours
                
                return {
                    "period_days": days,
                    "all_hours": hours,
                    "recommended_hours": [h["hour"] for h in top_hours],
                    "best_performing_hour": hours[0] if hours else None
                }
                
            except Exception as e:
                logger.error(f"Error analyzing send times: {str(e)}")
                return {"error": str(e)}
    
    @staticmethod
    async def generate_recommendations(store_id: UUID) -> List[Dict[str, Any]]:
        """
        Generate actionable recommendations based on learning loop analysis.
        
        Returns list of recommendations for improving performance.
        """
        recommendations = []
        
        try:
            # Analyze each campaign type
            campaign_types = ["cart_abandonment", "browse_abandonment", "post_purchase"]
            
            for campaign_type in campaign_types:
                performance = await LearningLoopService.analyze_campaign_performance(
                    store_id, campaign_type, days=30
                )
                
                if "error" in performance:
                    continue
                
                # Generate recommendations based on performance
                if performance["conversion_rate"] < 1.0:
                    recommendations.append({
                        "type": "campaign_optimization",
                        "campaign_type": campaign_type,
                        "priority": "high",
                        "message": f"{campaign_type} has low conversion rate ({performance['conversion_rate']}%). Consider testing new content variants.",
                        "action": "test_new_templates"
                    })
                
                if performance["open_rate"] < 20.0:
                    recommendations.append({
                        "type": "subject_line_optimization",
                        "campaign_type": campaign_type,
                        "priority": "medium",
                        "message": f"Open rate for {campaign_type} is {performance['open_rate']}%. Try testing new subject lines.",
                        "action": "test_subject_lines"
                    })
            
            # Check send times
            send_times = await LearningLoopService.get_optimal_send_times(store_id)
            if "recommended_hours" in send_times and send_times["recommended_hours"]:
                best_hour = send_times["best_performing_hour"]
                if best_hour:
                    recommendations.append({
                        "type": "timing_optimization",
                        "priority": "medium",
                        "message": f"Best send time is {best_hour['time_range']} with {best_hour['conversion_rate']}% conversion rate.",
                        "action": "adjust_send_times",
                        "recommended_hours": send_times["recommended_hours"]
                    })
            
            # Get best performing content
            for campaign_type in campaign_types:
                best_content = await LearningLoopService.get_best_performing_content(
                    store_id, campaign_type, days=30
                )
                
                if best_content and len(best_content) > 0:
                    top_template = best_content[0]
                    recommendations.append({
                        "type": "content_recommendation",
                        "campaign_type": campaign_type,
                        "priority": "low",
                        "message": f"Template '{top_template['template_name']}' performs best with {top_template['conversion_rate']}% conversion rate.",
                        "action": "use_template",
                        "template_id": top_template["template_id"]
                    })
            
            return recommendations
            
        except Exception as e:
            logger.error(f"Error generating recommendations: {str(e)}")
            return []
    
    @staticmethod
    async def record_message_outcome(
        message_id: UUID,
        outcome_type: str,  # 'opened', 'clicked', 'converted', 'bounced'
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Record the outcome of a sent message for learning.
        
        This feeds data back into the learning loop.
        """
        with Session(engine) as session:
            try:
                if outcome_type == "opened":
                    session.execute(
                        text("UPDATE messages SET opened_at = NOW() WHERE id = :message_id"),
                        {"message_id": str(message_id)}
                    )
                elif outcome_type == "clicked":
                    session.execute(
                        text("UPDATE messages SET clicked_at = NOW() WHERE id = :message_id"),
                        {"message_id": str(message_id)}
                    )
                
                session.commit()
                return True
                
            except Exception as e:
                logger.error(f"Error recording message outcome: {str(e)}")
                session.rollback()
                return False