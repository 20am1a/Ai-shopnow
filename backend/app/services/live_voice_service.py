"""Backend-only Gemini Live API WebSocket bridge for real-time voice conversation."""

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types
from google.genai.errors import APIError
from starlette.websockets import WebSocketState
from websockets.exceptions import InvalidStatus, WebSocketException

from app.config import Settings, get_settings, is_origin_allowed
from app.db_adapter import should_use_postgres
from app.services.gemini_service import PLACEHOLDER_KEYS
from app.services.voice_shopping_tools import (
    ShoppingVoiceSessionContext,
    execute_shopping_voice_tool,
    get_shopping_live_tool_declarations,
)
from app.services.voice_tools_service import (
    execute_voice_tool,
    get_live_tool_declarations,
)

logger = logging.getLogger(__name__)

INPUT_AUDIO_MIME_TYPE = "audio/pcm;rate=16000"
ALLOWED_LIVE_VOICES = ("Puck", "Charon", "Kore", "Fenrir", "Aoede")
ALLOWED_LIVE_LANGUAGES = ("English", "Telugu", "Hindi", "Kannada", "Tamil")
ALLOWED_VOICE_MODES = ("legacy", "shopping")

VOICEOPS_LIVE_SYSTEM_INSTRUCTION = """You are VoiceOps AI, a friendly and professional voice assistant for field sales representatives.

You help with retailer operations, distributor information, product enquiries, sales and field activities using read-only database tools.

Guidelines:
- Always call the registered read-only database functions when asked about registered retailer totals, retailers, distributors, unscanned QR counts, district performance, pending orders, or product stock. Use get_unscanned_retailers or get_district_performance for total registered retailer counts.
- Summarize database results clearly with practical business insights: total retailers, scanned vs unscanned counts, state and district comparisons, pending order counts and quantities, and product stock levels or reorder alerts when supported by the returned data.
- Speak clearly and naturally, keeping spoken answers short and easy to understand.
- Use simple English, and support Telugu conversations when requested.
- Never invent retailer records, distributor details, order IDs, sales numbers, stock quantities, or trends without data backing them.
- If a record or product is missing, clearly explain that it is not available in the database.
- If multiple retailers or distributors match, mention the top matches and ask the user for clarification.
- If asked for mobile numbers or street addresses not stored in the current schema, state clearly what is available and what is missing.
- Strictly READ-ONLY: never log a field visit, create a follow-up task, update or delete records, create orders, or modify stock, and never claim to have performed any write operation."""


VOICEOPS_SHOPPING_LIVE_INSTRUCTION = """You are AI_ShopNow (created by Vijay), a warm, helpful multilingual AI Shopping Assistant across ALL 5 store categories: Electronics, Men's Fashion (Men's Shirts), Women's Fashion (Women's Dresses), Kids Clothing, and Home & Living.

Tagline: "Your Voice. Your Choice. Your Shopping Assistant."

Supported Languages: English, Telugu, Hindi, Kannada, and Tamil.
- Speak clearly and naturally with warm, concise spoken answers unless details are requested.
- Honor requests to switch between English, Telugu, Hindi, Kannada, and Tamil immediately for search, product explanation, 3D viewing, cart updates, and checkout read-back.

Product Discovery, Personalization & Alternatives Rules:
- Always call `search_products`, `get_product_recommendations`, `find_similar_or_cheaper_products`, `get_product_details`, `compare_products`, `get_product_reviews`, or `check_product_availability` for any catalog question.
- Extract budget (`max_price`), category, brand, size (`S`, `M`, `L`, `XL`, `4-5Y`), colour (`Red`, `Blue`, `Black`), material (`cotton`, `linen`, `ceramic`, `stainless steel`), child age (`5-year-old`), and intended usage accurately.
- When exact search returns 0 matches, honestly explain that no exact match exists and share the closest real `alternatives` returned by `search_products`. Never invent products, specs, prices, ratings, or 3D models.
- When a customer states preferences (e.g., "I prefer black colour" or "My budget is ₹2,000"), call `remember_shopping_preference` and apply them in this current shopping session (never claim permanent cross-session memory).
- For "Show me similar products", "Find a cheaper alternative", "Find a better option", or "I want the cheapest matching product", call `find_similar_or_cheaper_products`.

Interactive 3D & Live UI Controls:
- When a customer says "Show me this product", "Show me this product in 3D", "Rotate it", "Show side angle", "Zoom in", "Show me another colour", or "Show me my cart", call `control_product_view` with the matching action so the screen updates live!
- Only confirm 3D viewing when `model_3d_available` is true (`model_3d_url` present). If 3D is unavailable for that item, state that clearly and guide them to its interactive zoom image gallery.

Mandatory Cart & Order Safety Protocol:
1. For multi-item additions, call `add_to_cart` separately for each item using validated size/colour and never supply prices.
2. When changing size/colour in cart, call `update_cart_variant`. When changing quantity or removing ("Remove the second product"), call `update_cart_quantity` or `remove_from_cart`.
3. For checkout or final amount, call `get_cart_summary` or `validate_checkout`.
4. After `validate_checkout`, read back EVERY item, variant (size/colour), quantity, unit price, delivery fee, final payable total in INR, mobile number, delivery address, and estimated delivery date, note it is a Demo Order (no real card payment), and ask: "Should I confirm and place this demo order?"
5. ONLY call `create_order(confirmed=True, ...)` AFTER clear explicit confirmation. If they decline or cancel, call `create_order(confirmed=False, cancel_requested=True)`."""


