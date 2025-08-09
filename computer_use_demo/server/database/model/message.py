from datetime import datetime
from typing import Dict, Any, Optional
from sqlalchemy import Column, String, DateTime, Integer, ForeignKey, JSON
from sqlalchemy.ext.declarative import declarative_base

from computer_use_demo.server.models.message import MessageCreate, MessageStatus

Base = declarative_base()

class MessageDB(Base):
    __tablename__ = "messages"

    message_id = Column(String(36), primary_key=True, index=True)

    session_id = Column(String(36), ForeignKey("sessions.session_id"), nullable=False, index=True)

    role = Column(String(20), nullable=False)
    content = Column(JSON, nullable=False)
    status = Column(String(20), nullable=False, default="pending")

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    processing_time_ms = Column(Integer, nullable=True)
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)

    tool_calls_count = Column(Integer, nullable=False, default=0)
    successful_tools = Column(Integer, nullable=False, default=0)
    failed_tools = Column(Integer, nullable=False, default=0)

    metadata = Column(JSON, nullable=True)

    # Relationship to session (optional - if you want to load session data)
    # session = relationship("SessionDB", back_populates="messages")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "session_id": self.session_id,
            "role": self.role,
            "content": self.content,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "processing_time_ms": self.processing_time_ms,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "tool_calls_count": self.tool_calls_count,
            "successful_tools": self.successful_tools,
            "failed_tools": self.failed_tools,
            "metadata": self.metadata or {}
        }

    @classmethod
    def from_create_data(
            cls,
            message_data: MessageCreate,
            message_id: str,
            session_id: str
    ) -> "MessageDB":
        return cls(
            message_id=message_id,
            session_id=session_id,
            role=message_data.role,
            content=message_data.content,
            status="pending",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            processing_time_ms=None,
            input_tokens=None,
            output_tokens=None,
            tool_calls_count=0,
            successful_tools=0,
            failed_tools=0,
            metadata=message_data.metadata
        )

    def update_processing_results(
            self,
            status: MessageStatus,
            processing_time_ms: Optional[int] = None,
            input_tokens: Optional[int] = None,
            output_tokens: Optional[int] = None,
            tool_calls_count: Optional[int] = None,
            successful_tools: Optional[int] = None,
            failed_tools: Optional[int] = None
    ) -> None:
        self.status = status
        self.updated_at = datetime.utcnow()

        if processing_time_ms is not None:
            self.processing_time_ms = processing_time_ms
        if input_tokens is not None:
            self.input_tokens = input_tokens
        if output_tokens is not None:
            self.output_tokens = output_tokens
        if tool_calls_count is not None:
            self.tool_calls_count = tool_calls_count
        if successful_tools is not None:
            self.successful_tools = successful_tools
        if failed_tools is not None:
            self.failed_tools = failed_tools

    def has_tool_calls(self) -> bool:
        return self.tool_calls_count > 0

    def has_errors(self) -> bool:
        return self.failed_tools > 0 or self.status == "error"

    def is_completed(self) -> bool:
        return self.status in ["completed", "error", "interrupted"]

    def get_total_tokens(self) -> int:
        input_tokens = self.input_tokens or 0
        output_tokens = self.output_tokens or 0
        return input_tokens + output_tokens

    def __repr__(self) -> str:
        return f"<MessageDB(id={self.message_id}, session={self.session_id}, role={self.role}, status={self.status})>"