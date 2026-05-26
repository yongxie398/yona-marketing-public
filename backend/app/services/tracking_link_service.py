"""
Tracking Link Service for Post-Purchase Campaign V1.1

This service handles:
1. Creating tracking links for all email CTAs (order URL, recommendations, review)
2. Logging click events with detailed metadata
3. Supporting revenue attribution
4. Integration with recommendation system

Key Changes from V1.0:
- All links go through tracking gateway
- Structured recommendation block with tracked links
- Attribution logic for revenue tracking
"""

import logging
import json
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from uuid import UUID, uuid4
from urllib.parse import urlencode, urlparse, urlunparse

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.core.config import settings
from app.services.tracking_token_service import tracking_token_service
from app.services.message_builders.base import build_product_url

logger = logging.getLogger(__name__)


class TrackingLinkService:
    """
    Service for creating and managing tracking links in emails.
    
    This service creates trackable URLs that:
    1. Route through our tracking endpoint
    2. Log click events
    3. Redirect to original destination with UTM params
    """
    
    def __init__(self):
        self.base_url = settings.BASE_URL.rstrip('/')
        logger.info(f"TrackingLinkService initialized with base URL: {self.base_url}")
    
    async def create_tracking_link(
        self,
        store_id: UUID,
        email_id: UUID,
        customer_id: UUID,
        campaign_type: str,
        target_url: str,
        link_type: str = "order",
        product_id: Optional[str] = None,
        product_title: Optional[str] = None,
        product_image: Optional[str] = None,
        product_price: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create a tracking link and store metadata in database.
        
        Args:
            store_id: Store UUID
            email_id: Email/message UUID
            customer_id: Customer UUID
            campaign_type: Type of campaign (post_purchase, cart_abandonment, etc.)
            target_url: Original URL to redirect to
            link_type: Type of link (order, product, review, recommendation)
            product_id: Product ID (for recommendation links)
            product_title: Product title (for recommendation links)
            product_image: Product image URL (for recommendation links)
            product_price: Product price (for recommendation links)
            
        Returns:
            Dict with tracking_link_id and tracking_url
        """
        tracking_link_id = uuid4()
        
        # Generate tracking token using existing service
        tracking_token = tracking_token_service.generate_token(
            store_id=store_id,
            customer_id=customer_id,
            message_id=email_id,
            campaign_type=campaign_type,
            original_url=target_url
        )
        
        # Build tracking URL
        tracking_url = f"{self.base_url}/click/{tracking_token}"
        
        # Store tracking link metadata
        try:
            with Session(engine) as session:
                # Store additional metadata as JSON for flexibility
                metadata = {
                    "product_title": product_title,
                    "product_image": product_image,
                    "product_price": product_price
                }
                
                session.execute(
                    text("""
                        INSERT INTO tracking_links (
                            id, store_id, email_id, customer_id, campaign_type,
                            product_id, target_url, link_type, tracking_token,
                            metadata, created_at
                        ) VALUES (
                            :id, :store_id, :email_id, :customer_id, :campaign_type,
                            :product_id, :target_url, :link_type, :tracking_token,
                            :metadata, NOW()
                        )
                    """),
                    {
                        "id": str(tracking_link_id),
                        "store_id": str(store_id),
                        "email_id": str(email_id),
                        "customer_id": str(customer_id),
                        "campaign_type": campaign_type,
                        "product_id": product_id,
                        "target_url": target_url,
                        "link_type": link_type,
                        "tracking_token": tracking_token,
                        "metadata": json.dumps(metadata) if any(metadata.values()) else None
                    }
                )
                session.commit()
                
                logger.info(f"Created tracking link {tracking_link_id} for {link_type}: {target_url[:60]}...")
                
        except Exception as e:
            logger.error(f"Failed to store tracking link: {e}")
            # Continue even if storage fails - link will still work
        
        return {
            "tracking_link_id": tracking_link_id,
            "tracking_url": tracking_url,
            "tracking_token": tracking_token,
            "target_url": target_url
        }
    
    async def create_order_tracking_link(
        self,
        store_id: UUID,
        email_id: UUID,
        customer_id: UUID,
        campaign_type: str,
        order_url: str
    ) -> Dict[str, Any]:
        """
        Create tracking link for "View Your Order" CTA.
        
        This is the primary CTA in post-purchase emails.
        """
        return await self.create_tracking_link(
            store_id=store_id,
            email_id=email_id,
            customer_id=customer_id,
            campaign_type=campaign_type,
            target_url=order_url,
            link_type="order"
        )
    
    async def create_recommendation_tracking_links(
        self,
        store_id: UUID,
        email_id: UUID,
        customer_id: UUID,
        campaign_type: str,
        recommendations: List[Dict[str, Any]],
        store_domain: str
    ) -> List[Dict[str, Any]]:
        """
        Create tracking links for product recommendations.
        
        Args:
            recommendations: List of product dicts with id, title, handle, image_url, price
            store_domain: Store domain for building product URLs
            
        Returns:
            List of recommendation dicts with tracking_url added
        """
        tracked_recommendations = []
        
        for rec in recommendations:
            product_id = str(rec.get('id', ''))
            handle = rec.get('handle', '')
            title = rec.get('title', '')
            image_url = rec.get('image_url', '')
            price = rec.get('price', '')
            
            # Build product URL
            product_url = build_product_url(store_domain, handle)
            
            # Create tracking link
            tracking_result = await self.create_tracking_link(
                store_id=store_id,
                email_id=email_id,
                customer_id=customer_id,
                campaign_type=campaign_type,
                target_url=product_url,
                link_type="recommendation",
                product_id=product_id,
                product_title=title,
                product_image=image_url,
                product_price=price
            )
            
            tracked_recommendations.append({
                **rec,
                "tracking_url": tracking_result["tracking_url"],
                "tracking_link_id": tracking_result["tracking_link_id"]
            })
        
        logger.info(f"Created {len(tracked_recommendations)} recommendation tracking links")
        return tracked_recommendations
    
    async def create_review_tracking_link(
        self,
        store_id: UUID,
        email_id: UUID,
        customer_id: UUID,
        campaign_type: str,
        review_url: str
    ) -> Optional[Dict[str, Any]]:
        """
        Create tracking link for review CTA.
        
        Returns None if no review URL is configured.
        """
        if not review_url or review_url == "#":
            return None
            
        return await self.create_tracking_link(
            store_id=store_id,
            email_id=email_id,
            customer_id=customer_id,
            campaign_type=campaign_type,
            target_url=review_url,
            link_type="review"
        )
    
    async def log_click_event(
        self,
        tracking_token: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        referrer: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Log a click event when a tracking link is clicked.
        
        Args:
            tracking_token: The tracking token from the URL
            ip_address: Client IP address
            user_agent: Client user agent
            referrer: Referrer URL
            
        Returns:
            Dict with click event details or None if failed
        """
        try:
            # Validate token first
            payload = tracking_token_service.validate_token(tracking_token)
            if not payload:
                logger.warning(f"Invalid tracking token: {tracking_token[:50]}...")
                return None
            
            click_event_id = uuid4()
            clicked_at = datetime.now(timezone.utc)
            
            with Session(engine) as session:
                # Insert click event
                session.execute(
                    text("""
                        INSERT INTO click_events (
                            id, tracking_token, store_id, customer_id, email_id,
                            campaign_type, target_url, clicked_at,
                            ip_address, user_agent, referrer
                        ) VALUES (
                            :id, :tracking_token, :store_id, :customer_id, :email_id,
                            :campaign_type, :target_url, :clicked_at,
                            :ip_address, :user_agent, :referrer
                        )
                    """),
                    {
                        "id": str(click_event_id),
                        "tracking_token": tracking_token,
                        "store_id": payload.store_id,
                        "customer_id": payload.customer_id,
                        "email_id": payload.message_id,
                        "campaign_type": payload.campaign_type,
                        "target_url": payload.original_url,
                        "clicked_at": clicked_at,
                        "ip_address": ip_address,
                        "user_agent": user_agent,
                        "referrer": referrer
                    }
                )
                
                # Update message status to clicked
                session.execute(
                    text("""
                        UPDATE messages 
                        SET clicked_at = :clicked_at,
                            status = 'clicked'
                        WHERE id = :message_id
                    """),
                    {
                        "clicked_at": clicked_at,
                        "message_id": payload.message_id
                    }
                )
                
                session.commit()
                
                logger.info(f"Logged click event {click_event_id} for message {payload.message_id}")
                
                return {
                    "click_event_id": click_event_id,
                    "store_id": payload.store_id,
                    "customer_id": payload.customer_id,
                    "email_id": payload.message_id,
                    "campaign_type": payload.campaign_type,
                    "target_url": payload.original_url,
                    "clicked_at": clicked_at
                }
                
        except Exception as e:
            logger.error(f"Failed to log click event: {e}")
            return None
    
    async def get_click_events_for_customer(
        self,
        customer_id: UUID,
        days: int = 7
    ) -> List[Dict[str, Any]]:
        """
        Get recent click events for a customer.
        
        Used for attribution logic - find clicks within attribution window.
        """
        try:
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        SELECT 
                            ce.id, ce.tracking_token, ce.campaign_type,
                            ce.target_url, ce.clicked_at, ce.email_id
                        FROM click_events ce
                        WHERE ce.customer_id = :customer_id
                          AND ce.clicked_at >= NOW() - INTERVAL ':days days'
                        ORDER BY ce.clicked_at DESC
                    """),
                    {
                        "customer_id": str(customer_id),
                        "days": days
                    }
                )
                
                rows = result.fetchall()
                return [
                    {
                        "id": str(row[0]),
                        "tracking_token": row[1],
                        "campaign_type": row[2],
                        "target_url": row[3],
                        "clicked_at": row[4],
                        "email_id": str(row[5]) if row[5] else None
                    }
                    for row in rows
                ]
                
        except Exception as e:
            logger.error(f"Failed to get click events: {e}")
            return []
    
    async def get_tracking_metrics(
        self,
        store_id: UUID,
        campaign_type: Optional[str] = None,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Get tracking metrics for dashboard.
        
        Returns:
            Dict with emails_sent, emails_clicked, ctr, attributed_revenue
        """
        try:
            with Session(engine) as session:
                # Base query conditions
                campaign_filter = "AND m.campaign_type = :campaign_type" if campaign_type else ""
                
                # Get emails sent count
                sent_result = session.execute(
                    text(f"""
                        SELECT COUNT(*) 
                        FROM messages m
                        WHERE m.store_id = :store_id
                          AND m.sent_at >= NOW() - INTERVAL ':days days'
                          {campaign_filter}
                    """),
                    {
                        "store_id": str(store_id),
                        "days": days,
                        "campaign_type": campaign_type
                    } if campaign_type else {
                        "store_id": str(store_id),
                        "days": days
                    }
                )
                emails_sent = sent_result.scalar() or 0
                
                # Get emails clicked count
                clicked_result = session.execute(
                    text(f"""
                        SELECT COUNT(DISTINCT m.id)
                        FROM messages m
                        WHERE m.store_id = :store_id
                          AND m.clicked_at IS NOT NULL
                          AND m.sent_at >= NOW() - INTERVAL ':days days'
                          {campaign_filter}
                    """),
                    {
                        "store_id": str(store_id),
                        "days": days,
                        "campaign_type": campaign_type
                    } if campaign_type else {
                        "store_id": str(store_id),
                        "days": days
                    }
                )
                emails_clicked = clicked_result.scalar() or 0
                
                # Get attributed revenue
                revenue_result = session.execute(
                    text(f"""
                        SELECT COALESCE(SUM(ae.order_amount), 0)
                        FROM attribution_events ae
                        WHERE ae.store_id = :store_id
                          AND ae.attributed_at >= NOW() - INTERVAL ':days days'
                          {campaign_filter.replace('m.campaign_type', 'ae.campaign_type')}
                    """),
                    {
                        "store_id": str(store_id),
                        "days": days,
                        "campaign_type": campaign_type
                    } if campaign_type else {
                        "store_id": str(store_id),
                        "days": days
                    }
                )
                attributed_revenue = revenue_result.scalar() or 0
                
                # Calculate CTR
                ctr = (emails_clicked / emails_sent * 100) if emails_sent > 0 else 0
                
                return {
                    "store_id": str(store_id),
                    "campaign_type": campaign_type or "all",
                    "period_days": days,
                    "emails_sent": emails_sent,
                    "emails_clicked": emails_clicked,
                    "ctr_percentage": round(ctr, 2),
                    "attributed_revenue": float(attributed_revenue),
                    "conversions": 0  # Will be populated from attribution_events
                }
                
        except Exception as e:
            logger.error(f"Failed to get tracking metrics: {e}")
            return {
                "store_id": str(store_id),
                "campaign_type": campaign_type or "all",
                "period_days": days,
                "emails_sent": 0,
                "emails_clicked": 0,
                "ctr_percentage": 0,
                "attributed_revenue": 0,
                "conversions": 0
            }


# Singleton instance
tracking_link_service = TrackingLinkService()
