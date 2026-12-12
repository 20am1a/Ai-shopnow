"""Automated tests for POST /chat and Gemini service error handling."""

import logging
from types import SimpleNamespace

import httpx2
import pytest
from fastapi.testclient import TestClient
from google.genai.errors import ClientError, ServerError

from app.config import get_settings
from app.services.gemini_service import VOICEOPS_SYSTEM_INSTRUCTION


class _FakeModels:
    """Fake google-genai client.models object capturing calls for assertions."""

    def __init__(self, handler) -> None:
        self._handler = handler
        self.calls: list[dict[str, object]] = []

    def generate_content(self, *, model: str, contents: str, config=None):
        self.calls.append({"model": model, "contents": contents, "config": config})
        return self._handler(model=model, contents=contents, config=config)


class _FakeGenAIClient:
    """Minimal fake genai.Client for testing without real network calls."""

    def __init__(self, handler) -> None:
        self.models = _FakeModels(handler)


@pytest.mark.parametrize(
    ("user_message", "expected_reply"),
    [
        (
            "Hello.",
            "Hello! I am VoiceOps AI, your field operations assistant. How can I help you today?",
        ),
        (
            "What is VoiceOps AI?",
            "VoiceOps AI is an assistant designed to help field sales reps with retail and operations questions.",
        ),
        (
            "How can you help a field sales representative?",
            "I can explain field workflows, retailer follow-up best practices, and distributor check-in steps.",
        ),
        (
            "Explain in Telugu.",
            "నమస్కారం! నేను VoiceOps AI. ఫీల్డ్ సేల్స్ మరియు రిటైలర్ల ప్రశ్నలలో మీకు సహాయం చేస్తాను.",
        ),
    ],
)
def test_chat_conversational_scenarios(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    user_message: str,
    expected_reply: str,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-123")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")

    captured_clients: list[_FakeGenAIClient] = []

    def fake_factory(api_key: str, timeout_seconds: int) -> _FakeGenAIClient:
        assert api_key == "test-fake-key-123"
        assert timeout_seconds == 30

        def reply_handler(*, model: str, contents: str, config=None):
            assert model == "gemini-3.8-flash"
            assert contents == user_message
            assert config is not None
            assert config.system_instruction == VOICEOPS_SYSTEM_INSTRUCTION
            return SimpleNamespace(text=expected_reply)

        fake_client = _FakeGenAIClient(reply_handler)
        captured_clients.append(fake_client)
        return fake_client

    monkeypatch.setattr("app.services.gemini_service._create_genai_client", fake_factory)

    response = client.post("/chat", json={"message": user_message})

    assert response.status_code == 200
    assert response.json() == {"reply": expected_reply}
    assert len(captured_clients) == 1


@pytest.mark.parametrize("empty_message", ["", "   ", "\n\t  "])
def test_chat_rejects_empty_message(client: TestClient, empty_message: str) -> None:
    response = client.post("/chat", json={"message": empty_message})

    assert response.status_code == 400
    assert "detail" in response.json()


def test_chat_missing_or_placeholder_api_key_returns_friendly_error(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "your_key_here")

    response = client.post("/chat", json={"message": "Hello"})

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert "GEMINI_API_KEY" in detail
    assert "your_key_here" not in detail


def test_chat_invalid_api_key_error_does_not_leak_secret(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_key = "fake-secret-do-not-expose"
    monkeypatch.setenv("GEMINI_API_KEY", secret_key)

    def fake_factory(api_key: str, timeout_seconds: int) -> _FakeGenAIClient:
        def fail_auth(**_kwargs):
            raise ClientError(
                400,
                {"error": {"message": "API key not valid.", "status": "INVALID_ARGUMENT"}},
            )

        return _FakeGenAIClient(fail_auth)

    monkeypatch.setattr("app.services.gemini_service._create_genai_client", fake_factory)

    with caplog.at_level(logging.INFO):
        response = client.post("/chat", json={"message": "Hello"})

    assert response.status_code == 502
    assert "authentication failed" in response.json()["detail"].lower()
    assert secret_key not in response.text
    assert secret_key not in caplog.text
    assert secret_key not in repr(get_settings())


def test_chat_rate_limit_returns_429(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-123")

    def fake_factory(api_key: str, timeout_seconds: int) -> _FakeGenAIClient:
        def fail_rate_limit(**_kwargs):
            raise ClientError(
                429,
                {"error": {"message": "Quota exceeded.", "status": "RESOURCE_EXHAUSTED"}},
            )

        return _FakeGenAIClient(fail_rate_limit)

    monkeypatch.setattr("app.services.gemini_service._create_genai_client", fake_factory)

    response = client.post("/chat", json={"message": "Hello"})

    assert response.status_code == 429
    assert "rate-limited" in response.json()["detail"].lower()


def test_chat_service_unavailable_returns_503(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-123")

    def fake_factory(api_key: str, timeout_seconds: int) -> _FakeGenAIClient:
        def fail_server(**_kwargs):
            raise ServerError(
                503,
                {"error": {"message": "The service is currently unavailable.", "status": "UNAVAILABLE"}},
            )

        return _FakeGenAIClient(fail_server)

    monkeypatch.setattr("app.services.gemini_service._create_genai_client", fake_factory)

    response = client.post("/chat", json={"message": "Hello"})

    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"].lower()


def test_chat_timeout_and_network_errors_are_handled_gracefully(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-123")

    def timeout_factory(api_key: str, timeout_seconds: int) -> _FakeGenAIClient:
        def raise_timeout(**_kwargs):
            raise httpx2.ReadTimeout("timed out")

        return _FakeGenAIClient(raise_timeout)

    monkeypatch.setattr("app.services.gemini_service._create_genai_client", timeout_factory)
    timeout_response = client.post("/chat", json={"message": "Hello"})
    assert timeout_response.status_code == 504
    assert "too long" in timeout_response.json()["detail"].lower()

    def network_factory(api_key: str, timeout_seconds: int) -> _FakeGenAIClient:
        def raise_network(**_kwargs):
            raise httpx2.ConnectError("network down")

        return _FakeGenAIClient(raise_network)

    monkeypatch.setattr("app.services.gemini_service._create_genai_client", network_factory)
    network_response = client.post("/chat", json={"message": "Hello"})
    assert network_response.status_code == 503
    assert "network" in network_response.json()["detail"].lower()


def test_chat_falls_back_when_primary_model_hits_503(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-123")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "gemini-3.6-flash")

    attempted_models: list[str] = []

    def fallback_factory(api_key: str, timeout_seconds: int) -> _FakeGenAIClient:
        def handler(*, model: str, contents: str, config=None):
            attempted_models.append(model)
            if model == "gemini-3.8-flash":
                raise ServerError(
                    503,
                    {"error": {"message": "High demand", "status": "UNAVAILABLE"}},
                )
            return SimpleNamespace(text="Hello from fallback model!")

        return _FakeGenAIClient(handler)

    monkeypatch.setattr("app.services.gemini_service._create_genai_client", fallback_factory)

    response = client.post("/chat", json={"message": "hi"})
    assert response.status_code == 200
    assert response.json() == {"reply": "Hello from fallback model!"}
    assert attempted_models == ["gemini-3.8-flash", "gemini-3.6-flash"]
