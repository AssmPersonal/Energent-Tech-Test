from pydantic import BaseModel, Field
from typing import Optional, Dict, Literal
from datetime import datetime

VNCActionType = Literal["click", "double_click", "right_click", "type", "key", "scroll"]
VNCStatus = Literal["available", "unavailable", "connecting", "connected", "error"]


class VNCInfo(BaseModel):
    session_id: str
    novnc_url: str
    websocket_url: str
    vnc_host: str = "localhost"
    vnc_port: int = 5900
    web_port: int = 6080
    screen_resolution: Dict[str, int] = {"width": 1024, "height": 768}
    status: VNCStatus = "available"

    display_number: int = 1
    connection_url: str = ""

    last_activity: Optional[datetime] = None
    uptime_seconds: Optional[int] = None

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class VNCActionRequest(BaseModel):
    action: VNCActionType = Field(..., description="Tipo de acción a ejecutar")

    x: Optional[int] = Field(None, ge=0, description="Coordenada X (para clicks/scroll)")
    y: Optional[int] = Field(None, ge=0, description="Coordenada Y (para clicks/scroll)")

    text: Optional[str] = Field(None, max_length=1000, description="Texto a escribir")

    key: Optional[str] = Field(None, description="Tecla especial (Enter, Tab, Escape, etc.)")

    scroll_direction: Optional[Literal["up", "down", "left", "right"]] = Field(None, description="Dirección del scroll")
    scroll_amount: Optional[int] = Field(3, ge=1, le=10, description="Cantidad de scroll")

    ctrl: bool = Field(False, description="Presionar Ctrl")
    alt: bool = Field(False, description="Presionar Alt")
    shift: bool = Field(False, description="Presionar Shift")

    description: Optional[str] = Field(None, max_length=200, description="Descripción de la acción")


class VNCActionResult(BaseModel):
    success: bool
    message: str
    action_type: VNCActionType
    execution_time_ms: Optional[int] = None

    screenshot_base64: Optional[str] = None

    error: Optional[str] = None
    error_code: Optional[str] = None

    timestamp: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class VNCScreenshot(BaseModel):
    session_id: str
    format: str = "png"
    width: int
    height: int
    size_bytes: int
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    data_base64: Optional[str] = None

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class VNCConnectionInfo(BaseModel):
    session_id: str
    connected: bool
    connection_id: str
    vnc_host: str
    vnc_port: int

    connected_at: Optional[datetime] = None
    last_activity: Optional[datetime] = None
    bytes_sent: int = 0
    bytes_received: int = 0

    client_ip: Optional[str] = None
    user_agent: Optional[str] = None

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


def create_vnc_info(session_id: str, base_url: str = "http://localhost") -> VNCInfo:
    return VNCInfo(
        session_id=session_id,
        novnc_url=f"{base_url}:6080/vnc.html?autoconnect=true&resize=remote",
        websocket_url=f"ws://{base_url.replace('http://', '')}:8000/api/v1/vnc/{session_id}/proxy",
        connection_url=f"vnc://localhost:5900"
    )


def create_click_action(x: int, y: int, double: bool = False, right: bool = False) -> VNCActionRequest:
    if double:
        action = "double_click"
    elif right:
        action = "right_click"
    else:
        action = "click"

    return VNCActionRequest(
        action=action,
        x=x,
        y=y,
        description=f"{action.replace('_', ' ').title()} at ({x}, {y})"
    )


def create_type_action(text: str) -> VNCActionRequest:
    return VNCActionRequest(
        action="type",
        text=text,
        description=f"Type: {text[:50]}{'...' if len(text) > 50 else ''}"
    )


def create_key_action(key: str, ctrl: bool = False, alt: bool = False, shift: bool = False) -> VNCActionRequest:
    modifiers = []
    if ctrl:
        modifiers.append("Ctrl")
    if alt:
        modifiers.append("Alt")
    if shift:
        modifiers.append("Shift")

    description = f"Press {'+'.join(modifiers + [key])}" if modifiers else f"Press {key}"

    return VNCActionRequest(
        action="key",
        key=key,
        ctrl=ctrl,
        alt=alt,
        shift=shift,
        description=description
    )


def create_success_result(action_type: VNCActionType,
                          message: str = "Action completed successfully") -> VNCActionResult:
    return VNCActionResult(
        success=True,
        message=message,
        action_type=action_type
    )


def create_error_result(action_type: VNCActionType, error: str,
                        error_code: str = "execution_failed") -> VNCActionResult:
    return VNCActionResult(
        success=False,
        message="Action failed",
        action_type=action_type,
        error=error,
        error_code=error_code
    )