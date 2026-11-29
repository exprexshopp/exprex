"""
SQLAlchemy — Postgres Neon (chatbot) ou SQLite local.
Optimisé Vercel serverless : NullPool + sslmode=require.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import NullPool

from app.config import settings


def _sanitize_database_url(url: str) -> str:
    url = url.strip().strip("'").strip('"')
    if "channel_binding=" in url:
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        qs.pop("channel_binding", None)
        if "sslmode" not in qs:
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
        os.getenv("VERCEL")
        or os.getenv("AWS_LAMBDA_FUNCTION_NAME")
        or os.getenv("VERCEL_ENV")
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
    if settings.DB_USE_NULL_POOL:
        return True
    return bool(
        os.getenv("VERCEL")
        or os.getenv("AWS_LAMBDA_FUNCTION_NAME")
        or os.getenv("VERCEL_ENV")
    )


raw_url = settings.DATABASE_URL
if raw_url.startswith("sqlite"):
    DATABASE_URL = _normalize_sqlite_url(raw_url)
else:
    DATABASE_URL = _sanitize_database_url(raw_url)

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _sqlite_pragma(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

else:
    connect_args = {"sslmode": "require", "connect_timeout": 10}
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
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            pool_timeout=settings.DB_POOL_TIMEOUT,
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

    Base.metadata.create_all(bind=engine)
