"""
SessionService - Business Logic Layer
"""

from typing import Optional
import logging
import uuid

from computer_use_demo.server.models.session import (
    SessionCreate, SessionUpdate, SessionResponse, SessionListResponse,
    SessionStatus, create_vnc_info, create_session_endpoints, create_session_stats
)

logger = logging.getLogger(__name__)


class SessionService:
    def __init__(self, session_repo):
        self.repo = session_repo

    async def create_session(self, session_data: SessionCreate) -> SessionResponse:
        try:
            await self._validate_session_creation(session_data)

            session_id = str(uuid.uuid4())
            db_session = await self.repo.create(session_data, session_id)

            logger.info(f"Session created: {session_id}")
            return await self._convert_db_to_response(db_session)

        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error creating session: {str(e)}")
            raise

    async def get_session(self, session_id: str) -> Optional[SessionResponse]:
        try:
            db_session = await self.repo.get_by_id(session_id)
            if not db_session:
                return None

            return await self._convert_db_to_response(db_session)

        except Exception as e:
            logger.error(f"Error getting session {session_id}: {str(e)}")
            raise

    async def list_sessions(
            self,
            skip: int = 0,
            limit: int = 100,
            status: Optional[SessionStatus] = None
    ) -> SessionListResponse:
        try:
            sessions_db, total_count = await self.repo.list_paginated(skip, limit, status)
            active_count = await self.repo.get_active_count()

            sessions = []
            for db_session in sessions_db:
                session_response = await self._convert_db_to_response(db_session)
                sessions.append(session_response)

            return SessionListResponse(
                sessions=sessions,
                total_count=total_count,
                active_count=active_count,
                page=(skip // limit) + 1,
                page_size=limit,
                has_next=(skip + limit) < total_count
            )

        except Exception as e:
            logger.error(f"Error listing sessions: {str(e)}")
            raise

    async def update_session(
            self,
            session_id: str,
            session_data: SessionUpdate
    ) -> Optional[SessionResponse]:
        try:
            if not await self.repo.exists(session_id):
                return None

            await self._validate_session_update(session_id, session_data)

            updated_db = await self.repo.update(session_id, session_data)
            if not updated_db:
                return None

            logger.info(f"Session updated: {session_id}")
            return await self._convert_db_to_response(updated_db)

        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error updating session {session_id}: {str(e)}")
            raise

    async def delete_session(self, session_id: str) -> bool:
        try:
            session = await self.get_session(session_id)
            if not session:
                return False

            if session.status == "processing":
                logger.warning(f"Deleting active session: {session_id}")

            deleted = await self.repo.delete(session_id)
            if deleted:
                logger.info(f"Session deleted: {session_id}")

            return deleted

        except Exception as e:
            logger.error(f"Error deleting session {session_id}: {str(e)}")
            raise

    async def get_session_status(self, session_id: str) -> Optional[SessionStatus]:
        try:
            return await self.repo.get_status(session_id)
        except Exception as e:
            logger.error(f"Error getting session status {session_id}: {str(e)}")
            raise

    async def _validate_session_creation(self, session_data: SessionCreate) -> None:
        active_count = await self.repo.get_active_count()
        if active_count >= 10:
            raise ValueError("Maximum number of active sessions reached (10)")

        if session_data.thinking_enabled and session_data.thinking_budget is None:
            raise ValueError("thinking_budget is required when thinking_enabled is True")

    async def _validate_session_update(self, session_id: str, session_data: SessionUpdate) -> None:
        session = await self.get_session(session_id)
        if session and session.status == "processing":
            allowed_fields = {"title", "thinking_budget"}
            update_fields = set(session_data.model_dump(exclude_unset=True).keys())
            forbidden_fields = update_fields - allowed_fields

            if forbidden_fields:
                raise ValueError(f"Cannot update {forbidden_fields} while session is processing")

    async def _convert_db_to_response(self, db_session) -> SessionResponse:
        stats = create_session_stats(
            message_count=db_session.message_count,
            total_tokens=db_session.total_tokens,
            tool_executions=db_session.tool_executions,
            last_activity=db_session.last_activity,
            created_at=db_session.created_at,
            error_count=db_session.error_count
        )

        vnc_info = create_vnc_info(db_session.session_id)
        endpoints = create_session_endpoints(db_session.session_id)

        return SessionResponse(
            session_id=db_session.session_id,
            title=db_session.title,
            status=db_session.status,
            created_at=db_session.created_at,
            updated_at=db_session.updated_at,
            model=db_session.model,
            provider=db_session.provider,
            max_tokens=db_session.max_tokens,
            tool_version=db_session.tool_version,
            thinking_enabled=db_session.thinking_enabled,
            thinking_budget=db_session.thinking_budget,
            custom_prompt=db_session.custom_prompt,
            only_n_most_recent_images=db_session.only_n_most_recent_images,
            token_efficient_tools=db_session.token_efficient_tools,
            stats=stats,
            vnc_info=vnc_info,
            endpoints=endpoints
        )


