import React, { useState } from 'react';
import { Loader2, KeyRound, X } from 'lucide-react';
import { passwordResetApi } from '../services/passwordReset';

type Props = {
  open: boolean;
  onClose: () => void;
  initialEmail?: string;
};

export function ForgotPasswordModal({ open, onClose, initialEmail = '' }: Props) {
  const [step, setStep] = useState<'email' | 'code'>('email');
  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  if (!open) return null;

  const sendCode = async () => {
    if (!email.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const r = await passwordResetApi.forgot(email.trim());
      setInfo(r.message);
      setStep('code');
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Envoi impossible');
    } finally {
      setLoading(false);
    }
  };

  const doReset = async () => {
    if (password.length < 6) {
      setError('Mot de passe : 6 caractères minimum');
      return;
    }
    if (password !== confirm) {
      setError('Les mots de passe ne correspondent pas');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const r = await passwordResetApi.reset(email.trim(), code.trim(), password);
      setInfo(r.message);
      setTimeout(onClose, 1200);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Code invalide');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/40" onClick={onClose} />
      <div className="relative w-full max-w-sm bg-white dark:bg-slate-900 rounded-[24px] shadow-xl border border-slate-100 p-6">
        <button type="button" onClick={onClose} className="absolute right-3 top-3 p-1 text-slate-400">
          <X className="w-4 h-4" />
        </button>
        <div className="w-11 h-11 rounded-full bg-indigo-50 flex items-center justify-center mb-3">
          <KeyRound className="w-5 h-5 text-indigo-500" />
        </div>
        <h2 className="text-[16px] font-semibold text-slate-800 mb-1">Mot de passe oublié</h2>
        <p className="text-[13px] text-slate-500 mb-4">
          {step === 'email'
            ? 'Entrez votre e-mail pour recevoir un code.'
            : 'Saisissez le code reçu et votre nouveau mot de passe.'}
        </p>

        {step === 'email' ? (
          <>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="vous@email.com"
              className="w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm outline-none focus:border-indigo-300"
            />
            <button
              type="button"
              disabled={loading || !email.trim()}
              onClick={sendCode}
              className="mt-4 w-full py-2.5 rounded-full bg-indigo-500 text-white text-[13px] font-medium disabled:opacity-40 flex items-center justify-center gap-2"
            >
              {loading && <Loader2 className="w-4 h-4 animate-spin" />}
              Envoyer le code
            </button>
          </>
        ) : (
          <>
            <input
              inputMode="numeric"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
              placeholder="Code à 6 chiffres"
              className="w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm tracking-widest text-center outline-none mb-2"
            />
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Nouveau mot de passe"
              className="w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm outline-none mb-2"
            />
            <input
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              placeholder="Confirmer"
              className="w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm outline-none"
            />
            <button
              type="button"
              disabled={loading || code.length < 4}
              onClick={doReset}
              className="mt-4 w-full py-2.5 rounded-full bg-indigo-500 text-white text-[13px] font-medium disabled:opacity-40 flex items-center justify-center gap-2"
            >
              {loading && <Loader2 className="w-4 h-4 animate-spin" />}
              Réinitialiser
            </button>
            <button
              type="button"
              className="mt-2 w-full text-[12px] text-slate-500"
              onClick={() => setStep('email')}
            >
              Renvoyer un code
            </button>
          </>
        )}
        {error && <p className="mt-2 text-[12px] text-rose-500">{error}</p>}
        {info && !error && <p className="mt-2 text-[12px] text-slate-400">{info}</p>}
      </div>
    </div>
  );
}
