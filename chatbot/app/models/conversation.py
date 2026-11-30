"""
Messagerie native acheteur ↔ vendeur.
1 conversation = 1 paire acheteur–vendeur ; produits ancrés sur messages + contexte courant.
"""
from sqlalchemy import Column, String, DateTime, Text, Boolean, Integer, ForeignKey, Float
from sqlalchemy.sql import func
from app.database import Base


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String, primary_key=True, index=True)

    buyer_id = Column(String, nullable=False, index=True)
    seller_id = Column(String, nullable=False, index=True)
    shop_id = Column(String, nullable=False, index=True)
    shop_slug = Column(String, nullable=True)
    shop_name = Column(String, nullable=True)

    # Contexte produit courant (dernier produit évoqué)
    product_id = Column(String, nullable=True)
    product_slug = Column(String, nullable=True)
    product_name = Column(String, nullable=True)
    product_price = Column(Float, nullable=True)
    product_image = Column(String, nullable=True)

    status = Column(String, nullable=False, default="active", index=True)
    mode = Column(String, nullable=False, default="auto", index=True)

    unread_buyer = Column(Integer, default=0)
    unread_seller = Column(Integer, default=0)

    last_message_preview = Column(String, nullable=True)
    last_message_at = Column(DateTime(timezone=True), nullable=True)
    last_message_by = Column(String, nullable=True)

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
    sender_id = Column(String, nullable=True)

    content = Column(Text, nullable=False)
    rich_json = Column(Text, nullable=True)

    # Ancrage produit (phase B)
    product_id = Column(String, nullable=True, index=True)
    product_slug = Column(String, nullable=True)
    product_name = Column(String, nullable=True)
    product_price = Column(Float, nullable=True)
    product_image = Column(String, nullable=True)

    is_ai = Column(Boolean, default=False)
    is_read_by_buyer = Column(Boolean, default=False)
    is_read_by_seller = Column(Boolean, default=False)
    is_error = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SellerChatConfig(Base):
    __tablename__ = "seller_chat_configs"

    id = Column(String, primary_key=True, index=True)
    shop_id = Column(String, nullable=False, unique=True, index=True)
    seller_id = Column(String, nullable=False, index=True)
    enabled = Column(Boolean, default=True)
    welcome_message = Column(Text, nullable=True)
    custom_instructions = Column(Text, nullable=True)
    context_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
