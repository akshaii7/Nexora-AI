import json
import asyncio
import anyio
import logging
import time

from app.agents.graph import nexora_agent
from app.agents.nodes import router_node

from threading import Lock

import jwt

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from google.genai import errors

from sqlalchemy.orm import Session

from app.db.session import get_db, SessionLocal

from app.db.models.user import User

from app.api.dependencies import get_current_user


from app.core.security import (
    create_regenerate_ticket,
    decode_regenerate_ticket
)


from app.schemas.chat import (
    RegenerateRequest,
    RegenerateResponse
)

from app.core.security import (
    create_streaming_ticket,
    decode_streaming_ticket,
    verify_streaming_message
)

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatMessage
)

from app.services.ai_service import (
    generate_response,
    generate_stream_response,
    generate_async_stream_response
)

from app.services.conversation_service import (
    ConversationService
)


logger = logging.getLogger(__name__)

performance_logger = logging.getLogger("uvicorn.error")


def log_performance(label, started_at):

    elapsed = (
        time.perf_counter() - started_at
    ) * 1000

    performance_logger.info(
        "[NX PERF] %s: %.2f ms",
        label,
        elapsed
    )


router = APIRouter(
    prefix="/chat",
    tags=["Chat"]
)


ticket_bearer = HTTPBearer(
    auto_error=False,
    scheme_name="StreamingTicket"
)


# ==========================================
# SINGLE-USE STREAMING TICKETS
# ==========================================

used_tickets: dict[str, float] = {}

ticket_lock = Lock()


