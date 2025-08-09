from typing import Optional, List, Tuple
from datetime import datetime
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func, and_, desc

from computer_use_demo.server.database.model.message import MessageDB
from computer_use_demo.server.models.message import (
    MessageCreate, MessageStatus, MessageRole
)

logger = logging.getLogger(__name__)


class MessageRepository:
    def __init__(self, db_session: AsyncSession):
        self.db = db_session

    async def create(self, session_id: str, message_data: MessageCreate, message_id: str) -> MessageDB:
        try:
            db_message = MessageDB.from_create_data(message_data, message_id, session_id)

            self.db.add(db_message)
            await self.db.commit()
            await self.db.refresh(db_message)

            logger.info(f"Message created in DB: {message_id}")
            return db_message

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error creating message in DB: {str(e)}", exc_info=True)
            raise

    async def get_by_id(self, session_id: str, message_id: str) -> Optional[MessageDB]:
        try:
            result = await self.db.execute(
                select(MessageDB).where(
                    and_(
                        MessageDB.message_id == message_id,
                        MessageDB.session_id == session_id
                    )
                )
            )
            message = result.scalar_one_or_none()

            if message:
                logger.debug(f"Message found in DB: {message_id}")
            else:
                logger.debug(f"Message not found in DB: {message_id}")

            return message

        except Exception as e:
            logger.error(f"Error getting message from DB {message_id}: {str(e)}", exc_info=True)
            raise

    async def list_by_session(
            self,
            session_id: str,
            skip: int = 0,
            limit: int = 100,
            role_filter: Optional[MessageRole] = None,
            status_filter: Optional[MessageStatus] = None
    ) -> Tuple[List[MessageDB], int]:
        try:
            query = select(MessageDB).where(MessageDB.session_id == session_id)

            if role_filter:
                query = query.where(MessageDB.role == role_filter)
            if status_filter:
                query = query.where(MessageDB.status == status_filter)

            query = query.order_by(MessageDB.created_at.asc())

            count_query = select(func.count(MessageDB.message_id)).where(MessageDB.session_id == session_id)
            if role_filter:
                count_query = count_query.where(MessageDB.role == role_filter)
            if status_filter:
                count_query = count_query.where(MessageDB.status == status_filter)

            total_result = await self.db.execute(count_query)
            total_count = total_result.scalar()

            paginated_query = query.offset(skip).limit(limit)
            messages_result = await self.db.execute(paginated_query)
            messages = messages_result.scalars().all()

            logger.debug(f"Listed {len(messages)} messages from session {session_id} (total: {total_count})")
            return list(messages), total_count

        except Exception as e:
            logger.error(f"Error listing messages from session {session_id}: {str(e)}", exc_info=True)
            raise

    async def update_status(self, message_id: str, new_status: MessageStatus) -> bool:
        try:
            result = await self.db.execute(
                update(MessageDB)
                .where(MessageDB.message_id == message_id)
                .values(
                    status=new_status,
                    updated_at=datetime.utcnow()
                )
            )
            await self.db.commit()

            updated = result.rowcount > 0
            if updated:
                logger.info(f"Message status updated in DB: {message_id} -> {new_status}")
            else:
                logger.debug(f"Message not found for status update: {message_id}")

            return updated

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error updating message status in DB {message_id}: {str(e)}", exc_info=True)
            raise

    async def update_processing_metadata(
            self,
            message_id: str,
            processing_time_ms: Optional[int] = None,
            input_tokens: Optional[int] = None,
            output_tokens: Optional[int] = None,
            tool_calls_count: Optional[int] = None,
            successful_tools: Optional[int] = None,
            failed_tools: Optional[int] = None
    ) -> bool:
        try:
            update_dict = {"updated_at": datetime.utcnow()}

            if processing_time_ms is not None:
                update_dict["processing_time_ms"] = processing_time_ms
            if input_tokens is not None:
                update_dict["input_tokens"] = input_tokens
            if output_tokens is not None:
                update_dict["output_tokens"] = output_tokens
            if tool_calls_count is not None:
                update_dict["tool_calls_count"] = tool_calls_count
            if successful_tools is not None:
                update_dict["successful_tools"] = successful_tools
            if failed_tools is not None:
                update_dict["failed_tools"] = failed_tools

            result = await self.db.execute(
                update(MessageDB)
                .where(MessageDB.message_id == message_id)
                .values(**update_dict)
            )
            await self.db.commit()

            updated = result.rowcount > 0
            if updated:
                logger.debug(f"Message metadata updated in DB: {message_id}")

            return updated

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error updating message metadata in DB {message_id}: {str(e)}", exc_info=True)
            raise

    async def delete_by_session(self, session_id: str) -> int:
        try:
            result = await self.db.execute(
                delete(MessageDB).where(MessageDB.session_id == session_id)
            )
            await self.db.commit()

            deleted_count = result.rowcount
            logger.info(f"Deleted {deleted_count} messages from session {session_id}")
            return deleted_count

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error deleting messages from session {session_id}: {str(e)}", exc_info=True)
            raise

    async def get_conversation_stats(self, session_id: str) -> dict:
        try:
            result = await self.db.execute(
                select(
                    MessageDB.role,
                    func.count(MessageDB.message_id).label('count'),
                    func.sum(MessageDB.input_tokens).label('input_tokens'),
                    func.sum(MessageDB.output_tokens).label('output_tokens'),
                    func.sum(MessageDB.tool_calls_count).label('tool_calls')
                )
                .where(MessageDB.session_id == session_id)
                .group_by(MessageDB.role)
            )

            stats = {
                "total_messages": 0,
                "user_messages": 0,
                "assistant_messages": 0,
                "system_messages": 0,
                "total_input_tokens": 0,
                "total_output_tokens": 0,
                "total_tool_calls": 0
            }

            for row in result:
                role, count, input_tokens, output_tokens, tool_calls = row
                stats["total_messages"] += count
                stats[f"{role}_messages"] = count
                stats["total_input_tokens"] += input_tokens or 0
                stats["total_output_tokens"] += output_tokens or 0
                stats["total_tool_calls"] += tool_calls or 0

            time_result = await self.db.execute(
                select(
                    func.min(MessageDB.created_at).label('first_message'),
                    func.max(MessageDB.updated_at).label('last_activity')
                )
                .where(MessageDB.session_id == session_id)
            )

            time_row = time_result.first()
            if time_row:
                stats["first_message"] = time_row.first_message
                stats["last_activity"] = time_row.last_activity

            return stats

        except Exception as e:
            logger.error(f"Error getting conversation stats for session {session_id}: {str(e)}", exc_info=True)
            raise

    async def session_exists(self, session_id: str) -> bool:
        try:
            result = await self.db.execute(
                select(func.count(MessageDB.message_id))
                .where(MessageDB.session_id == session_id)
            )
            count = result.scalar()
            return count > 0

        except Exception as e:
            logger.error(f"Error checking if session has messages {session_id}: {str(e)}", exc_info=True)
            raise

    async def get_latest_message(self, session_id: str) -> Optional[MessageDB]:
        try:
            result = await self.db.execute(
                select(MessageDB)
                .where(MessageDB.session_id == session_id)
                .order_by(desc(MessageDB.created_at))
                .limit(1)
            )
            message = result.scalar_one_or_none()

            if message:
                logger.debug(f"Latest message found for session {session_id}: {message.message_id}")

            return message

        except Exception as e:
            logger.error(f"Error getting latest message for session {session_id}: {str(e)}", exc_info=True)
            raise