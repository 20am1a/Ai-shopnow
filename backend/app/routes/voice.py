"""WebSocket endpoint for real-time voice conversations via Gemini Live API."""

from fastapi import APIRouter, Query, WebSocket

from app.services.live_voice_service import run_voice_bridge

router = APIRouter(tags=["Voice"])


@router.websocket("/ws/voice")
async def voice_websocket_endpoint(
    websocket: WebSocket,
    voice: str | None = Query(default=None),
    language: str | None = Query(default=None),
    mode: str = Query(default="legacy"),
    session_id: str = Query(default="default"),
) -> None:
    """Bridge real-time browser microphone audio and Gemini Live speech."""
    await run_voice_bridge(
        websocket,
        voice_name=voice,
        language=language,
        mode=mode,
        session_id=session_id,
    )
