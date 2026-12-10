# Doeakland

**Doeakland is an independent, local-first programming language and ecosystem. Release 0.202 currently provides the adapter catalog, verified-library tooling, and Docker-backed sandbox CLI. The language grammar and runtime are being specified and implemented in stages; this PR records the proposed grammar and direct-runtime contract without claiming the complete language has shipped.

## What lives here

- `registry/languages.json` — machine-readable list of supported language runtimes and their upstream source repositories.
- `spec/adapter.schema.json` — schema for language adapter entries.
- `snippets/` — reusable source snippets and ZipLang examples, indexed by `snippets/index.json`.
- `adapters/` — integration notes and contracts for each runtime.
- `src/doeakland/` — Python 3.11+ CLI for verified libraries and Docker-backed sandbox execution.
- `docs/LIBRARIES.md` and `docs/SANDBOX.md` — library format and sandbox security contract.
- `docs/DOEAKLAND_LANGUAGE.md` — language vocabulary, proposed grammar, and direct-runtime contract.
- `docs/KEY_SYSTEM.md` — one-month product-scoped key, IP binding, renewal, and launcher contract.

## Language catalog

Doeakland 0.202's legacy adapter catalog publishes six `supported` entries for ZipLang's `calcutol` path: Python, Node.js, Java, C, C++, and Go. This is separate from Doeakland's direct-runtime proposal. The registry uses schema version 2 and declares release version `0.202` independently from its schema version. Each entry records its upstream repository and exact branch, local executable/toolchain names, no-shell process policy, timeout, cancellation, and manual-install requirement. See [registry/languages.json](registry/languages.json) and the per-language adapter notes under [adapters/](adapters/).

**Runtime contract:** ZipLang 0.3.1 consumes the six-language adapter catalog. Doeakland also provides a separate Docker-backed sandbox runner. The legacy ZipLang adapter path remains local child-process execution and is not sandboxed unless the Doeakland sandbox is explicitly used.

## Supported adapters

