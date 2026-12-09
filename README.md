# Implémentation e-mail OTP + Brevo — Exprex

## Variables Vercel (déjà en place)

```env
MAIL_FROM=Exprex <exprexshopp1@gmail.com>
SMTP_HOST=smtp-relay.brevo.com
SMTP_PORT=587
SMTP_USER=...
SMTP_PASSWORD=...
SMTP_TLS=true
MAIL_DEBUG=false
OTP_TTL_SECONDS=600
OTP_RESEND_COOLDOWN_SECONDS=60
OTP_MAX_ATTEMPTS=5
REQUIRE_EMAIL_VERIFIED=true
```

## 1. Migration SQL (une fois)

```bash
psql "$DATABASE_URL" -f backend/migrations/001_email_verification.sql
```

## 2. Fichiers à copier / fusionner

| Destination | Source |
|-------------|--------|
| `backend/app/config.py` | Ajouter les champs MAIL_* / OTP_* (voir fichier fourni) |
| `backend/app/models/user.py` | + `email_verified`, `email_verified_at` |
| `backend/app/models/email_verification.py` | nouveau |
| `backend/app/services/mail.py` | nouveau |
| `backend/app/services/email_otp.py` | nouveau |
| `backend/app/schemas/email_verification.py` | nouveau |
| `backend/app/routers/email_verification.py` | nouveau |
| `backend/app/routers/auth.py` | envoi OTP après register |
| `backend/app/main.py` | `include_router(email_verification.router)` |

## 3. Front

- `emailVerification.ts` + `EmailVerifyModal.tsx`
- Après login/register : si `email_verified === false`, afficher le modal

## API

- `POST /api/auth/email/send-code`
- `POST /api/auth/email/verify`
- `GET /api/auth/email/status`
