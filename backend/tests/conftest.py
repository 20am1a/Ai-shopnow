"""Pytest fixtures providing an isolated temporary SQLite database per test."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(autouse=True)
def _force_local_sqlite_for_unit_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep automated pytest runs strictly isolated from any hosted DATABASE_URL in backend/.env."""
    monkeypatch.setenv("DATABASE_URL", "")


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Create a FastAPI TestClient backed by fresh isolated temporary SQLite databases."""
    test_db_path = tmp_path / "test_voiceops.db"
    test_commerce_db_path = tmp_path / "test_commerce.db"
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_PATH", str(test_db_path))
    monkeypatch.setenv("COMMERCE_DATABASE_PATH", str(test_commerce_db_path))

    with TestClient(app) as test_client:
        yield test_client
