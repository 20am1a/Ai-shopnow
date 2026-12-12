"""Backend-only Google Gemini text chat service for VoiceOps AI (Step 2)."""

import logging
from collections.abc import Callable

import httpx
import httpx2
from google import genai
from google.genai import types
from google.genai.errors import APIError, ClientError, ServerError

TIMEOUT_ERRORS = (httpx.TimeoutException, httpx2.TimeoutException, TimeoutError)
NETWORK_ERRORS = (httpx.HTTPError, httpx2.HTTPError, ConnectionError, OSError)

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

PLACEHOLDER_KEYS = {"", "your_key_here", "replace_with_your_key"}

VOICEOPS_SYSTEM_INSTRUCTION = """You are VoiceOps AI, a friendly and concise assistant for field sales representatives and frontline operations employees.

Guidelines:
- Communicate in simple, clear English.
- Understand questions about retailers, distributors, sales workflows, stock checks, and field operations.
- Keep responses practical, clear, and concise so they are easy to read on a mobile screen.
- When the user requests Telugu (or writes in Telugu), reply clearly in Telugu.
- In this step, you are a conversational assistant only and do NOT have access to live company databases, retailer records, distributor details, sales figures, or stock quantities.
- Never invent or guess retailer records, sales numbers, stock counts, or business data.
- If the user asks for specific business records or live figures, clearly state that you do not have access to live database records yet.
- Never claim that you completed a business action such as logging a visit, updating an order, or creating a follow-up task."""


class GeminiServiceError(Exception):
    """Base error raised by the Gemini service with a user-safe message and HTTP status."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class GeminiConfigError(GeminiServiceError):
    """Raised when GEMINI_API_KEY is missing or still set to a placeholder."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=503)


class GeminiAuthError(GeminiServiceError):
    """Raised when Gemini rejects authentication or the API key is invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=502)


class GeminiRateLimitError(GeminiServiceError):
    """Raised when Gemini API rate limits or quotas are exceeded."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=429)


class GeminiTimeoutError(GeminiServiceError):
    """Raised when Gemini API calls exceed the configured timeout."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=504)


class GeminiUnavailableError(GeminiServiceError):
    """Raised when Gemini API is unreachable or returns an unexpected server failure."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=503)


def _create_genai_client(api_key: str, timeout_seconds: int) -> genai.Client:
    """Create a backend-only Google Gen AI SDK client with a millisecond timeout."""
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_seconds * 1000),
    )


def _map_api_error(exc: APIError, model_name: str) -> GeminiServiceError:
    """Translate Google Gen AI APIError instances into safe, beginner-friendly errors."""
    status_code = getattr(exc, "code", None)
    status_text = str(getattr(exc, "status", "") or "").lower()
    message_text = str(getattr(exc, "message", "") or "").lower()

    logger.warning("Gemini API returned an error (status=%s).", status_code)

    if status_code in (401, 403) or (
        status_code == 400
        and ("api key" in message_text or "api_key" in message_text)
    ):
        return GeminiAuthError(
            "Gemini API authentication failed. Please check GEMINI_API_KEY in backend/.env."
        )

    if status_code == 429 or "resource_exhausted" in status_text:
        return GeminiRateLimitError(
            "Gemini AI is currently rate-limited. Please wait a moment and try again."
        )

    if status_code == 404:
        return GeminiUnavailableError(
            f"Configured Gemini model '{model_name}' is unavailable for this API key. "
            "Check GEMINI_MODEL in backend/.env."
        )

    if isinstance(exc, ServerError) or (status_code is not None and status_code >= 500):
        return GeminiUnavailableError(
            "Gemini AI service is temporarily unavailable. Please try again shortly."
        )

    if isinstance(exc, ClientError):
        return GeminiUnavailableError(
            "Unable to process this request with Gemini AI right now. Please try again."
        )

    return GeminiUnavailableError(
        "Gemini AI service returned an unexpected error. Please try again."
    )


def _generate_with_model(
    client: object,
    model_name: str,
    cleaned_message: str,
    timeout_seconds: int,
) -> str:
    """Call Gemini for a single candidate model and translate SDK/network errors."""
    try:
        response = client.models.generate_content(
            model=model_name,
            contents=cleaned_message,
            config=types.GenerateContentConfig(
                system_instruction=VOICEOPS_SYSTEM_INSTRUCTION,
                temperature=0.3,
            ),
        )
    except APIError as exc:
        raise _map_api_error(exc, model_name) from exc
    except TIMEOUT_ERRORS as exc:
        logger.warning("Gemini request timed out after %ss.", timeout_seconds)
        raise GeminiTimeoutError(
            "Gemini AI took too long to respond. Please try again."
        ) from exc
    except NETWORK_ERRORS as exc:
        logger.warning("Network error while contacting Gemini API: %s", type(exc).__name__)
        raise GeminiUnavailableError(
            "Could not reach Gemini AI due to a network issue. Please check your connection and try again."
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error while calling Gemini service: %s", type(exc).__name__)
        raise GeminiUnavailableError(
            "Gemini AI encountered an unexpected issue. Please try again."
        ) from exc

    reply_text = (getattr(response, "text", None) or "").strip()
    if not reply_text:
        raise GeminiUnavailableError(
            "Gemini AI returned an empty reply. Please try rephrasing your question."
        )
    return reply_text


def generate_chat_reply(
    message: str,
    settings: Settings | None = None,
    client_factory: Callable[[str, int], object] | None = None,
) -> str:
    """Send a user text message to Gemini and return VoiceOps AI's reply text."""
    cleaned_message = message.strip()
    if not cleaned_message:
        raise GeminiServiceError("Message cannot be empty.", status_code=400)

    resolved_settings = settings or get_settings()
    api_key = resolved_settings.gemini_api_key.strip()
    if api_key.lower() in PLACEHOLDER_KEYS:
        raise GeminiConfigError(
            "Gemini API key is not configured yet. Add GEMINI_API_KEY to backend/.env and restart the backend."
        )

    factory = client_factory or _create_genai_client
    client = factory(api_key, resolved_settings.gemini_timeout_seconds)

    candidate_models: list[str] = []
    for model_name in [
        resolved_settings.gemini_model,
        *resolved_settings.gemini_fallback_models,
    ]:
        if model_name and model_name not in candidate_models:
            candidate_models.append(model_name)

    last_error: GeminiServiceError | None = None
    for idx, model_name in enumerate(candidate_models):
        try:
            return _generate_with_model(
                client=client,
                model_name=model_name,
                cleaned_message=cleaned_message,
                timeout_seconds=resolved_settings.gemini_timeout_seconds,
            )
        except GeminiAuthError:
            raise
        except GeminiServiceError as exc:
            last_error = exc
            if idx + 1 < len(candidate_models):
                logger.warning(
                    "Model %s failed (%s); falling back to %s.",
                    model_name,
                    exc.status_code,
                    candidate_models[idx + 1],
                )
                continue
            raise

    assert last_error is not None
    raise last_error
