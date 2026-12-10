# Changelog

## Unreleased — initial language runtime

- Add a real Doeakland lexer, parser, AST evaluator, and CLI `run` / `check` commands for the initial documented language subset.
- Add tests for variables, output, conditions, loops, functions, arrays, objects, and error handling.
- Keep the monthly key issuer and enforcement explicitly incomplete; the key contract is documented but no production issuer is shipped.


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
