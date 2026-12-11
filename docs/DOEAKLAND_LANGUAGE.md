# Doeakland Language Specification (proposal for review)

**Repository release:** 0.202 (unchanged by this specification PR)  
**Status:** initial interpreter subset implemented on main; grammar and full language remain under staged development.

Doeakland is an independent language. It is not Python syntax, not a ZipLang dialect, and not merely the adapter catalog. ZipLang keeps its own .zl syntax and existing calcutol spelling. A ZipLang project may opt into Doeakland source/runtime features through the authenticated integration described in KEY_SYSTEM.md.

## 1. Language-wide rules

- Every reserved word introduced for Doeakland is at most **five letters**.
- Identifiers use letters, digits, and underscores, and may end in the established -ru suffix. The hyphen is allowed only as the final suffix separator.
- Source is UTF-8. Braces delimit blocks.
- Strings use double quotes and support escaped quote, backslash, newline, carriage return, and tab.
- Comments begin with # and continue to the end of the line.
- Expressions use conventional precedence: unary, multiplicative, additive, comparison, equality, logical AND, logical OR. Logical AND/OR require boolean operands and short-circuit from left to right.
- A semicolon is optional between complete statements on separate lines; inside a single line it separates statements.
- Diagnostics include file, line, column, and a stable diagnostic code.
- Implement a real Doeakland lexer/parser. Do not translate source by regex replacement into Python or ZipLang.

## 2. Accepted vocabulary

| Word / form | Meaning | Status |
|---|---|---|
| ut | Output / print | Accepted |
| rit | Conditional branch | Accepted |
| re | Alternative branch paired with rit | Accepted |
| valo | General iteration loop | Accepted; grammar proposed below |
| riot | Numeric count/range loop | Accepted; grammar proposed below |
| -ru | Identifier suffix | Accepted |
| let | Variable declaration | Approved |
| num | Number type | Approved |
| str | String type | Approved |
| bool | Boolean type | Approved |
| fun | Function declaration | Approved |
| ret | Return from function | Approved |
| arr | Array type / constructor | Approved |
| obj | Object type / constructor | Approved |
| imp | Import a module | Approved |
| try | Start an error-handling region | Approved |
| err | Error handler / binding | Approved |
| run | Invoke a Doeakland-managed language runtime | Proposed; requires review |
| in | Introduce a collection in a valo loop | Proposed syntax marker |
| step | Set an explicit riot increment | Proposed syntax marker |

The earlier r input/output idea remains unresolved and is not a keyword. ut means output only; it does not read standard input.

## 3. Proposed grammar and examples

The forms below are the proposed parser contract for this PR. They are intentionally small and consistent; review them before the grammar is treated as frozen.

### Output and variables

~~~doe
ut("Hello from Doeakland")

let score-ru: num = 95
let name-ru: str = "Alex"
let active-ru: bool = true
score-ru = score-ru + 1
~~~

Variables declared with let are mutable. A type annotation is required in the first implementation; inference may be added later without changing explicit annotations. Reassignment must preserve the declared type. num is finite numeric data; NaN and infinity handling must be specified and tested.

### Conditions

~~~doe
rit (score-ru >= 50) {
    ut("Pass")
} re {
    ut("Try again")
}
~~~

The condition must evaluate to bool. re is optional and may appear at most once immediately after its matching rit block. No implicit truthiness in the first release.

### Numeric range loop

~~~doe
riot i-ru: 1 -> 5 {
    ut(i-ru)
}
~~~

Proposed behavior: inclusive start and end, default step +1, counter scoped to the loop and read-only inside the body. A descending range requires an explicit negative step, proposed as:

~~~doe
riot i-ru: 5 -> 1 step -1 {
    ut(i-ru)
}
~~~

The parser must reject a zero step. Overflow and maximum-iteration limits must stop safely with a diagnostic.

### General iteration loop

~~~doe
let names-ru: arr<str> = ["Ari", "Bo"]
valo name-ru in names-ru {
    ut(name-ru)
}
~~~

valo item in collection visits array elements in source order. The loop variable is scoped to the body. The first implementation supports arrays only; object iteration and custom iterators are future work.

### Functions and return values

~~~doe
fun add-ru(a-ru: num, b-ru: num) -> num {
    ret a-ru + b-ru
}

let total-ru: num = add-ru(2, 3)
ut(total-ru)
~~~

Functions have typed parameters and an explicit return type. ret exits the current function. The first release must reject unsupported recursion or enforce a documented depth limit.

### Arrays and objects

~~~doe
let values-ru: arr<num> = [1, 2, 3]
let profile-ru: obj = {
    name: "Alex",
    age: 18
}
ut(values-ru[0])
ut(profile-ru.name)
~~~

Array indexes are zero-based. Out-of-range access is a runtime error with source location. Object keys are strings or identifier-like names; missing keys are errors unless a safe-access operator is approved later.

### Imports

~~~doe
imp "modules/math.doe"
~~~

Imports are relative to the importing file, normalized inside the project root, and reject traversal, symlink escapes, duplicate module identity, and unsupported extensions. Imports load source modules; they do not execute package installation scripts. Versioned third-party libraries require a verified manifest and pinned digest.

### Error handling

~~~doe
try {
    let value-ru: num = 10 / 0
    ut(value-ru)
} err problem-ru {
    ut(problem-ru.message)
}
~~~

The err block receives a read-only error object with stable fields such as code, message, and source location. It catches language runtime errors only; process termination, cancellation, and out-of-memory conditions are not catchable in the first release.

## 4. Direct language runtimes (no calcutol)

Doeakland's intended direct-runtime set is deliberately small:

