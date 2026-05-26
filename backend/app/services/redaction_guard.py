import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class RedactedCustomerError(Exception):
    def __init__(self, customer_id: Optional[str] = None):
        msg = f"Customer {customer_id} has been redacted under GDPR" if customer_id else "Customer has been redacted under GDPR"
        super().__init__(msg)
        self.customer_id = customer_id


class RedactionGuard:
    @staticmethod
    def is_redacted(customer_data: Dict[str, Any]) -> bool:
        if not customer_data:
            return False
        return bool(customer_data.get("redacted_at"))

    @staticmethod
    def check_and_raise(customer_data: Dict[str, Any]):
        if RedactionGuard.is_redacted(customer_data):
            raise RedactedCustomerError(customer_data.get("id"))

    @staticmethod
    def is_customer_object_redacted(customer) -> bool:
        if customer is None:
            return False
        redacted_at = getattr(customer, 'redacted_at', None)
        return bool(redacted_at)

    @staticmethod
    def sanitize_for_display(customer_data: Dict[str, Any]) -> Dict[str, Any]:
        if not customer_data or not RedactionGuard.is_redacted(customer_data):
            return customer_data
        return {
            "id": customer_data.get("id"),
            "email": "redacted@deleted.local",
            "first_name": "Redacted",
            "last_name": "Redacted",
            "phone": None,
            "email_opt_in": False,
            "sms_opt_in": False,
            "redacted_at": customer_data.get("redacted_at"),
        }
