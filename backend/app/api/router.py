from app.api.routes.rag import router as rag_router

from fastapi import APIRouter
from app.api.routes.admin import router as admin_router
from app.api.routes.conversation import router as conversation_router
from app.api.routes.integrations import router as integrations_router


from app.api.routes.auth import router as auth_router
from app.api.routes.chat import router as chat_router

api_router = APIRouter()

api_router.include_router(auth_router)
api_router.include_router(chat_router)
api_router.include_router(admin_router)
api_router.include_router(conversation_router)
api_router.include_router(integrations_router)
api_router.include_router(rag_router)
