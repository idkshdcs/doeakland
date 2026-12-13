# Deploying the product key issuer

## Recommended: Cloudflare Workers + D1 Free

This deployment needs no paid VPS, no custom domain, and no persistent VM. Cloudflare supplies HTTPS and a `workers.dev` URL; D1 stores key hashes and revocation state durably.

You still need to sign in to a Cloudflare account and perform the one-time resource creation/deploy. A GitHub push alone cannot create resources in someone else's Cloudflare account.

### 1. Install Wrangler and create the database

Install Node.js 20+ and run:

~~~bash
cd issuer
npm install --save-dev wrangler
npx wrangler login
npx wrangler d1 create product-key-issuer
~~~

Copy the returned database ID into `wrangler.toml`, replacing `REPLACE_WITH_D1_DATABASE_ID`. Keep the database name as `product-key-issuer`.

Apply the schema:

~~~bash
npx wrangler d1 migrations apply product-key-issuer --remote
~~~

### 2. Generate the Ed25519 key pair

Run once on a trusted computer. Keep the private output secret; the public output is safe to distribute.

~~~bash
python - <<'PY'
import base64
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
key = Ed25519PrivateKey.generate()
private = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
print("DOEAKLAND_ISSUER_PRIVATE_KEY=" + base64.b64encode(private).decode())
print("DOEAKLAND_ISSUER_PUBLIC_KEY=" + base64.b64encode(public).decode())
PY
~~~

### 3. Set secrets and deploy

Use the exact base64 values generated above. Wrangler prompts for each value:

~~~bash
npx wrangler secret put DOEAKLAND_ISSUER_PRIVATE_KEY
npx wrangler secret put DOEAKLAND_ISSUER_PUBLIC_KEY
npx wrangler secret put DOEAKLAND_ISSUER_ADMIN_TOKEN
npx wrangler deploy
~~~

For the admin token, generate a long random value and keep it only on the maintainer computer. Never place it in a customer installation, source file, or public CI variable.

The deployed base URL will look like:

~~~text
https://product-key-issuer.<your-cloudflare-subdomain>.workers.dev
~~~

Confirm deployment:

~~~bash
curl https://product-key-issuer.<your-cloudflare-subdomain>.workers.dev/health
curl https://product-key-issuer.<your-cloudflare-subdomain>.workers.dev/api/keys/public-key
~~~

### 4. Configure the clients

On the maintainer computer, set the issuer URL and admin secret:

~~~powershell
$env:PRODUCT_KEY_ISSUER_URL = "https://product-key-issuer.<your-cloudflare-subdomain>.workers.dev"
$env:PRODUCT_KEY_ISSUER_ADMIN_TOKEN = "<maintainer-only-admin-secret>"
~~~

On Doeakland client machines, set:

~~~powershell
$env:DOEAKLAND_LICENSE_ISSUER_URL = "https://product-key-issuer.<your-cloudflare-subdomain>.workers.dev"
$env:DOEAKLAND_LICENSE_PUBLIC_KEY = "<base64-public-key>"
~~~

ZipLang client machines need `PRODUCT_KEY_ISSUER_URL`. The public key is checked by Doeakland's local signature verifier; ZipLang verifies the signed token at the issuer.

### 5. Test locally

~~~bash
npm test
~~~

The Node test suite covers issue, verification, IP binding, reset/revocation, product scope, health, and public-key retrieval.

## Free-tier capacity and heartbeat

Cloudflare's published Workers Free limit is 100,000 requests/day. D1 Free includes 5 million rows read/day, 100,000 rows written/day, and 5 GB total storage. Both clients use a five-minute heartbeat: about 288 checks per continuously running installation per day. The Worker request quota is the likely first limit, with a theoretical ceiling of about 347 always-running installations if all requests were heartbeats; actual capacity is lower because other account Worker traffic shares the quota.

Exceeding a free daily quota causes requests or database queries to fail until the quota resets. Protected clients fail closed. This is a zero-cost early deployment, not an uptime guarantee. Check the Cloudflare dashboard for actual usage.

## FastAPI alternative (local or self-hosted)

The original FastAPI service remains in `app.py`. For local development:

~~~bash
python -m pip install -r ../requirements-issuer.txt
export DOEAKLAND_ISSUER_PRIVATE_KEY='...'
export DOEAKLAND_ISSUER_ADMIN_TOKEN='a-long-random-admin-secret'
export DOEAKLAND_ISSUER_DB='./issuer.sqlite3'
uvicorn app:app --host 127.0.0.1 --port 8080
~~~

Do not use SQLite on an ephemeral hosting filesystem. For a server deployment, use persistent storage and HTTPS.

## API

- `GET /health`
- `GET /api/keys/public-key`
- `POST /api/keys/issue` (requires `X-Issuer-Admin`)
- `POST /api/keys/reset` (requires `X-Issuer-Admin`; revokes previous key for same product/install)
- `POST /api/keys/verify` (checks signature, product, installation ID, current IP, expiry, and revocation)

Issue JSON example:

~~~json
{"product":"doeakland","repository_url":"https://github.com/idkshdcs/doeakland","installation_id":"<stable-installation-id>"}
~~~

ZipLang scope requires the exact ZipLang repository URL. A key lasts 30 days. Issue/reset are admin-only. Cloudflare Worker uses the edge-provided `CF-Connecting-IP` header and does not trust arbitrary forwarded headers.


## Security controls and rate limits

The Worker applies Cloudflare edge rate limits before parsing or verifying requests:

- Issue/reset: 5 requests per client IP per minute.
- Issue/reset: 3 requests per product + installation ID per minute.
- Verify and public-key retrieval: 30 requests per client IP per minute.
- JSON request bodies are streamed and capped at 16 KiB.

Excess requests receive HTTP `429` with `Retry-After: 60`. Missing or unavailable rate-limit bindings fail closed with HTTP `503`. Configure these bindings from `wrangler.toml`; use Wrangler 4.36.0 or newer.

**Rate-limit accuracy caveat:** Cloudflare's Workers Rate Limiting API is approximate and maintains counters per Cloudflare location. It reduces automated abuse but is not a strict global quota. A strict global issuance quota requires a single strongly consistent counter, such as a Durable Object. See [SECURITY.md](SECURITY.md) for the complete policy and limitations.
