from fastapi import APIRouter, HTTPException, status
from typing import Dict, Any
from datetime import datetime
import logging

from computer_use_demo.server.services.health import HealthService

logger = logging.getLogger(__name__)

class HealthController:
    def __init__(self, health_service: HealthService):
        self.router = APIRouter(
            prefix="/health",
            tags=["health", "monitoring"],
            responses={
                503: {"description": "Service unavailable"},
                500: {"description": "Internal server error"}
            }
        )

        self.health_service = health_service

        self.startup_time = datetime.utcnow()

        self._register_routes()

        logger.info("HealthController initialized")

    def _register_routes(self):
        self.router.get(
            "/",
            summary="Basic health check",
            description="Basic health status of the API service"
        )(self.health_check)

    async def health_check(self) -> Dict[str, Any]:
        try:
            uptime = datetime.utcnow() - self.startup_time
            uptime_seconds = int(uptime.total_seconds())

            is_healthy = await self.health_service.basic_health_check()

            response = {
                "status": "healthy" if is_healthy else "unhealthy",
                "timestamp": datetime.utcnow().isoformat(),
                "service": "Claude Computer Use API",
                "version": "1.0.0",
                "uptime_seconds": uptime_seconds,
                "uptime_human": str(uptime).split('.')[0]
            }

            if not is_healthy:
                logger.warning("Basic health check failed")
                response["message"] = "Service experiencing issues"

            return response

        except Exception as e:
            logger.error(f"Health check failed: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "status": "unhealthy",
                    "error": "health_check_failed",
                    "message": "Health check encountered an error",
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
