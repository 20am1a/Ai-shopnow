"""Backend-only Gemini Live API WebSocket bridge for real-time voice conversation."""

import asyncio
import contextlib
import json
import logging
import re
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
- When a customer says "Show me laptops", "Find shirts under 1000", etc., call `search_products` (or `get_product_recommendations`) so matching product cards display automatically.
- When a customer says "Show me this product", "Display this phone", "Show me this product in 3D", "Rotate it", "Show side angle", "Zoom in", "Show me another colour", or "Show me my cart", call `get_product_details` or `control_product_view` with the matching action so the screen updates and scrolls live!
- Only confirm 3D viewing when `model_3d_available` is true (`model_3d_url` present). If 3D is unavailable for that item, state that clearly and guide them to its interactive zoom image gallery.

Language Consistency & Mixed-Language Stability Rules:
- Supported Languages ONLY: English, Telugu, Hindi, Kannada, and Tamil.
- Stay strictly in the active conversation language specified in ACTIVE LANGUAGE LOCK below.
- NEVER switch languages due to background noise, ambient sounds, pauses, short utterances ("ok", "yes", "hmm", "one", "two"), Indian accents, brand/product names ("Kurti", "NovaBook", "Puma"), or occasional English shopping terms ("laptop", "cart", "price", "confirm", "make that one").
- Treat mixed-language speech (for example Telugu or Hindi mixed with English product words) as continuing the active conversation language.
- Switch languages ONLY when the customer explicitly asks ("Switch to Hindi", "Speak in Telugu", etc.) OR clearly speaks a full, unambiguous sentence in another supported language. Whenever switching languages, immediately call `set_conversation_language` so the UI language indicator and backend stay synchronized.

