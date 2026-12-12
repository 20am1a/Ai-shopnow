"""Application settings loaded from environment variables with safe defaults."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env", override=False)


def _resolve_db_path(raw_path: str) -> Path:
    """Resolve relative database paths relative to the backend directory."""
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate
    return BACKEND_DIR / candidate


def _parse_positive_int(raw_value: str | None, default: int) -> int:
    """Parse a positive integer environment variable safely."""
    if not raw_value:
        return default
    try:
        parsed = int(raw_value.strip())
        return parsed if parsed > 0 else default
    except ValueError:
        return default


def _normalize_database_url(raw_url: str | None) -> str:
    """Normalize postgres:// URLs and enforce Supabase SSL/timeout defaults without leaking credentials."""
    clean = (raw_url or "").strip()
    if clean.startswith("postgres://"):
        clean = "postgresql://" + clean[len("postgres://") :]
    if not clean:
        return clean
    if clean.lower().startswith("postgresql://"):
        base, sep, query = clean.partition("?")
        lower_q = query.lower()
        host_part = base.split("@")[-1].lower()
        is_supabase = ".supabase.com" in host_part or ".supabase.co" in host_part
        params = [part for part in query.split("&") if part] if sep else []
        if is_supabase and "sslmode=" not in lower_q:
            params.append("sslmode=require")
        if "connect_timeout=" not in lower_q:
            params.append("connect_timeout=10")
        if params:
            return f"{base}?{'&'.join(params)}"
    return clean


def redact_database_url(raw_url: str | None) -> str:
    """Return a masked connection string safe for diagnostics and logs."""
    clean = (raw_url or "").strip()
    if not clean:
        return "<not configured>"
    if "://" in clean and "@" in clean:
        scheme, rest = clean.split("://", 1)
        creds, host_part = rest.rsplit("@", 1)
        user = creds.split(":", 1)[0] if ":" in creds else creds
        return f"{scheme}://{user}:***@{host_part}"
    return "<configured>"


@dataclass(frozen=True)
class Settings:
    """Configuration values for the AI_ShopNow / VoiceOps backend."""

    app_name: str
    app_version: str
    database_path: Path
    commerce_database_path: Path
    olist_raw_dir: Path
    product_images_dir: Path
    allowed_origins: list[str]
    gemini_api_key: str = field(repr=False)
    pixabay_api_key: str = field(repr=False)
    gemini_model: str
    gemini_fallback_models: list[str]
    gemini_timeout_seconds: int
    gemini_live_model: str
    gemini_live_voice: str
    gemini_live_api_version: str | None
    database_url: str = field(default="", repr=False)
    allowed_origin_regex: str | None = None


def _normalize_origin(origin: str) -> str:
    """Normalize an HTTP/WebSocket origin string by removing whitespace and trailing slashes."""
    return origin.strip().rstrip("/")


def is_origin_allowed(origin: str | None, settings: Settings) -> bool:
    """Check whether an HTTP/WebSocket Origin matches ALLOWED_ORIGINS or ALLOWED_ORIGIN_REGEX."""
    if not origin:
        return True
    normalized = _normalize_origin(origin)
    if normalized in settings.allowed_origins:
        return True
    if settings.allowed_origin_regex:
        try:
            return bool(re.fullmatch(settings.allowed_origin_regex, normalized))
        except re.error:
            return False
    return False


def get_settings() -> Settings:
    """Build settings from environment variables."""
    raw_origins = os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    origins = [
        cleaned
        for origin in raw_origins.split(",")
        if (cleaned := _normalize_origin(origin))
    ]
    raw_origin_regex_env = os.getenv("ALLOWED_ORIGIN_REGEX")
    if (
        raw_origin_regex_env is None
        and os.getenv("RENDER", "").strip().lower() == "true"
    ):
        # Allow Vercel preview/production HTTPS deployments automatically when Render dashboard omits ALLOWED_ORIGIN_REGEX.
        raw_origin_regex: str | None = r"^https://.*\.vercel\.app$"
    else:
        raw_origin_regex = (raw_origin_regex_env or "").strip() or None
    raw_fallbacks = os.getenv(
        "GEMINI_FALLBACK_MODELS",
        "gemini-3.6-flash,gemini-3.5-flash-lite",
    )
    fallback_models = [
        item.strip() for item in raw_fallbacks.split(",") if item.strip()
    ]
    live_api_version = (
        os.getenv("GEMINI_LIVE_API_VERSION", "v1alpha").strip() or "v1alpha"
    )
    return Settings(
        app_name=os.getenv("APP_NAME", "AI_ShopNow Commerce Backend"),
        app_version="0.4.0",
        database_url=_normalize_database_url(os.getenv("DATABASE_URL")),
        database_path=_resolve_db_path(os.getenv("DATABASE_PATH", "data/voiceops.db")),
        commerce_database_path=_resolve_db_path(
            os.getenv("COMMERCE_DATABASE_PATH", "data/commerce.db")
        ),
        olist_raw_dir=_resolve_db_path(os.getenv("OLIST_RAW_DIR", "data/raw/olist")),
        product_images_dir=_resolve_db_path(
            os.getenv("PRODUCT_IMAGES_DIR", "data/product_images")
        ),
        allowed_origins=origins,
        allowed_origin_regex=raw_origin_regex,
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        pixabay_api_key=os.getenv("PIXABAY_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
        or "gemini-3.8-flash",
        gemini_fallback_models=fallback_models,
        gemini_timeout_seconds=_parse_positive_int(
            os.getenv("GEMINI_TIMEOUT_SECONDS"),
            default=30,
        ),
        gemini_live_model=os.getenv("GEMINI_LIVE_MODEL", "gemini-3.8-live").strip()
        or "gemini-3.8-live",
        gemini_live_voice=os.getenv("GEMINI_LIVE_VOICE", "Puck").strip() or "Puck",
        gemini_live_api_version=live_api_version,
    )
