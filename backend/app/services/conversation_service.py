
from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.schemas.chat import ChatMessage

from app.db.repositories.chat_repository import ChatRepository


class ConversationService:

    def __init__(self, db: Session):

        self.db = db
        self.repository = ChatRepository(db)

    # Create new conversation

    def create_conversation(
        self,
        user_id: int,
        title: str = "New Chat"
    ):

        title = title.strip()[:255] or "New Chat"

        try:

            conversation = self.repository.create_conversation(
                user_id=user_id,
                title=title
            )

            self.db.commit()
            self.db.refresh(conversation)

            return conversation

        except Exception:

            self.db.rollback()
            raise

    # Get all conversations

    def get_conversations(self, user_id: int):

        return self.repository.get_conversations(
            user_id=user_id
        )

    # Get single conversation

    def get_conversation(
        self,
        conversation_id: int,
        user_id: int
    ):

        conversation = self.repository.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id
        )

        if conversation is None:

            raise HTTPException(
                status_code=404,
                detail="Conversation not found"
            )

        return conversation

    # Get all conversation messages

    def get_messages(
        self,
        conversation_id: int,
        user_id: int
    ):

        self.get_conversation(
            conversation_id,
            user_id
        )

        return self.repository.get_messages(
            conversation_id=conversation_id,
            user_id=user_id
        )

    # Get recent messages for AI context

    def get_recent_messages(
        self,
        conversation_id: int,
        user_id: int,
        limit: int = 20
    ):

        self.get_conversation(
            conversation_id,
            user_id
        )

        return self.repository.get_recent_messages(
            conversation_id=conversation_id,
            user_id=user_id,
            limit=limit
        )

    # Optimized chat saving

    def save_chat(
        self,
        conversation_id: int,
        user_id: int,
        message: str,
        response: str
    ):

        try:

            saved = self.repository.create_chat_pair(
                conversation_id=conversation_id,
                user_id=user_id,
                message=message,
                response=response
            )

            if not saved:

                raise HTTPException(
                    status_code=404,
                    detail="Conversation not found"
                )

            self.db.commit()

        except Exception:

            self.db.rollback()
            raise

    # Rename conversation

    def rename_conversation(
        self,
        conversation_id: int,
        user_id: int,
        title: str
    ):

        title = title.strip()

        if not title or len(title) > 255:

            raise HTTPException(
                status_code=400,
                detail="Invalid conversation title"
            )

        try:

            conversation = self.repository.rename_conversation(
                conversation_id=conversation_id,
                user_id=user_id,
                title=title
            )

            if conversation is None:

                raise HTTPException(
                    status_code=404,
                    detail="Conversation not found"
                )

            self.db.commit()
            self.db.refresh(conversation)

            return conversation

        except Exception:

            self.db.rollback()
            raise

    # Delete conversation

    def delete_conversation(
        self,
        conversation_id: int,
        user_id: int
    ):

        try:

            deleted = self.repository.delete_conversation(
                conversation_id=conversation_id,
                user_id=user_id
            )

            if not deleted:

                raise HTTPException(
                    status_code=404,
                    detail="Conversation not found"
                )

            self.db.commit()

            return {
                "message": "Conversation deleted successfully",
                "conversation_id": conversation_id
            }

        except Exception:

            self.db.rollback()
            raise

    # ==========================================
    # PREPARE REGENERATE CONTEXT
    # ==========================================

    def prepare_regeneration(
        self,
        conversation_id: int,
        user_id: int,
        message_id: int
    ):

        target = self.repository.get_regenerate_target(
            conversation_id=conversation_id,
            user_id=user_id,
            message_id=message_id
        )

        if target is None:

            raise HTTPException(
                status_code=404,
                detail="Regenerate target not found."
            )

        messages = self.repository.get_regenerate_context(
            conversation_id=conversation_id,
            user_id=user_id,
            message_id=message_id,
            limit=21
        )

        if not messages or messages[-1].role != "user":

            raise HTTPException(
                status_code=409,
                detail="Original question not found."
            )

        original_message = messages[-1].content

        history = [

            ChatMessage(
                role=item.role,
                content=item.content[:30000]
            )

            for item in messages[:-1]

            if item.content.strip()

        ]

        return {
            "message": original_message,
            "history": history,
            "original_response": target.content
        }

    # ==========================================
    # SAVE REGENERATED RESPONSE
    # ==========================================

    def save_regenerated_response(
        self,
        conversation_id: int,
        user_id: int,
        message_id: int,
        original_response: str,
        response: str
    ):

        if not response.strip():

            raise HTTPException(
                status_code=400,
                detail="Generated response is empty."
            )

        try:

            from sqlalchemy import select
            from app.db.models.conversation import Conversation

            conversation = self.db.scalar(
                select(Conversation)
                .where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id
                )
                .with_for_update()
            )

            if conversation is None:

                raise HTTPException(
                    status_code=404,
                    detail="Conversation not found."
                )

            target = self.repository.get_regenerate_target(
                conversation_id=conversation_id,
                user_id=user_id,
                message_id=message_id
            )

            if target is None:

                raise HTTPException(
                    status_code=409,
                    detail="Conversation has changed."
                )

            if target.content != original_response:

                raise HTTPException(
                    status_code=409,
                    detail="Response has already changed."
                )

            target.content = response

            conversation.updated_at = func.now()

            self.db.commit()

            return {
                "conversation_id": conversation_id,
                "message_id": message_id,
                "response": response
            }

        except Exception:

            self.db.rollback()
            raise