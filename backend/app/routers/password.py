"""
Récupération de mot de passe par code e-mail (OTP).

  POST /api/auth/password/forgot  { "email": "..." }
  POST /api/auth/password/reset   { "email": "...", "code": "123456", "new_password": "..." }
"""
from __future__ import annotations

import logging
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_password_hash
from app.services import email_otp
from app.services.mail import send_email, otp_email_content
from app.config import settings

logger = logging.getLogger("exprex.password")
router = APIRouter(prefix="/api/auth/password", tags=["password-reset"])


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=4, max_length=8)
    new_password: str = Field(..., min_length=6, max_length=128)


class OkOut(BaseModel):
    ok: bool = True
    message: str


@router.post("/forgot", response_model=OkOut)
async def forgot_password(payload: ForgotIn, db: Session = Depends(get_db)):
    """
    Toujours 200 pour ne pas révéler si l'e-mail existe.
    Si compte trouvé → envoi OTP purpose=password_reset.
    """
    email = str(payload.email).strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user:
        try:
            # Réutilise la table email_verifications
            await email_otp.issue_and_send(db, user=user, purpose="password_reset")
        except ValueError as e:
            # cooldown : message générique
            logger.info("forgot cooldown/skip %s: %s", email, e)
        except Exception as e:
            logger.warning("forgot send failed %s: %s", email, e)
    return OkOut(
        ok=True,
        message="Si un compte existe pour cet e-mail, un code de réinitialisation a été envoyé.",
    )


@router.post("/reset", response_model=OkOut)
def reset_password(payload: ResetIn, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(400, "Code invalide ou e-mail inconnu.")

    try:
        email_otp.verify_code(
            db,
            user=user,
            code=payload.code,
            purpose="password_reset",
            email=email,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))

    user.hashed_password = get_password_hash(payload.new_password)
    db.commit()
    return OkOut(ok=True, message="Mot de passe mis à jour. Vous pouvez vous connecter.")
