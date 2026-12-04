import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from google.genai import errors
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.dependencies import get_current_user

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatMessage
)

from app.services.ai_service import (
    generate_response,
    generate_stream_response
)

from app.services.conversation_service import (
    ConversationService
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/chat",
    tags=["Chat"]
)


# ==========================================
# LOAD CONVERSATION HISTORY
# ==========================================

def load_history(
    service: ConversationService,
    conversation_id: int | None,
    user_id: int,
    fallback_history: list[ChatMessage]
):

    if conversation_id is None:

        return fallback_history

    service.get_conversation(
        conversation_id=conversation_id,
        user_id=user_id
    )

    previous_messages = service.get_messages(
        conversation_id=conversation_id,
        user_id=user_id
    )

    return [
        ChatMessage(
            role=item.role,
            content=item.content[:30000]
        )
        for item in previous_messages[-20:]
        if item.content.strip()
    ]


# ==========================================
# SAVE CHAT TO DATABASE
# ==========================================

def save_conversation(
    service: ConversationService,
    conversation_id: int | None,
    user_id: int,
    message: str,
    answer: str
):

    if conversation_id is None:

        title = message.strip()[:60]

        conversation = (
            service.repository.create_conversation(
                user_id=user_id,
                title=title or "New Chat"
            )
        )

        conversation_id = conversation.id

    service.save_chat(
        conversation_id=conversation_id,
        user_id=user_id,
        message=message,
        response=answer
    )

    return conversation_id


# ==========================================
# NORMAL CHAT ENDPOINT
# ==========================================

@router.post("/send", response_model=ChatResponse)
def send_message(
    request: ChatRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    user_id = current_user.id

    message = request.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    try:

        # Load previous conversation memory

        history = load_history(
            service=service,
            conversation_id=request.conversation_id,
            user_id=user_id,
            fallback_history=request.history
        )

        # Release database transaction before AI call

        db.rollback()

        # Generate normal Gemini response

        answer = generate_response(
            message=message,
            history=history
        )

        # Save completed conversation

        conversation_id = save_conversation(
            service=service,
            conversation_id=request.conversation_id,
            user_id=user_id,
            message=message,
            answer=answer
        )

        return ChatResponse(
            response=answer,
            conversation_id=conversation_id
        )

    except errors.APIError:

        db.rollback()

        logger.exception(
            "Gemini API request failed"
        )

        raise HTTPException(
            status_code=502,
            detail="AI service is temporarily unavailable."
        )

    except HTTPException:

        db.rollback()
        raise

    except Exception:

        db.rollback()

        logger.exception(
            "Chat processing failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to process chat message."
        )


# ==========================================
# REAL-TIME STREAMING ENDPOINT
# ==========================================

@router.post("/stream")
def stream_message(
    request: ChatRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    user_id = current_user.id

    conversation_id = request.conversation_id

    message = request.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    # ======================================
    # LOAD DATABASE MEMORY
    # ======================================

    try:

        history = load_history(
            service=service,
            conversation_id=conversation_id,
            user_id=user_id,
            fallback_history=request.history
        )

    except HTTPException:

        db.rollback()
        raise

    except Exception:

        db.rollback()

        logger.exception(
            "Unable to load conversation history"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to load conversation history."
        )

    # Release database transaction before streaming

    db.rollback()

    # ======================================
    # STREAM GENERATOR
    # ======================================

    def event_stream():

        chunks = []

        stream = None

        try:

            # Start Gemini streaming

            stream = generate_stream_response(
                message=message,
                history=history
            )

            # Receive each Gemini text chunk

            for chunk in stream:

                if not chunk:
                    continue

                chunks.append(chunk)

                yield json.dumps({

                    "type": "chunk",

                    "content": chunk

                }, ensure_ascii=False) + "\n"

            # Combine all chunks

            full_response = "".join(chunks)

            if not full_response.strip():

                raise ValueError(
                    "Empty AI response"
                )

            # Save completed conversation

            active_id = save_conversation(
                service=service,
                conversation_id=conversation_id,
                user_id=user_id,
                message=message,
                answer=full_response
            )

            # Send completion event

            yield json.dumps({

                "type": "done",

                "conversation_id": active_id

            }) + "\n"

        # Gemini API error

        except errors.APIError:

            db.rollback()

            logger.exception(
                "Gemini streaming API failed"
            )

            yield json.dumps({

                "type": "error",

                "message": (
                    "AI service is temporarily unavailable."
                )

            }) + "\n"

        # Conversation error

        except HTTPException:

            db.rollback()

            yield json.dumps({

                "type": "error",

                "message": (
                    "Unable to access conversation."
                )

            }) + "\n"

        # Unexpected streaming error

        except Exception:

            db.rollback()

            logger.exception(
                "Streaming chat failed"
            )

            yield json.dumps({

                "type": "error",

                "message": (
                    "Unable to complete AI response."
                )

            }) + "\n"

        finally:

            if stream is not None:

                close_stream = getattr(
                    stream, "close", None
                )

                if callable(close_stream):
                    close_stream()

            db.rollback()

    # ======================================
    # RETURN LIVE STREAMING RESPONSE
    # ======================================

    return StreamingResponse(

        event_stream(),

        media_type="application/x-ndjson",

        headers={

            "Cache-Control": "no-cache",

            "X-Accel-Buffering": "no"

        }

    )