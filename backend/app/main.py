
from fastapi import FastAPI

from app.api.router import api_router


app = FastAPI(
    title="Nexora AI",
    description="Cloud-based Agentic AI Assistant",
    version="0.1.0"
)


app.include_router(
    api_router,
    prefix="/api"
)


@app.get("/")
def home():
    return {
        "name": "Nexora AI",
        "message": "Welcome to Nexora AI",
        "version": "0.1.0"
    }


@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": "Nexora AI Backend"
    }
