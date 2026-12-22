import time
from threading import Lock

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jwt.exceptions import InvalidTokenError

from app.core.security import decode_access_token
from app.db.session import get_db
from app.db.repositories.user_repository import UserRepository


bearer_scheme = HTTPBearer(auto_error=False)
_USER_CACHE: dict[int, tuple[float, object]] = {}
_USER_CACHE_LOCK = Lock()
_USER_CACHE_TTL = 60.0


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
):

    unauthorized = HTTPException(
        status_code=401,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    if credentials is None:
        raise unauthorized

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])

    except (InvalidTokenError, ValueError, TypeError, KeyError):
        raise unauthorized

    now = time.monotonic()
    with _USER_CACHE_LOCK:
        cached = _USER_CACHE.get(user_id)
        if cached and cached[0] > now:
            cached_user = cached[1]
            if not getattr(cached_user, "is_verified", True):
                raise HTTPException(
                    status_code=403,
                    detail="Email verification required"
                )
            return cached_user

    user = UserRepository(db).get_by_id(user_id)

    if user is None or not user.is_active:
        raise unauthorized

    if not getattr(user, "is_verified", True):
        raise HTTPException(
            status_code=403,
            detail="Email verification required"
        )

    db.expunge(user)
    with _USER_CACHE_LOCK:
        _USER_CACHE[user_id] = (now + _USER_CACHE_TTL, user)

    return user

def get_current_admin(
    current_user=Depends(get_current_user)
):

    if current_user.role != "ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    return current_user