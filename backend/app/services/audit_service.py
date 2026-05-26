"""
Audit Logging Service for Security Monitoring

This service provides comprehensive audit logging for all sensitive operations
including authentication, billing, plan changes, and admin actions.
"""

import json
import logging
import os
import sys
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import Request

audit_logger = logging.getLogger("audit")
audit_logger.setLevel(logging.INFO)

audit_handler = None
try:
    os.makedirs("logs", exist_ok=True)
    audit_handler = logging.FileHandler("logs/audit.log")
except (OSError, PermissionError):
    audit_handler = logging.StreamHandler(sys.stdout)
audit_handler.setLevel(logging.INFO)

# Create formatter for structured JSON logging
audit_formatter = logging.Formatter('%(message)s')
audit_handler.setFormatter(audit_formatter)

# Add handler to logger
audit_logger.addHandler(audit_handler)


class AuditAction(str, Enum):
    """Audit action types"""
    # Authentication actions
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGOUT = "logout"
    TOKEN_REFRESH = "token_refresh"
    PASSWORD_CHANGE = "password_change"
    PASSWORD_RESET_REQUEST = "password_reset_request"
    PASSWORD_RESET_COMPLETE = "password_reset_complete"
    API_KEY_MISSING = "api_key_missing"
    API_KEY_INVALID = "api_key_invalid"
    
    # Billing actions
    BILLING_CHARGE_CREATE = "billing_charge_create"
    BILLING_CHARGE_SUCCESS = "billing_charge_success"
    BILLING_CHARGE_FAILURE = "billing_charge_failure"
    BILLING_REFUND = "billing_refund"
    INVOICE_CREATE = "invoice_create"
    INVOICE_PAY = "invoice_pay"
    
    # Plan change actions
    PLAN_UPGRADE = "plan_upgrade"
    PLAN_DOWNGRADE = "plan_downgrade"
    PLAN_CANCEL = "plan_cancel"
    PLAN_PAUSE = "plan_pause"
    PLAN_RESUME = "plan_resume"
    
    # Admin actions
    ADMIN_USER_CREATE = "admin_user_create"
    ADMIN_USER_UPDATE = "admin_user_update"
    ADMIN_USER_DELETE = "admin_user_delete"
    ADMIN_STORE_UPDATE = "admin_store_update"
    ADMIN_BILLING_ADJUST = "admin_billing_adjust"
    ADMIN_REFUND_APPROVE = "admin_refund_approve"
    ADMIN_REFUND_REJECT = "admin_refund_reject"
    
    # Data access actions
    DATA_EXPORT = "data_export"
    DATA_DELETE = "data_delete"
    CUSTOMER_DATA_ACCESS = "customer_data_access"
    STORE_DATA_ACCESS = "store_data_access"
    
    # GDPR compliance actions
    GDPR_DATA_REQUEST = "gdpr_data_request"
    GDPR_CUSTOMER_REDACT = "gdpr_customer_redact"
    GDPR_SHOP_REDACT = "gdpr_shop_redact"


