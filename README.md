# Doeakland

**Doeakland 0.202 is the versioned home repository for supported language integrations, adapter metadata, and reusable code snippets.** It is the catalog and shared source of truth for the Doeakland ecosystem; tools such as ZipLang can consume its manifests without making Doeakland a cloud runtime.

## What lives here

- `registry/languages.json` — machine-readable list of supported language runtimes and their upstream source repositories.
- `spec/adapter.schema.json` — schema for language adapter entries.
- `snippets/` — reusable source snippets and ZipLang examples, indexed by `snippets/index.json`.
- `adapters/` — integration notes and contracts for each runtime.

## Language catalog

Doeakland 0.202 publishes six `supported` adapters: Python, Node.js, Java, C, C++, and Go. The registry uses schema version 2 and declares release version `0.202` independently from its schema version. Each entry records its upstream repository and exact branch, local executable/toolchain names, no-shell process policy, timeout, cancellation, and manual-install requirement. See [registry/languages.json](registry/languages.json) and the per-language adapter notes under [adapters/](adapters/).

**Runtime contract:** ZipLang 0.3.0 consumes this versioned registry and routes all six languages through one adapter execution host. Each adapter requires a user-installed runtime/toolchain, uses a no-shell process contract, and inherits the user's OS permissions; it is not a sandbox.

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

ZipLang 0.3.0 syntax:

```zl
calcutol:python("""
print("Hello from Python")
""")
```

This calls a Python executable already installed on the user's machine. It does not download CPython or run code on a Doeakland server. ZipLang starts the runtime as a child process, captures output, supports cancellation, and enforces a 30-second limit. Foreign code inherits the current user's operating-system permissions; only trusted code should be run.

## Use snippets

Browse `snippets/index.json`, then copy a snippet into your own project. Snippets are source examples, not auto-run install scripts.

## Design rules

1. Every language entry names its upstream repository **and exact branch URL**.
2. Runtime installation is opt-in and must never be silently triggered by importing a snippet.
3. Adapters use argument arrays rather than shell interpolation.
4. Adapters document OS support, runtime requirements, cancellation, output, timeout, and permissions.
5. The registry is data; it is not executable code and does not grant extra permissions.
6. Keep local execution and ZipLang ZIP creation usable offline.

Doeakland is open-source metadata and snippets. It is not a paid API, online code runner, or replacement for the language's upstream project.

## Consuming the registry from ZipLang

ZipLang looks for `.doeakland/registry/languages.json` in a project, or accepts an explicit `DOEAKLAND_REGISTRY_PATH`. The 0.3.0 runtime rejects unknown registry versions, experimental entries, provenance mismatches, changed argument templates, executable paths outside the allowlist, shell execution, and unsafe process policies. Python, Node.js, Java, C, C++, and Go use one process host; C and C++ compile in a temporary directory, and Go toolchain/module downloads are disabled.

To use the repository as a local catalog checkout after the registry is merged:

```sh
git clone https://github.com/idkshdcs/doeakland .doeakland
```

ZipLang does not fetch the registry or install language runtimes during program execution; local projects remain offline-capable.