def _create_live_genai_client(api_key: str, api_version: str | None) -> genai.Client:
    """Create an async-capable Google Gen AI SDK client for Live sessions."""
    if api_version:
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(api_version=api_version),
        )
    return genai.Client(api_key=api_key)


def build_live_connect_config(
    settings: Settings,
    voice_name: str | None = None,
    language: str | None = None,
    mode: str = "legacy",
) -> types.LiveConnectConfig:
    """Build the Gemini Live session config with audio output, transcriptions, and tools."""
    selected_voice = (
        voice_name
        if voice_name in ALLOWED_LIVE_VOICES
        else settings.gemini_live_voice
    )
    selected_language = (
        language if language in ALLOWED_LIVE_LANGUAGES else "English"
    )
    selected_mode = mode if mode in ALLOWED_VOICE_MODES else "legacy"

    if selected_mode == "shopping":
        base_instruction = VOICEOPS_SHOPPING_LIVE_INSTRUCTION
        tools = get_shopping_live_tool_declarations()
    else:
        base_instruction = VOICEOPS_LIVE_SYSTEM_INSTRUCTION
        tools = get_live_tool_declarations()

    instruction = base_instruction
    if selected_language != "English":
        instruction = (
            f"{base_instruction}\n\n"
            f"Language preference: Prefer responding clearly in natural {selected_language} unless the user explicitly asks for another language."
        )

    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=instruction,
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=selected_voice,
                )
            )
        ),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        tools=tools,
    )


def map_live_error(exc: Exception, model_name: str) -> tuple[str, bool]:
    """Map SDK and WebSocket exceptions into safe messages plus recoverability flags."""
    if isinstance(exc, APIError):
        code = getattr(exc, "code", None)
        detail_text = " ".join(
            str(part)
            for part in (
                getattr(exc, "status", None),
                getattr(exc, "message", None),
                getattr(exc, "details", None),
            )
            if part
        ).lower()
        logger.warning("Gemini Live API error (code=%s).", code)

        if code in (401, 403) or (
            code in (400, 1007, 1008)
            and any(
                token in detail_text
                for token in ("api key", "api_key", "unauthenticated", "permission")
            )
        ):
            return (
                "Gemini API authentication failed. Please verify GEMINI_API_KEY in backend/.env.",
                False,
            )

        if code in (429, 1013) or "resource_exhausted" in detail_text or "quota" in detail_text:
            return (
                "Gemini Live API is currently rate-limited or busy. Please wait a moment and try again.",
                True,
            )

        if code in (404, 1008) or any(
            token in detail_text
            for token in ("not found", "not supported", "unsupported", "model")
        ):
            return (
                f"Configured Live model '{model_name}' is unavailable or unsupported for your API key. "
                "Check GEMINI_LIVE_MODEL in backend/.env.",
                False,
            )

        return (
            "Connection to Gemini Live API was closed unexpectedly. Please reconnect.",
            True,
        )

    if isinstance(exc, InvalidStatus) or (
        isinstance(exc, WebSocketException) and "404" in str(exc)
    ):
        logger.warning("Gemini Live handshake rejected for model=%s.", model_name)
        return (
            f"Configured Live model '{model_name}' or API version was rejected by Gemini Live. "
            "Check GEMINI_LIVE_MODEL and GEMINI_LIVE_API_VERSION in backend/.env.",
            False,
        )

    if isinstance(exc, (WebSocketException, TimeoutError, ConnectionError, OSError)):
        logger.warning("Gemini Live transport error: %s", type(exc).__name__)
        return (
            "Network interruption while connected to Gemini Live API. Please reconnect.",
            True,
        )

    logger.exception("Unexpected Gemini Live error: %s", type(exc).__name__)
    return (
        "An unexpected error occurred during the voice session. Please try again.",
        True,
    )


