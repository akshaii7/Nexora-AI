from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.db.models.conversation import Conversation
from app.db.models.message import Message


class ChatRepository:

    def __init__(self, db: Session):

        self.db = db

    # Create new conversation

    def create_conversation(
        self,
        user_id: int,
        title: str = "New Chat"
    ) -> Conversation:

        conversation = Conversation(
            user_id=user_id,
            title=title
        )

        self.db.add(conversation)
        self.db.flush()

        return conversation

    # Get user's conversations

    def get_conversations(
        self,
        user_id: int
    ) -> list[Conversation]:

        statement = (
            select(Conversation)
            .where(
                Conversation.user_id == user_id
            )
            .order_by(
                Conversation.updated_at.desc(),
                Conversation.id.desc()
            )
        )

        return list(
            self.db.scalars(statement).all()
        )

    # Get single conversation with ownership check

    def get_conversation(
        self,
        conversation_id: int,
        user_id: int
    ) -> Conversation | None:

        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id
        )

        return self.db.scalar(statement)

    # Save message

    def create_message(
        self,
        conversation_id: int,
        user_id: int,
        role: str,
        content: str
    ) -> Message | None:

        conversation = self.get_conversation(
            conversation_id,
            user_id
        )

        if conversation is None:
            return None

        if role not in ("user", "assistant"):
            raise ValueError("Invalid message role")

        message = Message(
            conversation_id=conversation_id,
            role=role,
            content=content
        )

        conversation.updated_at = func.now()

        self.db.add(message)
        self.db.flush()

        return message

    # Get conversation messages

    def get_messages(
        self,
        conversation_id: int,
        user_id: int
    ) -> list[Message]:

        statement = (
            select(Message)
            .join(
                Conversation,
                Conversation.id == Message.conversation_id
            )
            .where(
                Message.conversation_id == conversation_id,
                Conversation.user_id == user_id
            )
            .order_by(Message.id.asc())
        )

        return list(
            self.db.scalars(statement).all()
        )

    # Rename conversation

    def rename_conversation(
        self,
        conversation_id: int,
        user_id: int,
        title: str
    ) -> Conversation | None:

        conversation = self.get_conversation(
            conversation_id,
            user_id
        )

        if conversation is None:
            return None

        conversation.title = title
        conversation.updated_at = func.now()

        self.db.flush()

        return conversation

    # Delete conversation

    def delete_conversation(
        self,
        conversation_id: int,
        user_id: int
    ) -> bool:

        conversation = self.get_conversation(
            conversation_id,
            user_id
        )

        if conversation is None:
            return False

        self.db.delete(conversation)
        self.db.flush()

        return True