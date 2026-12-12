"""Backend Pixabay product image search, 24-hour cache, and local image persistence."""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import dotenv_values

from app.config import BACKEND_DIR, Settings

logger = logging.getLogger(__name__)

PIXABAY_API_URL = "https://pixabay.com/api/"
CACHE_TTL_HOURS = 24
MAX_IMAGE_BYTES = 5 * 1024 * 1024
PLACEHOLDER_PIXABAY_KEYS = {"", "your_pixabay_key_here", "your_key_here"}
FILENAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,120}\.(jpg|jpeg|png|webp)$")

CONTENT_TYPE_TO_EXT = {
    "image/jpeg": ("jpg", "image/jpeg"),
    "image/jpg": ("jpg", "image/jpeg"),
    "image/png": ("png", "image/png"),
    "image/webp": ("webp", "image/webp"),
}


@dataclass(frozen=True)
class ProductImageQuery:
    product_id: str
    title: str
    category: str
    department: str


@dataclass(frozen=True)
class ResolvedProductImage:
    product_id: str
    available: bool
    image_url: str | None
    query_used: str
    cached_from: str
    pixabay_id: int | None = None
    photographer: str | None = None
    page_url: str | None = None
    source: str = "Pixabay"
    reason: str | None = None


def resolve_pixabay_api_key(settings: Settings) -> str:
    """Resolve PIXABAY_API_KEY cleanly from env vars or backend/.env without leaking secrets."""
    if "PIXABAY_API_KEY" in os.environ:
        candidate = os.environ["PIXABAY_API_KEY"].strip()
    elif settings.pixabay_api_key:
        candidate = settings.pixabay_api_key.strip()
    else:
        env_values = dotenv_values(BACKEND_DIR / ".env")
        candidate = str(env_values.get("PIXABAY_API_KEY") or "").strip()

    if candidate.lower() in PLACEHOLDER_PIXABAY_KEYS:
        return ""
    return candidate


def build_pixabay_queries(
    title: str,
    category: str,
    department: str,
) -> list[str]:
    """Map product title, category, and department to Pixabay product search queries."""
    combined = f"{department} {category} {title}".lower()

    if "shirt" in combined or "menswear" in combined or "male_clothing" in combined or (
        "men" in combined and "women" not in combined
    ):
        primary = "men's casual shirt product photography"
    elif "dress" in combined or "female_clothing" in combined or "women" in combined:
        primary = "women's fashion dress product photography"
    elif "kid" in combined or "child" in combined:
        primary = "kids fashion clothing product photography"
    elif "electronic" in combined or "headset" in combined or "watch" in combined or "audio" in combined:
        primary = "electronics product photography"
    elif "home" in combined or "lamp" in combined or "decor" in combined or "furniture" in combined:
        primary = "home decor product photography"
        specific_terms = [
            "sofa", "bed", "chair", "nightstand", "vanity", "mirror", "swing",
            "frame", "plant", "planter", "mug", "spice", "blender", "cooktop",
            "microwave", "stockpot", "wok", "board", "tray", "lunch", "tiffin",
        ]
        if any(term in title.lower() for term in specific_terms):
            clean_title = re.sub(r"[^a-zA-Z0-9\s]", " ", title).strip()
            return [f"{clean_title[:50]} product photography", primary]
    else:
        clean_base = re.sub(r"[^a-zA-Z0-9\s]", " ", f"{category} {title}").strip()
        primary = f"{clean_base[:60]} product photography".strip()

    # Keep title tokens as a targeted secondary query if unique department hits run out.
    title_words = [
        w
        for w in re.sub(r"[^a-zA-Z0-9\s]", " ", title).split()
        if len(w) > 2
    ][:3]
    dept_hint = department.strip() or category.strip()
    secondary = " ".join([dept_hint, *title_words]).strip()

    queries = [primary]
    if secondary and secondary.lower() != primary.lower():
        queries.append(secondary)
    return queries


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _is_fresh(raw_timestamp: str | None, ttl_hours: int = CACHE_TTL_HOURS) -> bool:
    dt = _parse_iso_utc(raw_timestamp)
    if dt is None:
        return False
    return datetime.now(timezone.utc) - dt < timedelta(hours=ttl_hours)


