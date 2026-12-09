# Gate vérification e-mail

## Problème
Le backend créait le compte + envoyait le code, mais le **front** connectait tout de suite sans afficher la saisie OTP.

## Correctif
1. `UserResponse` expose `email_verified`
2. Login/register renvoient `email_verified`
3. `AuthModal` ouvre `EmailVerifyModal` si `email_verified === false`
4. Fermeture OTP sans code → logout (compte non activé côté UI)

## Déployer
- backend: `schemas/user.py`, `routers/auth.py`
- frontend: `AuthModal.tsx` (+ EmailVerifyModal déjà présent)

Vérifier aussi que la migration SQL a bien tourné (`email_verified` sur `users`).
