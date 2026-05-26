"""
Experiment Time Series Service

Provides daily time-series data for experiment charts showing:
- Revenue Over Time
- Conversions Over Time

This service queries the orders table and aggregates data by date,
categorizing each order into control or treatment groups.
"""

from typing import Optional, List, Dict
from uuid import UUID
from datetime import datetime, timedelta
from collections import defaultdict
from sqlalchemy import text
from sqlalchemy.orm import Session
import logging

from app.db import engine
from app.models.experiment import ExperimentDailyStats, ExperimentTimeSeriesResponse
from app.services.control_group_service import ControlGroupService

logger = logging.getLogger(__name__)


class ExperimentTimeSeriesService:
    """Service for generating experiment time series data"""
    
    @staticmethod
    async def get_daily_stats(
        experiment_id: UUID,
        days: Optional[int] = None
    ) -> Optional[ExperimentTimeSeriesResponse]:
        """
        Get daily stats for an experiment.
        
        Args:
            experiment_id: The experiment UUID
            days: Number of days to look back (None = all days since experiment start)
            
        Returns:
            ExperimentTimeSeriesResponse with daily data or None if experiment not found
        """
        with Session(engine) as session:
            try:
                # 1. Get experiment details
                experiment = session.execute(
                    text("""
                        SELECT id, store_id, start_date, end_date, status, traffic_allocation, target_event
                        FROM experiments
                        WHERE id = :experiment_id
                    """),
                    {"experiment_id": str(experiment_id)}
                ).fetchone()
                
                if not experiment:
                    logger.warning(f"Experiment {experiment_id} not found")
                    return None
                
                exp_id, store_id, start_date, end_date, status, traffic_allocation, target_event = experiment
                
                # 2. Determine date range
                # Use start_date if available, otherwise fall back to created_at or 30 days ago
                if start_date is None:
                    # Try to get created_at from the experiment
                    created_result = session.execute(
                        text("SELECT created_at FROM experiments WHERE id = :experiment_id"),
                        {"experiment_id": str(experiment_id)}
                    ).fetchone()
                    
                    if created_result and created_result[0]:
                        start_date = created_result[0]
                        logger.info(f"Using created_at as fallback for experiment {experiment_id}")
                    else:
                        # Default to 30 days ago if no dates available
                        start_date = datetime.now(timezone.utc) - timedelta(days=30)
                        logger.info(f"Using default date (30 days ago) for experiment {experiment_id}")
                
                # Ensure timezone-aware (use UTC for consistency)
                from datetime import timezone
                
                if start_date.tzinfo is None:
                    start_date = start_date.replace(tzinfo=timezone.utc)
                else:
                    start_date = start_date.astimezone(timezone.utc)
                
                # Calculate end date
                if days is not None:
                    # Use last N days from now or experiment end
                    query_end = datetime.now(timezone.utc)
                    query_start = query_end - timedelta(days=days)
                    
                    # Clamp to experiment dates
                    if query_start < start_date:
                        query_start = start_date
                else:
                    # Use full experiment duration
                    query_start = start_date
                    query_end = end_date if end_date else datetime.now(timezone.utc)
                
                if end_date:
                    if end_date.tzinfo is None:
                        end_date = end_date.replace(tzinfo=timezone.utc)
                    else:
                        end_date = end_date.astimezone(timezone.utc)
                
                # 3. Query orders within date range
                logger.info(f"Querying orders for store {store_id} from {query_start} to {query_end}")

                from app.services.metrics_aggregation_service import _get_store_timezone
                store_tz_name = _get_store_timezone(store_id, session)

                if target_event:
                    orders_result = session.execute(
                        text("""
                            SELECT DISTINCT
                                DATE(o.ordered_at AT TIME ZONE :tz) as order_date,
                                o.customer_id,
                                o.total_amount
                            FROM orders o
                            JOIN ai_decisions ad ON ad.store_id = o.store_id
                                AND ad.customer_id = o.customer_id
                                AND ad.campaign_type = :target_event
                                AND ad.created_at >= :experiment_start
                            WHERE o.store_id = :store_id
                              AND o.ordered_at >= :start_date
                              AND o.ordered_at <= :end_date
                            ORDER BY DATE(o.ordered_at AT TIME ZONE :tz)
                        """),
                        {
                            "store_id": str(store_id),
                            "start_date": query_start,
                            "end_date": query_end,
                            "target_event": target_event,
                            "experiment_start": start_date,
                            "tz": store_tz_name
                        }
                    )
                else:
                    orders_result = session.execute(
                        text("""
                            SELECT
                                DATE(ordered_at AT TIME ZONE :tz) as order_date,
                                customer_id,
                                total_amount
                            FROM orders
                            WHERE store_id = :store_id
                              AND ordered_at >= :start_date
                              AND ordered_at <= :end_date
                            ORDER BY DATE(ordered_at AT TIME ZONE :tz)
                        """),
                        {
                            "store_id": str(store_id),
                            "start_date": query_start,
                            "end_date": query_end,
                            "tz": store_tz_name
                        }
                    )
                
                # Convert to list to count
                orders_list = list(orders_result)
                logger.info(f"Found {len(orders_list)} orders for experiment {experiment_id}")
                
                # 4. Aggregate data by date and group
                daily_data = defaultdict(lambda: {
                    'control_revenue': 0.0,
                    'control_conversions': 0,
                    'control_users': set(),
                    'treatment_revenue': 0.0,
                    'treatment_conversions': 0,
                    'treatment_users': set()
                })
                
                for row in orders_list:
                    order_date = row[0]
                    customer_id = str(row[1]) if row[1] else None
                    total_amount = float(row[2]) if row[2] else 0.0
                    
                    if not customer_id:
                        continue
                    
                    # Determine group using hash-based assignment
                    is_control = ControlGroupService.is_control_group(customer_id, str(store_id), traffic_allocation=traffic_allocation)
                    
                    date_key = order_date.isoformat()
                    
                    if is_control:
                        daily_data[date_key]['control_revenue'] += total_amount
                        daily_data[date_key]['control_conversions'] += 1
                        daily_data[date_key]['control_users'].add(customer_id)
                    else:
                        daily_data[date_key]['treatment_revenue'] += total_amount
                        daily_data[date_key]['treatment_conversions'] += 1
                        daily_data[date_key]['treatment_users'].add(customer_id)
                
                # 5. Generate complete date range and fill missing dates
                date_range = ExperimentTimeSeriesService._generate_date_range(query_start, query_end)
                
                daily_stats_list = []
                for date_str in date_range:
                    data = daily_data.get(date_str, {
                        'control_revenue': 0.0,
                        'control_conversions': 0,
                        'control_users': set(),
                        'treatment_revenue': 0.0,
                        'treatment_conversions': 0,
                        'treatment_users': set()
                    })
                    
                    daily_stats = ExperimentDailyStats(
                        date=date_str,
                        control_revenue=round(data['control_revenue'], 2),
                        control_conversions=data['control_conversions'],
                        control_users=len(data['control_users']),
                        treatment_revenue=round(data['treatment_revenue'], 2),
                        treatment_conversions=data['treatment_conversions'],
                        treatment_users=len(data['treatment_users'])
                    )
                    daily_stats_list.append(daily_stats)
                
                # 6. Build response
                response = ExperimentTimeSeriesResponse(
                    experiment_id=str(experiment_id),
                    store_id=str(store_id),
                    start_date=query_start.date().isoformat(),
                    end_date=query_end.date().isoformat(),
                    days=daily_stats_list
                )
                
                logger.info(
                    f"Generated time series for experiment {experiment_id}: "
                    f"{len(daily_stats_list)} days, "
                    f"control_revenue=${sum(d.control_revenue for d in daily_stats_list):.2f}, "
                    f"treatment_revenue=${sum(d.treatment_revenue for d in daily_stats_list):.2f}"
                )
                
                return response
                
            except Exception as e:
                logger.error(f"Error generating time series for experiment {experiment_id}: {e}")
                return None
    
    @staticmethod
    def _generate_date_range(start_date: datetime, end_date: datetime) -> List[str]:
        """
        Generate list of date strings between start and end dates (inclusive).
        
        Args:
            start_date: Start datetime
            end_date: End datetime
            
        Returns:
            List of ISO format date strings (YYYY-MM-DD)
        """
        dates = []
        current = start_date.date()
        end = end_date.date()
        
        while current <= end:
            dates.append(current.isoformat())
            current += timedelta(days=1)
        
        return dates
    
    @staticmethod
    async def get_experiment_time_series_for_response(
        experiment_id: UUID,
        days: Optional[int] = None
    ) -> Optional[List[ExperimentDailyStats]]:
        """
        Get just the daily stats list for embedding in experiment response.
        
        Args:
            experiment_id: The experiment UUID
            days: Number of days to include
            
        Returns:
            List of ExperimentDailyStats or None
        """
        response = await ExperimentTimeSeriesService.get_daily_stats(experiment_id, days)
        return response.days if response else None


# Singleton instance for easy import
experiment_time_series_service = ExperimentTimeSeriesService()