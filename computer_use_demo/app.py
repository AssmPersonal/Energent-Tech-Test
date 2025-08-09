import asyncio

from computer_use_demo.server.controllers.chat_controller import ChatController
from computer_use_demo.server.controllers.health_controller import HealthController
from computer_use_demo.server.controllers.session_controller import SessionController
from computer_use_demo.server.controllers.websocket_controller import WebSocketController
from computer_use_demo.server.database.repositories.message import MessageRepository
from computer_use_demo.server.database.repositories.session import SessionRepository
from computer_use_demo.server.services.chat import ChatService
from computer_use_demo.server.services.health import HealthService
from computer_use_demo.server.services.session import SessionService
from computer_use_demo.server.services.websocket import WebSocketService


async def main() -> None:
    session_repository = SessionRepository()
    message_repository = MessageRepository()

    session_service = SessionService(session_repository)
    chat_service = ChatService(message_repository, session_repository)
    websocket_service = WebSocketService()
    health_service = HealthService()

    session_controller = SessionController(session_service)
    chat_controller = ChatController(chat_service)
    health_controller = HealthController(health_service)
    websocket_controller = WebSocketController(websocket_service, chat_service)



if __name__ == "__main__":
    asyncio.run(main())