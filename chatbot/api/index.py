"""
Point d'entrée Vercel (Python ASGI).
Root Directory du projet Vercel = dossier chatbot/
"""
import sys
from pathlib import Path

# Garantit l'import de app.* depuis la racine chatbot/
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402

# Vercel Python runtime cherche `app` dans ce module
__all__ = ["app"]
