# Monthly key and launcher contract

**Status:** design specification; no production token issuer, verification service, or renewal endpoint is shipped by this document.

## Product scopes

A key is issued for exactly one product:
- zipland (ZipLang product scope; authorizes ZipLang-native features)
- doeakland (Doeakland product scope; authorizes Doeakland language, library, sandbox, and direct-runtime features)

The authentication bootstrap itself remains available without a key: help, createkey, resetkey, and auth status. A key from one product must never authorize the other.

A key issued for one product must never authorize the other. A ZipLang key gates ZipLang-native CLI/runtime, project, Workspace, and ZIP features; the existing legacy calcutol adapter calls are the explicit no-key exception. A Doeakland key gates Doeakland language, library, sandbox, and direct-runtime features. The CLI accepts one selector per issuance request:

~~~cmd
createkey --zipland
createkey --doeakland
~~~

Supplying both selectors, neither selector, or an unknown selector is an error.

## Machine and IP binding

At issuance, the service records the public IP address observed by the service and binds the entitlement to the requesting installation identity. A local/private address such as 192.168.x.x is not a globally useful identity. IP is a binding signal, not a cryptographic secret.

Because public IPs can change (mobile networks, VPNs, ISP reassignment), an IP mismatch must enter an explicit rebind/recovery flow. It must not silently issue a second active key. The service must rate-limit rebinds and retain an auditable revocation record. The exact device identity mechanism and recovery policy remain a release gate; a copied text token alone is not sufficient proof of device ownership.

## Lifetime and expiry

- Lifetime: one calendar month from server issuance time (the service must define month arithmetic and UTC handling).
- On application startup, validate protected entitlements before enabling protected features.
- While a protected session is active, refresh/expiry enforcement must stop protected operations no later than 10 seconds after the entitlement expires.
- Expiry must never delete projects, source files, libraries, or user data.
- ZipLang's legacy calcutol path is outside the Doeakland token gate.
- Offline behavior must be explicit: a signed local entitlement can be checked offline until its embedded expiry, so installed local features remain usable without a network connection while the key is valid. Offline clients cannot learn about a new revocation or IP rebind until reconnecting. No unlimited offline grace period is allowed by default.

## Renewal command

The proposed reset syntax is:

~~~cmd
resetkey --cd https://github.com/idkshdcs/ziplang
resetkey --cd https://github.com/idkshdcs/doeakland
~~~

Only those two canonical repository URLs (and their documented canonical forms) are accepted. The URL selects the product scope; it is not a command to execute arbitrary repository contents. The client contacts the trusted key service, authenticates the existing installation/recovery identity, requests a replacement, verifies the signed response, stores it atomically, and only then retires the old local credential. A failed network request must not destroy the last credential before its expiry.

The GitHub repository is a product identity/reference, not the issuer. Never download and execute a script from a branch or PR to mint a key. Pin trusted release metadata and verify signatures before updating any client component.

## Token display, storage, and verification

At initial issuance and successful reset, show the plaintext token once in the CMD output so the user can copy it. Save the credential immediately in the protected OS credential store. Do not write it to shell history, log files, source code, or project folders, and never display it again through status commands. Redact it from errors and diagnostics.



- Use a signed, short, opaque credential; never store the plaintext key in source code, Git, project ZIPs, logs, or command history.
- Prefer Windows Credential Manager / DPAPI on Windows and the platform credential store elsewhere.
- Verify signature, issuer, audience/product scope, installation binding, issued-at, not-before, and expiry.
- Use UTC timestamps and protect against local clock rollback where possible.
- Redact credentials from all output and diagnostics.
- Server-side issuance, renewal, revocation, rate limits, audit events, key rotation, and recovery must be implemented before production use.

## summer.cmd launcher

The primary ZipLang repository includes summer.cmd as a double-clickable Windows entry point. It opens a separate persistent CMD window and detects whether the ZipLang CLI is on PATH. This first shell-launcher version does not validate keys; auth status and cryptographic checks must be connected after the trusted issuer and CLI auth commands exist.

The launcher must:
1. Resolve its own directory safely (spaces and non-ASCII paths included).
2. Locate a supported ZipLang/Doeakland installation without changing the user's working directory unexpectedly.
3. Read the protected local credential through the official CLI/credential-store API, not by trusting a plaintext file's presence.
4. Show which product scope is active and the expiry date, never print the secret.
5. Invoke the trusted CLI and return its exit code.
6. Fail closed for protected Doeakland features if the credential is missing, invalid, expired, or has the wrong product scope.
7. Leave legacy ZipLang calcutol calls available without a Doeakland key.
8. Never download and execute unverified code.

The launcher is not an authentication system. The CLI and issuer perform cryptographic validation. Until the issuer and CLI auth commands exist, summer.cmd must not be advertised as a working key validator.

## Required commands and outcomes

| Command | Expected behavior |
|---|---|
| createkey --zipland | Request a ZipLang-scoped one-month key |
| createkey --doeakland | Request a Doeakland-scoped one-month key |
| resetkey --cd <canonical-repo-url> | Renew/reissue only the selected product key |
| ziplang auth status | Show scope, validity, expiry, and binding status without revealing the key |
| doeakland auth status | Same status contract for Doeakland |

The commands above are the required interface, not a claim that all command handlers or the remote service are already implemented.


## Implementation status — 2026-12-10

Implemented in the Doeakland CLI:
- Ed25519 signature verification using the issuer public key supplied through `DOEAKLAND_LICENSE_PUBLIC_KEY` (base64-encoded raw 32-byte public key).
- Claims checked: `product=doeakland`, integer `iat`, integer future `exp`, and `installation_id` matching the local OS installation identifier.
- Key installation uses a hidden terminal prompt and the OS credential store via Python `keyring`; status never prints the token.
- Protected commands: `run`, `library create`, `library verify`, and `sandbox run`.

Still pending before production support:
- Hosted issuer API, private signing-key custody, issuance, one-month expiry policy, and `resetkey --cd` repository validation.
- Public-IP binding and explicit recovery/rebinding workflow.
- Active-process entitlement refresh/enforcement within 10 seconds of expiry.
- Equivalent independent ZipLang-scope verifier and launcher integration.
- Deployment, end-to-end tests, and operational monitoring.

A local verifier without a deployed issuer is not a complete licensing system. Never put the Ed25519 private signing key in either public repository or ship it with a CLI.
