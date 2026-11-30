from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import DATABASE_URL, init_db
from app.routers import chat, catalog, messaging

_db_error = None
try:
    init_db()
except Exception as e:
    _db_error = str(e)
    print(f"[chatbot] init_db warning: {e}")

try:
    from app.migrate_product_columns import migrate_product_columns

    migrate_product_columns()
except Exception as e:
    print(f"[chatbot] migrate_product_columns warning: {e}")

app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    version="1.4.0",
    description="Exprex AI Shopping + Messagerie native (contexte produit)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://exprex.vercel.app",
        "https://exprex-chatbot.vercel.app",
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://localhost:8001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router, prefix="/api")
app.include_router(catalog.router, prefix="/api")
app.include_router(messaging.router, prefix="/api")
app.include_router(chat.router)
app.include_router(catalog.router)
app.include_router(messaging.router)


def _db_label(url: str) -> str:
    if url.startswith("sqlite"):
        return url
    try:
        return url.split("@", 1)[-1].split("?", 1)[0]
    except Exception:
        return "configured"


def _health_payload():
    return {
        "status": "ok" if not _db_error else "degraded",
        "app": settings.APP_NAME,
        "module": "chatbot+messaging",
        "channel": "web",
        "version": "1.4.0",
        "llm_mock": settings.LLM_MOCK,
        "catalog_cache_ttl": settings.CATALOG_CACHE_TTL,
        "database": _db_label(DATABASE_URL),
        "db_engine": "postgres" if "postgresql" in DATABASE_URL else "sqlite",
        "db_init_error": _db_error,
        "messaging": "polling+db+product_context",
    }


@app.get("/")
def root():
    return {
        "app": settings.APP_NAME,
        "health": "/api/health",
        "chat": "/api/chat/message",
        **_health_payload(),
    }


@app.get("/api/health")
@app.get("/health")
def health():
    return _health_payload()
