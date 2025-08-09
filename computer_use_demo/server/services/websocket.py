import json
import logging
from typing import Dict, List, Optional
from datetime import datetime
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketService:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}

        self.subscriptions: Dict[id, Dict[str, any]] = {}

        logger.info("WebSocketService initialized")

    async def connect(self, websocket: WebSocket, session_id: str) -> None:
        try:
            if session_id not in self.active_connections:
                self.active_connections[session_id] = []

            self.active_connections[session_id].append(websocket)

            websocket_id = id(websocket)
            self.subscriptions[websocket_id] = {
                "session_id": session_id,
                "subscribed_events": {"all"},
                "connected_at": datetime.utcnow()
            }

            logger.info(
                f"WebSocket connected - Session: {session_id}, Total connections: {len(self.active_connections[session_id])}")

        except Exception as e:
            logger.error(f"Error connecting WebSocket for session {session_id}: {str(e)}")
            raise

    async def disconnect(self, websocket: WebSocket, session_id: str) -> None:
        try:
            if session_id in self.active_connections:
                if websocket in self.active_connections[session_id]:
                    self.active_connections[session_id].remove(websocket)

                if not self.active_connections[session_id]:
                    del self.active_connections[session_id]

            websocket_id = id(websocket)
            if websocket_id in self.subscriptions:
                del self.subscriptions[websocket_id]

            logger.info(f"WebSocket disconnected - Session: {session_id}")

        except Exception as e:
            logger.error(f"Error disconnecting WebSocket for session {session_id}: {str(e)}")

    async def subscribe_to_events(self, websocket: WebSocket, session_id: str, events: List[str]) -> None:
        try:
            websocket_id = id(websocket)

            if websocket_id not in self.subscriptions:
                logger.warning(f"WebSocket not found in subscriptions: {session_id}")
                return

            self.subscriptions[websocket_id]["subscribed_events"] = set(events)

            logger.info(f"WebSocket subscribed to events {events} - Session: {session_id}")

        except Exception as e:
            logger.error(f"Error subscribing to events for session {session_id}: {str(e)}")

    async def broadcast_to_session(self, session_id: str, message: dict, event_type: Optional[str] = None) -> int:
        if session_id not in self.active_connections:
            logger.debug(f"No active connections for session: {session_id}")
            return 0

        message_text = json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            **message
        })

        sent_count = 0
        dead_connections = []

        for websocket in self.active_connections[session_id]:
            try:
                if event_type and not self._is_subscribed_to_event(websocket, event_type):
                    continue

                await websocket.send_text(message_text)
                sent_count += 1

            except Exception as e:
                logger.warning(f"Failed to send message to WebSocket in session {session_id}: {str(e)}")
                dead_connections.append(websocket)

        await self._cleanup_dead_connections(session_id, dead_connections)

        logger.debug(f"Broadcast sent to {sent_count} connections in session {session_id}")
        return sent_count

    async def broadcast_to_all_sessions(self, message: dict, event_type: Optional[str] = None) -> int:
        total_sent = 0

        for session_id in list(self.active_connections.keys()):
            sent_count = await self.broadcast_to_session(session_id, message, event_type)
            total_sent += sent_count

        logger.debug(f"Global broadcast sent to {total_sent} total connections")
        return total_sent

    async def send_to_connection(self, websocket: WebSocket, message: dict) -> bool:
        try:
            message_text = json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                **message
            })

            await websocket.send_text(message_text)
            return True

        except Exception as e:
            logger.warning(f"Failed to send message to specific WebSocket: {str(e)}")
            return False

    def get_connection_count(self, session_id: Optional[str] = None) -> int:
        if session_id:
            return len(self.active_connections.get(session_id, []))

        return sum(len(connections) for connections in self.active_connections.values())

    def get_active_sessions(self) -> List[str]:
        return list(self.active_connections.keys())

    def get_session_info(self, session_id: str) -> Optional[dict]:
        if session_id not in self.active_connections:
            return None

        connections = self.active_connections[session_id]
        connection_info = []

        for websocket in connections:
            websocket_id = id(websocket)
            if websocket_id in self.subscriptions:
                sub_info = self.subscriptions[websocket_id]
                connection_info.append({
                    "websocket_id": websocket_id,
                    "connected_at": sub_info["connected_at"].isoformat(),
                    "subscribed_events": list(sub_info["subscribed_events"])
                })

        return {
            "session_id": session_id,
            "connection_count": len(connections),
            "connections": connection_info
        }

    def _is_subscribed_to_event(self, websocket: WebSocket, event_type: str) -> bool:
        websocket_id = id(websocket)

        if websocket_id not in self.subscriptions:
            return False

        subscribed_events = self.subscriptions[websocket_id]["subscribed_events"]

        return "all" in subscribed_events or event_type in subscribed_events

    async def _cleanup_dead_connections(self, session_id: str, dead_connections: List[WebSocket]) -> None:
        if not dead_connections:
            return

        try:
            for dead_websocket in dead_connections:
                await self.disconnect(dead_websocket, session_id)

            logger.info(f"Cleaned up {len(dead_connections)} dead connections from session {session_id}")

        except Exception as e:
            logger.error(f"Error cleaning up dead connections: {str(e)}")