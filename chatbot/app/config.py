import os
from pydantic_settings import BaseSettings


def _default_database_url() -> str:
    explicit = os.getenv("DATABASE_URL", "").strip()
    if explicit:
        return explicit
    if os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("VERCEL_ENV"):
        return "sqlite:////tmp/exprex_chatbot.db"
    return "sqlite:///./chatbot.db"


class Settings(BaseSettings):
    APP_NAME: str = "Exprex AI Shopping"
    DEBUG: bool = False
    HOST: str = "0.0.0.0"
    PORT: int = 8001

    DATABASE_URL: str = _default_database_url()

    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    # Lu depuis l'env Vercel ; ne pas hardcoder True/False en prod
    LLM_MOCK: bool = False

    EXPREX_FRONTEND_URL: str = "https://exprex.vercel.app"
    EXPREX_API_URL: str = ""

    # JWT partagé avec le backend principal (même SECRET_KEY)
    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"

    SESSION_TTL_HOURS: int = 72
    MAX_HISTORY_MESSAGES: int = 20
    CATALOG_CACHE_TTL: int = 60
    CATALOG_PROMPT_LIMIT: int = 40
    # Nombre max de mini-cartes produit dans rich_json
    MAX_PRODUCT_CARDS: int = 5
    LLM_MAX_TOKENS: int = 500
    LLM_TEMPERATURE: float = 0.4

    # Polling recommandé côté client : 2–3 s
    MESSAGING_POLL_INTERVAL_MS: int = 2500

    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 5
    DB_POOL_TIMEOUT: int = 30
    DB_USE_NULL_POOL: bool = False

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
