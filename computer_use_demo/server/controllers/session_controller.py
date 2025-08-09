from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Optional
from datetime import datetime
import logging

from computer_use_demo.server.models.session import SessionResponse, SessionListResponse, SessionCreate, SessionUpdate, \
    SessionStatus
from computer_use_demo.server.services.session import SessionService

logger = logging.getLogger(__name__)

class SessionController:
    def __init__(self, session_service: SessionService):
        self.router = APIRouter(
            prefix="/sessions",
            tags=["sessions"],
            responses={
                404: {"description": "Session not found"},
                400: {"description": "Invalid request"},
                500: {"description": "Internal server error"}
            }
        )

        self._register_routes()
        self.session_service = session_service

        logger.info("SessionController initialized")

    def _register_routes(self):
        self.router.post(
            "/",
            response_model=SessionResponse,
            status_code=status.HTTP_201_CREATED,
            summary="Create new session",
            description="Create a new Computer Use session with specified configuration"
        )(self.create_session)

        self.router.get(
            "/",
            response_model=SessionListResponse,
            summary="List all sessions",
            description="Get paginated list of all sessions with optional filtering"
        )(self.list_sessions)

        self.router.get(
            "/{session_id}",
            response_model=SessionResponse,
            summary="Get session by ID",
            description="Retrieve detailed information about a specific session"
        )(self.get_session)

        self.router.put(
            "/{session_id}",
            response_model=SessionResponse,
            summary="Update session configuration",
            description="Update session settings like model, tokens, etc."
        )(self.update_session)

        self.router.delete(
            "/{session_id}",
            status_code=status.HTTP_204_NO_CONTENT,
            summary="Delete session",
            description="Terminate and delete a session permanently"
        )(self.delete_session)

        self.router.get(
            "/{session_id}/status",
            summary="Get session status",
            description="Get current status and health of a session"
        )(self.get_session_status)

    async def create_session(
            self,
            session_data: SessionCreate
    ) -> SessionResponse:
        try:
            logger.info(f"Creating new session with model: {session_data.model}")

            session = await self.session_service.create_session(session_data)

            logger.info(f"Session created successfully: {session.id}")
            return session

        except ValueError as e:
            logger.warning(f"Session creation validation error: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "validation_error",
                    "message": str(e),
                    "type": "session_creation_failed",
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
        except Exception as e:
            logger.error(f"Unexpected error creating session: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to create session",
                    "type": "session_creation_failed",
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def get_session(
            self,
            session_id: str
    ) -> SessionResponse:
        try:
            logger.debug(f"Fetching session: {session_id}")

            session = await self.session_service.get_session(session_id)

            if not session:
                logger.warning(f"Session not found: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "not_found",
                        "message": f"Session {session_id} not found",
                        "type": "session_not_found",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            logger.debug(f"Session retrieved: {session_id}")
            return session

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error getting session {session_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to retrieve session",
                    "type": "session_retrieval_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def list_sessions(
            self,
            skip: int = Query(0, ge=0, description="Number of sessions to skip for pagination"),
            limit: int = Query(100, ge=1, le=1000, description="Maximum number of sessions to return"),
            status_filter: Optional[SessionStatus] = Query(None, description="Filter sessions by status")
    ) -> SessionListResponse:
        try:
            logger.debug(f"Listing sessions: skip={skip}, limit={limit}, status={status_filter}")

            sessions = await self.session_service.list_sessions(
                skip=skip,
                limit=limit,
                status=status_filter
            )

            logger.debug(f"Retrieved {len(sessions.sessions)} sessions")
            return sessions

        except Exception as e:
            logger.error(f"Error listing sessions: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to list sessions",
                    "type": "session_list_failed",
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def update_session(
            self,
            session_id: str,
            session_data: SessionUpdate
    ) -> SessionResponse:
        try:
            logger.info(f"Updating session {session_id}")

            updated_session = await self.session_service.update_session(session_id, session_data)

            if not updated_session:
                logger.warning(f"Session not found for update: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "not_found",
                        "message": f"Session {session_id} not found",
                        "type": "session_not_found",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            logger.info(f"Session updated successfully: {session_id}")
            return updated_session

        except HTTPException:
            raise
        except ValueError as e:
            logger.warning(f"Session update validation error: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "validation_error",
                    "message": str(e),
                    "type": "session_update_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
        except Exception as e:
            logger.error(f"Error updating session {session_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to update session",
                    "type": "session_update_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def delete_session(
            self,
            session_id: str
    ):
        try:
            logger.info(f"Deleting session: {session_id}")

            deleted = await self.session_service.delete_session(session_id)

            if not deleted:
                logger.warning(f"Session not found for deletion: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "not_found",
                        "message": f"Session {session_id} not found",
                        "type": "session_not_found",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            logger.info(f"Session deleted successfully: {session_id}")
            # Return 204 No Content (FastAPI maneja automáticamente)
            return

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error deleting session {session_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to delete session",
                    "type": "session_deletion_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def get_session_status(
            self,
            session_id: str
    ):
        try:
            logger.debug(f"Getting session status: {session_id}")

            session_status = await self.session_service.get_session_status(session_id)

            if session_status is None:
                logger.warning(f"Session not found for status check: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "not_found",
                        "message": f"Session {session_id} not found",
                        "type": "session_not_found",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            session = await self.session_service.get_session(session_id)

            return {
                "session_id": session_id,
                "status": session_status.value,
                "uptime_seconds": session.stats.uptime_seconds if session else None,
                "last_activity": session.stats.last_activity if session else None,
                "message_count": session.stats.message_count if session else 0,
                "healthy": session_status not in ["error", "terminated"],
                "timestamp": datetime.utcnow().isoformat()
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error getting session status {session_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to get session status",
                    "type": "session_status_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

