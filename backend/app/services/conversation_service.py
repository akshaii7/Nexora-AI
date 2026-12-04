from fastapi import HTTPException
from sqlalchemy.orm import Session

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

    # Get conversation messages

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

    # Save user question and AI response

    def save_chat(
        self,
        conversation_id: int,
        user_id: int,
        message: str,
        response: str
    ):

        try:

            self.get_conversation(
                conversation_id,
                user_id
            )

            user_message = self.repository.create_message(
                conversation_id=conversation_id,
                user_id=user_id,
                role="user",
                content=message
            )

            ai_message = self.repository.create_message(
                conversation_id=conversation_id,
                user_id=user_id,
                role="assistant",
                content=response
            )

            if user_message is None or ai_message is None:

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