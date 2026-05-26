"""
Fixtures package for tests.
"""

from .real_data_fixtures import (
    get_real_customers,
    get_real_products,
    get_real_checkout_events,
    get_real_pending_campaigns,
    get_real_emails,
    get_store_config,
    get_store_templates,
    get_store_ai_prompts,
    get_real_campaign_triggers,
    get_real_checkout_urls,
    verify_store_has_data,
    STORE_ID,
)

__all__ = [
    'get_real_customers',
    'get_real_products',
    'get_real_checkout_events',
    'get_real_pending_campaigns',
    'get_real_emails',
    'get_store_config',
    'get_store_templates',
    'get_store_ai_prompts',
    'get_real_campaign_triggers',
    'get_real_checkout_urls',
    'verify_store_has_data',
    'STORE_ID',
]
