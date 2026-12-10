# Deploying the product key issuer

This is a small FastAPI service for the two independent product scopes. It is **not deployed by a GitHub push**. Deploy it to a private server/container host with HTTPS before issuing customer keys.

## Generate signing material (run once, on a trusted machine)

```bash
python - <<'PY'
import base64
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
key = Ed25519PrivateKey.generate()
private = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
print("DOEAKLAND_ISSUER_PRIVATE_KEY=" + base64.b64encode(private).decode())
print("DOEAKLAND_LICENSE_PUBLIC_KEY=" + base64.b64encode(public).decode())
PY
```

Keep the private value only in the host's secret manager. Never commit it or place it in a client package. Configure the public value as `DOEAKLAND_LICENSE_PUBLIC_KEY` for Doeakland clients.

## Client configuration

Set these values on each Doeakland installation after deploying the issuer:

```powershell
$env:DOEAKLAND_LICENSE_ISSUER_URL = "https://your-issuer.example"
$env:DOEAKLAND_LICENSE_PUBLIC_KEY = "<base64 raw Ed25519 public key from /api/keys/public-key>"
```

For maintainers issuing keys from ZipLang CLI, also set `PRODUCT_KEY_ISSUER_URL` to the same HTTPS base URL and `PRODUCT_KEY_ISSUER_ADMIN_TOKEN` to the same admin secret configured on the server. Do not set or distribute the admin secret on customer machines.

## Run

```bash
python -m pip install -r requirements-issuer.txt
export DOEAKLAND_ISSUER_PRIVATE_KEY='...'
export DOEAKLAND_ISSUER_ADMIN_TOKEN='a-long-random-admin-secret'
export DOEAKLAND_ISSUER_DB='/var/lib/doeakland-issuer/issuer.sqlite3'
uvicorn issuer.app:app --host 0.0.0.0 --port 8080
```

Put an HTTPS reverse proxy in front. If using a proxy, set `ISSUER_TRUSTED_PROXY_IPS` to the exact proxy peer IPs; do not trust arbitrary X-Forwarded-For values. Persist the SQLite directory and back it up. Run one issuer worker while using SQLite; use a transactional shared database before horizontal scaling.

## API

- `GET /health`
- `GET /api/keys/public-key`
- `POST /api/keys/issue` (requires `X-Issuer-Admin`)
- `POST /api/keys/reset` (requires `X-Issuer-Admin`; revokes previous key for that product/install)
- `POST /api/keys/verify` (checks signature, product record, revocation, expiry, installation ID, and current IP)

Issue JSON example:

```json
{"product":"doeakland","repository_url":"https://github.com/idkshdcs/doeakland","installation_id":"<stable-installation-id>"}
```

ZipLang scope requires the exact ZipLang repository URL. A key lasts 30 days. Issue/reset are admin-only: never expose the admin token in a public desktop app or CLI. The current implementation binds the public IP observed by the service; an IP change fails verification. A human-operated recovery procedure is required before re-binding.

## Production caveats

- This API currently uses SQLite and is intended for a single instance.
- There is no self-service customer checkout/account system.
- Both clients perform an online entitlement heartbeat every 10 seconds while protected processes remain active.
- IP recovery is an admin-only reset: it revokes the previous product/install key and binds a replacement to the current observed IP.
- The service must still be deployed and monitored; the repository itself is not an issuer.
