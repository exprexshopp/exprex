-- Vérification e-mail Exprex (OTP)
ALTER TABLE users
  ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ NULL;

CREATE TABLE IF NOT EXISTS email_verifications (
  id VARCHAR PRIMARY KEY,
  user_id VARCHAR NOT NULL REFERENCES users(id),
  email VARCHAR NOT NULL,
  code_hash VARCHAR NOT NULL,
  purpose VARCHAR NOT NULL DEFAULT 'signup',
  attempts INTEGER DEFAULT 0,
  max_attempts INTEGER DEFAULT 5,
  is_consumed BOOLEAN DEFAULT FALSE,
  expires_at TIMESTAMPTZ NOT NULL,
  last_sent_at TIMESTAMPTZ DEFAULT NOW(),
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_email_verifications_user_id ON email_verifications(user_id);
CREATE INDEX IF NOT EXISTS ix_email_verifications_email ON email_verifications(email);
CREATE INDEX IF NOT EXISTS ix_email_verif_user_purpose ON email_verifications(user_id, purpose);
