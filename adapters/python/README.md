# Doeakland Python adapter

**Status:** Supported in Doeakland 0.202 with ZipLang 0.3.1; requires the documented local Python runtime.

## Upstream and branch

- Repository: https://github.com/python/cpython
- Branch: https://github.com/python/cpython/tree/main
- Runtime: local `python` on Windows, local `python3` on Linux/macOS (fallback `python`).

## ZipLang invocation

```zl
calcutol:python("""
print("Hello")
""")
```

## Execution contract

- Starts the interpreter directly as a child process; does not invoke a shell.
- Passes source as one process argument after `-c`.
- Captures stdout and stderr.
- Stops the process tree when ZipLang cancellation is requested.
- Enforces a 30-second timeout.
- Limits source to 64 KiB and each stdout/stderr stream to 1 MiB of UTF-8 output.
- Requires a user-installed Python runtime on PATH; no runtime is downloaded automatically.
- Uses the current project as working directory.
- Python code has the current user's OS permissions. It can access files and network resources available to that user, so review code before running it.

The adapter invokes the installed runtime. The CPython source link is provenance/reference metadata, not a source-build or installation instruction.
