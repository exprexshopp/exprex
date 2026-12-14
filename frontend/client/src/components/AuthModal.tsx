// Design: Afrique Moderne - auth + vérification e-mail obligatoire
import React, { useState, useEffect } from 'react';
import { X, User, Store, Eye, EyeOff, AlertCircle } from 'lucide-react';
import { useApp } from '../contexts/AppContext';
import { db } from '../services/db';
import { logger } from '../lib/logger';
import { EmailVerifyModal } from './EmailVerifyModal';

export function AuthModal() {
  const { authModalState, setAuthModalState, setCurrentUser, bumpData } = useApp();
  const { isOpen, actionReason, initialRole } = authModalState;

  const defaultRole: 'CUSTOMER' | 'SELLER' = initialRole === 'SELLER' ? 'SELLER' : 'CUSTOMER';

  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [role, setRole] = useState<'CUSTOMER' | 'SELLER'>(defaultRole);
  const [showPwd, setShowPwd] = useState(false);
  const [showAdminKey, setShowAdminKey] = useState(false);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [form, setForm] = useState({
    username: '',
    email: '',
    first_name: '',
    last_name: '',
    password: '',
    confirm: '',
    securityKey: '',
  });

  // Étape vérification e-mail (après register ou login non vérifié)
  const [pendingVerify, setPendingVerify] = useState<{
    email: string;
    user: any;
  } | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setRole(defaultRole);
    setMode('login');
    setShowPwd(false);
    setShowAdminKey(false);
    setError('');
    setIsLoading(false);
    setPendingVerify(null);
    setForm({
      username: '',
      email: '',
      first_name: '',
      last_name: '',
      password: '',
      confirm: '',
      securityKey: '',
    });
  }, [isOpen, defaultRole]);

  const close = () => {
    setAuthModalState({ isOpen: false });
    setError('');
    setIsLoading(false);
    setPendingVerify(null);
    setForm({
      username: '',
      email: '',
      first_name: '',
      last_name: '',
      password: '',
      confirm: '',
      securityKey: '',
    });
  };

  const finishAuth = (user: any) => {
    setCurrentUser(user);
    bumpData();
    close();
  };

  const handleLogin = async () => {
    setError('');
    setIsLoading(true);
    try {
      const user = await db.authenticateUser(
        form.username,
        form.password,
        showAdminKey ? form.securityKey : undefined
      );
      if (user && user.email_verified === false) {
        setPendingVerify({ email: user.email, user });
        return;
      }
      finishAuth(user);
    } catch (error: any) {
      const message = error instanceof Error ? error.message : String(error);

      if (
        message === 'SECURITY_KEY_REQUIRED' ||
        /security key/i.test(message) ||
        /admin access/i.test(message)
      ) {
        setShowAdminKey(true);
        setError(
          'Ce compte nécessite une clé de sécurité admin. Entrez la clé pour confirmer la connexion.'
        );
        return;
      }

      if (error?.response?.data?.detail) {
        setError(String(error.response.data.detail));
      } else {
        setError(message || 'Identifiants incorrects.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleRegister = async () => {
    setError('');
    if (!form.email || !form.password || !form.first_name) {
      setError('Remplissez les champs obligatoires.');
      return;
    }
    if (form.password !== form.confirm) {
      setError('Les mots de passe ne correspondent pas.');
      return;
    }
    if (form.password.length < 6) {
      setError('Le mot de passe doit contenir au moins 6 caractères.');
      return;
    }

    setIsLoading(true);
    try {
      const user = await db.registerUser({
        email: form.email,
        username: form.username || form.email,
        first_name: form.first_name,
        last_name: form.last_name,
        password: form.password,
        role: role,
      });

      if (!user) {
        setError("Cet email ou nom d'utilisateur est déjà utilisé.");
        return;
      }

      // Compte créé mais PAS encore utilisable sans vérif e-mail
      if (user.email_verified === false || user.email_verified === undefined) {
        setPendingVerify({ email: user.email || form.email, user });
        return;
      }
      finishAuth(user);
    } catch (error: any) {
      logger.error('Erreur inscription:', error);
      const message = error?.response?.data?.detail || "Erreur lors de l'inscription";
      setError(typeof message === 'string' ? message : "Erreur lors de l'inscription");
    } finally {
      setIsLoading(false);
    }
  };

  // Modal OTP par-dessus l'auth
  if (pendingVerify) {
    return (
      <EmailVerifyModal
        open
        email={pendingVerify.email}
        onVerified={async () => {
          try {
            // Rafraîchir le profil (email_verified=true)
            const refreshed =
              (await db.refreshCurrentUser?.()) ||
              pendingVerify.user;
            finishAuth({ ...refreshed, email_verified: true });
          } catch {
            finishAuth({ ...pendingVerify.user, email_verified: true });
          }
        }}
        onClose={() => {
          // Annuler : déconnexion du token partiel
          db.logout?.();
          setPendingVerify(null);
          setError('Vérifiez votre e-mail pour activer le compte.');
        }}
      />
    );
  }

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={close} />
      <div className="relative w-full max-w-md bg-white dark:bg-slate-900 rounded-3xl shadow-2xl overflow-hidden animate-in slide-in-from-bottom duration-300">
        <div className="bg-gradient-to-r from-indigo-700 to-indigo-600 p-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-white text-xl font-bold">
                {mode === 'login' ? 'Connexion' : 'Créer un compte'}
              </h2>
              {actionReason && (
                <p className="text-indigo-200 text-xs mt-0.5">{actionReason}</p>
              )}
            </div>
            <button
              onClick={close}
              className="p-2 rounded-full bg-white/20 hover:bg-white/30 transition-colors"
            >
              <X className="w-4 h-4 text-white" />
            </button>
          </div>
          <div className="flex gap-1 mt-4 bg-white/10 rounded-xl p-1">
            {(['login', 'register'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => {
                  setMode(m);
                  setError('');
                }}
                className={`flex-1 py-2 rounded-lg text-sm font-medium transition-colors ${
                  mode === m ? 'bg-white text-indigo-700' : 'text-white/80 hover:text-white'
                }`}
              >
                {m === 'login' ? 'Connexion' : 'Inscription'}
              </button>
            ))}
          </div>
        </div>

        <div className="p-5 space-y-3 max-h-[70vh] overflow-y-auto">
          {error && (
            <div className="flex items-start gap-2 text-sm text-red-600 bg-red-50 dark:bg-red-900/20 rounded-xl px-3 py-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {mode === 'register' && (
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setRole('CUSTOMER')}
                className={`flex-1 flex items-center justify-center gap-2 py-2.5 rounded-xl text-sm font-medium border ${
                  role === 'CUSTOMER'
                    ? 'border-indigo-500 bg-indigo-50 text-indigo-700'
                    : 'border-slate-200 text-slate-600'
                }`}
              >
                <User className="w-4 h-4" /> Acheteur
              </button>
              <button
                type="button"
                onClick={() => setRole('SELLER')}
                className={`flex-1 flex items-center justify-center gap-2 py-2.5 rounded-xl text-sm font-medium border ${
                  role === 'SELLER'
                    ? 'border-indigo-500 bg-indigo-50 text-indigo-700'
                    : 'border-slate-200 text-slate-600'
                }`}
              >
                <Store className="w-4 h-4" /> Vendeur
              </button>
            </div>
          )}

          {mode === 'register' && (
            <div className="grid grid-cols-2 gap-2">
              <input
                placeholder="Prénom *"
                value={form.first_name}
                onChange={(e) => setForm({ ...form, first_name: e.target.value })}
                className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <input
                placeholder="Nom"
                value={form.last_name}
                onChange={(e) => setForm({ ...form, last_name: e.target.value })}
                className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          )}

          <input
            placeholder={mode === 'login' ? 'Email' : 'Email *'}
            type="email"
            value={mode === 'login' ? form.username : form.email}
            onChange={(e) =>
              mode === 'login'
                ? setForm({ ...form, username: e.target.value })
                : setForm({ ...form, email: e.target.value })
            }
            className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-indigo-500"
          />

          {mode === 'register' && (
            <input
              placeholder="Nom d'utilisateur"
              value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-indigo-500"
            />
          )}

          <div className="relative">
            <input
              placeholder="Mot de passe *"
              type={showPwd ? 'text' : 'password'}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-indigo-500 pr-10"
            />
            <button
              type="button"
              onClick={() => setShowPwd(!showPwd)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400"
            >
              {showPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
            </button>
          </div>

          {mode === 'register' && (
            <input
              placeholder="Confirmer le mot de passe *"
              type={showPwd ? 'text' : 'password'}
              value={form.confirm}
              onChange={(e) => setForm({ ...form, confirm: e.target.value })}
              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-indigo-500"
            />
          )}

          {showAdminKey && mode === 'login' && (
            <input
              placeholder="Clé de sécurité admin"
              type="password"
              value={form.securityKey}
              onChange={(e) => setForm({ ...form, securityKey: e.target.value })}
              className="w-full rounded-xl border border-amber-200 bg-amber-50 dark:bg-amber-900/20 px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-amber-400"
            />
          )}

          {mode === 'register' && (
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Un code de vérification sera envoyé à votre e-mail pour activer le compte.
            </p>
          )}

          <button
            type="button"
            disabled={isLoading}
            onClick={mode === 'login' ? handleLogin : handleRegister}
            className="w-full py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm transition-colors"
          >
            {isLoading
              ? 'Chargement…'
              : mode === 'login'
                ? 'Se connecter'
                : 'Créer mon compte'}
          </button>
        </div>
      </div>
    </div>
  );
}
