from fastapi import APIRouter, HTTPException, status, WebSocket, WebSocketDisconnect
from fastapi.responses import RedirectResponse, Response
from datetime import datetime
import logging
import asyncio

from computer_use_demo.server.models.vnc import VNCInfo, VNCActionRequest
from computer_use_demo.server.services.session import SessionService
from computer_use_demo.server.services.vnc import VNCService

logger = logging.getLogger(__name__)


class VNCController:
    def __init__(self, vnc_service: VNCService, session_service: SessionService):
        self.router = APIRouter(
            prefix="/vnc",
            tags=["vnc", "virtual-desktop"],
            responses={
                404: {"description": "Session not found"},
                503: {"description": "VNC service unavailable"},
                500: {"description": "Internal server error"}
            }
        )

        self.session_service = session_service
        self.vnc_service = vnc_service
        self._register_routes()

        logger.info("VNCController initialized")

    def _register_routes(self):
        self.router.get(
            "/{session_id}",
            response_model=VNCInfo,
            summary="Get VNC connection info",
            description="Get VNC connection details and status for a session"
        )(self.get_vnc_info)

        self.router.get(
            "/{session_id}/screenshot",
            summary="Get current screenshot",
            description="Get current screenshot of the virtual desktop",
            responses={
                200: {"content": {"image/png": {}}},
                404: {"description": "Session not found"}
            }
        )(self.get_screenshot)

        self.router.get(
            "/{session_id}/novnc",
            summary="Redirect to noVNC client",
            description="Redirect to noVNC web client for the session"
        )(self.redirect_to_novnc)

        self.router.post(
            "/{session_id}/action",
            summary="Send manual action",
            description="Send manual mouse/keyboard action to the desktop"
        )(self.send_action)

        self.router.websocket("/{session_id}/proxy")(self.vnc_websocket_proxy)

    async def get_vnc_info(
            self,
            session_id: str
    ) -> VNCInfo:
        try:
            logger.debug(f"Getting VNC info for session: {session_id}")


            session = await self.session_service.get_session(session_id)
            if not session:
                logger.warning(f"Session not found: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "session_not_found",
                        "message": f"Session {session_id} not found",
                        "type": "vnc_session_not_found",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            vnc_info = await self.vnc_service.get_vnc_info(session_id)

            if not vnc_info:
                logger.error(f"VNC service unavailable for session: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "error": "vnc_unavailable",
                        "message": "VNC service is not available",
                        "type": "vnc_service_unavailable",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            logger.debug(f"VNC info retrieved for session: {session_id}")
            return vnc_info

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error getting VNC info for {session_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to get VNC information",
                    "type": "vnc_info_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def get_screenshot(
            self,
            session_id: str,
            format: str = "png"
    ):
        try:
            logger.debug(f"Taking screenshot for session: {session_id}")

            session = await self.session_service.get_session(session_id)
            if not session:
                logger.warning(f"Session not found for screenshot: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "session_not_found",
                        "message": f"Session {session_id} not found",
                        "type": "screenshot_session_not_found",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            screenshot_data = await self.vnc_service.take_screenshot(session_id, format)

            if not screenshot_data:
                logger.error(f"Failed to take screenshot for session: {session_id}")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "error": "screenshot_failed",
                        "message": "Failed to capture screenshot",
                        "type": "screenshot_capture_failed",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            media_type = f"image/{format}"
            logger.debug(f"Screenshot captured for session: {session_id}")

            return Response(
                content=screenshot_data,
                media_type=media_type,
                headers={
                    "Content-Disposition": f"inline; filename=screenshot_{session_id}.{format}",
                    "Cache-Control": "no-cache"
                }
            )

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error taking screenshot for {session_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to capture screenshot",
                    "type": "screenshot_failed",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def redirect_to_novnc(
            self,
            session_id: str
    ):
        try:
            logger.debug(f"Redirecting to noVNC for session: {session_id}")

            session = await self.session_service.get_session(session_id)
            if not session:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "session_not_found",
                        "message": f"Session {session_id} not found"
                    }
                )

            novnc_url = await self.vnc_service.get_novnc_url(session_id)

            if not novnc_url:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "error": "novnc_unavailable",
                        "message": "noVNC client is not available"
                    }
                )

            return RedirectResponse(url=novnc_url, status_code=302)

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error redirecting to noVNC for {session_id}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to redirect to noVNC"
                }
            )

    async def send_action(
            self,
            session_id: str,
            action_data: VNCActionRequest
    ):
        try:
            logger.info(f"Sending manual action to session {session_id}: {action_data.action}")

            session = await self.session_service.get_session(session_id)
            if not session:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "session_not_found",
                        "message": f"Session {session_id} not found"
                    }
                )

            result = await self.vnc_service.send_action(session_id, action_data)

            if not result.success:
                logger.warning(f"Action failed for session {session_id}: {result.error}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "error": "action_failed",
                        "message": result.error,
                        "type": "vnc_action_failed",
                        "session_id": session_id,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            logger.info(f"Action executed successfully for session {session_id}")
            return {
                "session_id": session_id,
                "action": action_data.action,
                "success": True,
                "result": result.message,
                "timestamp": datetime.utcnow().isoformat()
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error sending action to {session_id}: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "internal_server_error",
                    "message": "Failed to send action",
                    "type": "vnc_action_error",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

    async def vnc_websocket_proxy(
            self,
            websocket: WebSocket,
            session_id: str
    ):
        client_info = f"{websocket.client.host}:{websocket.client.port}" if websocket.client else "unknown"

        try:
            session = await self.session_service.get_session(session_id)
            if not session:
                logger.warning(f"VNC WebSocket rejected - session not found: {session_id}")
                await websocket.close(code=4004, reason="Session not found")
                return

            await websocket.accept()
            logger.info(f"VNC WebSocket connected - Session: {session_id}, Client: {client_info}")

            vnc_connection = await self.vnc_service.create_vnc_connection(session_id)

            if not vnc_connection:
                logger.error(f"Failed to connect to VNC server for session: {session_id}")
                await websocket.close(code=1011, reason="VNC connection failed")
                return

            await asyncio.gather(
                self._proxy_websocket_to_vnc(websocket, vnc_connection, self.vnc_service),
                self._proxy_vnc_to_websocket(vnc_connection, websocket, self.vnc_service),
                return_exceptions=True
            )

        except WebSocketDisconnect:
            logger.info(f"VNC WebSocket disconnected - Session: {session_id}, Client: {client_info}")
        except Exception as e:
            logger.error(f"VNC WebSocket error - Session: {session_id}: {str(e)}", exc_info=True)
            try:
                await websocket.close(code=1011, reason="Internal server error")
            except:
                pass
        finally:
            if 'vnc_connection' in locals():
                await self.vnc_service.close_vnc_connection(vnc_connection)
            logger.debug(f"VNC WebSocket cleanup completed - Session: {session_id}")

    async def _proxy_websocket_to_vnc(self, websocket: WebSocket, vnc_connection, vnc_service: VNCService):
        try:
            reader, writer = vnc_connection

            while True:
                data = await websocket.receive_bytes()
                success = await vnc_service.write_to_vnc(writer, data)
                if not success:
                    break

        except WebSocketDisconnect:
            pass
        except Exception as e:
            logger.error(f"Error in WebSocket->VNC proxy: {str(e)}")
            raise

    async def _proxy_vnc_to_websocket(self, vnc_connection, websocket: WebSocket, vnc_service: VNCService):
        try:
            reader, writer = vnc_connection

            while True:
                data = await vnc_service.read_from_vnc(reader)
                if not data:
                    break
                await websocket.send_bytes(data)

        except Exception as e:
            logger.error(f"Error in VNC->WebSocket proxy: {str(e)}")
            raise
