from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class HealthService:
    async def basic_health_check(self) -> bool:
        try:
            return True

        except Exception as e:
            logger.error(f"Health check failed: {str(e)}")
            return False