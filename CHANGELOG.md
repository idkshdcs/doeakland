# Changelog

## 0.202 — 2026-12-10

- Publish registry schema version 2 and explicit Doeakland release version 0.202.
- Align all six supported adapter contracts with ZipLang 0.3.1, including complete registry verification and strict ZIP integrity support.
- Promote Python, Node.js, Java, C, C++, and Go adapter contracts to `supported`.
- Pin each adapter's upstream repository, branch, ZipLang syntax, local executable allowlist, and fixed process argument contract.
- Require manual runtime installation, no-shell execution, bounded timeout, stdout/stderr capture, cancellation, and explicit user-permission inheritance.
- Add a registry-level JSON Schema and strengthen validation for the six supported runtime invocation contracts.
- Keep Doeakland as a local metadata/snippet distribution; it does not host or download language runtimes.