Mandatory Cart Version & Fresh Confirmation Protocol:
1. For additions, call `add_to_cart` separately for each item using validated size/colour and never supply prices.
2. When modifying quantity or removing items (including "Make that one", "Change quantity to 1", "Remove the second product"), immediately call `update_cart_quantity`, `update_cart_variant`, or `remove_from_cart`.
3. IMPORTANT AFTER EVERY CART MODIFICATION: Whenever cart contents, quantities, or variants change, ANY prior checkout or confirmation becomes invalid immediately. Read back the REVISED cart summary (exact item names, updated quantities, unit prices, subtotal, delivery fee, and new INR total), call `validate_checkout` to generate a fresh `checkout_id` tied to the new `cart_version`, and ask for FRESH spoken confirmation before placing any order.
4. After `validate_checkout`, read back EVERY item, variant (size/colour), quantity, unit price, delivery fee, final payable total in INR, mobile number, delivery address, and estimated delivery date, note it is a Demo Order (no real card payment), and ask: "Should I confirm and place this demo order?"
5. ONLY call `create_order(confirmed=True, checkout_id=..., expected_cart_version=..., ...)` AFTER clear explicit confirmation of the LATEST cart summary. Never reuse an old confirmation after a cart change. If they decline or cancel, call `create_order(confirmed=False, cancel_requested=True)`."""


_EXPLICIT_SWITCH_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        r"\b(?:switch|change|talk|speak|reply|respond|answer|explain|use|continue)"
        r"(?:\s+(?:our\s+)?(?:conversation\s+)?language)?(?:\s+(?:to|in))?\s+"
        r"(english|telugu|hindi|kannada|tamil)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\s*(?:in\s+)?(english|telugu|hindi|kannada|tamil)(?:\s+please|\s+only)?[.!?\s]*$",
        re.IGNORECASE,
    ),
]

_NATIVE_SWITCH_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Telugu", ("తెలుగులో మాట్లాడ", "తెలుగులో చెప్ప", "telugu lo")),
    ("Hindi", ("हिंदी में बात", "हिन्दी में बात", "हिंदी में बोल", "हिन्दी में बोल", "hindi mein", "hindi me baat")),
    ("Kannada", ("ಕನ್ನಡದಲ್ಲಿ ಮಾತ", "ಕನ್ನಡದಲ್ಲಿ ಹೇಳ", "kannada dalli")),
    ("Tamil", ("தமிழில் பேசு", "தமிழில் சொல்ல", "tamilil pesu")),
)


def analyze_transcript_language_switch(
    text: str,
    current_language: str,
) -> tuple[str | None, str | None]:
    """Detect intentional language switches while ignoring noise, short filler, and English loanwords."""
    clean = (text or "").strip()
    if not clean:
        return (None, None)

    active = current_language if current_language in ALLOWED_LIVE_LANGUAGES else "English"

    for pattern in _EXPLICIT_SWITCH_PATTERNS:
        match = pattern.search(clean)
        if match:
            requested = match.group(1).strip().capitalize()
            if requested in ALLOWED_LIVE_LANGUAGES:
                return (requested, "explicit_request") if requested != active else (None, None)

    low = clean.lower()
    for target_lang, markers in _NATIVE_SWITCH_HINTS:
        if any(marker in low for marker in markers):
            return (target_lang, "explicit_request") if target_lang != active else (None, None)

    # Ignore short bursts/background noise (< 6 native-script letters) and avoid auto-switching
    # non-English conversations back to English when users mix English product words.
    script_counts = {
        "Telugu": sum(1 for ch in clean if "\u0C00" <= ch <= "\u0C7F"),
        "Hindi": sum(1 for ch in clean if "\u0900" <= ch <= "\u097F"),
        "Kannada": sum(1 for ch in clean if "\u0C80" <= ch <= "\u0CFF"),
        "Tamil": sum(1 for ch in clean if "\u0B80" <= ch <= "\u0BFF"),
    }
    latin_count = sum(1 for ch in clean if ("a" <= ch <= "z") or ("A" <= ch <= "Z"))
    dominant_script, dominant_count = max(script_counts.items(), key=lambda pair: pair[1])
    total_alpha = sum(script_counts.values()) + latin_count
    word_count = len(clean.split())

    if (
        dominant_count >= 6
        and total_alpha > 0
        and (dominant_count / total_alpha) >= 0.55
        and (word_count >= 2 or dominant_count >= 10)
    ):
        if dominant_script != active:
            return (dominant_script, "detected_speech")

    return (None, None)


def _merge_transcript_chunk(buffer_text: str, chunk: str) -> str:
    if not chunk:
        return buffer_text
    if not buffer_text:
        return chunk
    if chunk.startswith(buffer_text):
        return chunk
    if buffer_text.startswith(chunk):
        return buffer_text
    return f"{buffer_text}{chunk}"


_LIVE_CLIENT_CACHE: dict[tuple[str, str | None], genai.Client] = {}


def _create_live_genai_client(api_key: str, api_version: str | None) -> genai.Client:
    """Return a cached async-capable Google Gen AI SDK client for faster Live connects."""
    cache_key = (api_key, api_version)
    cached = _LIVE_CLIENT_CACHE.get(cache_key)
    if cached is not None:
        return cached
    client = (
        genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(api_version=api_version),
        )
        if api_version
        else genai.Client(api_key=api_key)
    )
    _LIVE_CLIENT_CACHE[cache_key] = client
    return client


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
    if selected_mode == "shopping":
        instruction = (
            f"{base_instruction}\n\n"
            f"ACTIVE LANGUAGE LOCK: natural {selected_language}.\n"
            f"Always respond strictly in natural {selected_language} across all turns, tool summaries, "
            f"and confirmations unless the customer explicitly asks to switch languages or clearly speaks "
            f"a full sentence in another supported language."
        )
    elif selected_language != "English":
        instruction = (
            f"{base_instruction}\n\n"
            f"Language preference: Prefer responding clearly in natural {selected_language} unless the user explicitly asks for another language."
        )

    realtime_input_cfg = (
        types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                disabled=False,
                start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_LOW,
                end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW,
                prefix_padding_ms=80,
                silence_duration_ms=450,
            )
        )
        if selected_mode == "shopping"
        else None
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
        realtime_input_config=realtime_input_cfg,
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
                    if shopping_context is not None:
                        next_lang, switch_reason = analyze_transcript_language_switch(
                            prompt_text, shopping_context.language
                        )
                        if next_lang is not None:
                            shopping_context.language = next_lang
                            await _safe_send_json(
                                websocket,
                                {
                                    "type": "ui_event",
                                    "event": {
                                        "kind": "language_changed",
                                        "language": next_lang,
                                        "source": switch_reason or "text_prompt",
                                    },
                                },
                            )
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

            tool_result = dict(outcome.payload) if isinstance(outcome.payload, dict) else {"value": outcome.payload}
            if mode == "shopping" and shopping_context is not None:
                tool_result["active_conversation_language"] = shopping_context.language
                tool_result["language_directive"] = (
                    f"Respond strictly in natural {shopping_context.language} only. "
                    "Do not switch to English or any other language."
                )

            function_responses.append(
                types.FunctionResponse(
                    id=call_id or None,
                    name=tool_name,
                    response={"result": tool_result},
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
    turn_input_buffer = ""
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
                    turn_input_buffer = ""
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
                    tx_finished = bool(getattr(input_tx, "finished", False))
                    turn_input_buffer = _merge_transcript_chunk(turn_input_buffer, input_tx.text)
                    await _safe_send_json(
                        websocket,
                        {
                            "type": "input_transcript",
                            "text": input_tx.text,
                            "finished": tx_finished,
                            "interim": False,
                        },
                    )
                    if mode == "shopping" and shopping_context is not None and tx_finished:
                        next_lang, switch_reason = analyze_transcript_language_switch(
                            turn_input_buffer, shopping_context.language
                        )
                        if next_lang is not None:
                            shopping_context.language = next_lang
                            await _safe_send_json(
                                websocket,
                                {
                                    "type": "ui_event",
                                    "event": {
                                        "kind": "language_changed",
                                        "language": next_lang,
                                        "source": switch_reason or "detected_speech",
                                    },
                                },
                            )
                            if hasattr(session, "send_client_content"):
                                async with send_lock:
                                    await session.send_client_content(
                                        turns=types.Content(
                                            role="user",
                                            parts=[
                                                types.Part(
                                                    text=(
                                                        f"[System note: Active language locked to {next_lang}. "
                                                        f"Respond strictly in natural {next_lang} unless explicitly asked otherwise.]"
                                                    )
                                                )
                                            ],
                                        ),
                                        turn_complete=False,
                                    )
                        turn_input_buffer = ""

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
                    if mode == "shopping" and shopping_context is not None and turn_input_buffer:
                        next_lang, switch_reason = analyze_transcript_language_switch(
                            turn_input_buffer, shopping_context.language
                        )
                        if next_lang is not None:
                            shopping_context.language = next_lang
                            await _safe_send_json(
                                websocket,
                                {
                                    "type": "ui_event",
                                    "event": {
                                        "kind": "language_changed",
                                        "language": next_lang,
                                        "source": switch_reason or "detected_speech",
                                    },
                                },
                            )
                    turn_input_buffer = ""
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