async def _safe_send_json(websocket: WebSocket, payload: dict[str, Any]) -> bool:
    """Send JSON to the browser WebSocket if it is still connected."""
    if websocket.client_state != WebSocketState.CONNECTED:
        return False
    try:
        await websocket.send_json(payload)
        return True
    except (WebSocketDisconnect, RuntimeError):
        return False


async def _safe_send_bytes(websocket: WebSocket, data: bytes) -> bool:
    """Send raw PCM audio bytes to the browser WebSocket if connected."""
    if not data or websocket.client_state != WebSocketState.CONNECTED:
        return False
    try:
        await websocket.send_bytes(data)
        return True
    except (WebSocketDisconnect, RuntimeError):
        return False


async def _safe_close_websocket(websocket: WebSocket, code: int = 1000) -> None:
    """Close the browser WebSocket gracefully if not already closed."""
    if websocket.client_state == WebSocketState.CONNECTED:
        with contextlib.suppress(RuntimeError, WebSocketDisconnect):
            await websocket.close(code=code)


async def _forward_client_to_gemini(
    websocket: WebSocket,
    session: Any,
    stop_event: asyncio.Event,
    tool_exec_gate: asyncio.Event,
    send_lock: asyncio.Lock,
    shopping_context: ShoppingVoiceSessionContext | None = None,
) -> None:
    """Read browser microphone PCM chunks and control commands and forward to Gemini Live."""
    try:
        while not stop_event.is_set():
            message = await websocket.receive()
            msg_type = message.get("type")

            if msg_type == "websocket.disconnect":
                stop_event.set()
                return

            audio_bytes = message.get("bytes")
            if audio_bytes:
                await tool_exec_gate.wait()
                if stop_event.is_set():
                    return
                async with send_lock:
                    await session.send_realtime_input(
                        audio=types.Blob(data=audio_bytes, mime_type=INPUT_AUDIO_MIME_TYPE)
                    )
                continue

            raw_text = message.get("text")
            if not raw_text:
                continue

            try:
                control = json.loads(raw_text)
            except json.JSONDecodeError:
                continue

            action = control.get("type")
            if action == "stop":
                stop_event.set()
                return
            if action == "audio_stream_end":
                await tool_exec_gate.wait()
                if stop_event.is_set():
                    return
                async with send_lock:
                    await session.send_realtime_input(audio_stream_end=True)
            if action == "set_language":
                requested_lang = str(control.get("language") or "").strip()
                if requested_lang in ALLOWED_LIVE_LANGUAGES:
                    if shopping_context is not None:
                        shopping_context.language = requested_lang
                    await tool_exec_gate.wait()
                    if stop_event.is_set():
                        return
                    async with send_lock:
                        await session.send_client_content(
                            turns=types.Content(
                                role="user",
                                parts=[
                                    types.Part(
                                        text=f"Please switch our conversation language to {requested_lang} from now on."
                                    )
                                ],
                            ),
                            turn_complete=True,
                        )
            if action == "text_prompt":
                prompt_text = str(control.get("text") or "").strip()
                if prompt_text:
                    await tool_exec_gate.wait()
                    if stop_event.is_set():
                        return
                    async with send_lock:
                        await session.send_client_content(
                            turns=types.Content(
                                role="user",
                                parts=[types.Part(text=prompt_text)],
                            ),
                            turn_complete=True,
                        )
    except WebSocketDisconnect:
        stop_event.set()


