import json
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.fernet import Fernet
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.oauth_token import OAuthToken

GOOGLE_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/drive.readonly",
]

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


def _fernet() -> Fernet:
    if not settings.OAUTH_ENCRYPTION_KEY:
        raise RuntimeError("OAUTH_ENCRYPTION_KEY is not configured in .env")
    return Fernet(settings.OAUTH_ENCRYPTION_KEY.encode())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode()


def create_oauth_state(user_id: int) -> str:
    payload = {
        "sub": str(user_id),
        "purpose": "google_oauth",
        "exp": int(datetime.now(timezone.utc).timestamp()) + 600,
    }
    return jwt.encode(payload, settings.APP_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_oauth_state(state: str) -> int:
    payload = jwt.decode(state, settings.APP_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if payload.get("purpose") != "google_oauth":
        raise ValueError("Invalid OAuth state purpose")
    return int(payload["sub"])


def build_google_consent_url(user_id: int) -> str:
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise RuntimeError("GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET missing in .env")
    state = create_oauth_state(user_id)
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def exchange_code_and_store(db: Session, user_id: int, code: str) -> OAuthToken:
    with httpx.Client(timeout=20.0) as client:
        token_resp = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        token_resp.raise_for_status()
        token_data = token_resp.json()

        access_token = token_data["access_token"]
        refresh_token = token_data.get("refresh_token")
        expires_in = int(token_data.get("expires_in", 3600))
        expires_at = datetime.fromtimestamp(
            datetime.now(timezone.utc).timestamp() + expires_in, tz=timezone.utc
        )

        userinfo_resp = client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        google_email = None
        if userinfo_resp.status_code == 200:
            google_email = userinfo_resp.json().get("email")

    record = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == user_id, OAuthToken.provider == "google")
        .first()
    )

    if record:
        record.access_token_enc = encrypt_secret(access_token)
        if refresh_token:
            record.refresh_token_enc = encrypt_secret(refresh_token)
        if google_email:
            record.google_email = google_email
        record.scopes = json.dumps(GOOGLE_SCOPES)
        record.expires_at = expires_at
    else:
        record = OAuthToken(
            user_id=user_id,
            provider="google",
            google_email=google_email,
            access_token_enc=encrypt_secret(access_token),
            refresh_token_enc=encrypt_secret(refresh_token) if refresh_token else None,
            scopes=json.dumps(GOOGLE_SCOPES),
            expires_at=expires_at,
        )
        db.add(record)

    db.commit()
    db.refresh(record)
    return record


def get_google_connection_status(db: Session, user_id: int) -> dict:
    record = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == user_id, OAuthToken.provider == "google")
        .first()
    )
    if not record or not record.refresh_token_enc:
        return {"connected": False, "email": None, "scopes": []}
    scopes = json.loads(record.scopes) if record.scopes else []
    return {
        "connected": True,
        "email": record.google_email,
        "scopes": scopes,
    }


def disconnect_google_account(db: Session, user_id: int) -> bool:
    record = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == user_id, OAuthToken.provider == "google")
        .first()
    )
    if not record:
        return False
    db.delete(record)
    db.commit()
    return True


def get_user_google_credentials(db: Session, user_id: int) -> Optional[Credentials]:
    record = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == user_id, OAuthToken.provider == "google")
        .first()
    )
    if not record or not record.refresh_token_enc:
        return None

    access_token = decrypt_secret(record.access_token_enc)
    refresh_token = decrypt_secret(record.refresh_token_enc)
    scopes = json.loads(record.scopes) if record.scopes else GOOGLE_SCOPES

    creds = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri=GOOGLE_TOKEN_URL,
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        scopes=scopes,
    )

    now_utc = datetime.now(timezone.utc)
    if not record.expires_at or record.expires_at <= now_utc:
        creds.refresh(Request())
        record.access_token_enc = encrypt_secret(creds.token)
        if creds.expiry:
            record.expires_at = (
                creds.expiry.replace(tzinfo=timezone.utc)
                if creds.expiry.tzinfo is None
                else creds.expiry
            )
        db.commit()

    return creds
