"""Automated tests for the Step 3 /ws/voice Gemini Live WebSocket bridge."""

import asyncio
import contextlib
import json
import logging
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.genai import types
from google.genai.errors import APIError, ClientError
from starlette.websockets import WebSocketDisconnect
from websockets.exceptions import ConnectionClosedError, InvalidStatus

from app.services.live_voice_service import VOICEOPS_LIVE_SYSTEM_INSTRUCTION


class _FakeLiveSession:
    """Fake Gemini Live AsyncSession recording audio inputs and yielding scripted turns."""

    def __init__(self, turns: list[list[object]], state: dict[str, object]) -> None:
        self._turns = list(turns)
        self._state = state
        self.received_audio: list[bytes] = []
        self.client_prompts: list[str] = []
        self.tool_responses: list[object] = []
        self.stream_end_count = 0
        self.audio_received = asyncio.Event()
        self.stream_ended = asyncio.Event()
        self.tool_response_received = asyncio.Event()
        self._turn_index = 0

    async def send_client_content(self, *, turns=None, turn_complete: bool = False) -> None:
        if turns is not None and getattr(turns, "parts", None):
            for part in turns.parts:
                if getattr(part, "text", None):
                    self.client_prompts.append(part.text)
        if turn_complete:
            self.audio_received.set()

    async def send_realtime_input(self, **kwargs) -> None:
        if "audio" in kwargs and kwargs["audio"] is not None:
            blob = kwargs["audio"]
            self.received_audio.append(blob.data)
            self.audio_received.set()
        if kwargs.get("audio_stream_end"):
            self.stream_end_count += 1
            self.stream_ended.set()

    async def send_tool_response(self, *, function_responses) -> None:
        self.tool_responses.extend(function_responses)
        self.tool_response_received.set()

    async def receive(self):
        if self._turn_index == 0:
            await self.audio_received.wait()
        elif self._turn_index == 1:
            if self._state.get("wait_for_tool_response"):
                await self.tool_response_received.wait()
            else:
                await self.stream_ended.wait()
        else:
            # Stay open waiting for more user audio until client sends "stop".
            await asyncio.Future()

        if self._turn_index >= len(self._turns):
            return

        turn = self._turns[self._turn_index]
        self._turn_index += 1
        for message in turn:
            yield message


class _FakeLiveConnector:
    """Fake client.aio.live object providing async context manager connect()."""

    def __init__(
        self,
        turns: list[list[object]],
        state: dict[str, object],
        connect_error: Exception | None = None,
    ) -> None:
        self._turns = turns
        self._state = state
        self._connect_error = connect_error

    @contextlib.asynccontextmanager
    async def connect(self, *, model: str, config: types.LiveConnectConfig):
        self._state["model"] = model
        self._state["config"] = config
        if self._connect_error is not None:
            raise self._connect_error
        session = _FakeLiveSession(self._turns, self._state)
        self._state["session"] = session
        try:
            yield session
        finally:
            self._state["closed"] = True


def _make_fake_client_factory(
    turns: list[list[object]],
    state: dict[str, object],
    connect_error: Exception | None = None,
):
    def factory(api_key: str, api_version: str | None):
        state["api_key"] = api_key
        state["api_version"] = api_version
        return SimpleNamespace(
            aio=SimpleNamespace(
                live=_FakeLiveConnector(turns, state, connect_error=connect_error)
            )
        )

    return factory


def test_voice_ws_missing_api_key_reports_error_cleanly(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "your_key_here")

    with client.websocket_connect("/ws/voice") as ws:
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["recoverable"] is False
        assert "GEMINI_API_KEY" in err["message"]
        assert "your_key_here" not in err["message"]


def test_voice_ws_rejects_disallowed_origin(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            "/ws/voice",
            headers={"Origin": "https://evil.example.com"},
        ):
            pass
    assert exc_info.value.code == 1008


