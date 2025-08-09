from pydantic import BaseModel, Field, field_validator
from typing import Optional, Dict, List, Literal
from datetime import datetime

from computer_use_demo.tools import ToolVersion

APIProvider = Literal["anthropic", "bedrock", "vertex"]
SessionStatus = Literal["created", "active", "processing", "idle", "completed", "error", "terminated"]

class SessionCreate(BaseModel):
    title: Optional[str] = Field(None, max_length=200, description="Optional session title")
    api_key: str = Field(..., min_length=10, description="Anthropic API key")
    model: str = Field("claude-sonnet-4-20250514", description="Model name")
    provider: APIProvider = Field("anthropic", description="API provider")

    max_tokens: int = Field(4096, ge=1, le=200000, description="Max tokens per response")
    tool_version: ToolVersion = Field("computer_use_20250124", description="Tool version")
    thinking_enabled: bool = Field(False, description="Enable thinking mode")
    thinking_budget: Optional[int] = Field(None, ge=0, le=50000, description="Thinking budget tokens")
    custom_prompt: Optional[str] = Field(None, max_length=10000, description="Custom system prompt suffix")
    only_n_most_recent_images: int = Field(3, ge=0, le=10, description="Number of recent images to keep")
    token_efficient_tools: bool = Field(False, description="Enable token-efficient tools beta")

    @field_validator('api_key')
    @classmethod
    def validate_api_key_format(cls, v):
        if not v.startswith('sk-'):
            raise ValueError('API key must start with sk-')
        return v

    @field_validator('thinking_budget')
    @classmethod
    def set_default_thinking_budget(cls, v, info):
        if info.data.get('thinking_enabled') and v is None:
            return 2048
        if not info.data.get('thinking_enabled'):
            return None
        return v

    @field_validator('title')
    @classmethod
    def generate_title_if_empty(cls, v):
        if not v or not v.strip():
            return f"Computer Use Task - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        return v.strip()


class SessionUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    model: Optional[str] = None
    max_tokens: Optional[int] = Field(None, ge=1, le=200000)
    thinking_enabled: Optional[bool] = None
    thinking_budget: Optional[int] = Field(None, ge=0, le=50000)
    custom_prompt: Optional[str] = Field(None, max_length=10000)
    only_n_most_recent_images: Optional[int] = Field(None, ge=0, le=10)
    token_efficient_tools: Optional[bool] = None

    class Config:
        exclude_unset = True


class SessionStats(BaseModel):
    message_count: int = 0
    total_tokens: int = 0
    tool_executions: int = 0
    last_activity: Optional[datetime] = None
    uptime_seconds: Optional[int] = None
    error_count: int = 0


class VNCInfo(BaseModel):
    novnc_url: str
    websocket_url: str
    vnc_host: str = "localhost"
    vnc_port: int = 5900
    screen_resolution: Dict[str, int] = {"width": 1024, "height": 768}
    status: str = "available"


class SessionEndpoints(BaseModel):
    chat: str
    stream: str
    vnc: str
    health: str


class SessionResponse(BaseModel):
    session_id: str
    title: str
    status: SessionStatus
    created_at: datetime
    updated_at: datetime

    model: str
    provider: APIProvider
    max_tokens: int
    tool_version: ToolVersion
    thinking_enabled: bool
    thinking_budget: Optional[int]
    custom_prompt: Optional[str]
    only_n_most_recent_images: int
    token_efficient_tools: bool

    stats: SessionStats
    vnc_info: VNCInfo
    endpoints: SessionEndpoints

    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class SessionListResponse(BaseModel):
    sessions: List[SessionResponse]
    total_count: int
    active_count: int
    page: int = 1
    page_size: int = 100
    has_next: bool = False


def create_vnc_info(session_id: str, base_url: str = "http://localhost") -> VNCInfo:
    return VNCInfo(
        novnc_url=f"{base_url}:6080/vnc.html?token={session_id}",
        websocket_url=f"ws://{base_url.replace('http://', '')}:8000/api/v1/vnc/{session_id}/proxy"
    )


def create_session_endpoints(session_id: str, base_url: str = "/api/v1") -> SessionEndpoints:
    return SessionEndpoints(
        chat=f"{base_url}/chat/{session_id}/messages",
        stream=f"ws://localhost:8000{base_url}/stream/{session_id}",
        vnc=f"{base_url}/vnc/{session_id}",
        health=f"{base_url}/health"
    )


def create_session_stats(
        message_count: int = 0,
        total_tokens: int = 0,
        tool_executions: int = 0,
        last_activity: Optional[datetime] = None,
        created_at: Optional[datetime] = None,
        error_count: int = 0
) -> SessionStats:
    uptime_seconds = None
    if created_at:
        uptime_seconds = int((datetime.utcnow() - created_at).total_seconds())

    return SessionStats(
        message_count=message_count,
        total_tokens=total_tokens,
        tool_executions=tool_executions,
        last_activity=last_activity,
        uptime_seconds=uptime_seconds,
        error_count=error_count
    )