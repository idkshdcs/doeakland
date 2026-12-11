# Doeakland sandbox

Doeakland's foreign-language runner uses Docker as a mandatory isolation boundary. Supported language images are Python, Node.js, Java, C, C++, and Go. It does not fall back to launching code directly on the host.

## Invocation

```sh
doeakland sandbox run --language python ./main.py
doeakland sandbox run --language nodejs ./main.js
doeakland sandbox run --language java ./Main.java
doeakland sandbox run --language c ./main.c
doeakland sandbox run --language cpp ./main.cpp
doeakland sandbox run --language go ./main.go
```

Images must already exist locally. Doeakland uses `docker run --pull=never`; it never downloads images or language runtimes implicitly.

## Enforced container policy

- No network (`--network=none`).
- Read-only container root filesystem; only a bounded temporary filesystem is writable.
- Input source is mounted read-only as one file.
- 256 MiB memory, one CPU, 64 process limit, 128 MiB temporary filesystem.
- All Linux capabilities dropped; `no-new-privileges`; non-root UID.
- 1–60 second wall-clock timeout; stdout and stderr are streamed into bounded 1 MiB buffers, and the container is stopped if either stream exceeds its limit.
- Go toolchain/module downloads disabled.

The sandbox is only as strong as the host's Docker daemon, kernel, and container runtime configuration. Do not expose an unauthenticated Docker socket to untrusted users. This is defense-in-depth, not a formal proof against container escapes. C/C++ compilation occurs inside the container. No shell is invoked on the host; the C/C++ image's fixed in-container command is not derived from source text.

## Runtime prerequisites

- Python 3.11+ to run the Doeakland CLI.
- Docker Engine or Docker Desktop running.
- Preloaded images: `python:3.13-alpine`, `node:22-alpine`, `eclipse-temurin:21-jdk-alpine`, `gcc:14`, and `golang:1.24-alpine`.

Pull images explicitly as a separate administrator-controlled setup step. The sandbox command itself always refuses to pull.


## Doeakland monthly entitlement

The Docker sandbox is a Doeakland feature and is protected by a valid Doeakland-scoped monthly key. The authentication/bootstrap commands (help, createkey, resetkey, and auth status) remain available without a key so a user can recover access. This entitlement check is separate from Docker's isolation policy; a valid key does not make untrusted code safe.

The direct Doeakland Batch and PowerShell runtimes are not supported by this Docker sandbox. They execute through the installed Windows command/PowerShell hosts and inherit the user's permissions. Do not treat them as isolated containers.