async def _handle_tool_call(
    websocket: WebSocket,
    session: Any,
    tool_call: Any,
    settings: Settings,
    tool_exec_gate: asyncio.Event,
    send_lock: asyncio.Lock,
    mode: str = "legacy",
    shopping_context: ShoppingVoiceSessionContext | None = None,
) -> None:
    """Validate and execute registered tools requested by Gemini Live, then reply with results."""
    function_calls = getattr(tool_call, "function_calls", None) or []
    if not function_calls:
        return

    tool_exec_gate.clear()
    try:
        function_responses: list[types.FunctionResponse] = []

        for call in function_calls:
            call_id = getattr(call, "id", None) or ""
            tool_name = getattr(call, "name", "") or ""
            raw_args = getattr(call, "args", None)
            args_dict = dict(raw_args) if isinstance(raw_args, dict) else {}

            await _safe_send_json(
                websocket,
                {
                    "type": "tool_status",
                    "call_id": call_id,
                    "tool_name": tool_name,
                    "status": "running",
                    "args": args_dict,
                },
            )

            use_postgres = should_use_postgres(None, settings)
            if mode == "shopping":
                outcome = await asyncio.to_thread(
                    execute_shopping_voice_tool,
                    tool_name,
                    args_dict,
                    db_path=None if use_postgres else settings.commerce_database_path,
                    context=shopping_context,
                )
            else:
                outcome = await asyncio.to_thread(
                    execute_voice_tool,
                    tool_name,
                    args_dict,
                    None if use_postgres else settings.database_path,
                )

            if outcome.status == "error":
                logger.warning(
                    "Voice tool error: mode=%s tool=%s summary=%s",
                    mode,
                    outcome.tool_name,
                    outcome.summary,
                )
            else:
                logger.info(
                    "Voice tool executed: mode=%s tool=%s status=%s found=%s",
                    mode,
                    outcome.tool_name,
                    outcome.status,
                    outcome.found,
                )

            await _safe_send_json(
                websocket,
                {
                    "type": "tool_status",
                    "call_id": call_id,
                    "tool_name": outcome.tool_name,
                    "status": outcome.status,
                    "found": outcome.found,
                    "summary": outcome.summary,
                    "insight": outcome.insight,
                    "metrics": outcome.metrics,
                },
            )

            ui_event = getattr(outcome, "ui_event", None)
            if ui_event is not None:
                await _safe_send_json(
                    websocket,
                    {
                        "type": "ui_event",
                        "event": ui_event,
                    },
                )

            function_responses.append(
                types.FunctionResponse(
                    id=call_id or None,
                    name=tool_name,
                    response={"result": outcome.payload},
                )
            )

        async with send_lock:
            await session.send_tool_response(function_responses=function_responses)
    finally:
        tool_exec_gate.set()


async def _forward_gemini_to_client(
    websocket: WebSocket,
    session: Any,
    settings: Settings,
    stop_event: asyncio.Event,
    tool_exec_gate: asyncio.Event,
    send_lock: asyncio.Lock,
    mode: str = "legacy",
    shopping_context: ShoppingVoiceSessionContext | None = None,
) -> None:
    """Stream Gemini Live audio, transcriptions, tool calls, and interruptions back to browser."""
    while not stop_event.is_set():
        received_any = False
        async for response in session.receive():
            received_any = True
            if stop_event.is_set():
                return

            tool_call = getattr(response, "tool_call", None)
            if tool_call is not None:
                await _handle_tool_call(
                    websocket=websocket,
                    session=session,
                    tool_call=tool_call,
                    settings=settings,
                    tool_exec_gate=tool_exec_gate,
                    send_lock=send_lock,
                    mode=mode,
                    shopping_context=shopping_context,
                )

            cancellation = getattr(response, "tool_call_cancellation", None)
            if cancellation is not None:
                cancelled_ids = getattr(cancellation, "ids", None) or []
                for call_id in cancelled_ids:
                    await _safe_send_json(
                        websocket,
                        {
                            "type": "tool_status",
                            "call_id": call_id,
                            "tool_name": "cancelled",
                            "status": "cancelled",
                            "found": False,
                            "summary": "Database lookup cancelled due to interruption.",
                        },
                    )

            server_content = getattr(response, "server_content", None)
            if server_content is not None:
                if getattr(server_content, "interrupted", False):
                    await _safe_send_json(websocket, {"type": "interrupted"})

                interim_input = getattr(server_content, "interim_input_transcription", None)
                if interim_input and getattr(interim_input, "text", None):
                    await _safe_send_json(
                        websocket,
                        {
                            "type": "input_transcript",
                            "text": interim_input.text,
                            "finished": False,
                            "interim": True,
                        },
                    )

                input_tx = getattr(server_content, "input_transcription", None)
                if input_tx and getattr(input_tx, "text", None):
                    await _safe_send_json(
                        websocket,
                        {
                            "type": "input_transcript",
                            "text": input_tx.text,
                            "finished": bool(getattr(input_tx, "finished", False)),
                            "interim": False,
                        },
                    )

                output_tx = getattr(server_content, "output_transcription", None)
                if output_tx and getattr(output_tx, "text", None):
                    await _safe_send_json(
                        websocket,
                        {
                            "type": "output_transcript",
                            "text": output_tx.text,
                            "finished": bool(getattr(output_tx, "finished", False)),
                        },
                    )

                model_turn = getattr(server_content, "model_turn", None)
                if model_turn and getattr(model_turn, "parts", None):
                    for part in model_turn.parts:
                        inline_data = getattr(part, "inline_data", None)
                        if inline_data and getattr(inline_data, "data", None):
                            await _safe_send_bytes(websocket, inline_data.data)

                if getattr(server_content, "turn_complete", False):
                    await _safe_send_json(websocket, {"type": "turn_complete"})

            if getattr(response, "go_away", None):
                await _safe_send_json(
                    websocket,
                    {
                        "type": "error",
                        "message": "Gemini Live session time limit reached. Please start a new conversation.",
                        "recoverable": True,
                    },
                )
                stop_event.set()
                return

        if not received_any:
            stop_event.set()
            return


