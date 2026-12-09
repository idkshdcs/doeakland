# Doeakland Java adapter

**Status:** Experimental; implemented by ZipLang's local v0.3 runtime host.

- Upstream: https://github.com/openjdk/jdk
- Branch: https://github.com/openjdk/jdk/tree/master
- Local runtime: `java` from JDK 11+ (must already be installed and on PATH)
- Invocation: `java <temporary .java source file>`
- ZipLang syntax: `calcutol:java(code)`

ZipLang writes source to a temporary `Main.java` file and uses Java source-file mode. If a public class is declared, its name must be `Main`. The temporary directory is removed after success, failure, timeout, or cancellation.

The host disables shell execution, captures stdout/stderr, enforces a 30-second timeout, supports cancellation, limits source to 64 KiB and each output stream to 1 MiB UTF-8. Java code inherits the current user's OS permissions and is not sandboxed. No runtime is downloaded or installed automatically.
