# Réparer https://exprex-chatbot.vercel.app (500)

## Pourquoi ça plante
1. Pas de point d'entrée Vercel (`api/index.py`) → fonction Python invalide
2. `create_all` SQLite en read-only ou Postgres sans `psycopg2` → crash au démarrage
3. requirements sans `psycopg2-binary`

## À faire (ordre)

### A. Code
Copier dans le repo `chatbot/` :
- `api/index.py` (nouveau)
- `vercel.json` (nouveau)
- `requirements.txt` (avec psycopg2-binary)
- `app/config.py`, `app/database.py`, `app/main.py`

Push branche liée au projet Vercel `exprex-chatbot`.

### B. Projet Vercel → Settings
- **Root Directory** = `chatbot` (important)
- Framework = Other / Python

### C. Environment Variables
```
DATABASE_URL=postgresql://neondb_owner:npg_bjOtvsN4dpm9@ep-winter-pine-av3gvtbr-pooler.c-11.us-east-1.aws.neon.tech/neondb?sslmode=require
DB_USE_NULL_POOL=true
LLM_MOCK=true
```

### D. Redeploy
Deployments → Redeploy

### E. Test
https://exprex-chatbot.vercel.app/api/health

Attendu : JSON avec `"status":"ok"` et `"db_engine":"postgres"`

### F. Backend Exprex
```
CHATBOT_URL=https://exprex-chatbot.vercel.app
```