class AuditEvent:
    """Audit event model"""
    
    def __init__(
        self,
        action: AuditAction,
        user_id: Optional[UUID] = None,
        store_id: Optional[UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        result: str = "success",
        error_message: Optional[str] = None
    ):
        self.timestamp = datetime.now(timezone.utc)
        self.action = action
        self.user_id = str(user_id) if user_id else None
        self.store_id = str(store_id) if store_id else None
        self.ip_address = ip_address
        self.user_agent = user_agent
        self.details = details or {}
        self.result = result
        self.error_message = error_message
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert audit event to dictionary"""
        return {
            "timestamp": self.timestamp.isoformat(),
            "action": self.action.value if isinstance(self.action, Enum) else self.action,
            "user_id": self.user_id,
            "store_id": self.store_id,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "details": self.details,
            "result": self.result,
            "error_message": self.error_message
        }
    
    def to_json(self) -> str:
        """Convert audit event to JSON string"""
        return json.dumps(self.to_dict(), default=str)


class AuditService:
    """Service for logging audit events"""
    
    @staticmethod
    def _get_request_context(request: Optional[Request]) -> Dict[str, Optional[str]]:
        """Extract request context for audit logging"""
        if not request:
            return {"ip_address": None, "user_agent": None}
        
        # Get client IP (handle proxies)
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            ip_address = forwarded_for.split(",")[0].strip()
        else:
            ip_address = request.client.host if request.client else None
        
        user_agent = request.headers.get("User-Agent")
        
        return {"ip_address": ip_address, "user_agent": user_agent}
    
    @staticmethod
    async def log_event(event: AuditEvent) -> None:
        """Log an audit event"""
        audit_logger.info(event.to_json())
    
    @classmethod
    async def log_auth_event(
        cls,
        action: AuditAction,
        user_id: Optional[UUID] = None,
        store_id: Optional[UUID] = None,
        success: bool = True,
        details: Optional[Dict[str, Any]] = None,
        error_message: Optional[str] = None,
        request: Optional[Request] = None
    ) -> None:
        """Log authentication-related events"""
        context = cls._get_request_context(request)
        
        event = AuditEvent(
            action=action,
            user_id=user_id,
            store_id=store_id,
            ip_address=context["ip_address"],
            user_agent=context["user_agent"],
            details=details,
            result="success" if success else "failure",
            error_message=error_message
        )
        
        await cls.log_event(event)
    
    @classmethod
    async def log_billing_event(
        cls,
        action: AuditAction,
        store_id: UUID,
        user_id: Optional[UUID] = None,
        details: Optional[Dict[str, Any]] = None,
        success: bool = True,
        error_message: Optional[str] = None,
        request: Optional[Request] = None
    ) -> None:
        """Log billing-related events"""
        context = cls._get_request_context(request)
        
        event = AuditEvent(
            action=action,
            user_id=user_id,
            store_id=store_id,
            ip_address=context["ip_address"],
            user_agent=context["user_agent"],
            details=details,
            result="success" if success else "failure",
            error_message=error_message
        )
        
        await cls.log_event(event)
    
    @classmethod
    async def log_plan_change(
        cls,
        store_id: UUID,
        old_plan: str,
        new_plan: str,
        initiated_by: UUID,
        change_type: str = "upgrade",  # upgrade, downgrade, cancel
        request: Optional[Request] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log plan change events"""
        action_map = {
            "upgrade": AuditAction.PLAN_UPGRADE,
            "downgrade": AuditAction.PLAN_DOWNGRADE,
            "cancel": AuditAction.PLAN_CANCEL
        }
        
        context = cls._get_request_context(request)
        
        # Build base details
        base_details = {
            "old_plan": old_plan,
            "new_plan": new_plan,
            "change_type": change_type
        }
        
        # Merge with additional details if provided
        if details:
            base_details.update(details)
        
        event = AuditEvent(
            action=action_map.get(change_type, AuditAction.PLAN_UPGRADE),
            user_id=initiated_by,
            store_id=store_id,
            ip_address=context["ip_address"],
            user_agent=context["user_agent"],
            details=base_details
        )
        
        await cls.log_event(event)
    
    @classmethod
    async def log_admin_event(
        cls,
        action: AuditAction,
        admin_id: UUID,
        target_type: str,
        target_id: str,
        details: Optional[Dict[str, Any]] = None,
        success: bool = True,
        error_message: Optional[str] = None,
        request: Optional[Request] = None
    ) -> None:
        """Log admin-related events"""
        context = cls._get_request_context(request)
        
        event_details = details or {}
        event_details.update({
            "target_type": target_type,
            "target_id": target_id
        })
        
        event = AuditEvent(
            action=action,
            user_id=admin_id,
            ip_address=context["ip_address"],
            user_agent=context["user_agent"],
            details=event_details,
            result="success" if success else "failure",
            error_message=error_message
        )
        
        await cls.log_event(event)
    
    @classmethod
    async def log_data_access(
        cls,
        user_id: UUID,
        store_id: Optional[UUID],
        resource_type: str,
        resource_id: str,
        action: str,
        details: Optional[Dict[str, Any]] = None,
        request: Optional[Request] = None
    ) -> None:
        """Log data access events"""
        context = cls._get_request_context(request)
        
        action_map = {
            "export": AuditAction.DATA_EXPORT,
            "delete": AuditAction.DATA_DELETE,
            "access": AuditAction.CUSTOMER_DATA_ACCESS
        }
        
        event_details = details or {}
        event_details.update({
            "resource_type": resource_type,
            "resource_id": resource_id,
            "access_action": action
        })
        
        event = AuditEvent(
            action=action_map.get(action, AuditAction.CUSTOMER_DATA_ACCESS),
            user_id=user_id,
            store_id=store_id,
            ip_address=context["ip_address"],
            user_agent=context["user_agent"],
            details=event_details
        )
        
        await cls.log_event(event)
    
    @classmethod
    async def log_subscription_pause_resume(
        cls,
        store_id: UUID,
        user_id: UUID,
        action: str,  # "pause" or "resume"
        pause_days: Optional[int] = None,
        request: Optional[Request] = None
    ) -> None:
        """Log subscription pause/resume events"""
        context = cls._get_request_context(request)
        
        audit_action = AuditAction.PLAN_PAUSE if action == "pause" else AuditAction.PLAN_RESUME
        
        details = {"action": action}
        if pause_days:
            details["pause_days"] = pause_days
        
        event = AuditEvent(
            action=audit_action,
            user_id=user_id,
            store_id=store_id,
            ip_address=context["ip_address"],
            user_agent=context["user_agent"],
            details=details
        )
        
        await cls.log_event(event)

    @classmethod
    async def log_gdpr_event(
        cls,
        action: AuditAction,
        shop_domain: str,
        customer_id: Optional[str] = None,
        customer_email: Optional[str] = None,
        webhook_id: Optional[str] = None,
        success: bool = True,
        error_message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        request: Optional[Request] = None
    ) -> None:
        """Log GDPR compliance events (data request, customer redact, shop redact)"""
        context = cls._get_request_context(request)

        event_details = details or {}
        event_details.update({
            "shop_domain": shop_domain,
            "gdpr_action": action.value if isinstance(action, Enum) else action,
        })
        if customer_id:
            event_details["customer_id"] = customer_id
        if customer_email:
            event_details["customer_email"] = "***"
        if webhook_id:
            event_details["webhook_id"] = webhook_id

        event = AuditEvent(
            action=action,
            ip_address=context["ip_address"],
            user_agent=context["user_agent"],
            details=event_details,
            result="success" if success else "failure",
            error_message=error_message
        )

        try:
            from app.db import engine as db_engine
            from sqlalchemy import text as sql_text
            from sqlalchemy.orm import Session as DBSession

            with DBSession(db_engine) as session:
                session.execute(
                    sql_text("""
                        INSERT INTO gdpr_audit_logs
                        (shop_domain, action_type, customer_id, customer_email,
                         webhook_id, status, details, error_message)
                        VALUES (:shop_domain, :action_type, :customer_id, :customer_email,
                                :webhook_id, :status, :details, :error_message)
                    """),
                    {
                        "shop_domain": shop_domain,
                        "action_type": action.value if isinstance(action, Enum) else action,
                        "customer_id": customer_id,
                        "customer_email": customer_email,
                        "webhook_id": webhook_id,
                        "status": "success" if success else "failed",
                        "details": json.dumps(event_details, default=str),
                        "error_message": error_message[:1000] if error_message else None
                    }
                )
                session.commit()
        except Exception as db_err:
            audit_logger.warning(f"Failed to write GDPR audit log to database: {db_err}")

        await cls.log_event(event)


# Singleton instance
audit_service = AuditService()
