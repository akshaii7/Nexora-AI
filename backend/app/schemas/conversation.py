from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


# Create new conversation

class ConversationCreate(BaseModel):

    title: str = Field(
        default="New Chat",
        min_length=1,
        max_length=255
    )


# Rename conversation

class ConversationUpdate(BaseModel):

    title: str = Field(
        min_length=1,
        max_length=255
    )


# Conversation response

class ConversationResponse(BaseModel):

    id: int

    user_id: int

    title: str

    created_at: datetime

    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )


# Individual message response

class MessageResponse(BaseModel):

    id: int

    conversation_id: int

    role: Literal["user", "assistant"]

    content: str

    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )


# Conversation with all messages

class ConversationDetailResponse(
    ConversationResponse
):

    messages: list[MessageResponse] = Field(
        default_factory=list
    )


# Delete conversation response

class ConversationDeleteResponse(BaseModel):

    message: str

    conversation_id: int