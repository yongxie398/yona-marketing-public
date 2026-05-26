"""Test billing service import"""
try:
    from app.services.billing_service import BillingService
    print("BillingService import: OK")
except Exception as e:
    print(f"BillingService import error: {e}")

try:
    from app.models.billing import Plan, Subscription
    print("Billing models import: OK")
except Exception as e:
    print(f"Billing models import error: {e}")

try:
    from app.api.v1.endpoints.billing import router
    print("Billing router import: OK")
except Exception as e:
    print(f"Billing router import error: {e}")
