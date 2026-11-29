"""
Messagerie native acheteur ↔ vendeur (PDF Exprex Messaging).
Conversation = 1 paire acheteur–vendeur (shop), avec contexte produit optionnel.
"""
from sqlalchemy import Column, String, DateTime, Text, Boolean, Integer, ForeignKey
from sqlalchemy.sql import func
from app.database import Base


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String, primary_key=True, index=True)

    # Participants
    buyer_id = Column(String, nullable=False, index=True)
    seller_id = Column(String, nullable=False, index=True)  # owner_id of the shop
    shop_id = Column(String, nullable=False, index=True)
    shop_slug = Column(String, nullable=True)
    shop_name = Column(String, nullable=True)

    # Contexte produit (dernier ou initial)
    product_id = Column(String, nullable=True)
    product_slug = Column(String, nullable=True)
    product_name = Column(String, nullable=True)

    # État
    # active | archived
    status = Column(String, nullable=False, default="active", index=True)
    # auto | human   (mode de gestion IA)
    mode = Column(String, nullable=False, default="auto", index=True)

    # Compteurs non-lus (mis à jour à l'envoi / lecture)
    unread_buyer = Column(Integer, default=0)
    unread_seller = Column(Integer, default=0)

    last_message_preview = Column(String, nullable=True)
    last_message_at = Column(DateTime(timezone=True), nullable=True)
    last_message_by = Column(String, nullable=True)  # buyer | seller | ai

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class MessagingMessage(Base):
    __tablename__ = "messaging_messages"

    id = Column(String, primary_key=True, index=True)
    conversation_id = Column(String, ForeignKey("conversations.id"), nullable=False, index=True)

    # buyer | seller | ai | system
    sender_role = Column(String, nullable=False)
    sender_id = Column(String, nullable=True)  # user_id for human, null for ai/system

    content = Column(Text, nullable=False)
    rich_json = Column(Text, nullable=True)

    is_ai = Column(Boolean, default=False)
    is_read_by_buyer = Column(Boolean, default=False)
    is_read_by_seller = Column(Boolean, default=False)
    is_error = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SellerChatConfig(Base):
    """Configuration chatbot IA par boutique (activé uniquement si le vendeur le souhaite)."""
    __tablename__ = "seller_chat_configs"

    id = Column(String, primary_key=True, index=True)
    shop_id = Column(String, unique=True, nullable=False, index=True)
    seller_id = Column(String, nullable=False, index=True)

    enabled = Column(Boolean, default=False)
    welcome_message = Column(Text, nullable=True)
    custom_instructions = Column(Text, nullable=True)
    # JSON : FAQ, horaires, livraison, paiement, retours…
    context_json = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
