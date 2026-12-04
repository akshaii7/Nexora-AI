from collections.abc import Iterator

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.prompts import SYSTEM_PROMPT
from app.schemas.chat import ChatMessage


# Gemini Client

client = genai.Client(
    api_key=settings.GEMINI_API_KEY
)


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
# NORMAL AI RESPONSE
# ==========================================

def generate_response(
    message: str,
    history: list[ChatMessage] | None = None
) -> str:

    contents = build_contents(
        message=message,
        history=history
    )

    response = client.models.generate_content(

        model=settings.GEMINI_MODEL,

        contents=contents,

        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT
        )

    )

    return response.text or "No response generated."


# ==========================================
# REAL-TIME AI STREAMING
# ==========================================

def generate_stream_response(
    message: str,
    history: list[ChatMessage] | None = None
) -> Iterator[str]:

    contents = build_contents(
        message=message,
        history=history
    )

    stream = client.models.generate_content_stream(

        model=settings.GEMINI_MODEL,

        contents=contents,

        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT
        )

    )

    for chunk in stream:

        if chunk.text:

            yield chunk.text