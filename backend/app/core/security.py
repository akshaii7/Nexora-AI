from datetime import datetime, timedelta, timezone
from uuid import uuid4
import hashlib
import hmac

import jwt
from pwdlib import PasswordHash

from app.core.config import settings


password_hasher = PasswordHash.recommended()


# ==========================================
# PASSWORD SECURITY
# ==========================================

def hash_password(password: str) -> str:

    return password_hasher.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:

    return password_hasher.verify(
        plain_password,
        hashed_password
    )


# ==========================================
# LOGIN ACCESS TOKEN
# ==========================================

def create_access_token(user_id: int) -> str:

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "exp": expire
    }

    return jwt.encode(
        payload,
        settings.APP_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )


def decode_access_token(token: str) -> dict:

    return jwt.decode(
        token,
        settings.APP_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "exp"]}
    )


# ==========================================
# STREAMING SIGNING KEY
# ==========================================

def get_streaming_secret() -> str:

    return hmac.new(
        settings.APP_SECRET_KEY.encode("utf-8"),
        b"nexora-streaming-ticket-v1",
        hashlib.sha256
    ).hexdigest()


# ==========================================
# CREATE STREAMING TICKET
# ==========================================

def create_streaming_ticket(
    user_id: int,
    message: str,
    conversation_id: int | None = None
) -> str:

    now = datetime.now(timezone.utc)

    payload = {
        "uid": user_id,
        "type": "streaming",
        "aud": "nexora-chat-stream",
        "iat": now,
        "exp": now + timedelta(seconds=60),
        "jti": uuid4().hex,
        "conversation_id": conversation_id,
        "message_hash": hashlib.sha256(
            message.encode("utf-8")
        ).hexdigest()
    }

    return jwt.encode(
        payload,
        get_streaming_secret(),
        algorithm=settings.JWT_ALGORITHM
    )


# ==========================================
# VERIFY STREAMING TICKET
# ==========================================

def decode_streaming_ticket(token: str) -> dict:

    payload = jwt.decode(
        token,
        get_streaming_secret(),
        algorithms=[settings.JWT_ALGORITHM],
        audience="nexora-chat-stream",
        options={
            "require": [
                "uid",
                "type",
                "aud",
                "iat",
                "exp",
                "jti",
                "message_hash"
            ]
        }
    )

    # Validate ticket type

    if payload.get("type") != "streaming":

        raise jwt.InvalidTokenError(
            "Invalid streaming ticket."
        )

    # Validate user ID

    if (
        type(payload.get("uid")) is not int
        or payload["uid"] <= 0
    ):

        raise jwt.InvalidTokenError(
            "Invalid user ID."
        )

    # Validate conversation ID
    # None is allowed for a new conversation

    if "conversation_id" not in payload:

        raise jwt.InvalidTokenError(
            "Missing conversation ID."
        )

    conversation_id = payload["conversation_id"]

    if conversation_id is not None:

        if (
            type(conversation_id) is not int
            or conversation_id <= 0
        ):

            raise jwt.InvalidTokenError(
                "Invalid conversation ID."
            )

    # Validate message hash

    message_hash = payload.get("message_hash")

    if (
        not isinstance(message_hash, str)
        or len(message_hash) != 64
        or any(
            char not in "0123456789abcdef"
            for char in message_hash
        )
    ):

        raise jwt.InvalidTokenError(
            "Invalid message hash."
        )

    return payload


# ==========================================
# VERIFY STREAMING MESSAGE
# ==========================================

def verify_streaming_message(
    message: str,
    message_hash: str
) -> bool:

    calculated_hash = hashlib.sha256(
        message.encode("utf-8")
    ).hexdigest()

    return hmac.compare_digest(
        calculated_hash,
        message_hash
    )
# ==========================================
# REGENERATE STREAMING TICKET
# ==========================================

def create_regenerate_ticket(
    user_id: int,
    conversation_id: int,
    message_id: int
) -> str:

    import time
    import uuid
    import jwt

    now = int(time.time())

    payload = {
        "uid": user_id,
        "type": "regenerate",
        "aud": "nexora-regenerate-stream",
        "conversation_id": conversation_id,
        "message_id": message_id,
        "iat": now,
        "exp": now + 60,
        "jti": uuid.uuid4().hex
    }

    return jwt.encode(
        payload,
        get_streaming_secret(),
        algorithm="HS256"
    )


def decode_regenerate_ticket(ticket: str):

    import jwt

    payload = jwt.decode(
        ticket,
        get_streaming_secret(),
        algorithms=["HS256"],
        audience="nexora-regenerate-stream",
        options={
            "require": [
                "uid",
                "type",
                "aud",
                "conversation_id",
                "message_id",
                "iat",
                "exp",
                "jti"
            ]
        }
    )

    if payload["type"] != "regenerate":

        raise jwt.InvalidTokenError(
            "Invalid ticket type."
        )

    for field in (
        "uid",
        "conversation_id",
        "message_id"
    ):

        if (
            type(payload[field]) is not int
            or payload[field] <= 0
        ):

            raise jwt.InvalidTokenError(
                "Invalid ticket identifier."
            )

    if (
        not isinstance(payload["jti"], str)
        or not payload["jti"]
    ):

        raise jwt.InvalidTokenError(
            "Invalid ticket ID."
        )

    return payload