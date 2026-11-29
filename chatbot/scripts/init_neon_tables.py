#!/usr/bin/env python3
"""Crée les tables chatbot sur Neon. Usage:
  DATABASE_URL='postgresql://...' python scripts/init_neon_tables.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import init_db, DATABASE_URL, engine
from sqlalchemy import text


def main():
    print("DATABASE:", DATABASE_URL.split("@")[-1] if "@" in DATABASE_URL else DATABASE_URL)
    init_db()
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT table_name FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name IN ('chat_sessions', 'chat_messages', 'catalog_snapshots')
                ORDER BY table_name
                """
            )
        ).fetchall()
        print("tables:", [r[0] for r in rows])
    print("OK")


if __name__ == "__main__":
    main()
