from sqlalchemy import Column, String, Integer, Boolean, DateTime, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime, UTC
from typing import Optional

Base = declarative_base()


class SessionDB(Base):
    """
    SQLAlchemy model para sesiones en la base de datos.

    Representa el estado persistente de una sesión de Computer Use,
    incluyendo configuración, estado actual y estadísticas.
    """

    __tablename__ = "sessions"

    # Primary Key
    id = Column(String, primary_key=True)

    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)

    # Core session info
    title = Column(String(200), nullable=False)
    status = Column(String(50), default="created", nullable=False)  # SessionStatus

    # API Configuration
    api_key = Column(Text, nullable=False)  # Store encrypted in production
    model = Column(String(100), default="claude-sonnet-4-20250514", nullable=False)
    provider = Column(String(20), default="anthropic", nullable=False)  # APIProvider

    # Token and processing settings
    max_tokens = Column(Integer, default=4096, nullable=False)
    tool_version = Column(String(50), default="computer_use_20250124", nullable=False)  # ToolVersion
    thinking_enabled = Column(Boolean, default=False, nullable=False)
    thinking_budget = Column(Integer, nullable=True)

    # Advanced settings
    custom_prompt = Column(Text, nullable=True)
    only_n_most_recent_images = Column(Integer, default=3, nullable=False)
    token_efficient_tools = Column(Boolean, default=False, nullable=False)

    # Statistics (denormalized for performance)
    message_count = Column(Integer, default=0, nullable=False)
    total_tokens = Column(Integer, default=0, nullable=False)
    tool_executions_count = Column(Integer, default=0, nullable=False)
    error_count = Column(Integer, default=0, nullable=False)
    last_activity = Column(DateTime, nullable=True)

    # JSON field for additional metadata
    metadata = Column(JSON, default=dict, nullable=False)

    def __repr__(self):
        return f"<SessionDB(id='{self.id}', status='{self.status}', model='{self.model}')>"

    def __str__(self):
        return f"Session {self.id} ({self.status})"

    # Helper methods for conversion to DTOs
    def to_dict(self) -> dict:
        """Convert to dictionary for easy DTO conversion"""
        return {
            "session_id": self.id,
            "title": self.title,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "model": self.model,
            "provider": self.provider,
            "max_tokens": self.max_tokens,
            "tool_version": self.tool_version,
            "thinking_enabled": self.thinking_enabled,
            "thinking_budget": self.thinking_budget,
            "custom_prompt": self.custom_prompt,
            "only_n_most_recent_images": self.only_n_most_recent_images,
            "token_efficient_tools": self.token_efficient_tools,
            "message_count": self.message_count,
            "total_tokens": self.total_tokens,
            "tool_executions_count": self.tool_executions_count,
            "error_count": self.error_count,
            "last_activity": self.last_activity,
            "metadata": self.metadata
        }

    @classmethod
    def from_create_data(
            cls,
            session_id: str,
            title: str,
            api_key: str,
            model: str,
            provider: APIProvider,
            max_tokens: int,
            tool_version: ToolVersion,
            thinking_enabled: bool,
            thinking_budget: Optional[int],
            custom_prompt: Optional[str],
            only_n_most_recent_images: int,
            token_efficient_tools: bool
    ) -> "SessionDB":
        """Create SessionDB from session creation data"""
        return cls(
            id=session_id,
            title=title,
            status="created",
            api_key=api_key,
            model=model,
            provider=provider,
            max_tokens=max_tokens,
            tool_version=tool_version,
            thinking_enabled=thinking_enabled,
            thinking_budget=thinking_budget,
            custom_prompt=custom_prompt,
            only_n_most_recent_images=only_n_most_recent_images,
            token_efficient_tools=token_efficient_tools,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC)
        )