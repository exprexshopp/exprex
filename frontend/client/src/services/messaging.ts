/**
 * Service messagerie native acheteur ↔ vendeur (polling + Postgres chatbot).
 * Distinct de l'assistant IA global (chatbot.ts).
 */
import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_URL || '/api';

const api = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

export type Conversation = {
  id: string;
  buyer_id: string;
  seller_id: string;
  shop_id: string;
  shop_slug?: string | null;
  shop_name?: string | null;
  product_id?: string | null;
  product_slug?: string | null;
  product_name?: string | null;
  product_price?: number | null;
  product_image?: string | null;
  status: string;
  mode: string;
  unread_buyer: number;
  unread_seller: number;
  last_message_preview?: string | null;
  last_message_at?: string | null;
  last_message_by?: string | null;
  created_at?: string;
  updated_at?: string;
};

export type MessagingMessage = {
  id: string;
  conversation_id: string;
  sender_role: string;
  sender_id?: string | null;
  content: string;
  rich_json?: string | null;
  product_id?: string | null;
  product_slug?: string | null;
  product_name?: string | null;
  product_price?: number | null;
  product_image?: string | null;
  is_ai: boolean;
  is_read_by_buyer: boolean;
  is_read_by_seller: boolean;
  is_error: boolean;
  created_at?: string;
};

export type SellerChatConfig = {
  id: string;
  shop_id: string;
  seller_id: string;
  enabled: boolean;
  welcome_message?: string | null;
  custom_instructions?: string | null;
  context_json?: string | null;
};

export const messagingApi = {
  /** Crée ou réutilise la conversation acheteur–vendeur */
  // Tous les appels passent par le pont backend /api/chatbot/* → service chatbot
  getOrCreateConversation: async (payload: {
    shop_id: string;
    seller_id: string;
    shop_slug?: string;
    shop_name?: string;
    product_id?: string;
    product_slug?: string;
    product_name?: string;
    product_price?: number;
    product_image?: string;
  }): Promise<Conversation> => {
    const r = await api.post('/chatbot/messaging/conversations', payload);
    return r.data;
  },

  listConversations: async (opts?: {
    role?: 'buyer' | 'seller';
    filter?: string;
    status?: string;
    mode?: string;
  }): Promise<{ conversations: Conversation[]; total: number }> => {
    const r = await api.get('/chatbot/messaging/conversations', { params: opts || {} });
    return r.data;
  },

  getConversation: async (id: string): Promise<Conversation> => {
    const r = await api.get(`/chatbot/messaging/conversations/${id}`);
    return r.data;
  },

  updateConversation: async (
    id: string,
    data: { status?: string; mode?: string }
  ): Promise<Conversation> => {
    const r = await api.patch(`/chatbot/messaging/conversations/${id}`, data);
    return r.data;
  },

  listMessages: async (
    conversationId: string,
    after?: string
  ): Promise<MessagingMessage[]> => {
    const r = await api.get(`/chatbot/messaging/conversations/${conversationId}/messages`, {
      params: after ? { after } : {},
    });
    return r.data || [];
  },

  sendMessage: async (
    conversationId: string,
    content: string,
    product?: {
      product_id?: string;
      product_slug?: string;
      product_name?: string;
      product_price?: number;
      product_image?: string;
    } | null
  ): Promise<MessagingMessage> => {
    const r = await api.post(`/chatbot/messaging/conversations/${conversationId}/messages`, {
      content,
      ...(product || {}),
    });
    return r.data;
  },

  getSellerConfig: async (shopId: string): Promise<SellerChatConfig | null> => {
    const r = await api.get(`/chatbot/messaging/shops/${shopId}/chat-config`);
    return r.data;
  },

  upsertSellerConfig: async (
    shopId: string,
    data: {
      enabled: boolean;
      welcome_message?: string;
      custom_instructions?: string;
      context_json?: string;
    }
  ): Promise<SellerChatConfig> => {
    const r = await api.put(`/chatbot/messaging/shops/${shopId}/chat-config`, data);
    return r.data;
  },
};
