ALTER TABLE stores
ADD COLUMN IF NOT EXISTS token_needs_reauth BOOLEAN DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_stores_token_needs_reauth
ON stores (token_needs_reauth)
WHERE token_needs_reauth = TRUE;
