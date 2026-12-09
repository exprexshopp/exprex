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

export type EmailStatus = {
  email: string;
  email_verified: boolean;
  can_resend_in_seconds: number;
};

export type SendCodeResult = {
  ok: boolean;
  message: string;
  expires_in_seconds: number;
  can_resend_in_seconds: number;
  debug_code?: string | null;
};

export type VerifyResult = {
  ok: boolean;
  email_verified: boolean;
  message: string;
};

export const emailVerificationApi = {
  status: async (): Promise<EmailStatus> => {
    const r = await api.get('/auth/email/status');
    return r.data;
  },

  sendCode: async (opts?: {
    email?: string;
    purpose?: 'signup' | 'change_email' | 'login';
  }): Promise<SendCodeResult> => {
    const r = await api.post('/auth/email/send-code', {
      purpose: opts?.purpose || 'signup',
      email: opts?.email,
    });
    return r.data;
  },

  verify: async (
    code: string,
    opts?: { email?: string; purpose?: 'signup' | 'change_email' | 'login' }
  ): Promise<VerifyResult> => {
    const r = await api.post('/auth/email/verify', {
      code,
      purpose: opts?.purpose || 'signup',
      email: opts?.email,
    });
    return r.data;
  },
};
