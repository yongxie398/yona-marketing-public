"""Billing-related constants for the AI Revenue Agent"""

from app.core.config import settings

# Free tier configuration
# Default free tier amount in USD (can be overridden via environment variable)
FREE_TIER_AMOUNT = getattr(settings, 'FREE_TIER_AMOUNT', 200.0)
STARTER_FREE_TIER_AMOUNT = 200.0  # Alias for upgrade calculator

# Attribution window in days
ATTRIBUTION_WINDOW_DAYS = 7

# Fee percentages by plan slug
PLAN_FEES = {
    'starter': 2.5,
    'growth': 1.5
}

# Plan Prices (V1 Pricing)
STARTER_PRICE_MONTHLY = 0.00
GROWTH_PRICE_MONTHLY = 29.00

# Revenue Share Percentages
STARTER_REVENUE_SHARE = 2.5
GROWTH_REVENUE_SHARE = 1.5

# AI Message Limits
STARTER_AI_MESSAGE_LIMIT = 500
GROWTH_AI_MESSAGE_LIMIT = None  # Unlimited

# Break-Even Threshold for Upgrade Nudge
UPGRADE_NUDGE_THRESHOLD = 3000.00

# First month free eligibility in days
FIRST_MONTH_FREE_DAYS = 30

# Plan free tier configuration
# This should match the database values in plans table
PLAN_FREE_TIER_CONFIG = {
    'starter': {
        'has_free_tier': True,
        'free_tier_amount': 200.0
    },
    'growth': {
        'has_free_tier': False,
        'free_tier_amount': 0.0
    }
}

# Feature Availability (V1)
PLAN_FEATURES = {
    'starter': {
        'ab_testing': False,
        'advanced_analytics': False,
        'priority_support': False,
        'ai_personalization': True,
        'browse_abandonment': False,
        're_engagement': False,
    },
    'growth': {
        'ab_testing': True,
        'advanced_analytics': True,
        'priority_support': True,
        'ai_personalization': True,
        'browse_abandonment': True,
        're_engagement': True,
    }
}

PLAN_CAPPED_AMOUNTS = {
    'starter': 500.00,
    'growth': 1000.00,
}


def get_plan_free_tier_config(plan_slug: str) -> dict:
    """Get free tier configuration for a plan.
    
    Args:
        plan_slug: The plan slug (e.g., 'starter', 'growth')
        
    Returns:
        Dict with has_free_tier and free_tier_amount
    """
    return PLAN_FREE_TIER_CONFIG.get(plan_slug.lower(), {
        'has_free_tier': False,
        'free_tier_amount': 0.0
    })


def get_plan_features(plan_slug: str) -> dict:
    """Get feature availability for a plan.
    
    Args:
        plan_slug: The plan slug (e.g., 'starter', 'growth')
        
    Returns:
        Dict with feature flags
    """
    return PLAN_FEATURES.get(plan_slug.lower(), PLAN_FEATURES['starter'])


def get_plan_capped_amount(plan_slug: str) -> float:
    """Get the capped amount for a plan.
    
    Args:
        plan_slug: The plan slug (e.g., 'starter', 'growth')
        
    Returns:
        The capped amount in USD
    """
    return PLAN_CAPPED_AMOUNTS.get(plan_slug.lower(), 500.00)
