# Doeakland C++ adapter

**Status:** Supported in Doeakland 0.202 with ZipLang 0.3.1; requires the documented local runtime/toolchain.

- Upstream/toolchain source: https://github.com/gcc-mirror/gcc
- Branch: https://github.com/gcc-mirror/gcc/tree/master
- Local compiler: `g++` or `clang++` with C++20 support (must already be installed and on PATH)
- ZipLang syntax: `calcutol:cpp(code)`

ZipLang writes source to a private temporary `.cpp` file, compiles it with `-std=c++20` to a temporary executable using a fixed argument array, then runs that executable directly. The temporary directory is cleaned up after success, failure, timeout, or cancellation.

Compilation and execution share a 30-second overall limit. Shell execution is disabled; stdout/stderr are captured, source is limited to 64 KiB and each output stream to 1 MiB UTF-8. Native code inherits the current user's OS permissions and is not sandboxed. No compiler is downloaded or installed automatically.
