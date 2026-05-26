"""
Experiment Stats Service - Synchronous Real-time Updates

This service provides synchronous updates to experiment statistics
when orders are created, enabling real-time A/B testing dashboards.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session
from datetime import datetime, timezone
import math
import logging

from app.db import engine
from app.services.control_group_service import ControlGroupService

logger = logging.getLogger(__name__)


class ExperimentStatsService:
    """
    Synchronous experiment statistics updater.
    Updates experiment stats in real-time when orders are created.
    """

    @staticmethod
    async def record_order(
        store_id: UUID,
        customer_id: UUID,
        order_amount: float,
        is_conversion: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Record an order and update experiment stats synchronously.
        Updates conversions and revenue only; user counting is handled by record_user_entered().

        Args:
            store_id: The store UUID
            customer_id: The customer UUID
            order_amount: The order revenue amount
            is_conversion: Whether this counts as a conversion

        Returns:
            Update result or None if no running experiment
        """
        with Session(engine) as session:
            try:
                experiment = session.execute(
                    text("""
                        SELECT id, traffic_allocation, start_date, target_event
                        FROM experiments
                        WHERE store_id = :store_id
                        AND status = 'running'
                        LIMIT 1
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()

                if not experiment:
                    logger.debug(f"No running experiment for store {store_id}")
                    return None

                exp_id, traffic_allocation, start_date, target_event = experiment

                is_control = ControlGroupService.is_control_group(
                    str(customer_id), str(store_id),
                    traffic_allocation=traffic_allocation
                )

                if target_event:
                    has_matching_decision = session.execute(
                        text("""
                            SELECT 1 FROM ai_decisions
                            WHERE store_id = :store_id
                            AND customer_id = :customer_id
                            AND campaign_type = :target_event
                            AND created_at >= :experiment_start
                            LIMIT 1
                        """),
                        {
                            "store_id": str(store_id),
                            "customer_id": str(customer_id),
                            "target_event": target_event,
                            "experiment_start": start_date
                        }
                    ).fetchone()

                    if not has_matching_decision:
                        logger.debug(
                            f"Customer {customer_id} has no matching ai_decision for "
                            f"target_event={target_event}, skipping experiment {exp_id}. "
                            f"This is expected for control group customers if no decision was recorded."
                        )
                        return None
                else:
                    logger.debug(
                        f"Experiment {exp_id} has no target_event, counting all customers"
                    )

                if is_control:
                    conv_increment = 1 if is_conversion else 0
                    session.execute(
                        text("""
                            UPDATE experiments
                            SET control_conversions = control_conversions + :conv_inc,
                                control_revenue = control_revenue + :revenue_inc,
                                updated_at = NOW()
                            WHERE id = :exp_id AND status = 'running'
                        """),
                        {
                            "exp_id": str(exp_id),
                            "conv_inc": conv_increment,
                            "revenue_inc": order_amount
                        }
                    )
                    group = "control"
                else:
                    conv_increment = 1 if is_conversion else 0
                    session.execute(
                        text("""
                            UPDATE experiments
                            SET treatment_conversions = treatment_conversions + :conv_inc,
                                treatment_revenue = treatment_revenue + :revenue_inc,
                                updated_at = NOW()
                            WHERE id = :exp_id AND status = 'running'
                        """),
                        {
                            "exp_id": str(exp_id),
                            "conv_inc": conv_increment,
                            "revenue_inc": order_amount
                        }
                    )
                    group = "treatment"

                ExperimentStatsService._recalculate_stats_in_session(session, exp_id)

                session.commit()

                updated = session.execute(
                    text("""
                        SELECT control_users, control_conversions, control_revenue,
                               treatment_users, treatment_conversions, treatment_revenue
                        FROM experiments WHERE id = :exp_id
                    """),
                    {"exp_id": str(exp_id)}
                ).fetchone()

                if group == "control":
                    new_conversions = updated[1] or 0
                    new_revenue = float(updated[2] or 0)
                else:
                    new_conversions = updated[4] or 0
                    new_revenue = float(updated[5] or 0)

                logger.info(
                    f"Updated experiment {exp_id} for {group} group: "
                    f"conversions=+{conv_increment}, revenue=+${order_amount:.2f}"
                )

                return {
                    "experiment_id": str(exp_id),
                    "group": group,
                    "conversions": new_conversions,
                    "revenue": new_revenue
                }

            except Exception as e:
                session.rollback()
                logger.error(f"Error updating experiment stats: {e}")
                return None

    @staticmethod
    def _recalculate_stats_in_session(session: Session, experiment_id) -> None:
        """
        Recalculate derived statistics (lift, p-value, confidence) within
        an existing session/transaction. This avoids opening a separate
        session and ensures consistency with the counter update.
        """
        row = session.execute(
            text("""
                SELECT control_users, control_conversions, control_revenue,
                       treatment_users, treatment_conversions, treatment_revenue,
                       primary_metric
                FROM experiments
                WHERE id = :exp_id
            """),
            {"exp_id": str(experiment_id)}
        ).fetchone()

        if not row:
            return

        (ctrl_users, ctrl_conv, ctrl_rev,
         treat_users, treat_conv, treat_rev,
         primary_metric) = row

        ctrl_users = ctrl_users or 0
        ctrl_conv = ctrl_conv or 0
        ctrl_rev = float(ctrl_rev or 0)
        treat_users = treat_users or 0
        treat_conv = treat_conv or 0
        treat_rev = float(treat_rev or 0)
        primary_metric = primary_metric or 'conversion_rate'

        if primary_metric == 'revenue':
            lift, p_value, confidence, is_significant = ExperimentStatsService._calc_revenue_stats(
                ctrl_users, ctrl_rev, treat_users, treat_rev
            )
        elif primary_metric == 'aov':
            lift, p_value, confidence, is_significant = ExperimentStatsService._calc_aov_stats(
                ctrl_users, ctrl_conv, ctrl_rev, treat_users, treat_conv, treat_rev
            )
        else:
            lift, p_value, confidence, is_significant = ExperimentStatsService._calc_conversion_stats(
                ctrl_users, ctrl_conv, treat_users, treat_conv
            )

        session.execute(
            text("""
                UPDATE experiments
                SET lift_percentage = :lift,
                    p_value = :p_value,
                    confidence_level = :confidence,
                    is_significant = :is_significant,
                    updated_at = NOW()
                WHERE id = :exp_id
            """),
            {
                "exp_id": str(experiment_id),
                "lift": round(lift, 2),
                "p_value": round(p_value, 6),
                "confidence": round(confidence, 2),
                "is_significant": is_significant
            }
        )

    @staticmethod
    def _calc_conversion_stats(ctrl_users, ctrl_conv, treat_users, treat_conv):
        ctrl_rate = (ctrl_conv / ctrl_users * 100) if ctrl_users > 0 else 0
        treat_rate = (treat_conv / treat_users * 100) if treat_users > 0 else 0
        lift = ((treat_rate - ctrl_rate) / ctrl_rate * 100) if ctrl_rate > 0 else 0

        if ctrl_users > 0 and treat_users > 0:
            p_control = ctrl_conv / ctrl_users
            p_treatment = treat_conv / treat_users
            total_conv = ctrl_conv + treat_conv
            total_users = ctrl_users + treat_users
            p_pooled = total_conv / total_users if total_users > 0 else 0

            if 0 < p_pooled < 1:
                se = math.sqrt(p_pooled * (1 - p_pooled) * (1 / ctrl_users + 1 / treat_users))
                if se > 0:
                    z = (p_treatment - p_control) / se
                    p_value = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
                    confidence = (1 - p_value) * 100
                    is_significant = p_value < 0.05
                else:
                    p_value, confidence, is_significant = 1.0, 0.0, False
            else:
                p_value, confidence, is_significant = 1.0, 0.0, False
        else:
            p_value, confidence, is_significant = 1.0, 0.0, False

        return lift, p_value, confidence, is_significant

    @staticmethod
    def _calc_revenue_stats(ctrl_users, ctrl_rev, treat_users, treat_rev):
        ctrl_rpu = (ctrl_rev / ctrl_users) if ctrl_users > 0 else 0
        treat_rpu = (treat_rev / treat_users) if treat_users > 0 else 0
        lift = ((treat_rpu - ctrl_rpu) / ctrl_rpu * 100) if ctrl_rpu > 0 else 0

        if ctrl_users > 1 and treat_users > 1:
            ctrl_var = ctrl_rev / ctrl_users if ctrl_users > 0 else 0
            treat_var = treat_rev / treat_users if treat_users > 0 else 0
            se = math.sqrt(ctrl_var / ctrl_users + treat_var / treat_users)
            if se > 0:
                z = (treat_rpu - ctrl_rpu) / se
                p_value = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
                confidence = (1 - p_value) * 100
                is_significant = p_value < 0.05
            else:
                p_value, confidence, is_significant = 1.0, 0.0, False
        else:
            p_value, confidence, is_significant = 1.0, 0.0, False

        return lift, p_value, confidence, is_significant

    @staticmethod
    def _calc_aov_stats(ctrl_users, ctrl_conv, ctrl_rev, treat_users, treat_conv, treat_rev):
        ctrl_aov = (ctrl_rev / ctrl_conv) if ctrl_conv > 0 else 0
        treat_aov = (treat_rev / treat_conv) if treat_conv > 0 else 0
        lift = ((treat_aov - ctrl_aov) / ctrl_aov * 100) if ctrl_aov > 0 else 0

        if ctrl_conv > 1 and treat_conv > 1:
            ctrl_var = ctrl_rev / ctrl_conv if ctrl_conv > 0 else 0
            treat_var = treat_rev / treat_conv if treat_conv > 0 else 0
            se = math.sqrt(ctrl_var / ctrl_conv + treat_var / treat_conv)
            if se > 0:
                z = (treat_aov - ctrl_aov) / se
                p_value = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
                confidence = (1 - p_value) * 100
                is_significant = p_value < 0.05
            else:
                p_value, confidence, is_significant = 1.0, 0.0, False
        else:
            p_value, confidence, is_significant = 1.0, 0.0, False

        return lift, p_value, confidence, is_significant

    @staticmethod
    async def _recalculate_stats(experiment_id: UUID) -> None:
        """
        Recalculate derived statistics (lift, p-value, confidence).
        Standalone entry point for recalculation outside of record_order.
        """
        with Session(engine) as session:
            try:
                ExperimentStatsService._recalculate_stats_in_session(session, experiment_id)
                session.commit()
            except Exception as e:
                session.rollback()
                logger.error(f"Error recalculating stats: {e}")

    @staticmethod
    async def record_user_entered(
        store_id: UUID,
        customer_id: UUID
    ) -> Optional[Dict[str, Any]]:
        """
        Record that a user entered the experiment (for user counting).
        Uses idempotency check via ai_decisions to avoid double-counting.

        Idempotency: If the customer already has an ai_decision record during
        the experiment period, they have already been counted and we skip the
        increment. This must be called BEFORE the ai_decision is created for
        the current event so the first call passes the check.

        Args:
            store_id: The store UUID
            customer_id: The customer UUID

        Returns:
            Update result or None if no running experiment
        """
        with Session(engine) as session:
            try:
                experiment = session.execute(
                    text("""
                        SELECT id, traffic_allocation, start_date
                        FROM experiments
                        WHERE store_id = :store_id
                        AND status = 'running'
                        LIMIT 1
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()

                if not experiment:
                    return None

                exp_id, traffic_allocation, start_date = experiment

                existing_decision = session.execute(
                    text("""
                        SELECT 1 FROM ai_decisions
                        WHERE store_id = :store_id
                        AND customer_id = :customer_id
                        AND created_at >= :experiment_start
                        LIMIT 1
                    """),
                    {
                        "store_id": str(store_id),
                        "customer_id": str(customer_id),
                        "experiment_start": start_date
                    }
                ).fetchone()

                if existing_decision:
                    logger.debug(f"Customer {customer_id} already counted in experiment {exp_id}, skipping increment")
                    return {"experiment_id": str(exp_id), "group": "already_counted"}

                is_control = ControlGroupService.is_control_group(
                    str(customer_id), str(store_id),
                    traffic_allocation=traffic_allocation
                )

                if is_control:
                    session.execute(
                        text("""
                            UPDATE experiments
                            SET control_users = control_users + 1,
                                updated_at = NOW()
                            WHERE id = :exp_id AND status = 'running'
                        """),
                        {"exp_id": str(exp_id)}
                    )
                    group = "control"
                else:
                    session.execute(
                        text("""
                            UPDATE experiments
                            SET treatment_users = treatment_users + 1,
                                updated_at = NOW()
                            WHERE id = :exp_id AND status = 'running'
                        """),
                        {"exp_id": str(exp_id)}
                    )
                    group = "treatment"

                session.commit()

                logger.info(f"Recorded user entry for experiment {exp_id}, group: {group}, customer: {customer_id}")

                return {
                    "experiment_id": str(exp_id),
                    "group": group
                }

            except Exception as e:
                session.rollback()
                logger.error(f"Error recording user entry: {e}")
                return None

    @staticmethod
    async def get_experiment_stats(experiment_id: UUID) -> Optional[Dict[str, Any]]:
        """
        Get current experiment statistics.

        Args:
            experiment_id: The experiment UUID

        Returns:
            Current stats or None if not found
        """
        with Session(engine) as session:
            try:
                row = session.execute(
                    text("""
                        SELECT
                            control_users, control_conversions, control_revenue,
                            treatment_users, treatment_conversions, treatment_revenue,
                            lift_percentage, p_value, confidence_level, is_significant
                        FROM experiments
                        WHERE id = :exp_id
                    """),
                    {"exp_id": str(experiment_id)}
                ).fetchone()

                if not row:
                    return None

                return {
                    "control": {
                        "users": row[0] or 0,
                        "conversions": row[1] or 0,
                        "revenue": float(row[2] or 0),
                        "conversion_rate": (row[1] / row[0] * 100) if row[0] else 0
                    },
                    "treatment": {
                        "users": row[3] or 0,
                        "conversions": row[4] or 0,
                        "revenue": float(row[5] or 0),
                        "conversion_rate": (row[4] / row[3] * 100) if row[3] else 0
                    },
                    "statistics": {
                        "lift_percentage": float(row[6] or 0),
                        "p_value": float(row[7] or 1.0),
                        "confidence_level": float(row[8] or 0),
                        "is_significant": row[9] or False
                    }
                }

            except Exception as e:
                logger.error(f"Error getting experiment stats: {e}")
                return None


experiment_stats_service = ExperimentStatsService()
