from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Union, Literal
from datetime import datetime

MessageRole = Literal["user", "assistant", "system"]
MessageStatus = Literal["pending", "processing", "completed", "error", "interrupted"]


class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=50000, description="Message content")
    role: MessageRole = Field("user", description="Message role")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")


class MessageResponse(BaseModel):
    message_id: str
    session_id: str
    role: MessageRole
    content: Union[str, List[Dict[str, Any]]]
    status: MessageStatus
    created_at: datetime
    updated_at: datetime

    processing_time_ms: Optional[int] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None

    tool_calls_count: int = 0
    successful_tools: int = 0
    failed_tools: int = 0

    metadata: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


class MessageListResponse(BaseModel):
    messages: List[MessageResponse]
    session_id: str
    total_count: int
    page: int = 1
    page_size: int = 100
    has_next: bool = False