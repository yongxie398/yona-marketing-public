"""Product View Session Tracker

Tracks unique products viewed per session per customer for browse abandonment campaigns.
Implements 1-hour session window for tracking product views.

Logic:
- Session window: 1 hour of inactivity
- Tracks unique products viewed per session
- Session cleared when user adds to cart
- Used for browse abandonment campaign triggers
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import engine
import logging
import json

logger = logging.getLogger(__name__)


class ProductViewSessionTracker:
    """
    Product View Session Tracker Service
    
    Manages customer browsing sessions to track unique products viewed.
    Used to trigger browse abandonment campaigns.
    """
    
    # Session window: 1 hour of inactivity
    SESSION_WINDOW_MINUTES = 60
    
    @staticmethod
    def _get_session_window() -> timedelta:
        """Get the session window duration."""
        return timedelta(minutes=ProductViewSessionTracker.SESSION_WINDOW_MINUTES)
    
    @staticmethod
    async def get_or_create_session(
        customer_id: UUID,
        store_id: UUID
    ) -> Dict[str, Any]:
        """
        Get existing active session or create a new one.
        
        A session is considered active if last_activity_at is within SESSION_WINDOW_MINUTES.
        
        Args:
            customer_id: The customer's unique ID
            store_id: The store's unique ID
            
        Returns:
            Session data dictionary
        """
        with Session(engine) as session:
            try:
                # Calculate session cutoff time
                cutoff_time = datetime.utcnow() - ProductViewSessionTracker._get_session_window()
                
                # Try to find existing active session
                result = session.execute(
                    text("""
                        SELECT id, customer_id, store_id, session_started_at, 
                               last_activity_at, product_ids
                        FROM product_view_sessions
                        WHERE customer_id = :customer_id
                        AND store_id = :store_id
                        AND last_activity_at >= :cutoff_time
                        ORDER BY last_activity_at DESC
                        LIMIT 1
                    """),
                    {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id),
                        "cutoff_time": cutoff_time
                    }
                )
                
                row = result.fetchone()
                
                if row:
                    # Existing session found
                    session_data = {
                        "id": str(row[0]),
                        "customer_id": str(row[1]),
                        "store_id": str(row[2]),
                        "session_started_at": row[3],
                        "last_activity_at": row[4],
                        "product_ids": row[5] if isinstance(row[5], list) else json.loads(row[5]) if row[5] else []
                    }
                    logger.debug(f"Found existing session {session_data['id']} for customer {customer_id}")
                    return session_data
                
                # No active session - create new one
                return await ProductViewSessionTracker._create_new_session(
                    customer_id, store_id, session
                )
                
            except Exception as e:
                logger.error(f"Error getting or creating session for customer {customer_id}: {str(e)}")
                raise
    
    @staticmethod
    async def _create_new_session(
        customer_id: UUID,
        store_id: UUID,
        db_session: Session
    ) -> Dict[str, Any]:
        """
        Create a new product view session.
        
        Args:
            customer_id: The customer's unique ID
            store_id: The store's unique ID
            db_session: SQLAlchemy session
            
        Returns:
            New session data dictionary
        """
        try:
            now = datetime.utcnow()
            result = db_session.execute(
                text("""
                    INSERT INTO product_view_sessions 
                    (id, customer_id, store_id, session_started_at, last_activity_at, product_ids)
                    VALUES 
                    (gen_random_uuid(), :customer_id, :store_id, :session_started_at, :last_activity_at, :product_ids)
                    RETURNING id, customer_id, store_id, session_started_at, last_activity_at, product_ids
                """),
                {
                    "customer_id": str(customer_id),
                    "store_id": str(store_id),
                    "session_started_at": now,
                    "last_activity_at": now,
                    "product_ids": json.dumps([])
                }
            )
            
            row = result.fetchone()
            db_session.commit()
            
            session_data = {
                "id": str(row[0]),
                "customer_id": str(row[1]),
                "store_id": str(row[2]),
                "session_started_at": row[3],
                "last_activity_at": row[4],
                "product_ids": []
            }
            
            logger.debug(f"Created new session {session_data['id']} for customer {customer_id}")
            return session_data
            
        except Exception as e:
            db_session.rollback()
            logger.error(f"Error creating new session for customer {customer_id}: {str(e)}")
            raise
    
    @staticmethod
    async def add_product_view(
        customer_id: UUID,
        store_id: UUID,
        product_id: str
    ) -> Dict[str, Any]:
        """
        Add a product view to the customer's session.
        
        If the product is already in the session, only updates last_activity_at.
        If the product is new, adds it to the product_ids list.
        
        Args:
            customer_id: The customer's unique ID
            store_id: The store's unique ID
            product_id: The product ID that was viewed
            
        Returns:
            Updated session data with current product count
        """
        with Session(engine) as session:
            try:
                # Get or create active session
                session_data = await ProductViewSessionTracker.get_or_create_session(
                    customer_id, store_id
                )
                
                session_id = session_data["id"]
                product_ids = session_data["product_ids"]
                
                # Check if product is already in session
                is_new_product = product_id not in product_ids
                
                if is_new_product:
                    # Add new product to the list
                    product_ids.append(product_id)
                    logger.debug(f"Adding new product {product_id} to session {session_id}")
                else:
                    logger.debug(f"Product {product_id} already in session {session_id}")
                
                # Update session with new product and activity time
                now = datetime.utcnow()
                session.execute(
                    text("""
                        UPDATE product_view_sessions
                        SET product_ids = :product_ids,
                            last_activity_at = :last_activity_at
                        WHERE id = :session_id
                    """),
                    {
                        "session_id": session_id,
                        "product_ids": json.dumps(product_ids),
                        "last_activity_at": now
                    }
                )
                session.commit()
                
                # Return updated session info
                result = {
                    "session_id": session_id,
                    "customer_id": str(customer_id),
                    "store_id": str(store_id),
                    "product_id": product_id,
                    "is_new_product": is_new_product,
                    "total_products_viewed": len(product_ids),
                    "product_ids": product_ids,
                    "session_started_at": session_data["session_started_at"],
                    "last_activity_at": now
                }
                
                logger.info(
                    f"Product view recorded: customer={customer_id}, product={product_id}, "
                    f"session_products={len(product_ids)}, is_new={is_new_product}"
                )
                
                return result
                
            except Exception as e:
                session.rollback()
                logger.error(
                    f"Error adding product view for customer {customer_id}, "
                    f"product {product_id}: {str(e)}"
                )
                raise
    
    @staticmethod
    async def get_session_product_count(
        customer_id: UUID,
        store_id: UUID
    ) -> int:
        """
        Get the count of unique products viewed in the current active session.
        
        Args:
            customer_id: The customer's unique ID
            store_id: The store's unique ID
            
        Returns:
            Number of unique products viewed in current session (0 if no active session)
        """
        with Session(engine) as session:
            try:
                cutoff_time = datetime.utcnow() - ProductViewSessionTracker._get_session_window()
                
                result = session.execute(
                    text("""
                        SELECT product_ids
                        FROM product_view_sessions
                        WHERE customer_id = :customer_id
                        AND store_id = :store_id
                        AND last_activity_at >= :cutoff_time
                        ORDER BY last_activity_at DESC
                        LIMIT 1
                    """),
                    {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id),
                        "cutoff_time": cutoff_time
                    }
                )
                
                row = result.fetchone()
                
                if not row:
                    logger.debug(f"No active session found for customer {customer_id}")
                    return 0
                
                product_ids = row[0] if isinstance(row[0], list) else json.loads(row[0]) if row[0] else []
                count = len(product_ids)
                
                logger.debug(f"Session product count for customer {customer_id}: {count}")
                return count
                
            except Exception as e:
                logger.error(f"Error getting session product count for customer {customer_id}: {str(e)}")
                return 0
    
    @staticmethod
    async def clear_session(
        customer_id: UUID,
        store_id: UUID
    ) -> Dict[str, Any]:
        """
        Clear the product view session for a customer.
        
        Called when user adds to cart or completes a purchase.
        Removes the active session from the database.
        
        Args:
            customer_id: The customer's unique ID
            store_id: The store's unique ID
            
        Returns:
            Result dictionary with status and cleared session info
        """
        with Session(engine) as session:
            try:
                # First get the session to return info about what was cleared
                cutoff_time = datetime.utcnow() - ProductViewSessionTracker._get_session_window()
                
                result = session.execute(
                    text("""
                        SELECT id, product_ids, session_started_at, last_activity_at
                        FROM product_view_sessions
                        WHERE customer_id = :customer_id
                        AND store_id = :store_id
                        AND last_activity_at >= :cutoff_time
                        ORDER BY last_activity_at DESC
                        LIMIT 1
                    """),
                    {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id),
                        "cutoff_time": cutoff_time
                    }
                )
                
                row = result.fetchone()
                
                if not row:
                    logger.debug(f"No active session to clear for customer {customer_id}")
                    return {
                        "status": "no_session",
                        "customer_id": str(customer_id),
                        "store_id": str(store_id),
                        "message": "No active session found"
                    }
                
                session_id = str(row[0])
                product_ids = row[1] if isinstance(row[1], list) else json.loads(row[1]) if row[1] else []
                session_started_at = row[2]
                last_activity_at = row[3]
                
                # Delete the session
                session.execute(
                    text("""
                        DELETE FROM product_view_sessions
                        WHERE id = :session_id
                    """),
                    {"session_id": session_id}
                )
                session.commit()
                
                result_data = {
                    "status": "cleared",
                    "session_id": session_id,
                    "customer_id": str(customer_id),
                    "store_id": str(store_id),
                    "products_viewed": len(product_ids),
                    "product_ids": product_ids,
                    "session_started_at": session_started_at,
                    "last_activity_at": last_activity_at,
                    "session_duration_minutes": (
                        (last_activity_at - session_started_at).total_seconds() / 60
                        if session_started_at and last_activity_at else 0
                    )
                }
                
                logger.info(
                    f"Session cleared: customer={customer_id}, session={session_id}, "
                    f"products_viewed={len(product_ids)}"
                )
                
                return result_data
                
            except Exception as e:
                session.rollback()
                logger.error(f"Error clearing session for customer {customer_id}: {str(e)}")
                raise
    
    @staticmethod
    async def get_session_details(
        customer_id: UUID,
        store_id: UUID
    ) -> Optional[Dict[str, Any]]:
        """
        Get full details of the current active session.
        
        Args:
            customer_id: The customer's unique ID
            store_id: The store's unique ID
            
        Returns:
            Session details dictionary or None if no active session
        """
        with Session(engine) as session:
            try:
                cutoff_time = datetime.utcnow() - ProductViewSessionTracker._get_session_window()
                
                result = session.execute(
                    text("""
                        SELECT id, customer_id, store_id, session_started_at, 
                               last_activity_at, product_ids
                        FROM product_view_sessions
                        WHERE customer_id = :customer_id
                        AND store_id = :store_id
                        AND last_activity_at >= :cutoff_time
                        ORDER BY last_activity_at DESC
                        LIMIT 1
                    """),
                    {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id),
                        "cutoff_time": cutoff_time
                    }
                )
                
                row = result.fetchone()
                
                if not row:
                    return None
                
                product_ids = row[5] if isinstance(row[5], list) else json.loads(row[5]) if row[5] else []
                session_started_at = row[3]
                last_activity_at = row[4]
                
                return {
                    "id": str(row[0]),
                    "customer_id": str(row[1]),
                    "store_id": str(row[2]),
                    "session_started_at": session_started_at,
                    "last_activity_at": last_activity_at,
                    "product_ids": product_ids,
                    "product_count": len(product_ids),
                    "session_duration_minutes": (
                        (last_activity_at - session_started_at).total_seconds() / 60
                        if session_started_at and last_activity_at else 0
                    ),
                    "time_since_last_activity_minutes": (
                        (datetime.utcnow() - last_activity_at).total_seconds() / 60
                        if last_activity_at else None
                    )
                }
                
            except Exception as e:
                logger.error(f"Error getting session details for customer {customer_id}: {str(e)}")
                return None
    
    @staticmethod
    async def cleanup_expired_sessions(
        store_id: Optional[UUID] = None,
        older_than_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Clean up expired sessions from the database.
        
        Args:
            store_id: Optional store ID to limit cleanup to specific store
            older_than_hours: Delete sessions older than this many hours
            
        Returns:
            Cleanup result with count of deleted sessions
        """
        with Session(engine) as session:
            try:
                cutoff_time = datetime.utcnow() - timedelta(hours=older_than_hours)
                
                # Build query based on whether store_id is provided
                if store_id:
                    result = session.execute(
                        text("""
                            DELETE FROM product_view_sessions
                            WHERE store_id = :store_id
                            AND last_activity_at < :cutoff_time
                            RETURNING id
                        """),
                        {
                            "store_id": str(store_id),
                            "cutoff_time": cutoff_time
                        }
                    )
                else:
                    result = session.execute(
                        text("""
                            DELETE FROM product_view_sessions
                            WHERE last_activity_at < :cutoff_time
                            RETURNING id
                        """),
                        {"cutoff_time": cutoff_time}
                    )
                
                deleted_ids = [str(row[0]) for row in result.fetchall()]
                session.commit()
                
                logger.info(f"Cleaned up {len(deleted_ids)} expired sessions")
                
                return {
                    "status": "success",
                    "deleted_count": len(deleted_ids),
                    "store_id": str(store_id) if store_id else None,
                    "older_than_hours": older_than_hours
                }
                
            except Exception as e:
                session.rollback()
                logger.error(f"Error cleaning up expired sessions: {str(e)}")
                raise


# Singleton instance for convenience
product_view_tracker = ProductViewSessionTracker()
