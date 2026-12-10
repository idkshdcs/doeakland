# Doeakland Go adapter

**Status:** Supported in Doeakland 0.202 with ZipLang 0.3.1; requires the documented local runtime/toolchain.

- Upstream: https://github.com/golang/go
- Branch: https://github.com/golang/go/tree/master
- Local executable: `go` (must already be installed and on PATH)
- Invocation: `go run <temporary .go source file>`
- ZipLang syntax: `calcutol:go(code)`

ZipLang writes source to a temporary `.go` file and invokes Go directly without a shell. The host sets `GOTOOLCHAIN=local`, `GOPROXY=off`, and `GOSUMDB=off` so the Go command cannot download toolchains or modules implicitly. External dependencies must already be available in the local module cache.

The host enforces a 30-second timeout, supports cancellation, captures stdout/stderr, limits source to 64 KiB and each output stream to 1 MiB UTF-8, and cleans up the temporary source directory. Go code inherits the current user's OS permissions and is not sandboxed. No runtime is downloaded or installed automatically.
