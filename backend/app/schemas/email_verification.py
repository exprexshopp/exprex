from pydantic import BaseModel, EmailStr, Field
from typing import Optional


class SendCodeIn(BaseModel):
    email: Optional[EmailStr] = None  # défaut = e-mail du compte courant
    purpose: str = Field(default="signup", pattern="^(signup|change_email|login)$")


class VerifyCodeIn(BaseModel):
    code: str = Field(..., min_length=4, max_length=8)
    email: Optional[EmailStr] = None
    purpose: str = Field(default="signup", pattern="^(signup|change_email|login)$")


class EmailStatusOut(BaseModel):
    email: str
    email_verified: bool
    can_resend_in_seconds: int = 0


class SendCodeOut(BaseModel):
    ok: bool = True
    message: str
    expires_in_seconds: int
    can_resend_in_seconds: int
    # en DEBUG uniquement le code peut être renvoyé (jamais en prod)
    debug_code: Optional[str] = None


class VerifyCodeOut(BaseModel):
    ok: bool
    email_verified: bool
    message: str
