from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.dependencies import get_current_user

from app.services.conversation_service import (
    ConversationService
)

from app.schemas.conversation import (
    ConversationCreate,
    ConversationUpdate,
    ConversationResponse,
    ConversationDetailResponse,
    ConversationDeleteResponse,
    MessageResponse
)


router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"]
)


# Create new conversation

@router.post(
    "",
    response_model=ConversationResponse,
    status_code=201
)
def create_conversation(
    request: ConversationCreate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    return service.create_conversation(
        user_id=current_user.id,
        title=request.title
    )


# Get all user conversations

@router.get(
    "",
    response_model=list[ConversationResponse]
)
def get_conversations(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    return service.get_conversations(
        user_id=current_user.id
    )


# Get conversation with messages

@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse
)
def get_conversation(
    conversation_id: int = Path(gt=0),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    conversation = service.get_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id
    )

    messages = service.get_messages(
        conversation_id=conversation_id,
        user_id=current_user.id
    )

    return ConversationDetailResponse(
        id=conversation.id,
        user_id=conversation.user_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[
            MessageResponse.model_validate(message)
            for message in messages
        ]
    )


# Rename conversation

@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse
)
def rename_conversation(
    request: ConversationUpdate,
    conversation_id: int = Path(gt=0),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    return service.rename_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id,
        title=request.title
    )


# Delete conversation

@router.delete(
    "/{conversation_id}",
    response_model=ConversationDeleteResponse
)
def delete_conversation(
    conversation_id: int = Path(gt=0),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = ConversationService(db)

    return service.delete_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id
    )