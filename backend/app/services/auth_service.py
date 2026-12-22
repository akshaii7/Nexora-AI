from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import _USER_CACHE, _USER_CACHE_LOCK
from app.core.config import settings
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token
)

from app.db.repositories.user_repository import UserRepository
from app.schemas.auth import (
    UserRegister,
    UserLogin,
    Token,
    RegisterResponse,
    OTPVerifyRequest,
    OTPResendRequest,
    OTPResendResponse,
)
from app.schemas.user import UserResponse
from app.db.models.user import User
from app.services.otp_service import OTPService


class AuthService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = UserRepository(db)
        self.otp_service = OTPService(db)

    def register(self, data: UserRegister) -> RegisterResponse:

        email = str(data.email).strip().lower()
        name = data.name.strip()

        if len(name) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid name"
            )

        existing_user = self.repository.get_by_email(email)

        if existing_user:
            if existing_user.is_verified:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email already registered"
                )
            # Pending unverified account: enforce cooldown & 24h limits before replacing
            # pending name/password so the real owner is never locked out, and any prior
            # OTP (bound to the old password_hash and marked used) can never verify the new signup.
            self.otp_service.assert_can_send_otp(existing_user, respect_cooldown=True)
            hashed_password = hash_password(data.password)
            user = self.repository.update_unverified_pending(
                user_id=existing_user.id,
                name=name,
                password_hash=hashed_password,
            )
            if user is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email already registered"
                )
        else:
            hashed_password = hash_password(data.password)

            try:
                user = self.repository.create(
                    name=name,
                    email=email,
                    password_hash=hashed_password,
                    is_verified=False,
                )

            except IntegrityError:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Unable to register account"
                )

        otp_result = self.otp_service.create_and_send_otp(
            user,
            respect_cooldown=False,
        )

        return RegisterResponse(
            requires_verification=True,
            email=user.email,
            verification_token=otp_result["verification_token"],
            cooldown_seconds=otp_result["cooldown_remaining"],
            message="Account created. Please enter the 6-digit verification code sent to your email.",
        )

    def login(self, data: UserLogin) -> Token:

        email = str(data.email).strip().lower()

        user = self.repository.get_by_email(email)

        if not user or not verify_password(
            data.password,
            user.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is disabled"
            )

        if not user.is_verified:
            otp_result = self.otp_service.create_and_send_otp(
                user,
                respect_cooldown=True,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "EMAIL_NOT_VERIFIED",
                    "email": user.email,
                    "verification_token": otp_result["verification_token"],
                    "cooldown_remaining": otp_result["cooldown_remaining"],
                    "otp_sent": otp_result["sent"],
                    "message": (
                        "Email not verified. A verification code has been sent to your email."
                        if otp_result["sent"]
                        else f"Email not verified. Please enter your code or wait {otp_result['cooldown_remaining']}s to resend."
                    ),
                },
            )

        access_token = create_access_token(user.id)

        return Token(
            access_token=access_token,
            token_type="bearer",
            user=UserResponse.model_validate(user)
        )

    def verify_otp(self, data: OTPVerifyRequest) -> Token:
        email = str(data.email).strip().lower()
        user = self.repository.get_by_email(email)

        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired verification code.",
            )

        if user.is_verified:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email is already verified. Please sign in.",
            )

        self.otp_service.verify_otp(user, data.otp, data.verification_token)
        verified_user = self.repository.mark_verified(user.id) or user

        with _USER_CACHE_LOCK:
            _USER_CACHE.pop(verified_user.id, None)

        access_token = create_access_token(verified_user.id)

        return Token(
            access_token=access_token,
            token_type="bearer",
            user=UserResponse.model_validate(verified_user),
        )

    def resend_otp(self, data: OTPResendRequest) -> OTPResendResponse:
        email = str(data.email).strip().lower()
        generic_msg = "If an unverified account exists for this email, a new verification code has been sent."
        user = self.repository.get_by_email(email)

        # Do not reveal whether the email is registered, already verified, or token superseded
        if (
            not user
            or not user.is_active
            or user.is_verified
            or not self.otp_service.matches_latest_verification_token(user, data.verification_token)
        ):
            self.otp_service.check_generic_email_limits(email)
            return OTPResendResponse(
                message=generic_msg,
                cooldown_seconds=settings.OTP_RESEND_COOLDOWN_SECONDS,
            )

        otp_result = self.otp_service.create_and_send_otp(
            user,
            respect_cooldown=True,
            existing_verification_token=data.verification_token,
        )
        if not otp_result["sent"]:
            rem = otp_result["cooldown_remaining"]
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "message": f"Please wait {rem} seconds before requesting another code.",
                    "cooldown_remaining": rem,
                },
            )

        return OTPResendResponse(
            message=generic_msg,
            cooldown_seconds=otp_result["cooldown_remaining"],
        )