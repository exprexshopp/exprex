import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_URL || '/api';
const api = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
});

export const passwordResetApi = {
  forgot: async (email: string) => {
    const r = await api.post('/auth/password/forgot', { email });
    return r.data as { ok: boolean; message: string };
  },
  reset: async (email: string, code: string, new_password: string) => {
    const r = await api.post('/auth/password/reset', { email, code, new_password });
    return r.data as { ok: boolean; message: string };
  },
};
