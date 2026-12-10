# Product monthly-key system

**Implementation status:** client and issuer API source are implemented. The issuer is not yet deployed; production key issuance is unavailable until an HTTPS host and secrets are configured.

## Product separation

A token is scoped to exactly one product:
- `ziplang`: ZipLang-native runtime, projects, Workspace, and ZIP features.
- `doeakland`: Doeakland language, libraries, Docker sandbox, and direct-runtime features.

A token for one product never authorizes the other. Existing legacy `calcutol:<language>(...)` adapter execution remains the explicit no-key exception. In ZipLang, the exemption applies to execution of a source file containing legacy adapter calls; `pack`, `build`, ZIP, Workspace, package and other protected operations still require ZipLang entitlement.

## Issuer implementation

The FastAPI service is in `issuer/app.py`. It provides:
- `GET /health`
- `GET /api/keys/public-key`
- `POST /api/keys/issue` (maintainer admin credential required)
- `POST /api/keys/reset` (maintainer admin credential required; revokes the previous product/installation key)
- `POST /api/keys/verify` (checks signature, product, installation ID, current observed IP, expiry and revocation)

The issuer signs Ed25519 claims and stores token hashes/revocation state in SQLite. Lifetime is 30 days from server issuance. The exact repository URL must match the selected product scope:
- `https://github.com/idkshdcs/ziplang`
- `https://github.com/idkshdcs/doeakland`

Issuance and reset are admin-only. The admin secret must never be shipped in a customer CLI. See [issuer deployment instructions](../issuer/README.md).

## Binding and recovery

The issuer binds each token to the OS installation ID supplied by the client and the public IP observed by the issuer. Forwarded IP headers are trusted only from proxy IPs explicitly listed in `ISSUER_TRUSTED_PROXY_IPS`.

An IP change causes verification to fail. Recovery is an explicit maintainer reset using the canonical repository URL; reset revokes the old token and binds a new token to the currently observed IP. This currently requires maintainer intervention; there is no self-service recovery UI.

## Expiry and online heartbeat

Both clients verify online before protected operations and repeat verification every 10 seconds while a protected process remains active. A failed heartbeat terminates the protected process. Expired, revoked, wrong-product, wrong-installation, and wrong-IP keys are rejected.

**Offline mode is not implemented.** Although the token carries a signed expiry, the current clients require the issuer to validate revocation and IP binding on each protected command/heartbeat. They fail closed if the issuer cannot be reached. A future offline mode would need an explicit policy and would be unable to observe revocation or IP changes while disconnected.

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

Issuer host:
- `DOEAKLAND_ISSUER_PRIVATE_KEY`: base64-encoded DER PKCS#8 Ed25519 private key.
- `DOEAKLAND_ISSUER_ADMIN_TOKEN`: long random maintainer secret.
- `DOEAKLAND_ISSUER_DB`: persistent SQLite database path.
- `ISSUER_TRUSTED_PROXY_IPS`: optional comma-separated trusted proxy peer IPs.

ZipLang client/maintainer:
- `PRODUCT_KEY_ISSUER_URL`: deployed HTTPS issuer base URL.
- `PRODUCT_KEY_ISSUER_ADMIN_TOKEN`: maintainer-only copy of the issuer admin secret, used only for create/reset.

Doeakland client:
- `DOEAKLAND_LICENSE_ISSUER_URL`: deployed HTTPS issuer base URL.
- `DOEAKLAND_LICENSE_PUBLIC_KEY`: base64 raw Ed25519 public key returned by `/api/keys/public-key`.

Never commit private signing keys or admin secrets.

## Launcher

`summer.cmd` opens a persistent CMD session and checks ZipLang and Doeakland key status through their official CLIs. It is a launcher, not a trust authority. The issuer and client libraries perform validation.

## Production gate

Before calling the system production-ready:
1. Deploy the issuer behind HTTPS and configure persistent storage/secrets.
2. Test issue, reset, revocation, product separation, installation binding and IP changes on real Windows devices.
3. Monitor issuer availability, database backups, signing-key rotation and audit events.
4. Add a documented self-service or support-based recovery process.
5. Decide whether offline use is required; current behavior is online-only.