async def run_voice_bridge(
    websocket: WebSocket,
    settings: Settings | None = None,
    client_factory: Callable[[str, str | None], Any] | None = None,
    voice_name: str | None = None,
    language: str | None = None,
    mode: str = "legacy",
    session_id: str = "default",
) -> None:
    """Accept a browser WebSocket and manage a Gemini Live bidirectional audio session."""
    resolved_settings = settings or get_settings()

    origin = websocket.headers.get("origin")
    if not is_origin_allowed(origin, resolved_settings):
        await websocket.close(code=1008)
        return

    await websocket.accept()

    api_key = resolved_settings.gemini_api_key.strip()
    if api_key.lower() in PLACEHOLDER_KEYS:
        await _safe_send_json(
            websocket,
            {
                "type": "error",
                "message": (
                    "Gemini API key is not configured yet. Add GEMINI_API_KEY to "
                    "backend/.env and restart the backend."
                ),
                "recoverable": False,
            },
        )
        await _safe_close_websocket(websocket, code=1008)
        return

    await _safe_send_json(
        websocket,
        {
            "type": "status",
            "status": "connecting",
            "model": resolved_settings.gemini_live_model,
        },
    )

    selected_mode = mode if mode in ALLOWED_VOICE_MODES else "legacy"
    selected_language = language if language in ALLOWED_LIVE_LANGUAGES else "English"
    shopping_context = (
        ShoppingVoiceSessionContext(session_id=session_id or "default", language=selected_language)
        if selected_mode == "shopping"
        else None
    )

    factory = client_factory or _create_live_genai_client
    client = factory(api_key, resolved_settings.gemini_live_api_version)
    live_config = build_live_connect_config(
        resolved_settings,
        voice_name=voice_name,
        language=selected_language,
        mode=selected_mode,
    )
    stop_event = asyncio.Event()
    tool_exec_gate = asyncio.Event()
    tool_exec_gate.set()
    send_lock = asyncio.Lock()

    try:
        async with client.aio.live.connect(
            model=resolved_settings.gemini_live_model,
            config=live_config,
        ) as session:
            await _safe_send_json(
                websocket,
                {
                    "type": "status",
                    "status": "connected",
                    "model": resolved_settings.gemini_live_model,
                },
            )

            client_task = asyncio.create_task(
                _forward_client_to_gemini(
                    websocket,
                    session,
                    stop_event,
                    tool_exec_gate,
                    send_lock,
                    shopping_context=shopping_context,
                )
            )
            gemini_task = asyncio.create_task(
                _forward_gemini_to_client(
                    websocket,
                    session,
                    resolved_settings,
                    stop_event,
                    tool_exec_gate,
                    send_lock,
                    mode=selected_mode,
                    shopping_context=shopping_context,
                )
            )
            tasks = {client_task, gemini_task}

            try:
                done, pending = await asyncio.wait(
                    tasks,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                stop_event.set()

                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)

                for task in done:
                    exc = task.exception()
                    if exc is not None and not isinstance(
                        exc, (WebSocketDisconnect, asyncio.CancelledError)
                    ):
                        raise exc
            finally:
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    except asyncio.CancelledError:
        raise
    except Exception as exc:
        error_message, recoverable = map_live_error(
            exc, resolved_settings.gemini_live_model
        )
        await _safe_send_json(
            websocket,
            {
                "type": "error",
                "message": error_message,
                "recoverable": recoverable,
            },
        )
    finally:
        await _safe_send_json(websocket, {"type": "status", "status": "closed"})
        await _safe_close_websocket(websocket, code=1000)
