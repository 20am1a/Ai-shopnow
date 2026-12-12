"""Text chat route powered by Google Gemini on the backend."""

from fastapi import APIRouter, HTTPException

from app.models import ChatRequest, ChatResponse
from app.services.gemini_service import GeminiServiceError, generate_chat_reply

router = APIRouter(tags=["Chat"])


@router.post("/chat", response_model=ChatResponse)
def chat_with_voiceops(payload: ChatRequest) -> ChatResponse:
    """Validate the user message and return a conversational reply from Gemini."""
    cleaned_message = payload.message.strip()
    if not cleaned_message:
        raise HTTPException(
            status_code=400,
            detail="Please enter a message before sending.",
        )

    try:
        reply = generate_chat_reply(cleaned_message)
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return ChatResponse(reply=reply)
