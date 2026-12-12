"""Tests for Pixabay product image search, 24h cache, persistent disk storage, and attribution."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.commerce_database import init_commerce_db
from app.config import Settings
from app.main import app
from app.services.product_image_service import (
    ProductImageQuery,
    build_pixabay_queries,
    resolve_local_media_file,
    resolve_product_images,
)


def test_build_pixabay_queries_matches_required_keywords() -> None:
    assert (
        build_pixabay_queries("Classic Oxford Shirt", "Men's Shirts", "Men")[0]
        == "men's casual shirt product photography"
    )
    assert (
        build_pixabay_queries("Botanical Midi Dress", "Women's Dresses", "Women")[0]
        == "women's fashion dress product photography"
    )
    assert (
        build_pixabay_queries("Playtime Cotton Tee", "Kids' Wear", "Kids")[0]
        == "kids fashion clothing product photography"
    )
    assert (
        build_pixabay_queries("ANC Headset", "Electronics", "Electronics")[0]
        == "electronics product photography"
    )
    assert (
        build_pixabay_queries("Ceramic Lamp", "Home & Living", "Home")[0]
        == "home decor product photography"
    )


def test_resolve_images_graceful_fallback_when_api_key_missing(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PIXABAY_API_KEY", "")

    res = client.post(
        "/commerce/media/resolve",
        json={
            "products": [
                {
                    "id": "cat-mens-oxford",
                    "title": "Classic Breathable Oxford Shirt",
                    "category": "Men's Shirts",
                    "department": "Men",
                }
            ]
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["pixabay_configured"] is False
    img = data["images"]["cat-mens-oxford"]
    assert img["available"] is False
    assert img["image_url"] is None
    assert img["reason"] == "pixabay_api_key_not_configured"
    assert img["query_used"] == "men's casual shirt product photography"


def test_resolve_images_downloads_deduplicates_caches_24h_and_serves_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "commerce.db"
    images_dir = tmp_path / "product_images"
    init_commerce_db(db_path)

    search_calls: list[str] = []
    download_calls: list[str] = []
    fake_jpg = b"\xff\xd8\xff\xe0" + b"FAKEJPGDATA" * 8

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "pixabay.com/api/" in url_str:
            q = request.url.params.get("q", "")
            search_calls.append(q)
            return httpx.Response(
                200,
                json={
                    "total": 2,
                    "hits": [
                        {
                            "id": 1001,
                            "webformatURL": "https://cdn.example.test/shirt1.jpg",
                            "user": "PhotographerOne",
                            "pageURL": "https://pixabay.com/photos/shirt-1001/",
                        },
                        {
                            "id": 1002,
                            "webformatURL": "https://cdn.example.test/shirt2.jpg",
                            "user": "PhotographerTwo",
                            "pageURL": "https://pixabay.com/photos/shirt-1002/",
                        },
                    ],
                },
            )
        download_calls.append(url_str)
        return httpx.Response(
            200,
            headers={"Content-Type": "image/jpeg"},
            content=fake_jpg,
        )

    transport = httpx.MockTransport(handler)
    mock_http = httpx.Client(transport=transport)
    settings = Settings(
        app_name="Test",
        app_version="0.3.0",
        database_path=tmp_path / "voiceops.db",
        commerce_database_path=db_path,
        olist_raw_dir=tmp_path / "olist",
        product_images_dir=images_dir,
        allowed_origins=["http://localhost:5173"],
        gemini_api_key="",
        pixabay_api_key="test-pixabay-key-123",
        gemini_model="gemini-3.8-flash",
        gemini_fallback_models=[],
        gemini_timeout_seconds=10,
        gemini_live_model="gemini-3.8-live",
        gemini_live_voice="Puck",
        gemini_live_api_version="v1alpha",
    )

    monkeypatch.setenv("PIXABAY_API_KEY", "test-pixabay-key-123")
    monkeypatch.setenv("COMMERCE_DATABASE_PATH", str(db_path))
    monkeypatch.setenv("PRODUCT_IMAGES_DIR", str(images_dir))

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        queries = [
            ProductImageQuery("cat-mens-oxford", "Oxford Shirt", "Men's Shirts", "Men"),
            ProductImageQuery("cat-mens-linen", "Linen Shirt", "Men's Shirts", "Men"),
        ]
        configured, first_result = resolve_product_images(
            conn, queries, settings=settings, http_client=mock_http
        )
        assert configured is True
        # Two products in same category pick TWO DISTINCT Pixabay photo IDs
        assert first_result["cat-mens-oxford"].pixabay_id == 1001
        assert first_result["cat-mens-linen"].pixabay_id == 1002
        assert first_result["cat-mens-oxford"].photographer == "PhotographerOne"
        assert first_result["cat-mens-linen"].photographer == "PhotographerTwo"
        assert len(search_calls) == 1  # Shared category query hit 24h cache on second item
        assert len(download_calls) == 2

        # Files actually persisted on disk
        file_1 = images_dir / "cat-mens-oxford_1001.jpg"
        file_2 = images_dir / "cat-mens-linen_1002.jpg"
        assert file_1.is_file() and file_1.read_bytes() == fake_jpg
        assert file_2.is_file() and file_2.read_bytes() == fake_jpg

        # Second call within 24 hours makes ZERO extra search or download requests
        _, second_result = resolve_product_images(
            conn, queries, settings=settings, http_client=mock_http
        )
        assert second_result["cat-mens-oxford"].cached_from == "24h_cache"
        assert len(search_calls) == 1
        assert len(download_calls) == 2

        # Expire cache timestamps (>24h ago) cleanly and verify refresh happens
        expired_ts = (datetime.now(timezone.utc) - timedelta(hours=25)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        with conn:
            conn.execute("UPDATE media_search_cache SET fetched_at = ?", (expired_ts,))
            conn.execute("UPDATE product_media SET fetched_at = ?", (expired_ts,))

        resolve_product_images(conn, queries, settings=settings, http_client=mock_http)
        assert len(search_calls) == 2
    finally:
        conn.close()
        mock_http.close()

    # Path traversal blocked & saved asset served over HTTP
    assert resolve_local_media_file("../secret.txt", images_dir) is None
    with TestClient(app) as client:
        served = client.get("/commerce/media/files/cat-mens-oxford_1001.jpg")
        assert served.status_code == 200
        assert served.content == fake_jpg
        missing = client.get("/commerce/media/files/nonexistent_999.jpg")
        assert missing.status_code == 404
