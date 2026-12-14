from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.auth import UserRegister, UserLogin, Token
from app.schemas.user import UserResponse, UserProfileUpdate
from app.services.auth_service import AuthService


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register(
    data: UserRegister,
    db: Session = Depends(get_db)
):
    service = AuthService(db)
    return service.register(data)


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


@router.patch("/profile", response_model=UserResponse)
def update_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if payload.name is not None:
        cleaned_name = payload.name.strip()
        if not cleaned_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Name cannot be empty."
            )
        current_user.name = cleaned_name

    if payload.email is not None:
        normalized_email = payload.email.strip().lower()
        if normalized_email != current_user.email.lower():
            existing = (
                db.query(User)
                .filter(User.email == normalized_email, User.id != current_user.id)
                .first()
            )
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email is already registered to another account."
                )
            current_user.email = normalized_email

    if payload.phone is not None:
        cleaned_phone = payload.phone.strip()
        current_user.phone = cleaned_phone if cleaned_phone else None

    if payload.avatar_url is not None:
        cleaned_avatar = payload.avatar_url.strip()
        current_user.avatar_url = cleaned_avatar if cleaned_avatar else None

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user
