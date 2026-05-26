"""Platform-wide safety controls to prevent runaway costs"""
import logging
from typing import Dict, Any
from datetime import datetime, timezone
from uuid import UUID
from sqlalchemy.orm import Session
from app.db import engine
from app.models.system_flag import SystemFlag
from app.models.billing import Subscription

logger = logging.getLogger(__name__)

SYSTEM_PAUSE_KEY = "SYSTEM_PAUSE"


class PlatformSafetyService:
    """Platform-wide safety controls to prevent runaway costs"""

    @staticmethod
    async def pause_system() -> Dict[str, Any]:
        """Pause all campaign processing platform-wide"""
        try:
            with Session(engine) as session:
                flag = session.query(SystemFlag).filter(
                    SystemFlag.key == SYSTEM_PAUSE_KEY
                ).first()
                if flag:
                    flag.value = "paused"
                    flag.updated_at = datetime.now(timezone.utc)
                else:
                    flag = SystemFlag(
                        key=SYSTEM_PAUSE_KEY,
                        value="paused",
                        updated_at=datetime.now(timezone.utc)
                    )
                    session.add(flag)
                session.commit()
            logger.warning("System pause activated - all campaign processing halted")
            return {"success": True, "message": "System pause activated - all campaigns halted"}
        except Exception as e:
            logger.error(f"Failed to activate system pause: {e}")
            return {"success": False, "message": f"Failed to activate system pause: {e}"}

    @staticmethod
    async def resume_system() -> Dict[str, Any]:
        """Resume all campaign processing platform-wide"""
        try:
            with Session(engine) as session:
                flag = session.query(SystemFlag).filter(
                    SystemFlag.key == SYSTEM_PAUSE_KEY
                ).first()
                if flag:
                    session.delete(flag)
                    session.commit()
                else:
                    session.commit()
            logger.info("System pause deactivated - campaign processing resumed")
            return {"success": True, "message": "System pause deactivated - campaigns resumed"}
        except Exception as e:
            logger.error(f"Failed to deactivate system pause: {e}")
            return {"success": False, "message": f"Failed to deactivate system pause: {e}"}

    @staticmethod
    async def is_system_paused() -> bool:
        """Check if system pause is active"""
        try:
            with Session(engine) as session:
                flag = session.query(SystemFlag).filter(
                    SystemFlag.key == SYSTEM_PAUSE_KEY
                ).first()
                return flag is not None
        except Exception as e:
            logger.error(f"Failed to check system pause status, failing open: {e}")
            return False

    @staticmethod
    async def can_use_ai(store_id) -> Dict[str, Any]:
        try:
            paused = await PlatformSafetyService.is_system_paused()
            if paused:
                return {
                    "can_use_ai": False,
                    "reason": "system_paused",
                    "message": "System is paused - all campaign processing halted"
                }

            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id
                ).order_by(Subscription.created_at.desc()).first()

                if subscription and subscription.status in ("cancelled", "expired"):
                    return {
                        "can_use_ai": False,
                        "reason": f"subscription_{subscription.status}",
                        "message": f"Store subscription is {subscription.status}"
                    }

            return {
                "can_use_ai": True,
                "reason": "system_active",
                "message": "System is active"
            }
        except Exception as e:
            logger.error(f"Failed to check AI availability, failing open: {e}")
            return {
                "can_use_ai": True,
                "reason": "check_failed",
                "message": f"Could not verify system status: {e}"
            }

    @staticmethod
    async def global_ai_pause():
        """Backward-compatible alias for pause_system()"""
        return await PlatformSafetyService.pause_system()

    @staticmethod
    async def global_ai_resume():
        """Backward-compatible alias for resume_system()"""
        return await PlatformSafetyService.resume_system()

    @staticmethod
    async def is_global_ai_paused() -> bool:
        """Backward-compatible alias for is_system_paused()"""
        return await PlatformSafetyService.is_system_paused()

    @staticmethod
    async def downgrade_all_stores_to_templates():
        """Force all stores to use template messages instead of AI generation"""
        return await PlatformSafetyService.pause_system()

    @staticmethod
    async def get_platform_cost_metrics() -> Dict[str, Any]:
        """Get overall platform cost metrics"""
        try:
            with Session(engine) as session:
                from app.models.billing import BillingEvent
                from sqlalchemy import func

                total_recovered = session.query(
                    func.sum(BillingEvent.revenue_amount)
                ).scalar() or 0

                total_fees = session.query(
                    func.sum(BillingEvent.calculated_fee)
                ).scalar() or 0

                is_paused = await PlatformSafetyService.is_system_paused()

                return {
                    "system_paused": is_paused,
                    "total_recovered_revenue": float(total_recovered),
                    "total_fees_collected": float(total_fees),
                    "profit_margin": (float(total_fees) / float(total_recovered)) if total_recovered and float(total_recovered) > 0 else 0
                }
        except Exception as e:
            logger.error(f"Failed to get platform cost metrics: {e}")
            return {
                "system_paused": False,
                "total_recovered_revenue": 0,
                "total_fees_collected": 0,
                "profit_margin": 0
            }
