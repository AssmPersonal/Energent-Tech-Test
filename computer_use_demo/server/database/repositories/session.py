"""
SessionRepository - SQLAlchemy Implementation

Maneja toda la persistencia de sesiones usando SQLAlchemy.
Implementación directa sin interfaces para mayor simplicidad.
"""

from typing import Optional, List, Tuple
from datetime import datetime
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func, and_

from computer_use_demo.server.database.model.session import SessionDB
from computer_use_demo.server.models.session import (
    SessionCreate, SessionUpdate, SessionStatus
)

logger = logging.getLogger(__name__)


class SessionRepository:
    """
    Repository para persistencia de sesiones usando SQLAlchemy.

    Encapsula todas las operaciones de base de datos para sesiones.
    El SessionService usará este repository sin conocer detalles de SQLAlchemy.
    """

    def __init__(self, db_session: AsyncSession):
        """
        Initialize SessionRepository

        Args:
            db_session: SQLAlchemy async session
        """
        self.db = db_session
        logger.debug("SessionRepository initialized")

    async def create(self, session_data: SessionCreate, session_id: str) -> SessionDB:
        """
        Crear nueva sesión en la base de datos

        Args:
            session_data: Datos de la sesión a crear
            session_id: ID único generado para la sesión

        Returns:
            SessionDB: Entidad creada con datos completos

        Raises:
            Exception: Si hay error en la creación
        """
        try:
            db_session = SessionDB.from_create_data(session_data, session_id)

            self.db.add(db_session)
            await self.db.commit()
            await self.db.refresh(db_session)

            logger.info(f"Session created in DB: {session_id}")
            return db_session

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error creating session in DB: {str(e)}", exc_info=True)
            raise

    async def get_by_id(self, session_id: str) -> Optional[SessionDB]:
        """
        Obtener sesión por ID

        Args:
            session_id: ID único de la sesión

        Returns:
            SessionDB si existe, None si no existe
        """
        try:
            result = await self.db.execute(
                select(SessionDB).where(SessionDB.session_id == session_id)
            )
            session = result.scalar_one_or_none()

            if session:
                logger.debug(f"Session found in DB: {session_id}")
            else:
                logger.debug(f"Session not found in DB: {session_id}")

            return session

        except Exception as e:
            logger.error(f"Error getting session from DB {session_id}: {str(e)}", exc_info=True)
            raise

    async def list_paginated(
            self,
            skip: int = 0,
            limit: int = 100,
            status_filter: Optional[SessionStatus] = None
    ) -> Tuple[List[SessionDB], int]:
        """
        Listar sesiones con paginación y filtros

        Args:
            skip: Número de registros a omitir
            limit: Máximo número de registros a retornar
            status_filter: Filtro opcional por estado

        Returns:
            Tuple[List[SessionDB], int]: (sesiones, total_count)
        """
        try:
            query = select(SessionDB).order_by(SessionDB.created_at.desc())

            if status_filter:
                query = query.where(SessionDB.status == status_filter)

            count_query = select(func.count(SessionDB.session_id))
            if status_filter:
                count_query = count_query.where(SessionDB.status == status_filter)

            total_result = await self.db.execute(count_query)
            total_count = total_result.scalar()

            paginated_query = query.offset(skip).limit(limit)
            sessions_result = await self.db.execute(paginated_query)
            sessions = sessions_result.scalars().all()

            logger.debug(f"Listed {len(sessions)} sessions from DB (total: {total_count})")
            return list(sessions), total_count

        except Exception as e:
            logger.error(f"Error listing sessions from DB: {str(e)}", exc_info=True)
            raise

    async def update(self, session_id: str, update_data: SessionUpdate) -> Optional[SessionDB]:
        """
        Actualizar sesión existente

        Args:
            session_id: ID de la sesión a actualizar
            update_data: Datos a actualizar (solo campos que cambian)

        Returns:
            SessionDB actualizada, None si no existe
        """
        try:
            existing_session = await self.get_by_id(session_id)
            if not existing_session:
                logger.debug(f"Session not found for update: {session_id}")
                return None

            update_dict = update_data.model_dump(exclude_unset=True)
            if update_dict:
                update_dict["updated_at"] = datetime.utcnow()

                await self.db.execute(
                    update(SessionDB)
                    .where(SessionDB.session_id == session_id)
                    .values(**update_dict)
                )
                await self.db.commit()

                logger.info(f"Session updated in DB: {session_id}")

            return await self.get_by_id(session_id)

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error updating session in DB {session_id}: {str(e)}", exc_info=True)
            raise

    async def delete(self, session_id: str) -> bool:
        """
        Eliminar sesión por ID

        Args:
            session_id: ID de la sesión a eliminar

        Returns:
            True si se eliminó, False si no existía
        """
        try:
            result = await self.db.execute(
                delete(SessionDB).where(SessionDB.session_id == session_id)
            )
            await self.db.commit()

            deleted = result.rowcount > 0
            if deleted:
                logger.info(f"Session deleted from DB: {session_id}")
            else:
                logger.debug(f"Session not found for deletion: {session_id}")

            return deleted

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error deleting session from DB {session_id}: {str(e)}", exc_info=True)
            raise

    async def get_status(self, session_id: str) -> Optional[SessionStatus]:
        """
        Obtener solo el estado de una sesión (consulta optimizada)

        Args:
            session_id: ID de la sesión

        Returns:
            SessionStatus si existe, None si no existe
        """
        try:
            result = await self.db.execute(
                select(SessionDB.status).where(SessionDB.session_id == session_id)
            )
            status = result.scalar_one_or_none()

            logger.debug(f"Session status from DB: {session_id} = {status}")
            return status

        except Exception as e:
            logger.error(f"Error getting session status from DB {session_id}: {str(e)}", exc_info=True)
            raise

    async def count_by_status(self, status: SessionStatus) -> int:
        """
        Contar sesiones por estado

        Args:
            status: Estado a contar

        Returns:
            int: Número de sesiones con ese estado
        """
        try:
            result = await self.db.execute(
                select(func.count(SessionDB.session_id))
                .where(SessionDB.status == status)
            )
            count = result.scalar()

            logger.debug(f"Session count by status {status}: {count}")
            return count

        except Exception as e:
            logger.error(f"Error counting sessions by status {status}: {str(e)}", exc_info=True)
            raise

    async def get_active_count(self) -> int:
        """
        Contar sesiones activas (status en ['active', 'processing'])

        Returns:
            int: Número de sesiones activas
        """
        try:
            result = await self.db.execute(
                select(func.count(SessionDB.session_id))
                .where(SessionDB.status.in_(["active", "processing"]))
            )
            count = result.scalar()

            logger.debug(f"Active sessions count: {count}")
            return count

        except Exception as e:
            logger.error(f"Error counting active sessions: {str(e)}", exc_info=True)
            raise

    async def update_status(self, session_id: str, new_status: SessionStatus) -> bool:
        """
        Actualizar solo el estado de una sesión (operación optimizada)

        Args:
            session_id: ID de la sesión
            new_status: Nuevo estado

        Returns:
            True si se actualizó, False si no existe
        """
        try:
            result = await self.db.execute(
                update(SessionDB)
                .where(SessionDB.session_id == session_id)
                .values(
                    status=new_status,
                    updated_at=datetime.utcnow()
                )
            )
            await self.db.commit()

            updated = result.rowcount > 0
            if updated:
                logger.info(f"Session status updated in DB: {session_id} -> {new_status}")
            else:
                logger.debug(f"Session not found for status update: {session_id}")

            return updated

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error updating session status in DB {session_id}: {str(e)}", exc_info=True)
            raise

    async def update_activity(
            self,
            session_id: str,
            message_count: Optional[int] = None,
            total_tokens: Optional[int] = None,
            tool_executions: Optional[int] = None,
            error_count: Optional[int] = None
    ) -> bool:
        """
        Actualizar estadísticas de actividad de una sesión

        Args:
            session_id: ID de la sesión
            message_count: Nuevo contador de mensajes (opcional)
            total_tokens: Nuevo total de tokens (opcional)
            tool_executions: Nuevo contador de tool executions (opcional)
            error_count: Nuevo contador de errores (opcional)

        Returns:
            True si se actualizó, False si no existe
        """
        try:
            update_dict = {"updated_at": datetime.utcnow(), "last_activity": datetime.utcnow()}

            if message_count is not None:
                update_dict["message_count"] = message_count
            if total_tokens is not None:
                update_dict["total_tokens"] = total_tokens
            if tool_executions is not None:
                update_dict["tool_executions"] = tool_executions
            if error_count is not None:
                update_dict["error_count"] = error_count

            result = await self.db.execute(
                update(SessionDB)
                .where(SessionDB.session_id == session_id)
                .values(**update_dict)
            )
            await self.db.commit()

            updated = result.rowcount > 0
            if updated:
                logger.debug(f"Session activity updated in DB: {session_id}")
            else:
                logger.debug(f"Session not found for activity update: {session_id}")

            return updated

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error updating session activity in DB {session_id}: {str(e)}", exc_info=True)
            raise

    async def exists(self, session_id: str) -> bool:
        """
        Verificar si una sesión existe (consulta rápida)

        Args:
            session_id: ID de la sesión

        Returns:
            True si existe, False si no existe
        """
        try:
            result = await self.db.execute(
                select(func.count(SessionDB.session_id))
                .where(SessionDB.session_id == session_id)
            )
            count = result.scalar()
            exists = count > 0

            logger.debug(f"Session exists check: {session_id} = {exists}")
            return exists

        except Exception as e:
            logger.error(f"Error checking if session exists {session_id}: {str(e)}", exc_info=True)
            raise

    async def list_by_date_range(
            self,
            start_date: datetime,
            end_date: datetime,
            limit: Optional[int] = None
    ) -> List[SessionDB]:
        """
        Listar sesiones por rango de fechas

        Args:
            start_date: Fecha de inicio (inclusive)
            end_date: Fecha de fin (inclusive)
            limit: Máximo número de registros (opcional)

        Returns:
            List[SessionDB]: Sesiones en el rango de fechas
        """
        try:
            query = (
                select(SessionDB)
                .where(
                    and_(
                        SessionDB.created_at >= start_date,
                        SessionDB.created_at <= end_date
                    )
                )
                .order_by(SessionDB.created_at.desc())
            )

            if limit:
                query = query.limit(limit)

            result = await self.db.execute(query)
            sessions = result.scalars().all()

            logger.debug(f"Found {len(sessions)} sessions in date range {start_date} - {end_date}")
            return list(sessions)

        except Exception as e:
            logger.error(f"Error listing sessions by date range: {str(e)}", exc_info=True)
            raise