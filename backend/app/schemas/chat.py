
from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):

    role: Literal["user", "assistant"]

    content: str = Field(
        min_length=1,
        max_length=30000
    )


class ChatRequest(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=10000
    )

    conversation_id: int | None = Field(
        default=None,
        gt=0
    )

    history: list[ChatMessage] = Field(
        default_factory=list,
        max_length=20
    )


class ChatResponse(BaseModel):

    response: str

    conversation_id: int | None = None


# ==========================================
# REGENERATE RESPONSE
# ==========================================

class RegenerateRequest(BaseModel):

    conversation_id: int = Field(
        gt=0
    )

    message_id: int = Field(
        gt=0
    )


class RegenerateResponse(BaseModel):

    conversation_id: int

    message_id: int

    response: str
