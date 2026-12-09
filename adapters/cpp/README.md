# Doeakland C++ adapter

**Status:** Experimental registry contract; ZipLang runtime integration is pending review.

- Upstream/toolchain source: https://github.com/gcc-mirror/gcc
- Branch: https://github.com/gcc-mirror/gcc/tree/master
- Local compiler: `g++` or `clang++` (must already be installed and on PATH)
- Execution contract: compile a temporary `.cpp` source with C++20 support, then run the resulting executable directly.

ZipLang syntax target: `calcutol:cpp(code)`.

The future host must use argument arrays, disable shell execution, keep source and output paths inside a private temporary directory, and clean up on every exit path. Compilation and execution share a 30-second overall limit, cancellation, and bounded stdout/stderr. Native code inherits the current user's OS permissions and is not sandboxed. No compiler download or automatic installation is permitted.
