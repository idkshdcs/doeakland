# Doeakland Node.js adapter

**Status:** Experimental registry contract; ZipLang runtime integration is pending review.

- Upstream: https://github.com/nodejs/node
- Branch: https://github.com/nodejs/node/tree/main
- Local executable: `node` (must already be installed and on PATH)
- Invocation contract: `node -e <source>`

ZipLang syntax target: `calcutol:nodejs(code)`.

The future host must use a direct child process with shell execution disabled, bounded stdout/stderr, cancellation, a 30-second timeout, and the project directory as working directory. Node.js code inherits the current user's OS permissions. No runtime download or automatic installation is permitted.
