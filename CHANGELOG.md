# Changelog

## Unreleased — language and monthly key specification

- Record the proposed Doeakland grammar for variables, types, conditions, loops, functions, arrays, objects, imports, and error handling.
- Specify direct Python, Windows Batch, and PowerShell runtime behavior separately from ZipLang's legacy calcutol adapters.
- Document product-scoped one-month keys, public-IP/installation binding, resetkey flow, 10-second expiry enforcement, and summer.cmd launcher requirements.
- These are design contracts; the complete language runtime and production key issuer are not claimed as shipped.


## 0.202 — 2026-12-10

- Add an installable Doeakland CLI package with create/verify support for SHA-256 manifested libraries.
- Add Docker-backed sandbox execution for Python, Node.js, Java, C, C++, and Go with network isolation, read-only source/root filesystem, dropped capabilities, and resource/time limits.
- Add library integrity and tamper-detection tests plus sandbox/library documentation.

- Publish registry schema version 2 and explicit Doeakland release version 0.202.
- Align all six supported adapter contracts with ZipLang 0.3.1, including complete registry verification and strict ZIP integrity support.
- Promote Python, Node.js, Java, C, C++, and Go adapter contracts to `supported`.
- Pin each adapter's upstream repository, branch, ZipLang syntax, local executable allowlist, and fixed process argument contract.
- Require manual runtime installation, no-shell execution, bounded timeout, stdout/stderr capture, cancellation, and explicit user-permission inheritance.
- Add a registry-level JSON Schema and strengthen validation for the six supported runtime invocation contracts.
- Keep Doeakland as a local metadata/snippet distribution; it does not host or download language runtimes.
