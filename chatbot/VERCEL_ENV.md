# Chatbot → Neon Postgres (base séparée)

## Env Vercel (service chatbot)
DATABASE_URL=postgresql://neondb_owner:npg_bjOtvsN4dpm9@ep-winter-pine-av3gvtbr-pooler.c-11.us-east-1.aws.neon.tech/neondb?sslmode=require
DB_USE_NULL_POOL=true

Sans channel_binding=require (incompatible souvent avec psycopg2).

Tables auto au boot : chat_sessions, chat_messages, catalog_snapshots

Backend Exprex : garder CHATBOT_URL vers ce service. Ne pas mettre cette DATABASE_URL sur le backend métier.
