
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

    # Get conversation with ownership check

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

    # Save single message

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

    # Optimized chat saving

    def create_chat_pair(
        self,
        conversation_id: int,
        user_id: int,
        message: str,
        response: str
    ) -> bool:

        conversation = self.get_conversation(
            conversation_id,
            user_id
        )

        if conversation is None:
            return False

        user_message = Message(
            conversation_id=conversation_id,
            role="user",
            content=message
        )

        ai_message = Message(
            conversation_id=conversation_id,
            role="assistant",
            content=response
        )

        self.db.add_all([
            user_message,
            ai_message
        ])

        conversation.updated_at = func.now()

        return True

    # Get all conversation messages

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

    # Get recent messages for AI context

    def get_recent_messages(
        self,
        conversation_id: int,
        user_id: int,
        limit: int = 20
    ) -> list[Message]:

        limit = max(1, min(limit, 100))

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
            .order_by(Message.id.desc())
            .limit(limit)
        )

        messages = list(
            self.db.scalars(statement).all()
        )

        return list(reversed(messages))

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
        # ==========================================
    # GET LATEST AI MESSAGE FOR REGENERATION
    # ==========================================

    def get_regenerate_target(
        self,
        conversation_id: int,
        user_id: int,
        message_id: int
    ) -> Message | None:

        conversation = self.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id
        )

        if conversation is None:
            return None

        statement = (
            select(Message)
            .where(
                Message.conversation_id == conversation_id
            )
            .order_by(Message.id.desc())
            .limit(1)
        )

        message = self.db.scalar(statement)

        if message is None:
            return None

        if message.id != message_id:
            return None

        if message.role != "assistant":
            return None

        return message

    # ==========================================
    # GET CONTEXT BEFORE TARGET MESSAGE
    # ==========================================

    def get_regenerate_context(
        self,
        conversation_id: int,
        user_id: int,
        message_id: int,
        limit: int = 21
    ) -> list[Message]:

        limit = max(1, min(limit, 21))

        statement = (
            select(Message)
            .join(
                Conversation,
                Conversation.id == Message.conversation_id
            )
            .where(
                Conversation.user_id == user_id,
                Message.conversation_id == conversation_id,
                Message.id < message_id
            )
            .order_by(Message.id.desc())
            .limit(limit)
        )

        messages = list(
            self.db.scalars(statement).all()
        )

        return list(reversed(messages))
