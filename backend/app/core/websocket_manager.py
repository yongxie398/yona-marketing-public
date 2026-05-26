"""
WebSocket Connection Manager for Real-time Updates

Manages WebSocket connections for real-time dashboard updates,
including revenue updates, campaign status changes, and AI insights.
"""

import asyncio
import json
import logging
from typing import Dict, List, Set
from datetime import datetime, timezone
from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class WebSocketManager:
    """
    Manages WebSocket connections for real-time updates.

    Features:
    - Store-specific channels for multi-tenant isolation
    - Automatic connection cleanup on disconnect
    - Message broadcasting to specific stores or all connections
    - Heartbeat/ping-pong for connection health monitoring
    - Connection limit to prevent memory exhaustion
    """

    MAX_CONNECTIONS = 500
    IDLE_TIMEOUT_SECONDS = 300

    def __init__(self):
        self.store_connections: Dict[str, List[WebSocket]] = {}
        self.all_connections: Set[WebSocket] = set()
        self.connection_metadata: Dict[WebSocket, Dict] = {}

    async def connect(self, websocket: WebSocket, store_id: str):
        """
        Accept a new WebSocket connection and register it.

        Args:
            websocket: The WebSocket connection object
            store_id: The store ID for channel isolation

        Raises:
            HTTPException: If max connections exceeded
        """
        if len(self.all_connections) >= self.MAX_CONNECTIONS:
            logger.warning(
                f"WebSocket connection rejected: max connections ({self.MAX_CONNECTIONS}) reached"
            )
            await websocket.close(code=1013, reason="Max connections reached")
            return

        await websocket.accept()

        if store_id not in self.store_connections:
            self.store_connections[store_id] = []
        self.store_connections[store_id].append(websocket)
        self.all_connections.add(websocket)

        self.connection_metadata[websocket] = {
            "store_id": store_id,
            "connected_at": datetime.now(timezone.utc),
            "last_ping": datetime.now(timezone.utc)
        }

        logger.info(f"WebSocket connected for store {store_id}. Total connections: {len(self.all_connections)}")

        await self.send_personal_message(websocket, {
            "type": "connection_established",
            "store_id": store_id,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })

    def disconnect(self, websocket: WebSocket):
        """
        Remove a WebSocket connection and clean up.

        Args:
            websocket: The WebSocket connection to remove
        """
        # Get store_id before removing metadata
        metadata = self.connection_metadata.get(websocket, {})
        store_id = metadata.get("store_id")

        # Remove from store-specific connections
        if store_id and store_id in self.store_connections:
            if websocket in self.store_connections[store_id]:
                self.store_connections[store_id].remove(websocket)
            # Clean up empty store lists
            if not self.store_connections[store_id]:
                del self.store_connections[store_id]

        # Remove from global tracking
        self.all_connections.discard(websocket)
        self.connection_metadata.pop(websocket, None)

        logger.info(f"WebSocket disconnected for store {store_id}. Total connections: {len(self.all_connections)}")

    async def send_personal_message(self, websocket: WebSocket, message: Dict):
        """
        Send a message to a specific WebSocket connection.

        Args:
            websocket: The target WebSocket connection
            message: The message dictionary to send
        """
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Error sending personal message: {e}")
            # Connection might be dead, clean it up
            self.disconnect(websocket)

    async def broadcast_to_store(self, store_id: str, message: Dict):
        """
        Broadcast a message to all connections for a specific store.

        Args:
            store_id: The store ID to broadcast to
            message: The message dictionary to broadcast
        """
        if store_id not in self.store_connections:
            return

        disconnected = []
        for connection in self.store_connections[store_id]:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Error broadcasting to store {store_id}: {e}")
                disconnected.append(connection)

        # Clean up dead connections
        for conn in disconnected:
            self.disconnect(conn)

    async def broadcast_to_all(self, message: Dict):
        """
        Broadcast a message to all connected clients.

        Args:
            message: The message dictionary to broadcast
        """
        disconnected = []
        for connection in self.all_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Error broadcasting to all: {e}")
                disconnected.append(connection)

        # Clean up dead connections
        for conn in disconnected:
            self.disconnect(conn)

    async def handle_message(self, websocket: WebSocket, message: str):
        """
        Handle incoming WebSocket messages.

        Args:
            websocket: The source WebSocket connection
            message: The received message string
        """
        try:
            data = json.loads(message)
            message_type = data.get("type")

            if message_type == "ping":
                # Update last ping time
                if websocket in self.connection_metadata:
                    self.connection_metadata[websocket]["last_ping"] = datetime.now(timezone.utc)
                await self.send_personal_message(websocket, {"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})

            elif message_type == "subscribe":
                # Client can subscribe to specific channels
                channels = data.get("channels", [])
                await self.send_personal_message(websocket, {
                    "type": "subscribed",
                    "channels": channels
                })

            else:
                logger.debug(f"Received unknown message type: {message_type}")

        except json.JSONDecodeError:
            logger.warning(f"Received invalid JSON: {message[:100]}")
        except Exception as e:
            logger.error(f"Error handling WebSocket message: {e}")

    def get_connection_stats(self) -> Dict:
        return {
            "total_connections": len(self.all_connections),
            "max_connections": self.MAX_CONNECTIONS,
            "stores_connected": len(self.store_connections),
            "connections_per_store": {
                store_id: len(connections)
                for store_id, connections in self.store_connections.items()
            }
        }

    async def cleanup_idle_connections(self):
        now = datetime.now(timezone.utc)
        idle_connections = []
        for ws, metadata in self.connection_metadata.items():
            last_ping = metadata.get("last_ping", metadata.get("connected_at", now))
            if (now - last_ping).total_seconds() > self.IDLE_TIMEOUT_SECONDS:
                idle_connections.append(ws)

        for ws in idle_connections:
            try:
                await ws.close(code=1000, reason="Idle timeout")
            except Exception:
                pass
            self.disconnect(ws)

        if idle_connections:
            logger.info(f"Cleaned up {len(idle_connections)} idle WebSocket connections")


# Global WebSocket manager instance
websocket_manager = WebSocketManager()


# Helper functions for broadcasting updates from other parts of the application

async def broadcast_revenue_update(store_id: str, revenue_data: Dict):
    """Broadcast revenue update to all connections for a store"""
    await websocket_manager.broadcast_to_store(store_id, {
        "type": "revenue_update",
        "data": revenue_data,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })


async def broadcast_campaign_update(store_id: str, campaign_data: Dict):
    """Broadcast campaign status update to all connections for a store"""
    await websocket_manager.broadcast_to_store(store_id, {
        "type": "campaign_update",
        "data": campaign_data,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })


async def broadcast_ai_insight(store_id: str, insight_data: Dict):
    """Broadcast AI insight to all connections for a store"""
    await websocket_manager.broadcast_to_store(store_id, {
        "type": "ai_insight",
        "data": insight_data,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })


async def broadcast_activity_feed_update(store_id: str, activity_data: Dict):
    """Broadcast activity feed update to all connections for a store"""
    await websocket_manager.broadcast_to_store(store_id, {
        "type": "activity_feed_update",
        "data": activity_data,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })
