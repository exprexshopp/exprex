from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    APP_NAME: str = "eXpress Shop API"
    DEBUG: bool = True
    DATABASE_URL: str
    SECRET_KEY: str = "express-shop-dev-secret"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    UPLOAD_DIR: Path = Path("./static/storage")
    CLOUDINARY_URL: str = ""

    # --- Mail SMTP (Brevo) ---
    BREVO_API_KEY: str = ""
    MAIL_FROM: str = "Exprex <exprexshopp1@gmail.com>"
    MAIL_DEBUG: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = True
    SMTP_SSL: bool = False

    # --- OTP ---
    OTP_TTL_SECONDS: int = 600
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_MAX_ATTEMPTS: int = 5
    OTP_PEPPER: str = ""
    MAIL_DISPOSABLE_DOMAINS: str = ""
    REQUIRE_EMAIL_VERIFIED: bool = True

    class Config:
        extra = "ignore"


settings = Settings()
