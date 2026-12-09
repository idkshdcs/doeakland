# Doeakland Java adapter

**Status:** Experimental registry contract; ZipLang runtime integration is pending review.

- Upstream: https://github.com/openjdk/jdk
- Branch: https://github.com/openjdk/jdk/tree/master
- Local executable: `java` (Java 11+ source-file mode; must already be installed and on PATH)
- Invocation contract: `java --source <temporary .java source file>`

ZipLang syntax target: `calcutol:java(code)`.

The future host must create a uniquely named temporary source file, execute Java source-file mode without a shell, and clean up the temporary file on success, failure, timeout, or cancellation. It must enforce bounded stdout/stderr and a 30-second timeout. Java code inherits the current user's OS permissions. No runtime download or automatic installation is permitted.
