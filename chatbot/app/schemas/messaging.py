from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class ConversationCreate(BaseModel):
    shop_id: str
    seller_id: str
    shop_slug: Optional[str] = None
    shop_name: Optional[str] = None
    product_id: Optional[str] = None
    product_slug: Optional[str] = None
    product_name: Optional[str] = None
    product_price: Optional[float] = None
    product_image: Optional[str] = None


class ConversationUpdate(BaseModel):
    status: Optional[str] = None
    mode: Optional[str] = None
    product_id: Optional[str] = None
    product_slug: Optional[str] = None
    product_name: Optional[str] = None
    product_price: Optional[float] = None
    product_image: Optional[str] = None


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
    product_price: Optional[float] = None
    product_image: Optional[str] = None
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


class ConversationListOut(BaseModel):
    conversations: List[ConversationOut]
    total: int


class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)
    product_id: Optional[str] = None
    product_slug: Optional[str] = None
    product_name: Optional[str] = None
    product_price: Optional[float] = None
    product_image: Optional[str] = None


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    sender_role: str
    sender_id: Optional[str] = None
    content: str
    rich_json: Optional[str] = None
    product_id: Optional[str] = None
    product_slug: Optional[str] = None
    product_name: Optional[str] = None
    product_price: Optional[float] = None
    product_image: Optional[str] = None
    is_ai: bool = False
    is_read_by_buyer: bool = False
    is_read_by_seller: bool = False
    is_error: bool = False
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SellerChatConfigIn(BaseModel):
    enabled: bool = True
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