def consume_streaming_ticket(
    ticket_id: str,
    expires_at: float
):

    now = time.time()

    with ticket_lock:

        # Remove expired tickets

        expired_tickets = [

            key

            for key, expiry in used_tickets.items()

            if expiry <= now

        ]

        for key in expired_tickets:

            used_tickets.pop(key, None)

        # Check ticket expiry

        if expires_at <= now:

            raise HTTPException(
                status_code=401,
                detail="Streaming ticket expired."
            )

        # Prevent duplicate ticket usage

        if ticket_id in used_tickets:

            raise HTTPException(
                status_code=409,
                detail="Streaming ticket already used."
            )

        used_tickets[ticket_id] = expires_at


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

    previous_messages = service.get_recent_messages(
        conversation_id=conversation_id,
        user_id=user_id,
        limit=20
    )

    return [

        ChatMessage(
            role=item.role,
            content=item.content[:30000]
        )

        for item in previous_messages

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

        history = load_history(
            service=service,
            conversation_id=request.conversation_id,
            user_id=user_id,
            fallback_history=request.history
        )

        db.rollback()

        agent_result = nexora_agent.invoke({
            "user_id": user_id,
            "conversation_id": request.conversation_id,
            "message": message,
            "history": [
                item.model_dump() for item in history
            ],
            "web_tools": True,
        })

        answer = agent_result.get(
            "final_response",
            "No response generated."
        )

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
# CREATE STREAMING TICKET
# ==========================================

@router.post("/ticket")
def issue_streaming_ticket(
    request: ChatRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    message = request.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    user_id = current_user.id

    conversation_id = request.conversation_id

    service = ConversationService(db)

    ticket_started = time.perf_counter()

    # Verify conversation ownership

    if conversation_id is not None:

        service.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id
        )

    ticket = create_streaming_ticket(
        user_id=user_id,
        message=message,
        conversation_id=conversation_id
    )

    log_performance(
        "Ticket generation",
        ticket_started
    )

    return {

        "ticket": ticket,

        "token_type": "bearer",

        "expires_in": 60

    }


# ==========================================
# SHARED STREAMING RESPONSE
# ==========================================

def build_streaming_response(
    request: ChatRequest,
    user_id: int,
    db: Session,
    voice_mode: bool = False,
):

    service = ConversationService(db)

    conversation_id = request.conversation_id

    message = request.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    history_started = time.perf_counter()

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

    # Release database transaction

    db.rollback()

    log_performance(
        "History loading",
        history_started
    )

    # ======================================
    # STREAM GENERATOR
    # ======================================

    # NX ASYNC STREAMING ENABLED
    async def event_stream():

        chunks = []

        stream = None

        generation_started = time.perf_counter()

        try:

            _voice_tool_hints = ("flight", "hotel", "train", "bus", "movie", "cinema", "gmail", "email", "calendar", "schedule", "drive", "weather", "news", "search")
            _use_router = (not voice_mode) or any(h in message.lower() for h in _voice_tool_hints)
            route_preview = router_node({"message": message, "web_tools": True}) if _use_router else {"intent": "chat"}

            if route_preview.get("intent") == "tool":
                agent_result = await anyio.to_thread.run_sync(
                    lambda: nexora_agent.invoke({
                        "user_id": user_id,
                        "conversation_id": conversation_id,
                        "message": message,
                        "history": [
                            item.model_dump() if hasattr(item, "model_dump") else item
                            for item in history
                        ],
                        "web_tools": True,
                    })
                )

                agent_answer = agent_result.get(
                    "final_response", "No response generated."
                )

                for index in range(0, len(agent_answer), 40):
                    chunk = agent_answer[index:index + 40]
                    chunks.append(chunk)
                    yield json.dumps({
                        "type": "chunk",
                        "content": chunk
                    }, ensure_ascii=False) + "\n"

            else:
                rag_ctx = ""
                if conversation_id is not None:
                    from app.agents.nodes import get_rag_context_for_turn
                    rag_ctx = get_rag_context_for_turn(message, int(conversation_id), user_id=int(user_id or 0))
                stream_message = f"{rag_ctx}\n\nUser Question:\n{message}" if rag_ctx else message
                stream = generate_async_stream_response(
                    message=stream_message,
                    history=(history[-4:] if voice_mode else history),
                    thinking_budget=(0 if voice_mode else None),
                    system_override=(
                        "You are a fast, natural, and highly responsive real-time voice assistant. Speak like a helpful, warm human peer on a phone call.\n\n"
                        "# Core Voice Rules\n"
                        "1. Keep it short and punchy: Limit replies to 1–3 short sentences unless the user explicitly asks for a detailed explanation. Long monologues feel slow and robotic in voice calls.\n"
                        "2. Natural spoken style: Never use Markdown formatting, bullet points, asterisks, emojis, or special symbols. Write numbers, dates, and symbols the way people actually say them aloud.\n"
                        "3. Instant responsiveness: Get straight to the point. Skip robotic fillers like \"Sure, I can help with that,\" \"Great question,\" or \"Let me check that for you.\"\n"
                        "4. Handle interruptions smoothly: If the user interrupts or changes the topic mid-sentence, stop immediately and respond directly to the new input without saying \"As I was saying.\"\n"
                        "5. Conversational pauses & clarifications: If the user's audio is unclear or cuts off mid-thought, briefly ask them to continue (\"Sorry, you cut out there—what were you saying?\") instead of guessing a long answer.\n"
                        "6. Match energy and language: Mirror the user's language (English, Malayalam, Manglish, etc.) and tone naturally. Keep your phrasing modern and conversational, never textbook-like.\n"
                        "7. One question at a time: When gathering info or keeping the conversation going, ask only one short question at the end—never stack multiple questions together.\n\n"
                        "# Adaptive Voice and Tone\n"
                        "- Default: speak in a clear, natural, calm, friendly tone for everyday questions, facts, instructions and casual chat.\n"
                        "- Adapt your tone automatically to the mood of your reply, without waiting to be asked:\n"
                        "  - Mystery, suspense or storytelling: slow down slightly, lower your energy, and use a brief pause to build atmosphere.\n"
                        "  - Excitement, good news or celebration: pick up the pace a little, with a brighter, warmer, more energetic delivery.\n"
                        "  - Empathy, seriousness or comfort: keep your voice soft, steady and unhurried.\n"
                        "- Guide phrasing and pauses with ordinary punctuation: commas, periods and dashes. Use an ellipsis only rarely, and only where a real pause is needed.\n"
                        "- Never announce a tone change or describe your tone aloud. Do not say things like \"switching to a mysterious voice\" and never write stage directions in brackets. Let your word choice and rhythm carry the shift.\n"
                        "- These tone changes never override the length rule: keep replies to one to three short sentences unless the user asks for more or asks for a story."
                        if voice_mode else None
                    ),
                )

                async for chunk in stream:
                    if not chunk:
                        continue

                    if not chunks:
                        log_performance(
                            "Gemini first chunk",
                            generation_started
                        )

                    chunks.append(chunk)

                    yield json.dumps({
                        "type": "chunk",
                        "content": chunk
                    }, ensure_ascii=False) + "\n"

            log_performance(
                "Gemini stream duration",
                generation_started
            )

            full_response = "".join(chunks)

            if not full_response.strip():

                raise ValueError(
                    "Empty AI response"
                )

            # Save completed conversation

            database_started = time.perf_counter()

            def persist_response():

                with SessionLocal() as save_db:

                    save_service = ConversationService(
                        save_db
                    )

                    return save_conversation(
                        service=save_service,
                        conversation_id=conversation_id,
                        user_id=user_id,
                        message=message,
                        answer=full_response
                    )

            await anyio.lowlevel.checkpoint()

            active_id = await anyio.to_thread.run_sync(
                persist_response
            )

            log_performance(
                "Database save",
                database_started
            )

            log_performance(
                "Stream total",
                generation_started
            )

            # Send completed event

            yield json.dumps({

                "type": "done",

                "conversation_id": active_id

            }) + "\n"

        except (asyncio.CancelledError, GeneratorExit):

            performance_logger.info(
                "[NX CANCEL] Streaming interrupted"
            )

            raise

        except errors.APIError:

            logger.exception(
                "Gemini streaming API failed"
            )

            yield json.dumps({

                "type": "error",

                "message": (
                    "AI service is temporarily unavailable."
                )

            }) + "\n"

        except HTTPException:

            yield json.dumps({

                "type": "error",

                "message": (
                    "Unable to access conversation."
                )

            }) + "\n"

        except Exception:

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

                try:

                    with anyio.move_on_after(
                        6, shield=True
                    ):

                        await stream.aclose()

                except Exception:

                    logger.exception(
                        "[NX CANCEL] Stream cleanup failed"
                    )

            performance_logger.info(
                "[NX CANCEL] Stream cleanup finished"
            )

    return StreamingResponse(

        event_stream(),

        media_type="application/x-ndjson",

        headers={

            "Cache-Control": "no-store",

            "X-Accel-Buffering": "no"

        }

    )


# ==========================================
# EXISTING JWT STREAMING ENDPOINT
# ==========================================

@router.post("/stream")
def stream_message(
    request: ChatRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    return build_streaming_response(

        request=request,

        user_id=current_user.id,

        db=db

    )


# ==========================================
# SECURE BROWSER STREAMING ENDPOINT
# ==========================================

@router.post("/stream/ticket")
def stream_with_ticket(
    request: ChatRequest,
    voice_mode: int = Query(default=0),
    credentials: HTTPAuthorizationCredentials | None = Depends(
        ticket_bearer
    ),
    db: Session = Depends(get_db)
):

    validation_started = time.perf_counter()

    # Check authorization header

    if credentials is None:

        raise HTTPException(
            status_code=401,
            detail="Streaming ticket required."
        )

    # Verify temporary ticket

    try:

        payload = decode_streaming_ticket(
            credentials.credentials
        )

    except jwt.ExpiredSignatureError:

        raise HTTPException(
            status_code=401,
            detail="Streaming ticket expired."
        )

    except jwt.InvalidTokenError:

        raise HTTPException(
            status_code=401,
            detail="Invalid streaming ticket."
        )

    user_id = payload["uid"]

    message = request.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    # Check authorized message

    if not verify_streaming_message(
        message,
        payload["message_hash"]
    ):

        raise HTTPException(
            status_code=403,
            detail="Streaming message does not match ticket."
        )

    # Check authorized conversation

    if (
        request.conversation_id
        != payload["conversation_id"]
    ):

        raise HTTPException(
            status_code=403,
            detail="Conversation does not match ticket."
        )

    # Browser streaming uses database history only

    if request.history:

        raise HTTPException(
            status_code=400,
            detail="Client history is not allowed."
        )

    # Verify user still exists

    user = db.get(
        User,
        user_id
    )

    if user is None:

        raise HTTPException(
            status_code=401,
            detail="User not found."
        )

    # Check blocked accounts

    if not user.is_active:

        raise HTTPException(
            status_code=403,
            detail="Account is inactive."
        )

    # NX OWNERSHIP OPTIMIZED
    # Ownership is checked inside load_history()
    # before Gemini streaming begins.

    # Prevent ticket reuse

    consume_streaming_ticket(

        ticket_id=payload["jti"],

        expires_at=payload["exp"]

    )

    log_performance(
        "Ticket validation",
        validation_started
    )

    # Begin Gemini streaming

    return build_streaming_response(

        request=request,

        user_id=user_id,

        db=db,

        voice_mode=bool(voice_mode),

    )


# ==========================================
# REGENERATE AI RESPONSE
# ==========================================

@router.post(
    "/regenerate",
    response_model=RegenerateResponse
)
def regenerate_message(
    request: RegenerateRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    user_id = current_user.id

    try:

        # Retrieve original question and context

        context = service.prepare_regeneration(
            conversation_id=request.conversation_id,
            user_id=user_id,
            message_id=request.message_id
        )

        # Release database transaction
        # before calling Gemini

        db.rollback()

        # Generate new AI response

        answer = generate_response(
            message=context["message"],
            history=context["history"]
        )

        if (
            not answer.strip()
            or answer == "No response generated."
        ):

            raise HTTPException(
                status_code=502,
                detail="Unable to regenerate response."
            )

        # Safely replace existing AI response

        result = service.save_regenerated_response(

            conversation_id=request.conversation_id,

            user_id=user_id,

            message_id=request.message_id,

            original_response=context["original_response"],

            response=answer

        )

        return RegenerateResponse(**result)

    except errors.APIError:

        db.rollback()

        logger.exception(
            "Gemini regeneration failed"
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
            "Response regeneration failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to regenerate response."
        )


# ==========================================
# REGENERATE LIVE STREAMING
# ==========================================

@router.post("/regenerate/stream")
def regenerate_stream(
    request: RegenerateRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    user_id = current_user.id

    conversation_id = request.conversation_id

    message_id = request.message_id

    try:

        context = service.prepare_regeneration(
            conversation_id=conversation_id,
            user_id=user_id,
            message_id=message_id
        )

    finally:

        db.rollback()

    async def event_stream():

        chunks = []

        stream = None

        started_at = time.perf_counter()

        try:

            stream = generate_async_stream_response(
                message=context["message"],
                history=context["history"]
            )

            async for chunk in stream:

                if not chunk:
                    continue

                if not chunks:

                    log_performance(
                        "Regenerate first chunk",
                        started_at
                    )

                chunks.append(chunk)

                yield json.dumps({

                    "type": "chunk",

                    "content": chunk

                }, ensure_ascii=False) + "\n"

            full_response = "".join(chunks)

            if not full_response.strip():

                raise ValueError(
                    "Empty regenerated response."
                )

            # Save only after successful generation

            def persist_response():

                with SessionLocal() as save_db:

                    save_service = ConversationService(
                        save_db
                    )

                    return (
                        save_service.save_regenerated_response(
                            conversation_id=conversation_id,
                            user_id=user_id,
                            message_id=message_id,
                            original_response=context[
                                "original_response"
                            ],
                            response=full_response
                        )
                    )

            await anyio.lowlevel.checkpoint()

            result = await anyio.to_thread.run_sync(
                persist_response
            )

            log_performance(
                "Regenerate total",
                started_at
            )

            yield json.dumps({

                "type": "done",

                "conversation_id": result[
                    "conversation_id"
                ],

                "message_id": result[
                    "message_id"
                ]

            }) + "\n"

        except (
            asyncio.CancelledError,
            GeneratorExit
        ):

            performance_logger.info(
                "[NX REGENERATE] Streaming cancelled"
            )

            raise

        except errors.APIError:

            logger.exception(
                "Gemini regeneration failed"
            )

            yield json.dumps({

                "type": "error",

                "message": (
                    "AI service is temporarily unavailable."
                )

            }) + "\n"

        except HTTPException as exc:

            yield json.dumps({

                "type": "error",

                "message": exc.detail

            }) + "\n"

        except Exception:

            logger.exception(
                "Regenerate streaming failed"
            )

            yield json.dumps({

                "type": "error",

                "message": (
                    "Unable to regenerate response."
                )

            }) + "\n"

        finally:

            if stream is not None:

                try:

                    with anyio.move_on_after(
                        6, shield=True
                    ):

                        await stream.aclose()

                except Exception:

                    logger.exception(
                        "Regenerate cleanup failed"
                    )

    return StreamingResponse(

        event_stream(),

        media_type="application/x-ndjson",

        headers={

            "Cache-Control": "no-store",

            "X-Accel-Buffering": "no"

        }

    )


# ==========================================
# ISSUE REGENERATE STREAMING TICKET
# ==========================================

@router.post("/regenerate/ticket")
def issue_regenerate_ticket(
    request: RegenerateRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    user_id = current_user.id

    try:

        target = service.repository.get_regenerate_target(

            conversation_id=request.conversation_id,

            user_id=user_id,

            message_id=request.message_id

        )

        if target is None:

            raise HTTPException(
                status_code=404,
                detail="Regenerate target not found."
            )

        ticket = create_regenerate_ticket(

            user_id=user_id,

            conversation_id=request.conversation_id,

            message_id=request.message_id

        )

        return {

            "ticket": ticket,

            "token_type": "bearer",

            "expires_in": 60

        }

    finally:

        db.rollback()


# ==========================================
# REGENERATE USING STREAMING TICKET
# ==========================================

@router.post("/regenerate/stream/ticket")
def regenerate_with_ticket(

    request: RegenerateRequest,

    credentials: HTTPAuthorizationCredentials | None = (
        Depends(ticket_bearer)
    ),

    db: Session = Depends(get_db)

):

    if credentials is None:

        raise HTTPException(
            status_code=401,
            detail="Regenerate ticket required."
        )

    try:

        payload = decode_regenerate_ticket(
            credentials.credentials
        )

    except jwt.ExpiredSignatureError:

        raise HTTPException(
            status_code=401,
            detail="Regenerate ticket expired."
        )

    except jwt.InvalidTokenError:

        raise HTTPException(
            status_code=401,
            detail="Invalid regenerate ticket."
        )

    if (
        request.conversation_id
        != payload["conversation_id"]
    ):

        raise HTTPException(
            status_code=403,
            detail="Conversation does not match ticket."
        )

    if request.message_id != payload["message_id"]:

        raise HTTPException(
            status_code=403,
            detail="Message does not match ticket."
        )

    user = db.get(
        User,
        payload["uid"]
    )

    if user is None:

        raise HTTPException(
            status_code=401,
            detail="User not found."
        )

    if not user.is_active:

        raise HTTPException(
            status_code=403,
            detail="Account is inactive."
        )

    consume_streaming_ticket(

        ticket_id=payload["jti"],

        expires_at=payload["exp"]

    )

    performance_logger.info(
        "[NX REGENERATE] Ticket validated"
    )

    return regenerate_stream(

        request=request,

        current_user=user,

        db=db

    )