| Language | ZipLang call | Required local command | Upstream |
|---|---|---|---|
| Python | `calcutol:python(code)` | `python` / `python3` | [CPython](https://github.com/python/cpython/tree/main) |
| Node.js | `calcutol:nodejs(code)` | `node` | [Node.js](https://github.com/nodejs/node/tree/main) |
| Java | `calcutol:java(code)` | JDK 11+ `java` | [OpenJDK](https://github.com/openjdk/jdk/tree/master) |
| C | `calcutol:c(code)` | `gcc` / `clang` | [GCC](https://github.com/gcc-mirror/gcc/tree/master) |
| C++ | `calcutol:cpp(code)` | `g++` / `clang++` | [GCC](https://github.com/gcc-mirror/gcc/tree/master) |
| Go | `calcutol:go(code)` | `go` | [Go](https://github.com/golang/go/tree/master) |

All six adapters are marked `supported` in Doeakland 0.202 and require the matching local runtime/toolchain to be installed manually. See [the release contract](spec/RELEASE.md) and each adapter's implementation notes.

## Python adapter

| Item | Source |
|---|---|
| Upstream repository | https://github.com/python/cpython |
| Supported source branch | https://github.com/python/cpython/tree/main |
| Doeakland registry | [registry/languages.json](registry/languages.json) |
| Adapter notes | [adapters/python/README.md](adapters/python/README.md) |

ZipLang 0.3.1 syntax:

```zl
calcutol:python("""
print("Hello from Python")
""")
```

This calls a Python executable already installed on the user's machine. It does not download CPython or run code on a Doeakland server. ZipLang starts the runtime as a child process, captures output, supports cancellation, and enforces a 30-second limit. Foreign code inherits the current user's operating-system permissions; only trusted code should be run.

## Doeakland direct runtimes (proposed)

Doeakland source/runtime is intended to execute these languages directly, without ZipLang's calcutol adapter syntax:

| Language | File type | Runtime |
|---|---|---|
| Python | .py | Installed python / python3 |
| Batch | .bat / .cmd | Windows cmd.exe (Windows only) |
| PowerShell | .ps1 | pwsh or powershell.exe |

Example source-level proposal:

~~~doe
run python "scripts/task.py"
run batch "scripts/build.bat"
run powershell "scripts/deploy.ps1"
~~~

This direct-runtime path is separate from the six-language legacy adapter catalog above. It requires a Doeakland-scoped monthly key. Batch and PowerShell inherit the current user's OS permissions and are not a sandbox. The source grammar and runtime are proposed, not shipped as a complete stable implementation.

See [Doeakland language specification](docs/DOEAKLAND_LANGUAGE.md) and [monthly key contract](docs/KEY_SYSTEM.md).

## Use snippets

Browse `snippets/index.json`, then copy a snippet into your own project. Snippets are source examples, not auto-run install scripts.

## Design rules

1. Every language entry names its upstream repository **and exact branch URL**.
2. Runtime installation is opt-in and must never be silently triggered by importing a snippet.
3. Adapters use argument arrays rather than shell interpolation.
4. Adapters document OS support, runtime requirements, cancellation, output, timeout, and permissions.
5. The registry is data; it is not executable code and does not grant extra permissions.
6. Keep local execution and ZipLang ZIP creation usable offline.

Doeakland is an open-source language project and local toolchain. The current release does not yet claim a complete stable lexer/parser/runtime. The proposed direct-runtime set for Doeakland source is Python, Windows Batch, and PowerShell; see [the language specification](docs/DOEAKLAND_LANGUAGE.md).

## Consuming the registry from ZipLang

ZipLang looks for `.doeakland/registry/languages.json` in a project, or accepts an explicit `DOEAKLAND_REGISTRY_PATH`. The 0.3.0 runtime rejects unknown registry versions, experimental entries, provenance mismatches, changed argument templates, executable paths outside the allowlist, shell execution, and unsafe process policies. Python, Node.js, Java, C, C++, and Go use one process host; C and C++ compile in a temporary directory, and Go toolchain/module downloads are disabled.

To use the repository as a local catalog checkout after the registry is merged:

```sh
git clone https://github.com/idkshdcs/doeakland .doeakland
```

ZipLang does not fetch the registry or install language runtimes during program execution. Existing calcutol calls remain the no-monthly-key compatibility path. The intended policy is that standalone Doeakland product operations (language execution, direct runtimes, verified-library operations, and the Docker sandbox) require a Doeakland-scoped monthly entitlement. The production issuer and CLI enforcement are not wired yet, so this release does not yet enforce that policy. See [the key system contract](docs/KEY_SYSTEM.md).

## Doeakland language runtime

The first interpreter subset is available through the CLI:

```sh
doeakland check main.doe
doeakland run main.doe
```

Implemented in this increment: UTF-8 source, comments, typed `let` declarations, `ut`, `rit/re`, inclusive `riot` ranges, array-based `valo`, typed functions and `ret`, arrays, objects, imports constrained to the project root, `try/err`, and direct Python/Batch/PowerShell launch statements. The interpreter uses a lexer, parser, and AST evaluator; it does not translate Doeakland source into Python. The first version is a subset, not a claim that every planned language feature is complete. See [language implementation status](docs/DOEAKLAND_LANGUAGE.md).

## Doeakland CLI: libraries and sandbox

Install from this repository with Python 3.11+:

```sh
python -m pip install .
```

Create a library and verify its SHA-256 manifest:

```sh
doeakland library create ./src ./dist/example.dlib --name example --version 1.0.0
doeakland library verify ./dist/example.dlib
```

Run foreign-language source in the Docker sandbox (images must already be present locally):

```sh
doeakland sandbox run --language python ./main.py
doeakland sandbox run --language nodejs ./main.js
doeakland sandbox run --language java ./Main.java
doeakland sandbox run --language c ./main.c
doeakland sandbox run --language cpp ./main.cpp
doeakland sandbox run --language go ./main.go
```

The sandbox refuses to fall back to host execution. It disables networking, mounts source read-only, uses a read-only container root, drops Linux capabilities, applies memory/CPU/process/time limits, and requires preloaded images (`--pull=never`). See [the sandbox contract](docs/SANDBOX.md) and [library format](docs/LIBRARIES.md).


## Monthly key client (implementation status)

Doeakland now has a signed-entitlement **client verifier**:

```powershell
$env:DOEAKLAND_LICENSE_PUBLIC_KEY = "<base64 Ed25519 public key from the issuer>"
doeakland key install
doeakland key status
doeakland key remove
```

The install command prompts for the token without echoing it and stores it through the operating system credential-store backend. The verifier checks the Ed25519 signature, product scope, expiry, issue time, and local installation identifier. Language execution, library operations, and Docker sandbox execution require a valid installed Doeakland entitlement; `version`, `check`, and key-management bootstrap commands remain available.

**Deployment pending:** the repository now contains both the FastAPI issuer and a Cloudflare Workers + D1 issuer, including IP binding, admin-only issue/reset, revocation, and a five-minute active-session heartbeat. The Cloudflare Worker is not live until an account owner creates the D1 database, configures secrets, and deploys it. There is no self-service recovery UI; IP changes require maintainer reset. Do not describe real customer issuance as available before live deployment and end-to-end testing.


The key client now checks the deployed issuer before protected operations and repeats online validation every five minutes while a protected process remains active. The issuer rejects revoked keys, expired keys, product-scope mismatches, installation mismatches, and public-IP changes. A maintainer can use the reset operation with the canonical product repository URL to revoke the prior key and bind a replacement to the currently observed IP.
