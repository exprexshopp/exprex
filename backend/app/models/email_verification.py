"""OTP e-mail : codes de vérification stockés hashés (jamais en clair)."""
from sqlalchemy import Column, String, DateTime, Integer, Boolean, ForeignKey, Index
from sqlalchemy.sql import func
from app.database import Base


class EmailVerification(Base):
    """
    Une ligne = un challenge OTP pour un e-mail / utilisateur.
    Modern pattern : code hashé, TTL court, compteur de tentatives, cooldown renvoi.
    """

    __tablename__ = "email_verifications"

    id = Column(String, primary_key=True, index=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    email = Column(String, nullable=False, index=True)
    # sha256(code + pepper) — le code en clair n'est jamais stocké
    code_hash = Column(String, nullable=False)
    purpose = Column(String, nullable=False, default="signup")  # signup | change_email | login
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=5)
    is_consumed = Column(Boolean, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    last_sent_at = Column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_email_verif_user_purpose", "user_id", "purpose"),
    )
