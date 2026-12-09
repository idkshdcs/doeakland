# Doeakland Go adapter

**Status:** Experimental registry contract; ZipLang runtime integration is pending review.

- Upstream: https://github.com/golang/go
- Branch: https://github.com/golang/go/tree/master
- Local executable: `go` (must already be installed and on PATH)
- Invocation contract: `go run <temporary .go source file>`

ZipLang syntax target: `calcutol:go(code)`.

The future host must create a temporary source file, invoke Go directly without a shell, and clean up on success, failure, timeout, or cancellation. It must enforce bounded stdout/stderr and a 30-second timeout. Go code inherits the current user's OS permissions. No runtime download or automatic installation is permitted.
