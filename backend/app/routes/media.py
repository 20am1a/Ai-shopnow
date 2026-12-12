"""Backend product image resolution and persistent local file serving via Pixabay."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.commerce_database import get_commerce_db
from app.config import get_settings
from app.services.product_image_service import (
    CACHE_TTL_HOURS,
    ProductImageQuery,
    resolve_local_media_file,
    resolve_product_images,
)

router = APIRouter(prefix="/commerce/media", tags=["Product Media"])


class ProductImageQueryItem(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=160)
    category: str = Field(min_length=1, max_length=100)
    department: str = Field(default="", max_length=100)


class ProductImageResolveRequest(BaseModel):
    products: list[ProductImageQueryItem] = Field(default_factory=list, max_length=120)


class ResolvedProductImageSchema(BaseModel):
    product_id: str
    available: bool
    image_url: str | None = None
    query_used: str
    cached_from: str
    pixabay_id: int | None = None
    photographer: str | None = None
    page_url: str | None = None
    source: str = "Pixabay"
    reason: str | None = None


class ProductImageResolveResponse(BaseModel):
    pixabay_configured: bool
    cache_ttl_hours: int = CACHE_TTL_HOURS
    images: dict[str, ResolvedProductImageSchema]


@router.post("/resolve", response_model=ProductImageResolveResponse)
def resolve_catalog_images(
    payload: ProductImageResolveRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> ProductImageResolveResponse:
    """Resolve dynamic Pixabay photography using 24-hour search cache and persistent storage."""
    settings = get_settings()
    queries = [
        ProductImageQuery(
            product_id=item.id,
            title=item.title,
            category=item.category,
            department=item.department,
        )
        for item in payload.products
    ]
    configured, resolved = resolve_product_images(conn, queries, settings=settings)
    return ProductImageResolveResponse(
        pixabay_configured=configured,
        cache_ttl_hours=CACHE_TTL_HOURS,
        images={
            pid: ResolvedProductImageSchema(
                product_id=val.product_id,
                available=val.available,
                image_url=val.image_url,
                query_used=val.query_used,
                cached_from=val.cached_from,
                pixabay_id=val.pixabay_id,
                photographer=val.photographer,
                page_url=val.page_url,
                source=val.source,
                reason=val.reason,
            )
            for pid, val in resolved.items()
        },
    )


@router.get("/files/{filename}")
def get_cached_product_image(filename: str) -> FileResponse:
    """Serve persistently cached product photographs from local server storage."""
    settings = get_settings()
    file_path = resolve_local_media_file(filename, settings.product_images_dir)
    if file_path is None:
        raise HTTPException(status_code=404, detail="Cached product image not found.")
    return FileResponse(
        path=file_path,
        headers={"Cache-Control": "public, max-age=86400"},
    )
