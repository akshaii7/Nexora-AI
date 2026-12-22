import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.routes.voice import router as voice_router
from app.core.config import settings
from app.services.email_service import validate_email_config_for_startup

validate_email_config_for_startup()

# Register voice routes under /api/voice via api_router
api_router.include_router(voice_router)


app = FastAPI(
    title="Nexora AI",
    description="Cloud-based Agentic AI Assistant",
    version="0.1.0"
)


# ==========================================
# CORS CONFIGURATION
# ==========================================

_base_origins = [
    "http://localhost:8501",
    "http://127.0.0.1:8501",
    "https://nexora-ai-am5y.onrender.com",
]
if settings.FRONTEND_URL:
    _base_origins.append(settings.FRONTEND_URL.strip().rstrip("/"))

_env_cors = os.getenv("CORS_ORIGINS") or settings.CORS_ORIGINS or ""
for _origin in _env_cors.split(","):
    _cleaned = _origin.strip().rstrip("/")
    if _cleaned:
        _base_origins.append(_cleaned)

allowed_origins = list(dict.fromkeys(_base_origins))


app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=[
        "GET",
        "POST",
        "PATCH",
        "DELETE",
        "OPTIONS"
    ],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept"
    ]
)


# ==========================================
# API ROUTER
# ==========================================

app.include_router(
    api_router,
    prefix="/api"
)


# ==========================================
# HOME ENDPOINT
# ==========================================

@app.get("/")
def home():

    return {
        "name": "Nexora AI",
        "message": "Welcome to Nexora AI",
        "version": "0.1.0"
    }


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/api/health", tags=["Health"])
def health_check():

    return {
        "status": "healthy",
        "service": "Nexora AI Backend"
    }