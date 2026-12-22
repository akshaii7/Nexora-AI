from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from threading import Lock
import time

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.email_otp import EmailOTP
from app.db.models.user import User
from app.services.email_service import send_otp_email


# Per-email in-memory 24h send history for unknown/already-verified emails
# so resend-otp responds identically for registered and unregistered emails
# (including 60s cooldown and 5/24h cap) without relying on IP alone.
_GENERIC_HISTORY_LOCK = Lock()
_GENERIC_RESEND_HISTORY: dict[str, list[float]] = {}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _hash_otp(user_id: int, otp_code: str, password_hash: str) -> str:
    # Bind OTP cryptographically to the user's current password_hash so a code
    # issued for one signup can never verify a different signup's password.
    msg = f"{user_id}:{password_hash}:{otp_code.strip()}".encode("utf-8")
    key = settings.APP_SECRET_KEY.encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def _generate_otp_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _generate_verification_token() -> str:
    return secrets.token_urlsafe(32)


def _hash_verification_token(user_id: int, token: str) -> str:
    msg = f"vt:{user_id}:{(token or '').strip()}".encode("utf-8")
    key = settings.APP_SECRET_KEY.encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


class OTPService:

    def __init__(self, db: Session):
        self.db = db

    def _sends_last_24h(self, user_id: int, now: datetime) -> int:
        cutoff = now - timedelta(hours=24)
        stmt = select(func.count(EmailOTP.id)).where(
            EmailOTP.user_id == user_id,
            EmailOTP.created_at >= cutoff,
        )
        return int(self.db.scalar(stmt) or 0)

    def _failed_attempts_last_24h(self, user_id: int, now: datetime) -> int:
        cutoff = now - timedelta(hours=24)
        stmt = select(func.coalesce(func.sum(EmailOTP.attempts), 0)).where(
            EmailOTP.user_id == user_id,
            EmailOTP.created_at >= cutoff,
        )
        return int(self.db.scalar(stmt) or 0)

    def _latest_otp(self, user_id: int) -> EmailOTP | None:
        stmt = (
            select(EmailOTP)
            .where(EmailOTP.user_id == user_id)
            .order_by(EmailOTP.created_at.desc(), EmailOTP.id.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def get_cooldown_remaining(self, user_id: int) -> int:
        latest = self._latest_otp(user_id)
        if not latest or not latest.created_at:
            return 0
        elapsed = (_utcnow() - _as_utc(latest.created_at)).total_seconds()
        remaining = int(settings.OTP_RESEND_COOLDOWN_SECONDS - elapsed)
        return max(0, remaining)

    def check_generic_email_limits(self, email: str) -> None:
        """Enforce the exact same 60s cooldown and 5/24h cap for unknown/already-verified emails."""
        key = email.strip().lower()
        now_wall = time.time()
        cutoff_24h = now_wall - 86400.0
        with _GENERIC_HISTORY_LOCK:
            history = [ts for ts in _GENERIC_RESEND_HISTORY.get(key, []) if ts >= cutoff_24h]
            if history:
                rem = int(settings.OTP_RESEND_COOLDOWN_SECONDS - (now_wall - history[-1]))
                if rem > 0:
                    _GENERIC_RESEND_HISTORY[key] = history
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail={
                            "message": f"Please wait {rem} seconds before requesting another code.",
                            "cooldown_remaining": rem,
                        },
                    )
            if len(history) >= settings.OTP_MAX_SENDS_PER_24H:
                _GENERIC_RESEND_HISTORY[key] = history
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Maximum verification codes sent for today. Please try again after 24 hours.",
                )
            history.append(now_wall)
            _GENERIC_RESEND_HISTORY[key] = history
            if len(_GENERIC_RESEND_HISTORY) > 5000:
                for k in list(_GENERIC_RESEND_HISTORY.keys()):
                    pruned = [ts for ts in _GENERIC_RESEND_HISTORY[k] if ts >= cutoff_24h]
                    if pruned:
                        _GENERIC_RESEND_HISTORY[k] = pruned
                    else:
                        _GENERIC_RESEND_HISTORY.pop(k, None)

    def assert_can_send_otp(self, user: User, *, respect_cooldown: bool = True) -> None:
        now = _utcnow()
        if respect_cooldown:
            remaining = self.get_cooldown_remaining(user.id)
            if remaining > 0:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={
                        "message": f"Please wait {remaining} seconds before requesting another code.",
                        "cooldown_remaining": remaining,
                    },
                )
        if self._sends_last_24h(user.id, now) >= settings.OTP_MAX_SENDS_PER_24H:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum verification codes sent for today. Please try again after 24 hours.",
            )
        if self._failed_attempts_last_24h(user.id, now) >= settings.OTP_MAX_FAILED_ATTEMPTS_PER_24H:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed verification attempts. Please try again after 24 hours.",
            )

    def create_and_send_otp(
        self,
        user: User,
        *,
        respect_cooldown: bool = True,
        existing_verification_token: str | None = None,
    ) -> dict:
        now = _utcnow()

        if respect_cooldown:
            remaining = self.get_cooldown_remaining(user.id)
            if remaining > 0:
                if existing_verification_token is not None:
                    return {
                        "sent": False,
                        "cooldown_remaining": remaining,
                        "verification_token": existing_verification_token,
                    }
                # Unverified login during cooldown: issue a fresh verification token and
                # bind it to the latest active OTP (if any) so the legitimate user's new
                # OTP page can verify it, while any older OTP page is invalidated.
                fresh_token = _generate_verification_token()
                fresh_hash = _hash_verification_token(user.id, fresh_token)
                latest = self._latest_otp(user.id)
                if latest is not None and not latest.is_used:
                    latest.verification_token_hash = fresh_hash
                    self.db.commit()
                return {
                    "sent": False,
                    "cooldown_remaining": remaining,
                    "verification_token": fresh_token,
                }

        sends_24h = self._sends_last_24h(user.id, now)
        if sends_24h >= settings.OTP_MAX_SENDS_PER_24H:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum verification codes sent for today. Please try again after 24 hours.",
            )

        failed_24h = self._failed_attempts_last_24h(user.id, now)
        if failed_24h >= settings.OTP_MAX_FAILED_ATTEMPTS_PER_24H:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed verification attempts. Please try again after 24 hours.",
            )

        verification_token = existing_verification_token or _generate_verification_token()
        verification_token_hash = _hash_verification_token(user.id, verification_token)

        otp_code = _generate_otp_code()
        otp_hash = _hash_otp(user.id, otp_code, user.password_hash)
        expires_at = now + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)

        try:
            # Invalidate all previous unused OTPs for this user (keep rows & attempts for 24h limits)
            self.db.execute(
                update(EmailOTP)
                .where(EmailOTP.user_id == user.id, EmailOTP.is_used.is_(False))
                .values(is_used=True)
            )
            record = EmailOTP(
                user_id=user.id,
                otp_hash=otp_hash,
                verification_token_hash=verification_token_hash,
                expires_at=expires_at,
                attempts=0,
                is_used=False,
                created_at=now,
            )
            self.db.add(record)
            self.db.flush()

            send_otp_email(to_email=user.email, otp_code=otp_code, name=user.name)
            self.db.commit()
        except HTTPException:
            self.db.rollback()
            raise
        except Exception as exc:
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to send verification email right now. Please try again shortly.",
            ) from exc

        return {
            "sent": True,
            "cooldown_remaining": settings.OTP_RESEND_COOLDOWN_SECONDS,
            "verification_token": verification_token,
        }

    def matches_latest_verification_token(self, user: User, verification_token: str) -> bool:
        latest = self._latest_otp(user.id)
        if latest is None or not latest.verification_token_hash:
            return False
        provided_hash = _hash_verification_token(user.id, verification_token)
        return hmac.compare_digest(latest.verification_token_hash, provided_hash)

    def verify_otp(self, user: User, otp_code: str, verification_token: str) -> None:
        now = _utcnow()
        code = (otp_code or "").strip()

        if len(code) != 6 or not code.isdigit():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter a valid 6-digit verification code.",
            )

        failed_24h = self._failed_attempts_last_24h(user.id, now)
        if failed_24h >= settings.OTP_MAX_FAILED_ATTEMPTS_PER_24H:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed verification attempts. Please try again after 24 hours.",
            )

        stmt = (
            select(EmailOTP)
            .where(EmailOTP.user_id == user.id, EmailOTP.is_used.is_(False))
            .order_by(EmailOTP.created_at.desc(), EmailOTP.id.desc())
            .limit(1)
        )
        record = self.db.scalar(stmt)

        if record is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification code is invalid or has already been used. Please request a new code.",
            )

        provided_token_hash = _hash_verification_token(user.id, verification_token)
        if not hmac.compare_digest(record.verification_token_hash, provided_token_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification session is no longer valid. Please sign in or sign up again.",
            )

        if _as_utc(record.expires_at) < now:
            record.is_used = True
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification code has expired. Please request a new code.",
            )

        if record.attempts >= settings.OTP_MAX_ATTEMPTS:
            record.is_used = True
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum attempts reached for this code. Please request a new code.",
            )

        expected_hash = _hash_otp(user.id, code, user.password_hash)
        if not hmac.compare_digest(record.otp_hash, expected_hash):
            record.attempts += 1
            attempts_left_otp = max(0, settings.OTP_MAX_ATTEMPTS - record.attempts)
            attempts_left_day = max(0, settings.OTP_MAX_FAILED_ATTEMPTS_PER_24H - (failed_24h + 1))
            if record.attempts >= settings.OTP_MAX_ATTEMPTS:
                record.is_used = True
            self.db.commit()

            if attempts_left_day == 0:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many failed verification attempts. Please try again after 24 hours.",
                )
            if attempts_left_otp == 0:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Maximum attempts reached for this code. Please request a new code.",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Incorrect verification code. {attempts_left_otp} attempt(s) remaining for this code.",
            )

        # Valid OTP: mark used
        record.is_used = True
        self.db.commit()
