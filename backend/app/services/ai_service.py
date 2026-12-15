from datetime import datetime
from zoneinfo import ZoneInfo

def _nx_realtime_prefix() -> str:
    now_ist = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%A, %B %d, %Y at %I:%M %p IST")
    return f"Current real-time date and time: {now_ist}. You have direct access to this live clock—always state this exact date and time clearly when asked.\n"

import asyncio
import logging
import time
from collections.abc import Iterator

import anyio
from google import genai
from google.genai import types

from app.core.config import settings
from app.core.prompts import SYSTEM_PROMPT
from app.schemas.chat import ChatMessage


logger = logging.getLogger("uvicorn.error")

# Gemini Client
client = genai.Client(
    api_key=settings.GEMINI_API_KEY
)

FALLBACK_MODEL = "gemini-2.0-flash"


def _is_retryable_error(exc: Exception) -> bool:
    """Check if the error is a transient 503 / 429 / timeout error."""
    err_msg = str(exc).upper()
    return any(
        code in err_msg
        for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "TIMEOUT")
    )


def _get_candidate_models() -> list[str]:
    """Return primary configured model followed by fallback model."""
    primary = settings.GEMINI_MODEL
    if primary == FALLBACK_MODEL:
        return [primary]
    return [primary, FALLBACK_MODEL]


# Prepare conversation history
def build_contents(
    message: str,
    history: list[ChatMessage] | None = None
):
    contents = []

    for item in history or []:
        role = (
            "user"
            if item.role == "user"
            else "model"
        )

        contents.append(
            types.Content(
                role=role,
                parts=[
                    types.Part(text=item.content)
                ]
            )
        )

    contents.append(
        types.Content(
            role="user",
            parts=[
                types.Part(text=message)
            ]
        )
    )

    return contents


# ==========================================
# NORMAL AI RESPONSE (WITH RETRY & FALLBACK)
# ==========================================

def generate_response(
    message: str,
    history: list[ChatMessage] | None = None
) -> str:

    contents = build_contents(
        message=message,
        history=history
    )

    last_error = None

    for model_name in _get_candidate_models():
        delay = 1.5

        for attempt in range(1, 4):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=_nx_realtime_prefix() + str(SYSTEM_PROMPT)
                    )
                )

                return response.text or "No response generated."

            except Exception as exc:
                last_error = exc
                if _is_retryable_error(exc) and attempt < 3:
                    logger.warning(
                        "[NX RETRY] %s failed (attempt %d/3): %s — retrying in %.1fs",
                        model_name, attempt, exc, delay
                    )
                    time.sleep(delay)
                    delay *= 2
                    continue

                logger.error(
                    "[NX ERROR] %s failed: %s",
                    model_name, exc
                )
                break

    return (
        "Gemini servers are currently overloaded (503/429). "
        f"Please try again shortly. ({type(last_error).__name__})"
    )


# ==========================================
# REAL-TIME AI STREAMING (WITH RETRY & FALLBACK)
# ==========================================

def generate_stream_response(
    message: str,
    history: list[ChatMessage] | None = None
) -> Iterator[str]:

    contents = build_contents(
        message=message,
        history=history
    )

    for model_name in _get_candidate_models():
        delay = 1.5

        for attempt in range(1, 4):
            stream = None
            completed = False
            yielded_any = False

            try:
                stream = client.models.generate_content_stream(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=_nx_realtime_prefix() + str(SYSTEM_PROMPT)
                    )
                )

                logger.info(
                    "[NX STREAM] Gemini stream opened (%s)",
                    model_name
                )

                for chunk in stream:
                    if chunk.text:
                        yielded_any = True
                        yield chunk.text

                completed = True
                logger.info(
                    "[NX STREAM] Gemini generation completed (%s)",
                    model_name
                )
                return

            except GeneratorExit:
                logger.info(
                    "[NX STREAM] Generator closed before completion"
                )
                raise

            except Exception as exc:
                # Retry only if no partial text was sent yet
                if not yielded_any and _is_retryable_error(exc):
                    if attempt < 3:
                        logger.warning(
                            "[NX STREAM RETRY] %s failed (attempt %d/3) — retrying in %.1fs",
                            model_name, attempt, delay
                        )
                        time.sleep(delay)
                        delay *= 2
                        continue
                    logger.warning(
                        "[NX STREAM FALLBACK] Switching model after %s failed",
                        model_name
                    )
                    break

                logger.exception("[NX STREAM] Stream error")
                raise

            finally:
                if stream is not None:
                    try:
                        close_stream = getattr(stream, "close", None)
                        if callable(close_stream):
                            close_stream()
                            logger.info("[NX STREAM] Gemini iterator closed")
                    except Exception:
                        logger.exception("[NX STREAM] Stream cleanup failed")

                logger.info(
                    "[NX STREAM] Cleanup finished | completed=%s",
                    completed
                )


# ==========================================
# ASYNC GEMINI STREAMING (WITH RETRY & FALLBACK)
# ==========================================

async def generate_async_stream_response(
    message: str,
    history: list[ChatMessage] | None = None,
    thinking_budget: int | None = None,
    system_suffix: str = "",
    system_override: str | None = None,
):

    contents = build_contents(
        message=message,
        history=history
    )

    for model_name in _get_candidate_models():
        delay = 1.5

        for attempt in range(1, 4):
            stream = None
            completed = False
            yielded_any = False

            try:
                base_sys = system_override if system_override is not None else (_nx_realtime_prefix() + str(SYSTEM_PROMPT))
                sys_inst = base_sys + (f"\n{system_suffix}" if system_suffix else "")
                cfg_kwargs = {
                    "system_instruction": sys_inst
                }
                stream = await client.aio.models.generate_content_stream(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(**cfg_kwargs),
                )

                logger.info(
                    "[NX ASYNC] Gemini stream opened (%s)",
                    model_name
                )

                async for chunk in stream:
                    await asyncio.sleep(0)
                    if chunk.text:
                        yielded_any = True
                        yield chunk.text

                completed = True
                return

            except asyncio.CancelledError:
                logger.info("[NX ASYNC] Generation cancelled")
                raise

            except Exception as exc:
                if not yielded_any and _is_retryable_error(exc):
                    if attempt < 3:
                        logger.warning(
                            "[NX ASYNC RETRY] %s failed (attempt %d/3) — retrying in %.1fs",
                            model_name, attempt, delay
                        )
                        await asyncio.sleep(delay)
                        delay *= 2
                        continue
                    logger.warning(
                        "[NX ASYNC FALLBACK] Switching model after %s failed",
                        model_name
                    )
                    break

                logger.exception("[NX ASYNC] Stream error")
                raise

            finally:
                if stream is not None:
                    try:
                        close_stream = getattr(stream, "aclose", None)
                        if callable(close_stream):
                            with anyio.move_on_after(5, shield=True):
                                await close_stream()
                    except Exception:
                        logger.exception("[NX ASYNC] Cleanup failed")

                logger.info(
                    "[NX ASYNC] Cleanup | completed=%s",
                    completed
                )