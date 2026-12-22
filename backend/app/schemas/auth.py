from pydantic import BaseModel, EmailStr, Field

from app.schemas.user import UserResponse


class UserRegister(BaseModel):

    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Token(BaseModel):

    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class RegisterResponse(BaseModel):

    requires_verification: bool = True
    email: EmailStr
    verification_token: str
    cooldown_seconds: int = 60
    message: str


class OTPVerifyRequest(BaseModel):

    email: EmailStr
    otp: str = Field(min_length=6, max_length=6)
    verification_token: str = Field(min_length=16, max_length=256)


class OTPResendRequest(BaseModel):

    email: EmailStr
    verification_token: str = Field(min_length=16, max_length=256)


class OTPResendResponse(BaseModel):

    message: str
    cooldown_seconds: int = 60