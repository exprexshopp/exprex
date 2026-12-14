/**
 * Modal soft - saisie du code OTP e-mail (6 chiffres).
 */
import React, { useEffect, useState } from 'react';
import { Loader2, Mail } from 'lucide-react';
import { emailVerificationApi } from '../services/emailVerification';

type Props = {
  email?: string;
  open: boolean;
  onVerified: () => void;
  onClose?: () => void;
};

export function EmailVerifyModal({ email, open, onVerified, onClose }: Props) {
  const [code, setCode] = useState('');
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    if (!open) return;
    setCode('');
    setError(null);
    (async () => {
      setSending(true);
      try {
        const r = await emailVerificationApi.sendCode({ purpose: 'signup' });
        setInfo(r.message || 'Code envoyé');
        setCooldown(r.can_resend_in_seconds || 60);
        // if (r.debug_code) setInfo(`Code (dev) : ${r.debug_code}`);
      } catch (e: any) {
        setError(e?.response?.data?.detail || 'Envoi impossible');
      } finally {
        setSending(false);
      }
    })();
  }, [open]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  if (!open) return null;

  const submit = async () => {
    if (code.trim().length < 4 || loading) return;
    setLoading(true);
    setError(null);
    try {
      const r = await emailVerificationApi.verify(code.trim());
      if (r.ok) onVerified();
      else setError(r.message);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Code invalide');
    } finally {
      setLoading(false);
    }
  };

  const resend = async () => {
    if (cooldown > 0 || sending) return;
    setSending(true);
    setError(null);
    try {
      const r = await emailVerificationApi.sendCode({ purpose: 'signup' });
      setInfo(r.message || 'Code renvoyé');
      setCooldown(r.can_resend_in_seconds || 60);
      // if (r.debug_code) setInfo(`Code (dev) : ${r.debug_code}`);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Renvoi impossible');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/30 backdrop-blur-[2px]" onClick={onClose} />
      <div className="relative w-full max-w-sm bg-white dark:bg-slate-900 rounded-[24px] shadow-xl border border-slate-100 dark:border-slate-800 p-6">
        <div className="w-11 h-11 rounded-full bg-indigo-50 dark:bg-indigo-950/40 flex items-center justify-center mb-4">
          <Mail className="w-5 h-5 text-indigo-500" />
        </div>
        <h2 className="text-[16px] font-semibold text-slate-800 dark:text-white mb-1">
          Vérifiez votre e-mail
        </h2>
        <p className="text-[13px] text-slate-500 mb-4 leading-relaxed">
          Un code à 6 chiffres a été envoyé
          {email ? (
            <>
              {' '}
              à <span className="font-medium text-slate-700 dark:text-slate-300">{email}</span>
            </>
          ) : null}
          .
        </p>

        <input
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={8}
          value={code}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
          onKeyDown={(e) => e.key === 'Enter' && submit()}
          placeholder="000000"
          className="w-full text-center tracking-[0.4em] text-xl font-semibold rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-3 outline-none focus:border-indigo-300"
        />

        {error && <p className="mt-2 text-[12px] text-rose-500">{error}</p>}
        {info && !error && <p className="mt-2 text-[12px] text-slate-400">{info}</p>}

        <button
          type="button"
          onClick={submit}
          disabled={loading || code.length < 4}
          className="mt-4 w-full py-2.5 rounded-full bg-indigo-500 hover:bg-indigo-600 disabled:opacity-40 text-white text-[13px] font-medium flex items-center justify-center gap-2"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
          Confirmer
        </button>

        <button
          type="button"
          onClick={resend}
          disabled={cooldown > 0 || sending}
          className="mt-2 w-full py-2 text-[12px] text-slate-500 hover:text-indigo-500 disabled:opacity-40"
        >
          {sending
            ? 'Envoi…'
            : cooldown > 0
              ? `Renvoyer le code (${cooldown}s)`
              : 'Renvoyer le code'}
        </button>
      </div>
    </div>
  );
}