def _fetch_pixabay_hits_sync(
    api_key: str,
    query: str,
    client: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Call Pixabay Image Search API cleanly (never logs secrets or full URL)."""
    owns_client = client is None
    http = client or httpx.Client(timeout=10.0)
    try:
        response = http.get(
            PIXABAY_API_URL,
            params={
                "key": api_key,
                "q": query,
                "image_type": "photo",
                "safesearch": "true",
                "per_page": 50,
            },
        )
        response.raise_for_status()
        payload = response.json()
        hits = payload.get("hits", [])
        return hits if isinstance(hits, list) else []
    finally:
        if owns_client:
            http.close()


def _download_image_bytes_sync(
    url: str,
    client: httpx.Client | None = None,
) -> tuple[bytes, str, str]:
    """Download an image asset cleanly and determine safe extension and MIME type."""
    owns_client = client is None
    http = client or httpx.Client(timeout=12.0, follow_redirects=True)
    try:
        response = http.get(url)
        response.raise_for_status()
        raw_ct = (response.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip().lower()
        ext, mime = CONTENT_TYPE_TO_EXT.get(raw_ct, ("jpg", "image/jpeg"))
        content = response.content
        if not content or len(content) > MAX_IMAGE_BYTES:
            raise ValueError("Downloaded image size is empty or exceeds 5MB limit")
        return content, ext, mime
    finally:
        if owns_client:
            http.close()


def _search_with_cache(
    conn: sqlite3.Connection,
    api_key: str,
    query: str,
    http_client: httpx.Client | None = None,
) -> tuple[list[dict[str, Any]], bool]:
    """Return Pixabay hits from 24h SQLite cache or fetch live and persist."""
    cached = conn.execute(
        "SELECT response_json, fetched_at FROM media_search_cache WHERE query_text = ?",
        (query,),
    ).fetchone()
    if cached and _is_fresh(str(cached["fetched_at"])):
        try:
            hits = json.loads(str(cached["response_json"]))
            if isinstance(hits, list):
                return hits, True
        except json.JSONDecodeError:
            pass

    hits = _fetch_pixabay_hits_sync(api_key, query, client=http_client)
    sanitized_hits = [
        {
            "id": int(hit["id"]),
            "webformatURL": hit.get("webformatURL"),
            "previewURL": hit.get("previewURL"),
            "user": hit.get("user") or "Pixabay Contributor",
            "pageURL": hit.get("pageURL") or "https://pixabay.com/",
        }
        for hit in hits
        if isinstance(hit, dict) and hit.get("id") and (hit.get("webformatURL") or hit.get("previewURL"))
    ]
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with conn:
        conn.execute(
            """
            INSERT INTO media_search_cache (query_text, response_json, fetched_at)
            VALUES (?, ?, ?)
            ON CONFLICT(query_text) DO UPDATE SET
                response_json = excluded.response_json,
                fetched_at = excluded.fetched_at
            """,
            (query, json.dumps(sanitized_hits), now_iso),
        )
    return sanitized_hits, False


def resolve_product_images(
    conn: sqlite3.Connection,
    products: list[ProductImageQuery],
    settings: Settings,
    http_client: httpx.Client | None = None,
) -> tuple[bool, dict[str, ResolvedProductImage]]:
    """Resolve and persistently cache realistic Pixabay product photos for catalog products."""
    api_key = resolve_pixabay_api_key(settings)
    images_dir = settings.product_images_dir
    images_dir.mkdir(parents=True, exist_ok=True)

    results: dict[str, ResolvedProductImage] = {}
    used_pixabay_ids: set[int] = set()

    # Track already-cached files first so distinct products retain unique Pixabay assets.
    existing_rows = {
        str(row["product_id"]): dict(row)
        for row in conn.execute("SELECT * FROM product_media").fetchall()
    }

    for item in products:
        cached_row = existing_rows.get(item.product_id)
        if cached_row and _is_fresh(str(cached_row["fetched_at"])):
            local_name = str(cached_row["local_filename"])
            local_path = images_dir / local_name
            pid = int(cached_row["pixabay_id"])
            if local_path.is_file() and pid not in used_pixabay_ids:
                used_pixabay_ids.add(pid)
                results[item.product_id] = ResolvedProductImage(
                    product_id=item.product_id,
                    available=True,
                    image_url=f"/commerce/media/files/{local_name}",
                    query_used=str(cached_row["query_used"]),
                    cached_from="24h_cache",
                    pixabay_id=pid,
                    photographer=str(cached_row["photographer"]),
                    page_url=str(cached_row["page_url"]),
                    source="Pixabay",
                )
                continue

        queries = build_pixabay_queries(item.title, item.category, item.department)
        primary_query = queries[0]

        if not api_key:
            results[item.product_id] = ResolvedProductImage(
                product_id=item.product_id,
                available=False,
                image_url=None,
                query_used=primary_query,
                cached_from="fallback",
                reason="pixabay_api_key_not_configured",
            )
            continue

        chosen_hit: dict[str, Any] | None = None
        chosen_query = primary_query
        came_from_cache = False

        try:
            for query in queries:
                hits, was_cached = _search_with_cache(
                    conn, api_key, query, http_client=http_client
                )
                if not hits:
                    continue
                unused = [h for h in hits if int(h["id"]) not in used_pixabay_ids]
                if unused:
                    chosen_hit = unused[0]
                    chosen_query = query
                    came_from_cache = was_cached
                    break
                if chosen_hit is None:
                    chosen_hit = hits[0]
                    chosen_query = query
                    came_from_cache = was_cached

            if chosen_hit is None:
                results[item.product_id] = ResolvedProductImage(
                    product_id=item.product_id,
                    available=False,
                    image_url=None,
                    query_used=primary_query,
                    cached_from="fallback",
                    reason="no_matching_images_found",
                )
                continue

            pixabay_id = int(chosen_hit["id"])
            used_pixabay_ids.add(pixabay_id)
            img_url = str(
                chosen_hit.get("webformatURL") or chosen_hit.get("previewURL")
            )
            content, ext, mime_type = _download_image_bytes_sync(
                img_url, client=http_client
            )
            safe_pid = re.sub(r"[^A-Za-z0-9_-]", "-", item.product_id)[:50]
            local_filename = f"{safe_pid}_{pixabay_id}.{ext}"
            target_file = images_dir / local_filename
            target_file.write_bytes(content)

            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            photographer = str(chosen_hit.get("user") or "Pixabay Contributor")
            page_url = str(chosen_hit.get("pageURL") or "https://pixabay.com/")

            with conn:
                conn.execute(
                    """
                    INSERT INTO product_media (
                        product_id, query_used, pixabay_id, local_filename,
                        mime_type, photographer, page_url, fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(product_id) DO UPDATE SET
                        query_used = excluded.query_used,
                        pixabay_id = excluded.pixabay_id,
                        local_filename = excluded.local_filename,
                        mime_type = excluded.mime_type,
                        photographer = excluded.photographer,
                        page_url = excluded.page_url,
                        fetched_at = excluded.fetched_at
                    """,
                    (
                        item.product_id,
                        chosen_query,
                        pixabay_id,
                        local_filename,
                        mime_type,
                        photographer,
                        page_url,
                        now_iso,
                    ),
                )

            results[item.product_id] = ResolvedProductImage(
                product_id=item.product_id,
                available=True,
                image_url=f"/commerce/media/files/{local_filename}",
                query_used=chosen_query,
                cached_from="24h_cache" if came_from_cache else "pixabay_live",
                pixabay_id=pixabay_id,
                photographer=photographer,
                page_url=page_url,
                source="Pixabay",
            )
        except Exception as exc:
            logger.warning(
                "Pixabay lookup/download failed for product=%s: %s",
                item.product_id,
                type(exc).__name__,
            )
            results[item.product_id] = ResolvedProductImage(
                product_id=item.product_id,
                available=False,
                image_url=None,
                query_used=primary_query,
                cached_from="fallback",
                reason="pixabay_request_failed",
            )

    return bool(api_key), results


def resolve_local_media_file(filename: str, images_dir: Path) -> Path | None:
    """Safely resolve a cached local product image filename inside images_dir."""
    if not FILENAME_PATTERN.match(filename):
        return None
    root = images_dir.resolve()
    candidate = (root / filename).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None