| Runtime | Direct support | Platform note | Token scope |
|---|---|---|---|
| Python | Yes | Windows, Linux, macOS when Python is installed | Doeakland entitlement |
| Batch (.bat / .cmd) | Yes | Windows only; uses the Windows command interpreter | Doeakland entitlement |
| PowerShell (.ps1) | Yes | Windows PowerShell or PowerShell 7; platform support depends on installed host | Doeakland entitlement |

Proposed source-level form:

~~~doe
run python "scripts/task.py"
run batch "scripts/build.bat"
run powershell "scripts/deploy.ps1"
~~~

This is a Doeakland run statement, not ZipLang's calcutol adapter syntax. It launches the installed runtime with a fixed argument contract. Batch necessarily executes through cmd.exe; its script path is passed as a quoted call target to cmd.exe, and paths containing `%` are rejected because cmd.exe expands percent variables. PowerShell executes through pwsh or powershell.exe. These are process boundaries, not security sandboxes. They inherit the current user's permissions unless a separate OS sandbox is enabled. Never run untrusted scripts.

Python, Batch, and PowerShell are the only direct runtimes in this design. Do not bundle all language toolchains into the default install. ZipLang's existing calcutol adapters continue to support the separate Doeakland 0.202 registry languages (Python, Node.js, Java, C, C++, Go) without being silently migrated to the direct-runtime path.

## 5. ZipLang integration and token boundary

- Existing ZipLang .zl syntax and declarative 0.2 projects remain compatible.
- Existing calcutol:<language>(...) calls keep their current local adapter behavior and do not require the Doeakland monthly token.
- Doeakland syntax embedded/used through ZipLang, and Doeakland's direct run runtime, require a valid Doeakland-scoped monthly token.
- A ZipLang-scoped token and a Doeakland-scoped token are distinct. One token cannot be used for both products.
- Standalone Doeakland use requires the Doeakland entitlement before entering its protected language/runtime features.
- Token checks must fail closed for protected features, but must not break unrelated ZipLang calcutol execution.

## 6. Implemented subset (Doeakland 0.202 development line)

The current CLI implements the following subset through a real lexer, parser, AST evaluator, and runtime:

- UTF-8 lexing, line comments, source-positioned syntax diagnostics.
- Typed `let` declarations for `num`, `str`, `bool`, `arr`, and `obj`; reassignment must preserve the declared type, and `arr<num>`, `arr<str>`, `arr<bool>`, `arr<arr>`, and `arr<obj>` validate every top-level element at declaration and reassignment.
- `ut`, `rit/re`, inclusive `riot` (including explicit `step`), array-only `valo`, typed `fun` and `ret`.
- Array and object literals, indexing, object member reads, arithmetic/comparison/logical expressions; generic array declarations validate element types, and logical AND/OR use strict booleans with short-circuit evaluation.
- Project-root-confined `.doe` imports, `try/err`, and direct Python/Batch/PowerShell process launch statements.
- A global execution-step limit, loop limit, and function call-depth limit.

Known limitations: semantic analysis is not yet a separate compiler pass; generic array element types are parsed but not enforced; object member writes, standard input, module exports, custom iterators, and full package resolution are not implemented. Direct runtime launch inherits the current user's OS permissions and is not a sandbox. The monthly entitlement contract is documented, but production issuance and enforcement are not wired into the CLI yet.

## 7. Runtime and security requirements

- Parse into an AST, then perform name resolution and type checks before execution.
- No dynamic evaluation of arbitrary strings as source.
- Use explicit argument arrays; never interpolate user source into a host shell command.
- Apply execution timeout, output caps, cancellation, and bounded memory/process use.
- File operations must be rooted in the project directory and reject path traversal and link escapes.
- Batch and PowerShell are explicitly shell/script execution. Their direct execution is not a sandbox and must display that warning.
- The Docker sandbox currently documented for Doeakland supports Python, Node.js, Java, C, C++, and Go. It does not yet provide a supported Windows Batch/PowerShell sandbox.
- Registry metadata is data, never an instruction to execute an arbitrary command.
- Tests must cover lexer edge cases, parser errors, type errors, scope, loop boundaries, module path attacks, runtime cancellation, and platform-specific process launch.

## 8. Release gates

Doeakland must not be called a stable general-purpose language until all of the following are complete:

1. Frozen grammar and keyword table.
2. Lexer, parser, AST, semantic analysis, and stable diagnostics for the complete grammar (initial subset exists).
3. Interpreter/runtime for every documented language construct (initial subset exists).
4. Python, Batch, and PowerShell launchers with platform-specific tests.
5. Token client and server-side issuance/validation/revocation (not yet implemented).
6. Compatibility tests for ZipLang .zl and calcutol.
7. Security tests for path handling, process arguments, timeouts, output caps, and token tampering.
8. Windows and Linux CI; macOS CI for the supported Python path.

The initial interpreter subset is implemented and tested. Doeakland is not yet a stable general-purpose language, and the production monthly token service has not shipped.


## 9. Direct runtime process lifetime

Direct Python, Batch, and PowerShell invocations run as child processes with the caller's permissions. Doeakland starts each invocation in a dedicated process group (or Windows process group) and applies a 30-second deadline. If the deadline expires, it terminates the process tree using the platform process-tree mechanism, waits for cleanup, and reports a controlled runtime diagnostic.

This is process-lifetime control, not sandbox isolation. A child that deliberately detaches into a separate session, schedules an external task, or delegates work to another service may outlive the process group. Do not execute untrusted scripts with direct host runtimes; use an OS/container isolation boundary with restricted identity, filesystem, network, and resource limits.
