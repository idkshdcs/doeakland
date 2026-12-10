# Product monthly-key system

**Implementation status:** issuer implementations are available in this repository. The Cloudflare Workers + D1 deployment is ready to configure, but it is **not live until an account owner creates the D1 database, sets secrets, and deploys it**.

## Product separation

A token is scoped to exactly one product:
- `ziplang`: ZipLang-native runtime, projects, Workspace, and ZIP features.
- `doeakland`: Doeakland language, libraries, Docker sandbox, and direct-runtime features.

A token for one product never authorizes the other. Existing legacy `calcutol:<language>(...)` adapter execution remains the explicit no-key exception. In ZipLang, the exemption applies to execution of a source file containing legacy adapter calls; `pack`, `build`, ZIP, Workspace, package and other protected operations still require ZipLang entitlement.

## Issuer options

The recommended zero-cost deployment is **Cloudflare Workers + D1 Free**:
- Worker: `issuer/worker.js`, HTTPS on a `workers.dev` hostname.
- Durable license and revocation records: Cloudflare D1.
- Ed25519 signatures: Web Crypto API.
- D1 migration: `issuer/migrations/0001_create_licenses.sql`.
- Deployment configuration: `issuer/wrangler.toml`.

The original FastAPI + SQLite implementation remains available for local development or a separately managed server. Do not deploy its SQLite file on an ephemeral filesystem.

## Cloudflare deployment

See [issuer/README.md](../issuer/README.md) for the exact zero-cost setup. No paid VPS or custom domain is required. A Cloudflare account and a one-time manual deploy are still required; this repository cannot create resources inside an account without its owner authorizing access.

The Worker exposes:
- `GET /health`
- `GET /api/keys/public-key`
- `POST /api/keys/issue` (maintainer admin credential required)
- `POST /api/keys/reset` (maintainer admin credential required; revokes the previous product/installation key)
- `POST /api/keys/verify` (checks signature, product, installation ID, current observed IP, expiry and revocation)

Issuance/reset are atomic in D1: existing active keys for the same product and installation are revoked before the replacement is inserted. The Worker reads the client IP from Cloudflare's `CF-Connecting-IP` edge header; it does not trust arbitrary `X-Forwarded-For` values.

## Binding and recovery

The issuer binds each token to the OS installation ID supplied by the client and the public IP observed by the issuer. An IP change causes verification to fail. Recovery is an explicit maintainer reset using the canonical repository URL; reset revokes the old token and binds a new token to the currently observed IP. This currently requires maintainer intervention; there is no self-service recovery UI.

## Expiry and online heartbeat

Tokens last 30 days. Both clients verify online before protected operations and repeat verification every **5 minutes** while a protected process remains active. This replaces the previous 10-second interval to make the free hosting quota practical. A revocation or IP change can therefore take up to approximately 5 minutes to stop an already-running protected process; new protected commands still verify immediately. A failed heartbeat terminates the protected process.

**Offline mode is not implemented.** The current clients require the issuer to validate revocation and IP binding on each protected command/heartbeat. They fail closed if the issuer cannot be reached. A future offline mode would need an explicit policy and could not observe revocation or IP changes while disconnected.

## Cloudflare Free quota planning

Cloudflare's published Workers Free allowance is 100,000 Worker requests per day. D1 Free includes 5 million rows read/day, 100,000 rows written/day, and 5 GB total storage. With one indexed license lookup per heartbeat, a continuously active installation produces about 288 heartbeat requests/day at a five-minute interval. The theoretical Worker-only ceiling is roughly 347 continuously active installations if every request were a heartbeat; real capacity is lower because issue/status/other requests and any other Workers on the account share quota. D1 reads are expected to be the less restrictive limit for this indexed lookup pattern.

If a daily free quota is exceeded, Cloudflare rejects further usage until the quota resets. The issuer therefore remains online-only and fail-closed; free hosting is suitable for an early/small deployment, not an availability guarantee. Monitor Workers and D1 usage in the Cloudflare dashboard.

## Client commands

Maintainer commands (run only on a trusted maintainer machine with the admin secret configured):

~~~cmd
createkey --zipland
createkey --doeakland
resetkey --cd https://github.com/idkshdcs/ziplang
resetkey --cd https://github.com/idkshdcs/doeakland
~~~

`createkey` issues and displays a token once. ZipLang keys are stored in the ZipLang credential store on the issuing machine. Doeakland keys must be installed through the Doeakland CLI.

End-user commands:

~~~cmd
ziplang key install
ziplang key status
ziplang key remove

doeakland key install
doeakland key status
doeakland key remove
~~~

Status output never reveals the token. ZipLang uses Windows Credential Manager on Windows and a user-only credential file on Unix. Doeakland uses Python `keyring`.

## Required environment

Issuer secrets:
- `DOEAKLAND_ISSUER_PRIVATE_KEY`: base64-encoded DER PKCS#8 Ed25519 private key.
- `DOEAKLAND_ISSUER_PUBLIC_KEY`: base64-encoded raw 32-byte Ed25519 public key.
- `DOEAKLAND_ISSUER_ADMIN_TOKEN`: long random maintainer secret.

ZipLang client/maintainer:
- `PRODUCT_KEY_ISSUER_URL`: deployed HTTPS issuer base URL.
- `PRODUCT_KEY_ISSUER_ADMIN_TOKEN`: maintainer-only copy of the issuer admin secret, used only for create/reset.

Doeakland client:
- `DOEAKLAND_LICENSE_ISSUER_URL`: deployed HTTPS issuer base URL.
- `DOEAKLAND_LICENSE_PUBLIC_KEY`: base64 raw Ed25519 public key returned by `/api/keys/public-key`.

Never commit private signing keys or admin secrets.

## Production gate

Before calling the system production-ready:
1. Create the Cloudflare D1 database, apply migrations, configure secrets, and deploy the Worker.
2. Test issue, reset, revocation, product separation, installation binding and IP changes on real Windows devices.
3. Monitor Worker request and D1 row quotas, availability, database backups, signing-key rotation and audit events.
4. Add a documented self-service or support-based recovery process.
5. Decide whether offline use is required; current behavior is online-only.
