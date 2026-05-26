ALTER TABLE stores
ADD COLUMN IF NOT EXISTS shopify_access_token_expires_at TIMESTAMP WITH TIME ZONE,
ADD COLUMN IF NOT EXISTS shopify_refresh_token VARCHAR(500),
ADD COLUMN IF NOT EXISTS shopify_refresh_token_expires_at TIMESTAMP WITH TIME ZONE;

COMMENT ON COLUMN stores.shopify_access_token_expires_at IS 'Expiration time of the Shopify expiring offline access token';
COMMENT ON COLUMN stores.shopify_refresh_token IS 'Refresh token for obtaining new Shopify expiring offline access tokens';
COMMENT ON COLUMN stores.shopify_refresh_token_expires_at IS 'Expiration time of the Shopify refresh token (90 days from issuance)';
