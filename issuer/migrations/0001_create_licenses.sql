CREATE TABLE IF NOT EXISTS licenses (
  jti TEXT PRIMARY KEY,
  product TEXT NOT NULL CHECK (product IN ('doeakland', 'ziplang')),
  installation_id TEXT NOT NULL,
  token_hash TEXT NOT NULL,
  issued_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  revoked INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_licenses_product_installation
  ON licenses(product, installation_id);

CREATE INDEX IF NOT EXISTS idx_licenses_expiry
  ON licenses(expires_at);
