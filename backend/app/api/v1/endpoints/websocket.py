"""
WebSocket Endpoint for Real-time Dashboard Updates

Provides WebSocket connections for real-time updates including:
- Revenue updates
- Campaign status changes
- AI insights
- Activity feed updates
"""

import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from typing import Optional

from app.core.websocket_manager import websocket_manager

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws/{store_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    store_id: str,
    token: Optional[str] = Query(None)
):
    """
    WebSocket endpoint for real-time dashboard updates.

    Args:
        websocket: The WebSocket connection
        store_id: The store ID for channel isolation
        token: Optional authentication token

    Connection Flow:
    1. Client connects to /ws/{store_id}?token={jwt_token}
    2. Server validates token and accepts connection
    3. Server sends connection_established message
    4. Client can send ping messages for keepalive
    5. Server broadcasts updates to all connections for the store

    Message Types:
    - connection_established: Sent when connection is accepted
    - ping/pong: Keepalive messages
    - revenue_update: Real-time revenue data updates
    - campaign_update: Campaign status changes
    - ai_insight: New AI-generated insights
    - activity_feed_update: New activity feed items

    Example JavaScript client:
    ```javascript
    const ws = new WebSocket('wss://api.example.com/ws/store-123?token=xyz');
    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        console.log('Received:', data);
    };
    ```
    """
    # TODO: Implement token validation
    # For now, we accept all connections (add JWT validation in production)
    if not store_id:
        await websocket.close(code=4001, reason="Store ID required")
        return

    try:
        # Register connection
        await websocket_manager.connect(websocket, store_id)

        # Listen for messages
        while True:
            try:
                # Receive message from client
                message = await websocket.receive_text()
                await websocket_manager.handle_message(websocket, message)

            except WebSocketDisconnect:
                logger.info(f"WebSocket disconnected for store {store_id}")
                break
            except Exception as e:
                logger.error(f"Error in WebSocket loop for store {store_id}: {e}")
                break

    except Exception as e:
        logger.error(f"Error establishing WebSocket connection for store {store_id}: {e}")

    finally:
        # Clean up connection
        websocket_manager.disconnect(websocket)


@router.get("/ws/stats")
async def get_websocket_stats():
    """
    Get WebSocket connection statistics.

    Returns:
        Dictionary with connection statistics
    """
    return websocket_manager.get_connection_stats()
