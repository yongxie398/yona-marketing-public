"""Metrics Aggregation Service

This service aggregates daily metrics from source tables into store_metrics_daily.
Provides both real-time updates and batch backfill capabilities.
"""

from typing import Optional, List
from uuid import UUID
from datetime import date, datetime, timedelta, time, timezone as tz
from decimal import Decimal
from zoneinfo import ZoneInfo
import logging
import asyncio

from sqlalchemy import func, select, insert, update, text
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db import engine
from app.models.store_metrics_daily_sqlalchemy import StoreMetricsDailySQL

logger = logging.getLogger(__name__)


def _get_store_timezone(store_id: UUID, session: Session) -> str:
    result = session.execute(
        text("SELECT timezone FROM stores WHERE id = :store_id"),
        {"store_id": str(store_id)}
    )
    row = result.fetchone()
    return row[0] if row and row[0] else "UTC"


def utc_to_store_date(utc_dt: datetime, store_tz_name: str) -> date:
    try:
        store_tz = ZoneInfo(store_tz_name)
    except Exception:
        store_tz = ZoneInfo("UTC")
    if utc_dt.tzinfo is None:
        utc_dt = utc_dt.replace(tzinfo=tz.utc)
    return utc_dt.astimezone(store_tz).date()


def get_store_local_date(store_id: UUID, session: Session) -> date:
    tz_name = _get_store_timezone(store_id, session)
    return utc_to_store_date(datetime.now(tz.utc), tz_name)


