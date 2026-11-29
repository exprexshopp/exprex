"""
SQLAlchemy — Postgres Neon (chatbot) ou SQLite.

Corrige les DATABASE_URL mal collées depuis Vercel / CLI Neon :
  psql 'postgresql://...'  →  postgresql://...
  guillemets, espaces, channel_binding
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import NullPool

from app.config import settings


def _extract_url(raw: str) -> str:
    """Nettoie une valeur d'env souvent cassée (psql, quotes, espaces)."""
    if raw is None:
        return ""
    s = str(raw).strip()
    # Enlever guillemets englobants
    if (s.startswith("'") and s.endswith("'")) or (s.startswith('"') and s.endswith('"')):
        s = s[1:-1].strip()
    # Collé depuis la doc Neon:  psql 'postgresql://...'
    if s.lower().startswith("psql "):
        s = s[5:].strip()
        if (s.startswith("'") and s.endswith("'")) or (s.startswith('"') and s.endswith('"')):
            s = s[1:-1].strip()
    # Extraire la première URL postgres si du bruit autour
    m = re.search(r"(postgres(?:ql)?://[^\s'\"]+)", s, re.IGNORECASE)
    if m:
        s = m.group(1)
    # sqlite explicite
    if s.startswith("sqlite:"):
        return s
    return s.strip().rstrip(";'\"")


def _sanitize_database_url(url: str) -> str:
    url = _extract_url(url)
    if not url:
        return ""

    # channel_binding casse souvent psycopg2
    if "://" in url and ("?" in url or "channel_binding" in url):
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        qs.pop("channel_binding", None)
        if url.startswith("postgres") and "sslmode" not in qs:
            qs["sslmode"] = ["require"]
        new_query = urlencode({k: v[0] for k, v in qs.items()})
        url = urlunparse(parsed._replace(query=new_query))

    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://") :]
    elif url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://") :]

    return url


def _normalize_sqlite_url(url: str) -> str:
    if not url.startswith("sqlite"):
        return url
    if url.startswith("sqlite:///"):
        rel = url[len("sqlite:///") :]
        path = Path(rel) if rel.startswith("/") else Path.cwd() / rel
    else:
        return url
    serverless = bool(
        os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("VERCEL_ENV")
    )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        writable = os.access(path.parent, os.W_OK)
    except OSError:
        writable = False
    if serverless or not writable:
        return "sqlite:////tmp/exprex_chatbot.db"
    return url


def _is_serverless() -> bool:
    if getattr(settings, "DB_USE_NULL_POOL", False):
        return True
    return bool(
        os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("VERCEL_ENV")
    )


def _is_valid_sa_url(url: str) -> bool:
    if not url or not isinstance(url, str):
        return False
    return url.startswith("sqlite:") or url.startswith("postgresql+") or url.startswith("postgres")


raw_url = _extract_url(settings.DATABASE_URL)
if not raw_url:
    # Fallback sûr
    DATABASE_URL = (
        "sqlite:////tmp/exprex_chatbot.db"
        if _is_serverless()
        else "sqlite:///./chatbot.db"
    )
elif raw_url.startswith("sqlite"):
    DATABASE_URL = _normalize_sqlite_url(raw_url)
else:
    DATABASE_URL = _sanitize_database_url(raw_url)

# Dernière sécurité : si toujours illisible → sqlite /tmp
if not _is_valid_sa_url(DATABASE_URL):
    print(f"[chatbot] DATABASE_URL invalide ({DATABASE_URL!r}) → fallback /tmp sqlite")
    DATABASE_URL = "sqlite:////tmp/exprex_chatbot.db"

print(f"[chatbot] DB engine URL scheme: {DATABASE_URL.split(':', 1)[0]}")

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _sqlite_pragma(dbapi_conn, _connection_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()
else:
    connect_args = {"sslmode": "require", "connect_timeout": 15}
    if _is_serverless():
        engine = create_engine(
            DATABASE_URL,
            poolclass=NullPool,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
    else:
        engine = create_engine(
            DATABASE_URL,
            pool_pre_ping=True,
            pool_size=getattr(settings, "DB_POOL_SIZE", 5),
            max_overflow=getattr(settings, "DB_MAX_OVERFLOW", 5),
            pool_timeout=getattr(settings, "DB_POOL_TIMEOUT", 30),
            pool_recycle=300,
            connect_args=connect_args,
        )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app.models import session as _s  # noqa: F401
    from app.models import message as _m  # noqa: F401
    from app.models import catalog as _c  # noqa: F401
    from app.models import conversation as _conv  # noqa: F401

    Base.metadata.create_all(bind=engine)
