"""Health check route."""

import sqlite3

from fastapi import APIRouter, Depends

from app.config import get_settings
from app.database import get_db
from app.models import HealthResponse
from app.services.operations_service import get_health_status

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def health_check(conn: sqlite3.Connection = Depends(get_db)) -> HealthResponse:
    """Confirm the API service and SQLite database are working."""
    settings = get_settings()
    return get_health_status(conn, service_name=settings.app_name)
