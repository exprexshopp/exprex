"""
Ajoute les colonnes produit si absentes (Neon / Postgres déjà existant).
Appelé au démarrage depuis main.py (best-effort).
"""
from __future__ import annotations

from sqlalchemy import text
from app.database import engine


ALTERS = [
    "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS product_price DOUBLE PRECISION",
    "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS product_image VARCHAR",
    "ALTER TABLE messaging_messages ADD COLUMN IF NOT EXISTS product_id VARCHAR",
    "ALTER TABLE messaging_messages ADD COLUMN IF NOT EXISTS product_slug VARCHAR",
    "ALTER TABLE messaging_messages ADD COLUMN IF NOT EXISTS product_name VARCHAR",
    "ALTER TABLE messaging_messages ADD COLUMN IF NOT EXISTS product_price DOUBLE PRECISION",
    "ALTER TABLE messaging_messages ADD COLUMN IF NOT EXISTS product_image VARCHAR",
]


def migrate_product_columns() -> None:
    url = str(engine.url)
    if not url.startswith("postgresql"):
        return
    try:
        with engine.begin() as conn:
            for stmt in ALTERS:
                try:
                    conn.execute(text(stmt))
                except Exception as e:
                    print(f"[migrate] skip {stmt}: {e}")
        print("[migrate] product columns OK")
    except Exception as e:
        print(f"[migrate] warning: {e}")