def test_voice_ws_streams_audio_transcriptions_and_interruptions(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-voice-key")
    monkeypatch.setenv("GEMINI_LIVE_MODEL", "gemini-3.8-live")

    state: dict[str, object] = {}
    turns = [
        [
            SimpleNamespace(
                server_content=SimpleNamespace(
                    interrupted=False,
                    interim_input_transcription=None,
                    input_transcription=SimpleNamespace(
                        text="Hello VoiceOps AI.",
                        finished=True,
                    ),
                    output_transcription=SimpleNamespace(
                        text="Hello! Welcome to VoiceOps AI. How can I help you today?",
                        finished=True,
                    ),
                    model_turn=SimpleNamespace(
                        parts=[
                            SimpleNamespace(
                                inline_data=SimpleNamespace(data=b"\x01\x02\x03\x04")
                            )
                        ]
                    ),
                    turn_complete=True,
                ),
                go_away=None,
            )
        ],
        [
            SimpleNamespace(
                server_content=SimpleNamespace(
                    interrupted=True,
                    interim_input_transcription=None,
                    input_transcription=SimpleNamespace(
                        text="తెలుగులో చెప్పండి",
                        finished=True,
                    ),
                    output_transcription=SimpleNamespace(
                        text="నమస్కారం! నేను తెలుగులో సహాయం చేయగలను.",
                        finished=True,
                    ),
                    model_turn=SimpleNamespace(
                        parts=[
                            SimpleNamespace(
                                inline_data=SimpleNamespace(data=b"\x05\x06\x07\x08")
                            )
                        ]
                    ),
                    turn_complete=True,
                ),
                go_away=None,
            )
        ],
    ]

    monkeypatch.setattr(
        "app.services.live_voice_service._create_live_genai_client",
        _make_fake_client_factory(turns, state),
    )

    with client.websocket_connect("/ws/voice") as ws:
        connecting = ws.receive_json()
        assert connecting == {
            "type": "status",
            "status": "connecting",
            "model": "gemini-3.8-live",
        }
        connected = ws.receive_json()
        assert connected == {
            "type": "status",
            "status": "connected",
            "model": "gemini-3.8-live",
        }

        ws.send_bytes(b"\x10\x20\x30\x40")
        ws.send_text(json.dumps({"type": "audio_stream_end"}))

        # Turn 1 events
        assert ws.receive_json() == {
            "type": "input_transcript",
            "text": "Hello VoiceOps AI.",
            "finished": True,
            "interim": False,
        }
        assert ws.receive_json() == {
            "type": "output_transcript",
            "text": "Hello! Welcome to VoiceOps AI. How can I help you today?",
            "finished": True,
        }
        assert ws.receive_bytes() == b"\x01\x02\x03\x04"
        assert ws.receive_json() == {"type": "turn_complete"}

        # Turn 2 events (interrupted + Telugu)
        assert ws.receive_json() == {"type": "interrupted"}
        assert ws.receive_json() == {
            "type": "input_transcript",
            "text": "తెలుగులో చెప్పండి",
            "finished": True,
            "interim": False,
        }
        assert ws.receive_json() == {
            "type": "output_transcript",
            "text": "నమస్కారం! నేను తెలుగులో సహాయం చేయగలను.",
            "finished": True,
        }
        assert ws.receive_bytes() == b"\x05\x06\x07\x08"
        assert ws.receive_json() == {"type": "turn_complete"}

        ws.send_text(json.dumps({"type": "stop"}))
        closed_msg = ws.receive_json()
        assert closed_msg == {"type": "status", "status": "closed"}

    assert state["model"] == "gemini-3.8-live"
    config = state["config"]
    assert isinstance(config, types.LiveConnectConfig)
    assert config.system_instruction == VOICEOPS_LIVE_SYSTEM_INSTRUCTION
    assert config.tools is not None
    declared_names = {
        decl.name
        for tool in config.tools
        for decl in (tool.function_declarations or [])
    }
    assert declared_names == {
        "get_retailer_details",
        "get_distributor_details",
        "get_pending_orders",
        "get_unscanned_retailers",
        "get_district_performance",
        "get_product_stock",
    }
    assert state["closed"] is True
    session = state["session"]
    assert session.received_audio == [b"\x10\x20\x30\x40"]
    assert session.stream_end_count == 1


@pytest.mark.parametrize(
    ("exc", "expected_fragment", "expected_recoverable"),
    [
        (
            APIError(1008, "API key not valid. Please pass a valid API key.", None),
            "authentication failed",
            False,
        ),
        (
            APIError(1008, "models/gemini-3.8-live is not found for api version", None),
            "unavailable or unsupported",
            False,
        ),
        (
            ClientError(429, {"error": {"message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}}),
            "rate-limited",
            True,
        ),
        (
            ConnectionClosedError(None, None),
            "network interruption",
            True,
        ),
        (
            InvalidStatus(SimpleNamespace(status_code=404, headers={}, body=b"")),
            "rejected by gemini live",
            False,
        ),
    ],
)
def test_voice_ws_handles_api_and_network_errors_safely(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    exc: Exception,
    expected_fragment: str,
    expected_recoverable: bool,
) -> None:
    secret = "super-secret-voice-key"
    monkeypatch.setenv("GEMINI_API_KEY", secret)

    state: dict[str, object] = {}
    monkeypatch.setattr(
        "app.services.live_voice_service._create_live_genai_client",
        _make_fake_client_factory([], state, connect_error=exc),
    )

    with caplog.at_level(logging.INFO):
        with client.websocket_connect("/ws/voice") as ws:
            connecting = ws.receive_json()
            assert connecting["status"] == "connecting"
            err = ws.receive_json()
            assert err["type"] == "error"
            assert expected_fragment in err["message"].lower()
            assert err["recoverable"] is expected_recoverable
            assert secret not in err["message"]
            closed = ws.receive_json()
            assert closed == {"type": "status", "status": "closed"}

    assert secret not in caplog.text


def test_voice_ws_executes_database_tool_call_and_returns_spoken_response(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-voice-key")
    monkeypatch.setenv("GEMINI_LIVE_MODEL", "gemini-3.8-live")

    state: dict[str, object] = {"wait_for_tool_response": True}
    turns = [
        [
            SimpleNamespace(
                tool_call=SimpleNamespace(
                    function_calls=[
                        SimpleNamespace(
                            id="call-karnataka-1",
                            name="get_unscanned_retailers",
                            args={"state": "Karnataka"},
                        ),
                        SimpleNamespace(
                            id="call-blocked-2",
                            name="delete_retailer",
                            args={"id": 1},
                        ),
                    ]
                ),
                tool_call_cancellation=None,
                server_content=SimpleNamespace(
                    interrupted=False,
                    interim_input_transcription=None,
                    input_transcription=SimpleNamespace(
                        text="How many retailers are not scanned in Karnataka?",
                        finished=True,
                    ),
                    output_transcription=None,
                    model_turn=None,
                    turn_complete=False,
                ),
                go_away=None,
            )
        ],
        [
            SimpleNamespace(
                tool_call=None,
                tool_call_cancellation=None,
                server_content=SimpleNamespace(
                    interrupted=False,
                    interim_input_transcription=None,
                    input_transcription=None,
                    output_transcription=SimpleNamespace(
                        text="In Karnataka, 2 out of 4 retailers have not scanned their QR code yet.",
                        finished=True,
                    ),
                    model_turn=SimpleNamespace(
                        parts=[
                            SimpleNamespace(
                                inline_data=SimpleNamespace(data=b"\x11\x22\x33\x44")
                            )
                        ]
                    ),
                    turn_complete=True,
                ),
                go_away=None,
            )
        ],
    ]

    monkeypatch.setattr(
        "app.services.live_voice_service._create_live_genai_client",
        _make_fake_client_factory(turns, state),
    )

    with client.websocket_connect("/ws/voice") as ws:
        assert ws.receive_json()["status"] == "connecting"
        assert ws.receive_json()["status"] == "connected"

        ws.send_bytes(b"\x01\x02\x03\x04")

        # Tool 1 running & completed
        assert ws.receive_json() == {
            "type": "tool_status",
            "call_id": "call-karnataka-1",
            "tool_name": "get_unscanned_retailers",
            "status": "running",
            "args": {"state": "Karnataka"},
        }
        completed_evt = ws.receive_json()
        assert completed_evt["type"] == "tool_status"
        assert completed_evt["call_id"] == "call-karnataka-1"
        assert completed_evt["status"] == "completed"
        assert completed_evt["found"] is True
        assert "2 of 4" in completed_evt["summary"]
        assert "50.0%" in completed_evt["insight"]
        assert completed_evt["metrics"]["Unscanned"] == 2

        # Tool 2 (unauthorized write tool) blocked cleanly
        assert ws.receive_json()["status"] == "running"
        blocked_evt = ws.receive_json()
        assert blocked_evt["status"] == "error"
        assert blocked_evt["found"] is False
        assert "blocked" in blocked_evt["summary"].lower()

        # User input transcription from Turn 1
        assert ws.receive_json() == {
            "type": "input_transcript",
            "text": "How many retailers are not scanned in Karnataka?",
            "finished": True,
            "interim": False,
        }

        # Spoken response after send_tool_response
        assert ws.receive_json() == {
            "type": "output_transcript",
            "text": "In Karnataka, 2 out of 4 retailers have not scanned their QR code yet.",
            "finished": True,
        }
        assert ws.receive_bytes() == b"\x11\x22\x33\x44"
        assert ws.receive_json() == {"type": "turn_complete"}

        ws.send_text(json.dumps({"type": "stop"}))
        assert ws.receive_json() == {"type": "status", "status": "closed"}

    session = state["session"]
    assert len(session.tool_responses) == 2
    assert session.tool_responses[0].id == "call-karnataka-1"
    assert session.tool_responses[0].response["result"]["unscanned_count"] == 2
    assert session.tool_responses[1].id == "call-blocked-2"
    assert "not registered" in session.tool_responses[1].response["result"]["error"]


def test_voice_ws_respects_voice_language_and_text_prompt(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key-999999999")
    monkeypatch.setenv("GEMINI_LIVE_MODEL", "gemini-3.8-live")

    turns = [
        [
            SimpleNamespace(
                server_content=SimpleNamespace(
                    output_transcription=SimpleNamespace(
                        text="తెలంగాణలో 4 రిటైలర్లు ఇంకా స్కాన్ చేయలేదు.",
                        finished=True,
                    ),
                    turn_complete=True,
                )
            )
        ]
    ]
    state: dict[str, object] = {}
    monkeypatch.setattr(
        "app.services.live_voice_service._create_live_genai_client",
        _make_fake_client_factory(turns, state),
    )

    with client.websocket_connect("/ws/voice?voice=Aoede&language=Telugu") as ws:
        assert ws.receive_json() == {
            "type": "status",
            "status": "connecting",
            "model": "gemini-3.8-live",
        }
        assert ws.receive_json() == {
            "type": "status",
            "status": "connected",
            "model": "gemini-3.8-live",
        }

        ws.send_text(
            json.dumps(
                {
                    "type": "text_prompt",
                    "text": "How many retailers are registered?",
                }
            )
        )
        assert ws.receive_json() == {
            "type": "output_transcript",
            "text": "తెలంగాణలో 4 రిటైలర్లు ఇంకా స్కాన్ చేయలేదు.",
            "finished": True,
        }
        assert ws.receive_json() == {"type": "turn_complete"}

        ws.send_text(json.dumps({"type": "stop"}))
        assert ws.receive_json() == {"type": "status", "status": "closed"}

    config = state["config"]
    assert isinstance(config, types.LiveConnectConfig)
    assert config.speech_config.voice_config.prebuilt_voice_config.voice_name == "Aoede"
    assert "natural Telugu" in config.system_instruction
    session = state["session"]
    assert session.client_prompts == ["How many retailers are registered?"]

