"""FastAPI application entry point for VoiceOps AI (Step 1: Read-only foundation)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.commerce_database import init_commerce_db
from app.config import get_settings
from app.database import init_db
from app.db_adapter import close_pg_pools
from app.routes.chat import router as chat_router
from app.routes.commerce import router as commerce_router
from app.routes.health import router as health_router
from app.routes.media import router as media_router
from app.routes.operations import router as operations_router
from app.routes.shopping import router as shopping_router
from app.routes.voice import router as voice_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize legacy and commerce database schemas once when the server starts."""
    init_db()
    init_commerce_db()
    try:
        yield
    finally:
        close_pg_pools()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "VoiceOps AI API with read-only synthetic SQLite endpoints, "
            "Gemini text chat, and Gemini Live voice streaming."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_origin_regex=settings.allowed_origin_regex,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(operations_router)
    app.include_router(commerce_router)
    app.include_router(shopping_router)
    app.include_router(media_router)
    app.include_router(chat_router)
    app.include_router(voice_router)
    return app


app = create_app()
