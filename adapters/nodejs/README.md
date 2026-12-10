# Doeakland Node.js adapter

**Status:** Supported in Doeakland 0.202 with ZipLang 0.3.0; requires the documented local runtime/toolchain.

- Upstream: https://github.com/nodejs/node
- Branch: https://github.com/nodejs/node/tree/main
- Local executable: `node` (must already be installed and on PATH)
- Invocation: `node -e <source>`
- ZipLang syntax: `calcutol:nodejs(code)`

ZipLang starts Node.js directly as a child process with shell execution disabled. It captures stdout/stderr, enforces a 30-second timeout, supports cancellation and kills the process tree on cancellation or output overflow. Source is limited to 64 KiB and each output stream to 1 MiB UTF-8.

Node.js code inherits the current user's OS permissions and is not sandboxed. No runtime is downloaded or installed automatically; run trusted code only.
