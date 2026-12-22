import cloudinary
import cloudinary.uploader
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies import _USER_CACHE, _USER_CACHE_LOCK, get_current_user
from app.core.config import settings
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.auth import (
    UserRegister,
    UserLogin,
    Token,
    RegisterResponse,
    OTPVerifyRequest,
    OTPResendRequest,
    OTPResendResponse,
)
from app.schemas.user import UserResponse, UserProfileUpdate
from app.services.auth_service import AuthService


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED
)
def register(
    data: UserRegister,
    db: Session = Depends(get_db)
):
    service = AuthService(db)
    return service.register(data)


@router.post(
    "/verify-otp",
    response_model=Token
)
def verify_otp(
    data: OTPVerifyRequest,
    db: Session = Depends(get_db)
):
    service = AuthService(db)
    return service.verify_otp(data)


@router.post(
    "/resend-otp",
    response_model=OTPResendResponse
)
def resend_otp(
    data: OTPResendRequest,
    db: Session = Depends(get_db)
):
    service = AuthService(db)
    return service.resend_otp(data)


@router.post(
    "/login",
    response_model=Token
)
def login(
    data: UserLogin,
    db: Session = Depends(get_db)
):
    service = AuthService(db)
    return service.login(data)


@router.get("/me", response_model=UserResponse)
def get_me(current_user=Depends(get_current_user)):
    return current_user


def _upload_avatar_to_cloudinary(source, user_id: int) -> str:
    if not (
        settings.CLOUDINARY_CLOUD_NAME
        and settings.CLOUDINARY_API_KEY
        and settings.CLOUDINARY_API_SECRET
    ):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Cloudinary is not configured.",
        )
    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME,
        api_key=settings.CLOUDINARY_API_KEY,
        api_secret=settings.CLOUDINARY_API_SECRET,
        secure=True,
    )
    try:
        result = cloudinary.uploader.upload(
            source,
            folder="nexora_avatars",
            public_id=f"user_{user_id}",
            overwrite=True,
            resource_type="image",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Cloudinary upload failed: {exc}",
        ) from exc

    secure_url = (result or {}).get("secure_url")
    if not secure_url:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Cloudinary did not return a secure_url.",
        )
    return secure_url


@router.post("/profile/avatar", response_model=UserResponse)
async def upload_profile_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file or not (file.content_type or "").startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a valid image file.",
        )
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded image is empty.")
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Image size exceeds 5 MB.")

    secure_url = _upload_avatar_to_cloudinary(raw_bytes, current_user.id)
    db_user = db.get(User, current_user.id)
    if db_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    db_user.avatar_url = secure_url
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    with _USER_CACHE_LOCK:
        _USER_CACHE.pop(db_user.id, None)
    return db_user


@router.patch("/profile", response_model=UserResponse)
def update_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_user = db.get(User, current_user.id)
    if db_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if payload.name is not None:
        cleaned_name = payload.name.strip()
        if not cleaned_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Name cannot be empty."
            )
        db_user.name = cleaned_name

    if payload.email is not None:
        normalized_email = payload.email.strip().lower()
        if normalized_email != db_user.email.lower():
            existing = (
                db.query(User)
                .filter(User.email == normalized_email, User.id != db_user.id)
                .first()
            )
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email is already registered to another account."
                )
            db_user.email = normalized_email

    if payload.phone is not None:
        cleaned_phone = payload.phone.strip()
        db_user.phone = cleaned_phone if cleaned_phone else None

    if payload.avatar_url is not None:
        cleaned_avatar = payload.avatar_url.strip()
        if cleaned_avatar.startswith("data:image/"):
            cleaned_avatar = _upload_avatar_to_cloudinary(cleaned_avatar, db_user.id)
        db_user.avatar_url = cleaned_avatar if cleaned_avatar else None

    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    with _USER_CACHE_LOCK:
        _USER_CACHE.pop(db_user.id, None)
    return db_user
