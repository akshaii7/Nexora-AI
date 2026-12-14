from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.routes.voice import router as voice_router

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

allowed_origins = [
    "http://localhost:8501",
    "http://127.0.0.1:8501"
]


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