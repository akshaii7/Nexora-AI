
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    # Application
    APP_NAME: str = "Nexora AI"
    APP_ENV: str = "development"

    # Database
    DATABASE_URL: str

    # JWT Authentication
    APP_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 43200

    # Gemini AI Configuration
    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # Web Search Configuration
    TAVILY_API_KEY: str

    # Movie API Configuration
    TMDB_API_TOKEN: str

    # Flight API Configuration (Duffel Test Mode)
    DUFFEL_ACCESS_TOKEN: str


    # Google Workspace OAuth 2.0 (Phase 7)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/integrations/google/callback"
    FRONTEND_URL: str = "http://localhost:8501"
    CORS_ORIGINS: str = ""
    OAUTH_ENCRYPTION_KEY: str = ""

    # Cloudinary Configuration
    CLOUDINARY_CLOUD_NAME: str = ""
    CLOUDINARY_API_KEY: str = ""
    CLOUDINARY_API_SECRET: str = ""

    # Email & OTP Verification Configuration
    # Supported providers: "brevo" (HTTPS, Render Free), "resend" (HTTPS), "smtp" (Gmail/SMTP), "console" (local dev only)
    EMAIL_PROVIDER: str = "console"
    EMAIL_FROM: str = ""
    EMAIL_FROM_NAME: str = "Nexora AI"
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    BREVO_API_KEY: str = ""
    RESEND_API_KEY: str = ""
    OTP_EXPIRE_MINUTES: int = 5
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_MAX_ATTEMPTS: int = 5
    OTP_MAX_SENDS_PER_24H: int = 5
    OTP_MAX_FAILED_ATTEMPTS_PER_24H: int = 10

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
