import asyncio
import json
import uuid
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime
from fastapi import WebSocket

from computer_use_demo.loop import sampling_loop, APIProvider
from computer_use_demo.server.models.message import (
    MessageCreate, MessageResponse, MessageListResponse
)

logger = logging.getLogger(__name__)


class ChatService:
    def __init__(self, message_repo, session_repo):
        self.message_repo = message_repo
        self.session_repo = session_repo

    async def validate_session(self, session_id: str) -> bool:
        try:
            session = await self.session_repo.get_by_id(session_id)
            if not session:
                logger.warning(f"Session not found: {session_id}")
                return False

            valid_statuses = ["created", "active", "idle"]
            if session.status not in valid_statuses:
                logger.warning(f"Session {session_id} has invalid status: {session.status}")
                return False

            logger.debug(f"Session validated: {session_id}")
            return True

        except Exception as e:
            logger.error(f"Error validating session {session_id}: {str(e)}")
            return False

    async def process_message(self, session_id: str, message_data: MessageCreate) -> MessageResponse:
        try:
            if not await self.validate_session(session_id):
                raise ValueError(f"Invalid or inactive session: {session_id}")

            session = await self.session_repo.get_by_id(session_id)
            if not session:
                raise ValueError(f"Session not found: {session_id}")

            user_message_id = str(uuid.uuid4())
            await self.message_repo.create(session_id, message_data, user_message_id)

            await self.session_repo.update_status(session_id, "processing")

            conversation_history = await self._build_conversation_history(session_id)

            start_time = datetime.utcnow()

            try:
                assistant_content = []
                tool_executions = []

                def output_callback(content_block):
                    assistant_content.append(content_block)

                def tool_output_callback(tool_result, tool_id):
                    tool_executions.append({
                        "tool_id": tool_id,
                        "result": tool_result,
                        "success": not tool_result.error
                    })

                def api_response_callback(request, response, error):
                    if error:
                        logger.warning(f"API error in sampling_loop: {error}")

                updated_messages = await sampling_loop(
                    model=session.model,
                    provider=APIProvider(session.provider),
                    system_prompt_suffix=session.custom_prompt or "",
                    messages=conversation_history,
                    output_callback=output_callback,
                    tool_output_callback=tool_output_callback,
                    api_response_callback=api_response_callback,
                    api_key=session.api_key,
                    only_n_most_recent_images=session.only_n_most_recent_images,
                    max_tokens=session.max_tokens,
                    tool_version=session.tool_version,
                    thinking_budget=session.thinking_budget if session.thinking_enabled else None,
                    token_efficient_tools_beta=session.token_efficient_tools
                )

                processing_time = int((datetime.utcnow() - start_time).total_seconds() * 1000)

                assistant_message = await self._save_assistant_response(
                    session_id=session_id,
                    assistant_content=assistant_content,
                    tool_executions=tool_executions,
                    processing_time_ms=processing_time,
                    updated_messages=updated_messages
                )

                await self.session_repo.update_status(session_id, "active")

                await self._update_session_stats(session_id)

                logger.info(f"Message processed successfully: {assistant_message.message_id}")
                return assistant_message

            except Exception as e:
                await self.message_repo.update_status(user_message_id, "error")
                await self.session_repo.update_status(session_id, "error")
                raise

        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error processing message in session {session_id}: {str(e)}", exc_info=True)
            raise

    async def get_conversation_history(
            self,
            session_id: str,
            skip: int = 0,
            limit: int = 100,
            include_tool_calls: bool = True
    ) -> Optional[MessageListResponse]:
        try:
            if not await self.session_repo.exists(session_id):
                return None

            messages_db, total_count = await self.message_repo.list_by_session(
                session_id=session_id,
                skip=skip,
                limit=limit
            )

            messages = []
            for msg_db in messages_db:
                message_response = await self._convert_db_to_response(msg_db, include_tool_calls)
                messages.append(message_response)

            return MessageListResponse(
                messages=messages,
                session_id=session_id,
                total_count=total_count,
                page=(skip // limit) + 1,
                page_size=limit,
                has_next=(skip + limit) < total_count
            )

        except Exception as e:
            logger.error(f"Error getting conversation history for {session_id}: {str(e)}", exc_info=True)
            raise

    async def get_message_by_id(self, session_id: str, message_id: str) -> Optional[MessageResponse]:
        try:
            message_db = await self.message_repo.get_by_id(session_id, message_id)
            if not message_db:
                return None

            return await self._convert_db_to_response(message_db, include_tool_calls=True)

        except Exception as e:
            logger.error(f"Error getting message {message_id}: {str(e)}", exc_info=True)
            raise

    async def process_message_with_websocket(
            self,
            session_id: str,
            message_data: MessageCreate,
            websocket: WebSocket
    ) -> MessageResponse:
        try:
            if not await self.validate_session(session_id):
                await self._send_websocket_error(websocket, "Invalid or inactive session")
                raise ValueError(f"Invalid or inactive session: {session_id}")

            session = await self.session_repo.get_by_id(session_id)
            if not session:
                await self._send_websocket_error(websocket, "Session not found")
                raise ValueError(f"Session not found: {session_id}")

            await self._send_websocket_event(websocket, "processing_started", {
                "session_id": session_id,
                "message": "Processing your message..."
            })

            user_message_id = str(uuid.uuid4())
            await self.message_repo.create(session_id, message_data, user_message_id)

            await self._send_websocket_event(websocket, "user_message_saved", {
                "message_id": user_message_id,
                "content": message_data.content
            })

            await self.session_repo.update_status(session_id, "processing")

            conversation_history = await self._build_conversation_history(session_id)

            start_time = datetime.utcnow()

            try:
                assistant_content = []
                tool_executions = []

                def websocket_output_callback(content_block):
                    assistant_content.append(content_block)

                    asyncio.create_task(self._send_websocket_event(websocket, "assistant_content", {
                        "type": content_block.get("type"),
                        "content": content_block
                    }))

                def websocket_tool_callback(tool_result, tool_id):
                    tool_executions.append({
                        "tool_id": tool_id,
                        "result": tool_result,
                        "success": not tool_result.error
                    })

                    asyncio.create_task(self._send_websocket_event(websocket, "tool_execution", {
                        "tool_id": tool_id,
                        "tool_name": getattr(tool_result, 'tool_name', 'unknown'),
                        "success": not tool_result.error,
                        "output": tool_result.output if tool_result.output else None,
                        "error": tool_result.error if tool_result.error else None,
                        "has_image": bool(tool_result.base64_image)
                    }))

                def websocket_api_callback(request, response, error):
                    if error:
                        logger.warning(f"API error in sampling_loop: {error}")
                        asyncio.create_task(self._send_websocket_event(websocket, "api_error", {
                            "error": str(error)
                        }))

                await self._send_websocket_event(websocket, "sampling_loop_started", {
                    "model": session.model,
                    "provider": session.provider
                })

                updated_messages = await sampling_loop(
                    model=session.model,
                    provider=APIProvider(session.provider),
                    system_prompt_suffix=session.custom_prompt or "",
                    messages=conversation_history,
                    output_callback=websocket_output_callback,
                    tool_output_callback=websocket_tool_callback,
                    api_response_callback=websocket_api_callback,
                    api_key=session.api_key,
                    only_n_most_recent_images=session.only_n_most_recent_images,
                    max_tokens=session.max_tokens,
                    tool_version=session.tool_version,
                    thinking_budget=session.thinking_budget if session.thinking_enabled else None,
                    token_efficient_tools_beta=session.token_efficient_tools
                )

                processing_time = int((datetime.utcnow() - start_time).total_seconds() * 1000)

                assistant_message = await self._save_assistant_response(
                    session_id=session_id,
                    assistant_content=assistant_content,
                    tool_executions=tool_executions,
                    processing_time_ms=processing_time,
                    updated_messages=updated_messages
                )

                await self.session_repo.update_status(session_id, "active")

                await self._update_session_stats(session_id)

                await self._send_websocket_event(websocket, "processing_completed", {
                    "message_id": assistant_message.message_id,
                    "processing_time_ms": processing_time,
                    "tool_calls": len(tool_executions),
                    "successful_tools": sum(1 for t in tool_executions if t["success"])
                })

                logger.info(f"Message processed with WebSocket streaming: {assistant_message.message_id}")
                return assistant_message

            except Exception as e:
                await self.message_repo.update_status(user_message_id, "error")
                await self.session_repo.update_status(session_id, "error")

                await self._send_websocket_event(websocket, "processing_error", {
                    "error": str(e),
                    "message": "Failed to process message"
                })
                raise

        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error processing message with WebSocket in session {session_id}: {str(e)}", exc_info=True)
            await self._send_websocket_error(websocket, "Internal server error")
            raise

    async def _build_conversation_history(self, session_id: str):
        from anthropic.types.beta import BetaMessageParam

        messages_db, _ = await self.message_repo.list_by_session(session_id, limit=1000)

        conversation = []
        for msg_db in messages_db:
            message = BetaMessageParam(
                role=msg_db.role,
                content=msg_db.content
            )
            conversation.append(message)

        return conversation

    async def _save_assistant_response(
            self,
            session_id: str,
            assistant_content: List[Dict[str, Any]],
            tool_executions: List[Dict[str, Any]],
            processing_time_ms: int,
            updated_messages: List[Dict[str, Any]]
    ) -> MessageResponse:
        assistant_message = None
        for msg in reversed(updated_messages):
            if msg.get("role") == "assistant":
                assistant_message = msg
                break

        if not assistant_message:
            raise ValueError("No assistant response found in sampling_loop result")

        assistant_message_data = MessageCreate(
            content=assistant_message["content"],
            role="assistant"
        )

        assistant_message_id = str(uuid.uuid4())
        await self.message_repo.create(
            session_id, assistant_message_data, assistant_message_id
        )

        tool_calls_count = len(tool_executions)
        successful_tools = sum(1 for tool in tool_executions if tool["success"])
        failed_tools = tool_calls_count - successful_tools

        await self.message_repo.update_processing_metadata(
            message_id=assistant_message_id,
            processing_time_ms=processing_time_ms,
            tool_calls_count=tool_calls_count,
            successful_tools=successful_tools,
            failed_tools=failed_tools
        )

        await self.message_repo.update_status(assistant_message_id, "completed")

        updated_db = await self.message_repo.get_by_id(session_id, assistant_message_id)
        return await self._convert_db_to_response(updated_db, include_tool_calls=True)

    async def _convert_db_to_response(self, msg_db, include_tool_calls: bool = True) -> MessageResponse:
        return MessageResponse(
            message_id=msg_db.message_id,
            session_id=msg_db.session_id,
            role=msg_db.role,
            content=msg_db.content,
            status=msg_db.status,
            created_at=msg_db.created_at,
            updated_at=msg_db.updated_at,
            processing_time_ms=msg_db.processing_time_ms,
            input_tokens=msg_db.input_tokens,
            output_tokens=msg_db.output_tokens,
            tool_calls_count=msg_db.tool_calls_count,
            successful_tools=msg_db.successful_tools,
            failed_tools=msg_db.failed_tools,
            metadata=msg_db.metadata
        )

    async def _update_session_stats(self, session_id: str) -> None:
        try:
            stats = await self.message_repo.get_conversation_stats(session_id)

            await self.session_repo.update_activity(
                session_id=session_id,
                message_count=stats.get("total_messages", 0),
                total_tokens=stats.get("total_input_tokens", 0) + stats.get("total_output_tokens", 0),
                tool_executions=stats.get("total_tool_calls", 0)
            )

        except Exception as e:
            logger.warning(f"Failed to update session stats for {session_id}: {str(e)}")

    async def _send_websocket_event(self, websocket: WebSocket, event_type: str, data: dict):
        try:
            message = {
                "event": event_type,
                "timestamp": datetime.utcnow().isoformat(),
                **data
            }
            await websocket.send_text(json.dumps(message))

        except Exception as e:
            logger.warning(f"Failed to send WebSocket event {event_type}: {str(e)}")

    async def _send_websocket_error(self, websocket: WebSocket, error_message: str):
        try:
            error_event = {
                "event": "error",
                "timestamp": datetime.utcnow().isoformat(),
                "error": "processing_error",
                "message": error_message
            }
            await websocket.send_text(json.dumps(error_event))

        except Exception as e:
            logger.warning(f"Failed to send WebSocket error: {str(e)}")