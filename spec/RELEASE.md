# Doeakland release contract

- Release version: `0.202` (stored in `VERSION` and `registry/languages.json`).
- Registry schema version: `2` (independent of the product release version).
- Supported adapters: Python, Node.js, Java, C, C++, and Go.
- Minimum ZipLang runtime: `0.3.0`.
- Runtime execution is local-only, no-shell, manually installed, cancellable, timeout-bounded, and inherits the current user's OS permissions. The registry fixes source transport per language, limits source to 64 KiB and each stdout/stderr stream to 1 MiB UTF-8, and sets the working directory to the project.
- A registry status of `supported` means the adapter contract is implemented and validated by the paired ZipLang runtime. It does not mean foreign code is sandboxed or that every arbitrary third-party library is bundled.
- Consumers must reject unsupported schema versions and must not silently downgrade an unknown adapter contract.
