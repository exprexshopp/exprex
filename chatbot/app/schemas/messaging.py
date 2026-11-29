"""Schemas pour la messagerie native acheteur ↔ vendeur."""
from __future__ import annotations
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    """Créer ou récupérer une conversation (buyer-seller pair)."""
    shop_id: str
    seller_id: str
    shop_slug: Optional[str] = None
    shop_name: Optional[str] = None
    product_id: Optional[str] = None
    product_slug: Optional[str] = None
    product_name: Optional[str] = None


class ConversationOut(BaseModel):
    id: str
    buyer_id: str
    seller_id: str
    shop_id: str
    shop_slug: Optional[str] = None
    shop_name: Optional[str] = None
    product_id: Optional[str] = None
    product_slug: Optional[str] = None
    product_name: Optional[str] = None
    status: str
    mode: str
    unread_buyer: int = 0
    unread_seller: int = 0
    last_message_preview: Optional[str] = None
    last_message_at: Optional[datetime] = None
    last_message_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    sender_role: str
    sender_id: Optional[str] = None
    content: str
    rich_json: Optional[str] = None
    is_ai: bool = False
    is_read_by_buyer: bool = False
    is_read_by_seller: bool = False
    is_error: bool = False
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ConversationUpdate(BaseModel):
    status: Optional[str] = None  # active | archived
    mode: Optional[str] = None    # auto | human


class SellerChatConfigIn(BaseModel):
    enabled: bool = False
    welcome_message: Optional[str] = None
    custom_instructions: Optional[str] = None
    context_json: Optional[str] = None


class SellerChatConfigOut(BaseModel):
    id: str
    shop_id: str
    seller_id: str
    enabled: bool
    welcome_message: Optional[str] = None
    custom_instructions: Optional[str] = None
    context_json: Optional[str] = None

    class Config:
        from_attributes = True


class ConversationListOut(BaseModel):
    conversations: List[ConversationOut]
    total: int