class MetricsAggregationService:
    """Service for aggregating and maintaining daily store metrics.
    
    This service populates the store_metrics_daily table with pre-aggregated
    data for fast dashboard queries and analytics.
    """
    
    @staticmethod
    def get_engine():
        """Get the database engine."""
        return engine
    
    @classmethod
    async def aggregate_daily_metrics(
        cls,
        store_id: UUID,
        target_date: date,
        session: Optional[Session] = None
    ) -> StoreMetricsDailySQL:
        """Aggregate all metrics for a store on a specific date."""
        def _sync():
            own_session = session is None
            _session = session
            if own_session:
                _session = Session(cls.get_engine())
            
            try:
                store_tz_name = _get_store_timezone(store_id, _session)
                try:
                    store_tz = ZoneInfo(store_tz_name)
                except Exception:
                    store_tz = ZoneInfo("UTC")
                start_dt = datetime.combine(target_date, time.min, tzinfo=store_tz)
                end_dt = datetime.combine(target_date + timedelta(days=1), time.min, tzinfo=store_tz)

                try:
                    messages_result = _session.execute(
                        text("""
                            SELECT COUNT(*) FROM messages 
                            WHERE store_id = :store_id 
                            AND sent_at >= :start_time
                            AND sent_at < :end_time
                        """),
                        {
                            "store_id": store_id,
                            "start_time": start_dt,
                            "end_time": end_dt
                        }
                    )
                    messages_sent = messages_result.scalar() or 0
                except Exception:
                    messages_sent = 0
                
                target_date_next = target_date + timedelta(days=1)

                ai_messages_result = _session.execute(
                    text("""
                        SELECT COALESCE(SUM(ai_messages_sent), 0) 
                        FROM store_billing_summaries 
                        WHERE store_id = :store_id 
                        AND billing_period_start < :target_date_next
                        AND billing_period_end >= :target_date
                        AND status = 'open'
                    """),
                    {"store_id": store_id, "target_date": target_date, "target_date_next": target_date_next}
                )
                ai_messages_sent = ai_messages_result.scalar() or 0

                emails_result = _session.execute(
                    text("""
                        SELECT COALESCE(SUM(emails_sent), 0) 
                        FROM store_billing_summaries 
                        WHERE store_id = :store_id 
                        AND billing_period_start < :target_date_next
                        AND billing_period_end >= :target_date
                        AND status = 'open'
                    """),
                    {"store_id": store_id, "target_date": target_date, "target_date_next": target_date_next}
                )
                emails_sent = emails_result.scalar() or 0

                revenue_result = _session.execute(
                    text("""
                        SELECT
                            COALESCE(SUM(revenue_amount), 0.00),
                            COALESCE(SUM(calculated_fee), 0.00),
                            COALESCE(SUM(billable_revenue), 0.00)
                        FROM billing_events
                        WHERE store_id = :store_id
                        AND (
                            (ordered_at >= :start_time AND ordered_at < :end_time)
                            OR (ordered_at IS NULL AND created_at >= :start_time AND created_at < :end_time)
                        )
                    """),
                    {"store_id": store_id, "start_time": start_dt, "end_time": end_dt}
                )
                revenue_row = revenue_result.fetchone()
                revenue_attributed = revenue_row[0] if revenue_row else Decimal("0.00")
                calculated_fee = revenue_row[1] if revenue_row else Decimal("0.00")
                billable_revenue = revenue_row[2] if revenue_row else Decimal("0.00")
                net_revenue = revenue_attributed - calculated_fee
                
                ai_cost_result = _session.execute(
                    text("""
                        SELECT COALESCE(SUM(ai_cost_incurred), 0.00) 
                        FROM store_billing_summaries 
                        WHERE store_id = :store_id 
                        AND billing_period_start < :target_date_next
                        AND billing_period_end >= :target_date
                        AND status = 'open'
                    """),
                    {"store_id": store_id, "target_date": target_date, "target_date_next": target_date_next}
                )
                ai_cost_incurred = ai_cost_result.scalar() or Decimal("0.00")
                
                product_views = 0
                cart_adds = 0
                
                stmt = pg_insert(StoreMetricsDailySQL).values(
                    store_id=store_id,
                    date=target_date,
                    messages_sent=messages_sent,
                    emails_sent=emails_sent,
                    ai_messages_sent=ai_messages_sent,
                    revenue_attributed=revenue_attributed,
                    billable_revenue=billable_revenue,
                    net_revenue=net_revenue,
                    calculated_fee=calculated_fee,
                    ai_cost_incurred=ai_cost_incurred,
                    product_views=product_views,
                    cart_adds=cart_adds
                ).on_conflict_do_update(
                    index_elements=['store_id', 'date'],
                    set_={
                        'messages_sent': messages_sent,
                        'revenue_attributed': revenue_attributed,
                        'billable_revenue': billable_revenue,
                        'net_revenue': net_revenue,
                        'calculated_fee': calculated_fee,
                        'product_views': product_views,
                        'cart_adds': cart_adds
                    }
                )
                
                _session.execute(stmt)
                
                if own_session:
                    _session.commit()
                
                logger.info(
                    f"Aggregated metrics for store {store_id} on {target_date}: "
                    f"messages={messages_sent}, revenue={revenue_attributed}"
                )
                
                result = _session.execute(
                    select(StoreMetricsDailySQL).where(
                        StoreMetricsDailySQL.store_id == store_id,
                        StoreMetricsDailySQL.date == target_date
                    )
                )
                return result.scalar_one()
                
            except Exception as e:
                if own_session:
                    _session.rollback()
                logger.error(f"Error aggregating metrics for store {store_id} on {target_date}: {e}")
                raise
            finally:
                if own_session:
                    _session.close()
        return await asyncio.to_thread(_sync)
    
    @classmethod
    async def increment_message_count(
        cls,
        store_id: UUID,
        target_date: date,
        message_type: str = "message"
    ) -> None:
        """Increment message count for a store on a specific date."""
        def _sync():
            with Session(cls.get_engine()) as session:
                try:
                    if message_type == "ai":
                        increment_col = "ai_messages_sent"
                    elif message_type == "email":
                        increment_col = "emails_sent"
                    else:
                        increment_col = "messages_sent"

                    session.execute(
                        text(f"""
                            INSERT INTO store_metrics_daily (store_id, date, messages_sent, ai_messages_sent, emails_sent,
                                revenue_attributed, billable_revenue, net_revenue, calculated_fee, ai_cost_incurred, product_views, cart_adds)
                            VALUES (:store_id, :date, :messages, :ai_messages, :emails, 0.00, 0.00, 0.00, 0.00, 0.00, 0, 0)
                            ON CONFLICT (store_id, date) DO UPDATE SET
                                {increment_col} = store_metrics_daily.{increment_col} + 1
                        """),
                        {
                            "store_id": str(store_id),
                            "date": target_date,
                            "messages": 1 if message_type == "message" else 0,
                            "ai_messages": 1 if message_type == "ai" else 0,
                            "emails": 1 if message_type == "email" else 0,
                        }
                    )

                    session.commit()
                    logger.debug(f"Incremented {message_type} count for store {store_id} on {target_date}")

                except Exception as e:
                    session.rollback()
                    logger.error(f"Error incrementing message count: {e}")
                    raise
        await asyncio.to_thread(_sync)
    
    @classmethod
    async def add_revenue(
        cls,
        store_id: UUID,
        target_date: date,
        revenue_amount: Decimal,
        billable_amount: Optional[Decimal] = None,
        fee_amount: Optional[Decimal] = None
    ) -> None:
        """Add revenue to daily metrics."""
        def _sync():
            with Session(cls.get_engine()) as session:
                try:
                    net_revenue_amount = revenue_amount - (fee_amount or Decimal("0.00"))

                    session.execute(
                        text("""
                            INSERT INTO store_metrics_daily (store_id, date, revenue_attributed, billable_revenue, net_revenue, calculated_fee,
                                messages_sent, ai_messages_sent, emails_sent, ai_cost_incurred, product_views, cart_adds)
                            VALUES (:store_id, :date, :revenue, :billable, :net, :fee, 0, 0, 0, 0.00, 0, 0)
                            ON CONFLICT (store_id, date) DO UPDATE SET
                                revenue_attributed = store_metrics_daily.revenue_attributed + :revenue,
                                billable_revenue = store_metrics_daily.billable_revenue + :billable,
                                net_revenue = store_metrics_daily.net_revenue + :net,
                                calculated_fee = store_metrics_daily.calculated_fee + :fee
                        """),
                        {
                            "store_id": str(store_id),
                            "date": target_date,
                            "revenue": float(revenue_amount),
                            "billable": float(billable_amount or Decimal("0.00")),
                            "net": float(net_revenue_amount),
                            "fee": float(fee_amount or Decimal("0.00")),
                        }
                    )

                    session.commit()
                    logger.debug(f"Added revenue {revenue_amount} for store {store_id} on {target_date}")

                except Exception as e:
                    session.rollback()
                    logger.error(f"Error adding revenue: {e}")
                    raise
        await asyncio.to_thread(_sync)
    
    @classmethod
    async def backfill_metrics(
        cls,
        start_date: date,
        end_date: date,
        store_ids: Optional[List[UUID]] = None
    ) -> int:
        """Backfill metrics for a date range."""
        def _sync_get_stores():
            with Session(cls.get_engine()) as session:
                if store_ids:
                    return store_ids
                result = session.execute(text("SELECT id FROM stores"))
                return [row[0] for row in result.fetchall()]
        
        stores = await asyncio.to_thread(_sync_get_stores)
        
        count = 0
        current_date = start_date
        
        while current_date <= end_date:
            for sid in stores:
                try:
                    await cls.aggregate_daily_metrics(sid, current_date)
                    count += 1
                except Exception as e:
                    logger.error(f"Error backfilling store {sid} on {current_date}: {e}")
            
            current_date += timedelta(days=1)
        
        logger.info(f"Backfilled {count} daily metric records from {start_date} to {end_date}")
        return count
    
    @classmethod
    def add_revenue_sync(
        cls,
        store_id: UUID,
        target_date: date,
        revenue_amount: Decimal,
        billable_amount: Optional[Decimal] = None,
        fee_amount: Optional[Decimal] = None
    ) -> None:
        """Synchronous version of add_revenue for use within synchronous contexts.

        This method is identical to add_revenue but does not use async/await,
        making it safe to call from synchronous code blocks.
        """
        with Session(cls.get_engine()) as session:
            try:
                net_revenue_amount = revenue_amount - (fee_amount or Decimal("0.00"))

                result = session.execute(
                    update(StoreMetricsDailySQL)
                    .where(
                        StoreMetricsDailySQL.store_id == store_id,
                        StoreMetricsDailySQL.date == target_date
                    )
                    .values({
                        StoreMetricsDailySQL.revenue_attributed:
                            StoreMetricsDailySQL.revenue_attributed + revenue_amount,
                        StoreMetricsDailySQL.billable_revenue:
                            StoreMetricsDailySQL.billable_revenue + (billable_amount or Decimal("0.00")),
                        StoreMetricsDailySQL.net_revenue:
                            StoreMetricsDailySQL.net_revenue + net_revenue_amount,
                        StoreMetricsDailySQL.calculated_fee:
                            StoreMetricsDailySQL.calculated_fee + (fee_amount or Decimal("0.00"))
                    })
                )

                if result.rowcount == 0:
                    metrics = StoreMetricsDailySQL(
                        store_id=store_id,
                        date=target_date,
                        revenue_attributed=revenue_amount,
                        billable_revenue=billable_amount or Decimal("0.00"),
                        net_revenue=net_revenue_amount,
                        calculated_fee=fee_amount or Decimal("0.00")
                    )
                    session.add(metrics)

                session.commit()
                logger.debug(f"Added revenue {revenue_amount} for store {store_id} on {target_date}")

            except Exception as e:
                session.rollback()
                logger.error(f"Error adding revenue: {e}")
                raise

    @classmethod
    async def backfill_metrics_for_store(
        cls,
        store_id: UUID,
        start_date: date,
        end_date: date
    ) -> List[StoreMetricsDailySQL]:
        """Get daily metrics for a date range for a specific store."""
        def _sync():
            with Session(cls.get_engine()) as session:
                result = session.execute(
                    select(StoreMetricsDailySQL)
                    .where(
                        StoreMetricsDailySQL.store_id == store_id,
                        StoreMetricsDailySQL.date >= start_date,
                        StoreMetricsDailySQL.date <= end_date
                    )
                    .order_by(StoreMetricsDailySQL.date)
                )
                return result.scalars().all()
        return await asyncio.to_thread(_sync)
    
    @classmethod
    def get_aggregated_metrics(
        cls,
        store_id: UUID,
        start_date: date,
        end_date: date
    ) -> dict:
        """Get aggregated totals for a date range."""
        with Session(cls.get_engine()) as session:
            result = session.execute(
                select(
                    func.coalesce(func.sum(StoreMetricsDailySQL.messages_sent), 0),
                    func.coalesce(func.sum(StoreMetricsDailySQL.emails_sent), 0),
                    func.coalesce(func.sum(StoreMetricsDailySQL.ai_messages_sent), 0),
                    func.coalesce(func.sum(StoreMetricsDailySQL.revenue_attributed), Decimal("0.00")),
                    func.coalesce(func.sum(StoreMetricsDailySQL.billable_revenue), Decimal("0.00")),
                    func.coalesce(func.sum(StoreMetricsDailySQL.calculated_fee), Decimal("0.00")),
                    func.coalesce(func.sum(StoreMetricsDailySQL.ai_cost_incurred), Decimal("0.00"))
                )
                .where(
                    StoreMetricsDailySQL.store_id == store_id,
                    StoreMetricsDailySQL.date >= start_date,
                    StoreMetricsDailySQL.date <= end_date
                )
            )
            row = result.fetchone()
            
            return {
                "messages_sent": row[0],
                "emails_sent": row[1],
                "ai_messages_sent": row[2],
                "revenue_attributed": row[3],
                "billable_revenue": row[4],
                "calculated_fee": row[5],
                "ai_cost_incurred": row[6],
                "roi": float(row[3]) / float(row[6]) if row[6] and float(row[6]) > 0 else 0.0
            }
