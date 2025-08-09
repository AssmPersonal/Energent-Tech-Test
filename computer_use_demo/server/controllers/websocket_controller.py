from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from typing import Dict, List
import json
import logging
import asyncio
from datetime import datetime

from computer_use_demo.server.models.message import MessageCreate
from computer_use_demo.server.services.chat import ChatService
from computer_use_demo.server.services.websocket import WebSocketService

logger = logging.getLogger(__name__)

class WebSocketController:
    def __init__(self, websocket_service: WebSocketService, chat_service: ChatService):
        self.router = APIRouter(
            prefix="/stream",
            tags=["websocket", "streaming"]
        )

        self.chat_service = chat_service
        self.websocket_service = websocket_service
        self.connection_manager: Dict[str, List[WebSocket]] = {}

        self._register_routes()

        logger.info("WebSocketController initialized")

    def _register_routes(self):
        self.router.websocket("/{session_id}")(self.websocket_endpoint)

    async def websocket_endpoint(
            self,
            websocket: WebSocket,
            session_id: str
    ):
        client_info = f"{websocket.client.host}:{websocket.client.port}" if websocket.client else "unknown"

        try:
            session_valid = await self.chat_service.validate_session(session_id)
            if not session_valid:
                logger.warning(f"WebSocket connection rejected - invalid session: {session_id}")
                await websocket.close(code=4004, reason="Session not found")
                return

            await websocket.accept()
            logger.info(f"WebSocket connected - Session: {session_id}, Client: {client_info}")

            await self.websocket_service.connect(websocket, session_id)

            welcome_message = {
                "event": "connection_established",
                "session_id": session_id,
                "timestamp": datetime.utcnow().isoformat(),
                "message": "Connected to real-time stream"
            }
            await websocket.send_text(json.dumps(welcome_message))

            await self._handle_websocket_messages(
                websocket,
                session_id
            )

        except WebSocketDisconnect:
            logger.info(f"WebSocket disconnected - Session: {session_id}, Client: {client_info}")
        except Exception as e:
            logger.error(f"WebSocket error - Session: {session_id}, Error: {str(e)}", exc_info=True)
            try:
                error_message = {
                    "event": "error",
                    "session_id": session_id,
                    "error": "internal_server_error",
                    "message": "Connection error occurred",
                    "timestamp": datetime.utcnow().isoformat()
                }
                await websocket.send_text(json.dumps(error_message))
                await websocket.close(code=1011, reason="Internal server error")
            except:
                pass
        finally:
            await self.websocket_service.disconnect(websocket, session_id)
            logger.debug(f"WebSocket cleanup completed - Session: {session_id}")

    async def _handle_websocket_messages(
            self,
            websocket: WebSocket,
            session_id: str
    ):
        try:
            while True:
                try:
                    message_text = await asyncio.wait_for(
                        websocket.receive_text(),
                        timeout=300.0
                    )
                except asyncio.TimeoutError:
                    logger.info(f"WebSocket timeout - Session: {session_id}")
                    ping_message = {
                        "event": "ping",
                        "timestamp": datetime.utcnow().isoformat()
                    }
                    await websocket.send_text(json.dumps(ping_message))
                    continue

                await self._process_incoming_message(
                    websocket,
                    session_id,
                    message_text
                )

        except WebSocketDisconnect:
            raise
        except Exception as e:
            logger.error(f"Error handling WebSocket messages - Session: {session_id}: {str(e)}")
            raise

    async def _process_incoming_message(
            self,
            websocket: WebSocket,
            session_id: str,
            message_text: str
    ):
        try:
            try:
                message_data = json.loads(message_text)
            except json.JSONDecodeError:
                logger.warning(f"Invalid JSON received - Session: {session_id}")
                error_response = {
                    "event": "error",
                    "error": "invalid_json",
                    "message": "Invalid JSON format",
                    "timestamp": datetime.utcnow().isoformat()
                }
                await websocket.send_text(json.dumps(error_response))
                return

            message_type = message_data.get("type", "unknown")

            if message_type == "chat_message":
                await self._handle_chat_message(
                    websocket,
                    session_id,
                    message_data
                )

            elif message_type == "subscribe":
                await self._handle_subscription(
                    websocket,
                    session_id,
                    message_data
                )

            else:
                logger.warning(f"Unknown message type: {message_type} - Session: {session_id}")
                error_response = {
                    "event": "error",
                    "error": "unknown_message_type",
                    "message": f"Unknown message type: {message_type}",
                    "timestamp": datetime.utcnow().isoformat()
                }
                await websocket.send_text(json.dumps(error_response))

        except Exception as e:
            logger.error(f"Error processing message - Session: {session_id}: {str(e)}")
            error_response = {
                "event": "error",
                "error": "message_processing_failed",
                "message": "Failed to process message",
                "timestamp": datetime.utcnow().isoformat()
            }
            try:
                await websocket.send_text(json.dumps(error_response))
            except:
                pass

    async def _handle_chat_message(
            self,
            websocket: WebSocket,
            session_id: str,
            message_data: dict
    ):
        try:
            content = message_data.get("content", "").strip()

            if not content:
                error_response = {
                    "event": "error",
                    "error": "empty_message",
                    "message": "Message content cannot be empty",
                    "timestamp": datetime.utcnow().isoformat()
                }
                await websocket.send_text(json.dumps(error_response))
                return

            confirmation = {
                "event": "message_received",
                "session_id": session_id,
                "content": content,
                "timestamp": datetime.utcnow().isoformat()
            }
            await websocket.send_text(json.dumps(confirmation))

            message_create = MessageCreate(content=content)

            await self.chat_service.process_message_with_websocket(
                session_id=session_id,
                message_data=message_create,
                websocket=websocket
            )

        except Exception as e:
            logger.error(f"Error handling chat message - Session: {session_id}: {str(e)}")
            error_response = {
                "event": "error",
                "error": "chat_message_failed",
                "message": "Failed to process chat message",
                "timestamp": datetime.utcnow().isoformat()
            }
            await websocket.send_text(json.dumps(error_response))

    async def _handle_subscription(
            self,
            websocket: WebSocket,
            session_id: str,
            message_data: dict,
            websocket_service: WebSocketService
    ):
        try:
            events = message_data.get("events", [])

            await websocket_service.subscribe_to_events(websocket, session_id, events)

            confirmation = {
                "event": "subscription_confirmed",
                "session_id": session_id,
                "subscribed_events": events,
                "timestamp": datetime.utcnow().isoformat()
            }
            await websocket.send_text(json.dumps(confirmation))

        except Exception as e:
            logger.error(f"Error handling subscription - Session: {session_id}: {str(e)}")
            error_response = {
                "event": "error",
                "error": "subscription_failed",
                "message": "Failed to process subscription",
                "timestamp": datetime.utcnow().isoformat()
            }
            await websocket.send_text(json.dumps(error_response))