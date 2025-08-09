from fastapi import APIRouter, HTTPException, status, Query
from datetime import datetime
import logging

from computer_use_demo.server.database.model.message import MessageCreate
from computer_use_demo.server.models.message import MessageResponse, MessageListResponse
from computer_use_demo.server.services.chat import ChatService

logger = logging.getLogger(__name__)

class ChatController:
    def __init__(self, chat_service: ChatService):
        self.router = APIRouter(
            prefix="/chat",
            tags=["chat"],
            responses={
                404: {"description": "Session not found"},
                400: {"description": "Invalid message"},
                500: {"description": "Internal server error"}
            }
        )

        self.chat_service = chat_service

        self._register_routes()

        logger.info("ChatController initialized")

    def _register_routes(self):
        self.router.post(
            "/{session_id}/messages",
            response_model=MessageResponse,
            status_code=status.HTTP_201_CREATED,
            summary="Send message to session",
            description="Send a user message to Claude and trigger processing"
        )(self.send_message)

        self.router.get(
            "/{session_id}/messages",
            response_model=MessageListResponse,
            summary="Get chat history",
            description="Retrieve complete conversation history for a session"
        )(self.get_messages)

        self.router.get(
            "/{session_id}/messages/{message_id}",
            response_model=MessageResponse,
            summary="Get specific message",
            description="Retrieve details of a specific message by ID"
        )(self.get_message)

    async def send_message(
            self,
            session_id: str,
            message_data: MessageCreate
    ) -> MessageResponse:
        try:
            logger.info(f"Sending message to session {session_id}")

            session_valid = await self.chat_service.validate_session(session_id)
            if not session_valid:
                logger.warning(f"Session not found or inactive: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "session_not_found",
                        "message": f"Session {session_id} not found or inactive",
                        "type": "chat_session_invalid",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            message_response = await self.chat_service.process_message(session_id, message_data)

            logger.info(f"Message queued for processing: {message_response.message_id}")
            return message_response

        except HTTPException:
            raise
        except ValueError as e:
            logger.warning(f"Message validation error: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "validation_error",
                    "message": str(e),
                    "type": "message_validation_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
        except Exception as e:
            logger.error(f"Error sending message to {session_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to send message",
                    "type": "message_send_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def get_messages(
            self,
            session_id: str,
            skip: int = Query(0, ge=0, description="Number of messages to skip"),
            limit: int = Query(100, ge=1, le=1000, description="Maximum messages to return"),
            include_tool_calls: bool = Query(True, description="Include tool execution details")
    ) -> MessageListResponse:
        try:
            logger.debug(f"Getting messages for session {session_id}")

            messages = await self.chat_service.get_conversation_history(
                session_id=session_id,
                skip=skip,
                limit=limit,
                include_tool_calls=include_tool_calls
            )

            if messages is None:
                logger.warning(f"Session not found: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "session_not_found",
                        "message": f"Session {session_id} not found",
                        "type": "chat_session_not_found",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            logger.debug(f"Retrieved {len(messages.messages)} messages for session {session_id}")
            return messages

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error getting messages for {session_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to retrieve messages",
                    "type": "message_retrieval_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def get_message(
            self,
            session_id: str,
            message_id: str
    ) -> MessageResponse:
        try:
            logger.debug(f"Getting message {message_id} from session {session_id}")

            message = await self.chat_service.get_message_by_id(session_id, message_id)

            if not message:
                logger.warning(f"Message not found: {message_id} in session {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "message_not_found",
                        "message": f"Message {message_id} not found in session {session_id}",
                        "type": "message_not_found",
                        "session_id": session_id,
                        "message_id": message_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            return message

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error getting message {message_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to retrieve message",
                    "type": "message_get_failed",
                    "session_id": session_id,
                    "message_id": message_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

