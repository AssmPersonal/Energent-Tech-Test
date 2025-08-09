import asyncio
import logging
from typing import Optional, Dict, Any
from datetime import datetime

from computer_use_demo.server.models.vnc import (
    VNCInfo, VNCActionRequest, VNCActionResult, VNCConnectionInfo,
    create_vnc_info, create_success_result, create_error_result
)

logger = logging.getLogger(__name__)


class VNCService:
    def __init__(self, vnc_host: str = "localhost", vnc_port: int = 5900, web_port: int = 6080):
        self.vnc_host = vnc_host
        self.vnc_port = vnc_port
        self.web_port = web_port
        self.active_connections: Dict[str, VNCConnectionInfo] = {}

        logger.info(f"VNCService initialized - VNC: {vnc_host}:{vnc_port}, Web: {web_port}")

    async def get_vnc_info(self, session_id: str) -> Optional[VNCInfo]:
        try:
            is_available = await self._check_vnc_availability()

            if not is_available:
                logger.warning("VNC server is not available")
                return None

            vnc_info = create_vnc_info(session_id, f"http://{self.vnc_host}")
            vnc_info.vnc_host = self.vnc_host
            vnc_info.vnc_port = self.vnc_port
            vnc_info.web_port = self.web_port
            vnc_info.status = "available"

            resolution = await self._get_screen_resolution()
            if resolution:
                vnc_info.screen_resolution = resolution

            if session_id in self.active_connections:
                connection = self.active_connections[session_id]
                if connection.connected_at:
                    uptime = (datetime.utcnow() - connection.connected_at).total_seconds()
                    vnc_info.uptime_seconds = int(uptime)
                    vnc_info.last_activity = connection.last_activity

            logger.debug(f"VNC info generated for session: {session_id}")
            return vnc_info

        except Exception as e:
            logger.error(f"Error getting VNC info for session {session_id}: {str(e)}")
            return None

    async def take_screenshot(self, session_id: str, format: str = "png") -> Optional[bytes]:
        try:
            logger.debug(f"Taking screenshot for session {session_id} in format {format}")

            cmd = f"DISPLAY=:1 xwd -root -out /tmp/screenshot_{session_id}.xwd"
            process = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                logger.error(f"xwd failed: {stderr.decode()}")
                return None

            convert_cmd = f"convert /tmp/screenshot_{session_id}.xwd /tmp/screenshot_{session_id}.{format}"
            convert_process = await asyncio.create_subprocess_shell(
                convert_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await convert_process.communicate()

            if convert_process.returncode != 0:
                logger.error(f"ImageMagick convert failed: {stderr.decode()}")
                return None

            try:
                with open(f"/tmp/screenshot_{session_id}.{format}", "rb") as f:
                    screenshot_data = f.read()

                await asyncio.create_subprocess_shell(f"rm -f /tmp/screenshot_{session_id}.*")

                logger.debug(f"Screenshot captured: {len(screenshot_data)} bytes")
                return screenshot_data

            except FileNotFoundError:
                logger.error(f"Screenshot file not found: /tmp/screenshot_{session_id}.{format}")
                return None

        except Exception as e:
            logger.error(f"Error taking screenshot for session {session_id}: {str(e)}")
            return None

    async def get_novnc_url(self, session_id: str) -> Optional[str]:
        try:
            is_available = await self._check_web_availability()

            if not is_available:
                logger.warning("noVNC web server is not available")
                return None

            novnc_url = f"http://{self.vnc_host}:{self.web_port}/vnc.html?autoconnect=true&resize=remote&host={self.vnc_host}&port={self.vnc_port}"

            logger.debug(f"noVNC URL generated for session {session_id}: {novnc_url}")
            return novnc_url

        except Exception as e:
            logger.error(f"Error getting noVNC URL for session {session_id}: {str(e)}")
            return None

    async def send_action(self, session_id: str, action_data: VNCActionRequest) -> VNCActionResult:
        start_time = datetime.utcnow()

        try:
            logger.info(f"Executing VNC action for session {session_id}: {action_data.action}")

            if not await self._check_vnc_availability():
                return create_error_result(action_data.action, "VNC server not available", "vnc_unavailable")

            if action_data.action in ["click", "double_click", "right_click"]:
                success = await self._execute_click_action(action_data)
            elif action_data.action == "type":
                success = await self._execute_type_action(action_data)
            elif action_data.action == "key":
                success = await self._execute_key_action(action_data)
            elif action_data.action == "scroll":
                success = await self._execute_scroll_action(action_data)
            else:
                return create_error_result(action_data.action, f"Unknown action type: {action_data.action}",
                                           "invalid_action")

            execution_time = int((datetime.utcnow() - start_time).total_seconds() * 1000)

            if session_id in self.active_connections:
                self.active_connections[session_id].last_activity = datetime.utcnow()

            if success:
                result = create_success_result(action_data.action, f"Action {action_data.action} executed successfully")
                result.execution_time_ms = execution_time
                logger.info(f"VNC action completed successfully: {action_data.action}")
                return result
            else:
                return create_error_result(action_data.action, "Action execution failed", "execution_failed")

        except Exception as e:
            execution_time = int((datetime.utcnow() - start_time).total_seconds() * 1000)
            logger.error(f"Error executing VNC action for session {session_id}: {str(e)}")

            result = create_error_result(action_data.action, str(e), "execution_error")
            result.execution_time_ms = execution_time
            return result

    async def create_vnc_connection(self, session_id: str) -> Optional[tuple]:
        try:
            logger.info(f"Creating VNC connection for session: {session_id}")

            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.vnc_host, self.vnc_port),
                timeout=10.0
            )

            connection_info = VNCConnectionInfo(
                session_id=session_id,
                connected=True,
                connection_id=f"vnc_{session_id}_{int(datetime.utcnow().timestamp())}",
                vnc_host=self.vnc_host,
                vnc_port=self.vnc_port,
                connected_at=datetime.utcnow()
            )

            self.active_connections[session_id] = connection_info
            logger.info(f"VNC TCP connection established for session: {session_id}")

            return reader, writer

        except (OSError, asyncio.TimeoutError) as e:
            logger.error(f"Error creating VNC connection for session {session_id}: {str(e)}")
            return None

    async def close_vnc_connection(self, connection) -> None:
        try:
            if connection and len(connection) == 2:
                reader, writer = connection

                writer.close()
                await writer.wait_closed()

                session_to_remove = None
                for session_id, conn_info in self.active_connections.items():
                    session_to_remove = session_id
                    break

                if session_to_remove:
                    del self.active_connections[session_to_remove]
                    logger.info(f"VNC connection closed for session: {session_to_remove}")

        except Exception as e:
            logger.error(f"Error closing VNC connection: {str(e)}")

    async def _check_vnc_availability(self) -> bool:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.vnc_host, self.vnc_port),
                timeout=5.0
            )
            writer.close()
            await writer.wait_closed()
            return True
        except (OSError, asyncio.TimeoutError):
            return False

    async def _check_web_availability(self) -> bool:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.vnc_host, self.web_port),
                timeout=5.0
            )
            writer.close()
            await writer.wait_closed()
            return True
        except (OSError, asyncio.TimeoutError):
            return False

    async def _get_screen_resolution(self) -> Optional[Dict[str, int]]:
        try:
            cmd = "DISPLAY=:1 xdpyinfo | grep dimensions"
            process = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await process.communicate()

            if process.returncode == 0:
                output = stdout.decode().strip()
                if "dimensions:" in output:
                    dimensions = output.split("dimensions:")[1].split()[0]
                    width, height = map(int, dimensions.split("x"))
                    return {"width": width, "height": height}

            return {"width": 1024, "height": 768}  # Default

        except Exception as e:
            logger.warning(f"Error getting screen resolution: {str(e)}")
            return {"width": 1024, "height": 768}  # Default

    async def _execute_click_action(self, action: VNCActionRequest) -> bool:
        try:
            if action.x is None or action.y is None:
                logger.error("Click action requires x and y coordinates")
                return False

            if action.action == "click":
                cmd = f"DISPLAY=:1 xdotool mousemove {action.x} {action.y} click 1"
            elif action.action == "double_click":
                cmd = f"DISPLAY=:1 xdotool mousemove {action.x} {action.y} click --repeat 2 1"
            elif action.action == "right_click":
                cmd = f"DISPLAY=:1 xdotool mousemove {action.x} {action.y} click 3"

            process = await asyncio.create_subprocess_shell(cmd)
            await process.communicate()

            return process.returncode == 0

        except Exception as e:
            logger.error(f"Error executing click action: {str(e)}")
            return False

    async def _execute_type_action(self, action: VNCActionRequest) -> bool:
        try:
            if not action.text:
                logger.error("Type action requires text")
                return False

            escaped_text = action.text.replace('"', '\\"').replace("'", "\\'")
            cmd = f'DISPLAY=:1 xdotool type "{escaped_text}"'

            process = await asyncio.create_subprocess_shell(cmd)
            await process.communicate()

            return process.returncode == 0

        except Exception as e:
            logger.error(f"Error executing type action: {str(e)}")
            return False

    async def _execute_key_action(self, action: VNCActionRequest) -> bool:
        try:
            if not action.key:
                logger.error("Key action requires key")
                return False

            modifiers = []
            if action.ctrl:
                modifiers.append("ctrl")
            if action.alt:
                modifiers.append("alt")
            if action.shift:
                modifiers.append("shift")

            key_combination = "+".join(modifiers + [action.key])
            cmd = f"DISPLAY=:1 xdotool key {key_combination}"

            process = await asyncio.create_subprocess_shell(cmd)
            await process.communicate()

            return process.returncode == 0

        except Exception as e:
            logger.error(f"Error executing key action: {str(e)}")
            return False

    async def _execute_scroll_action(self, action: VNCActionRequest) -> bool:
        try:
            if action.x is None or action.y is None:
                logger.error("Scroll action requires x and y coordinates")
                return False

            scroll_buttons = {
                "up": "4",
                "down": "5",
                "left": "6",
                "right": "7"
            }

            button = scroll_buttons.get(action.scroll_direction, "5")
            amount = action.scroll_amount or 3

            cmd = f"DISPLAY=:1 xdotool mousemove {action.x} {action.y}"
            for _ in range(amount):
                cmd += f" && DISPLAY=:1 xdotool click {button}"

            process = await asyncio.create_subprocess_shell(cmd)
            await process.communicate()

            return process.returncode == 0

        except Exception as e:
            logger.error(f"Error executing scroll action: {str(e)}")
            return False


    async def read_from_vnc(self, reader) -> Optional[bytes]:
        try:
            data = await reader.read(4096)  # Buffer de 4KB
            return data if data else None
        except Exception as e:
            logger.warning(f"Error reading from VNC: {str(e)}")
            return None

    async def write_to_vnc(self, writer, data: bytes) -> bool:
        try:
            writer.write(data)
            await writer.drain()
            return True
        except Exception as e:
            logger.warning(f"Error writing to VNC: {str(e)}")
            return False