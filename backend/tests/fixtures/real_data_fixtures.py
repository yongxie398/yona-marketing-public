"""
Real Data Fixtures for Checkout Abandoned Campaign Tests

This module provides fixtures that query actual data from the database
for store c0bd2655-f86e-4441-bf59-a7080e72f3e5.

All functions retrieve real customer, product, event, and campaign data
to ensure tests run with actual fundamental data rather than mocks.
"""

from typing import List, Dict, Any, Optional
from sqlalchemy import text
from sqlalchemy.orm import Session


STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"


def get_real_customers(db_session: Session, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Retrieve real customer records from the customers table.
    
    Args:
        db_session: Database session
        limit: Maximum number of customers to retrieve
        
    Returns:
        List of customer dictionaries with id, email, first_name, etc.
    """
    result = db_session.execute(text("""
        SELECT id, external_customer_id, email, first_name, last_name, email_opt_in, created_at
        FROM customers
        WHERE store_id = :store_id
        AND email_opt_in = true
        LIMIT :limit
    """), {"store_id": STORE_ID, "limit": limit})
    
    customers = [dict(row) for row in result]
    return customers


def get_real_products(db_session: Session, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Retrieve real product data from the ai_contexts table.
    
    Args:
        db_session: Database session
        limit: Maximum number of products to retrieve
        
    Returns:
        List of product dictionaries with id, title, price, image_url, etc.
    """
    result = db_session.execute(text("""
        SELECT id, context_type, context_data, created_at, updated_at
        FROM ai_contexts
        WHERE store_id = :store_id
        AND context_type = 'product'
        LIMIT :limit
    """), {"store_id": STORE_ID, "limit": limit})
    
    products = []
    for row in result:
        context_data = row['context_data']
        # Handle both JSONB and dict formats
        if isinstance(context_data, str):
            import json
            context_data = json.loads(context_data)
        
        # Extract image URL from various possible fields
        image_url = None
        if 'image_url' in context_data:
            image_url = context_data['image_url']
        elif 'images' in context_data and isinstance(context_data['images'], list):
            image_url = context_data['images'][0].get('src') if context_data['images'] else None
        
        products.append({
            'id': row['id'],
            'title': context_data.get('title') or context_data.get('name', 'Unknown Product'),
            'price': context_data.get('price', '0.00'),
            'image_url': image_url or 'https://via.placeholder.com/300',
            'product_type': context_data.get('product_type', ''),
            'description': context_data.get('description', ''),
            'context_data': context_data
        })
    
    return products


def get_real_checkout_events(db_session: Session, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Retrieve real checkout events from the unified_events table.
    
    Args:
        db_session: Database session
        limit: Maximum number of events to retrieve
        
    Returns:
        List of checkout event dictionaries
    """
    result = db_session.execute(text("""
        SELECT id, event_type, customer_id, payload, occurred_at, created_at
        FROM unified_events
        WHERE store_id = :store_id
        AND event_type = 'checkout_started'
        AND payload->>'abandoned_checkout_url' IS NOT NULL
        AND payload->'line_items' IS NOT NULL
        ORDER BY occurred_at DESC
        LIMIT :limit
    """), {"store_id": STORE_ID, "limit": limit})
    
    events = []
    for row in result:
        event = dict(row)
        # Parse JSONB payload if needed
        if isinstance(event['payload'], str):
            import json
            event['payload'] = json.loads(event['payload'])
        events.append(event)
    
    return events


def get_real_pending_campaigns(db_session: Session, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Retrieve real pending campaigns from the campaign_execution table.
    
    Args:
        db_session: Database session
        limit: Maximum number of campaigns to retrieve
        
    Returns:
        List of pending campaign dictionaries
    """
    result = db_session.execute(text("""
        SELECT id, campaign_type, customer_id, store_id, status, scheduled_at, decision, created_at
        FROM campaign_execution
        WHERE store_id = :store_id
        AND status = 'pending'
        LIMIT :limit
    """), {"store_id": STORE_ID, "limit": limit})
    
    campaigns = []
    for row in result:
        campaign = dict(row)
        # Parse JSONB decision if needed
        if campaign.get('decision') and isinstance(campaign['decision'], str):
            import json
            campaign['decision'] = json.loads(campaign['decision'])
        campaigns.append(campaign)
    
    return campaigns


def get_real_emails(db_session: Session, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Retrieve real emails from the messages table joined with customers.
    
    Args:
        db_session: Database session
        limit: Maximum number of emails to retrieve
        
    Returns:
        List of email dictionaries with customer info
    """
    result = db_session.execute(text("""
        SELECT m.id, m.subject, m.content, m.customer_id, m.status, m.sent_at, m.created_at,
               c.first_name, c.email as customer_email
        FROM messages m
        JOIN customers c ON m.customer_id = c.id
        WHERE m.store_id = :store_id
        AND m.channel = 'email'
        ORDER BY m.created_at DESC
        LIMIT :limit
    """), {"store_id": STORE_ID, "limit": limit})
    
    emails = [dict(row) for row in result]
    return emails


def get_store_config(db_session: Session) -> Dict[str, Any]:
    """
    Retrieve store configuration from the stores table.
    
    Args:
        db_session: Database session
        
    Returns:
        Store configuration dictionary
    """
    result = db_session.execute(text("""
        SELECT id, name, domain, brand_tone, status, campaign_delay_settings, from_email
        FROM stores
        WHERE id = :store_id
    """), {"store_id": STORE_ID})
    
    row = result.fetchone()
    if row:
        store = dict(row)
        # Parse JSONB campaign_delay_settings if needed
        if store.get('campaign_delay_settings') and isinstance(store['campaign_delay_settings'], str):
            import json
            store['campaign_delay_settings'] = json.loads(store['campaign_delay_settings'])
        return store
    return {}


def get_store_templates(db_session: Session, campaign_type: str = 'checkout_abandonment') -> List[Dict[str, Any]]:
    """
    Retrieve content templates for the store.
    
    Args:
        db_session: Database session
        campaign_type: Type of campaign template to retrieve
        
    Returns:
        List of template dictionaries
    """
    result = db_session.execute(text("""
        SELECT template_type, brand_voice, subject_tpl, body_tpl, created_at, updated_at
        FROM content_templates
        WHERE store_id = :store_id
        AND template_type = :campaign_type
    """), {"store_id": STORE_ID, "campaign_type": campaign_type})
    
    templates = [dict(row) for row in result]
    return templates


def get_store_ai_prompts(db_session: Session, campaign_type: str = 'checkout_abandonment') -> List[Dict[str, Any]]:
    """
    Retrieve AI prompt templates for the store.
    
    Args:
        db_session: Database session
        campaign_type: Type of campaign prompt to retrieve
        
    Returns:
        List of AI prompt dictionaries
    """
    result = db_session.execute(text("""
        SELECT campaign_type, brand_voice, system_prompt, user_template, created_at, updated_at
        FROM ai_prompt_templates
        WHERE campaign_type = :campaign_type
    """), {"campaign_type": campaign_type})
    
    prompts = [dict(row) for row in result]
    return prompts


def get_real_campaign_triggers(db_session: Session, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Retrieve real campaign triggers from the campaign_triggers table.
    
    Args:
        db_session: Database session
        limit: Maximum number of triggers to retrieve
        
    Returns:
        List of trigger dictionaries
    """
    result = db_session.execute(text("""
        SELECT id, customer_id, event_type, campaign_type, triggered_at, cooldown_until, status
        FROM campaign_triggers
        WHERE store_id = :store_id
        AND event_type = 'checkout_started'
        ORDER BY triggered_at DESC
        LIMIT :limit
    """), {"store_id": STORE_ID, "limit": limit})
    
    triggers = [dict(row) for row in result]
    return triggers


def get_real_checkout_urls(db_session: Session, limit: int = 10) -> List[str]:
    """
    Retrieve real checkout URLs from the unified_events table.
    
    Args:
        db_session: Database session
        limit: Maximum number of URLs to retrieve
        
    Returns:
        List of checkout URL strings
    """
    result = db_session.execute(text("""
        SELECT DISTINCT payload->>'abandoned_checkout_url' as url
        FROM unified_events
        WHERE store_id = :store_id
        AND event_type = 'checkout_started'
        AND payload->>'abandoned_checkout_url' IS NOT NULL
        LIMIT :limit
    """), {"store_id": STORE_ID, "limit": limit})
    
    urls = [row['url'] for row in result if row['url']]
    return urls


def verify_store_has_data(db_session: Session) -> Dict[str, bool]:
    """
    Verify that store c0bd2655 has all required data for testing.
    
    Args:
        db_session: Database session
        
    Returns:
        Dictionary with verification results for each data type
    """
    results = {}
    
    # Check store exists
    store = get_store_config(db_session)
    results['store_exists'] = bool(store)
    
    # Check customers
    customers = get_real_customers(db_session, limit=1)
    results['has_customers'] = len(customers) > 0
    
    # Check products
    products = get_real_products(db_session, limit=1)
    results['has_products'] = len(products) > 0
    
    # Check events
    events = get_real_checkout_events(db_session, limit=1)
    results['has_checkout_events'] = len(events) > 0
    
    # Check templates
    templates = get_store_templates(db_session)
    results['has_templates'] = len(templates) > 0
    
    # Check AI prompts
    prompts = get_store_ai_prompts(db_session)
    results['has_ai_prompts'] = len(prompts) > 0
    
    return results
