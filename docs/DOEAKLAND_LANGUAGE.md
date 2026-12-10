# Doeakland Language Design

**Status:** accepted vocabulary baseline; parser/runtime implementation is not yet complete.
**Project version:** 0.202 (the existing repository release; this document does not claim a new release).

Doeakland is a language in its own right. It is not a Python alias, a ZipLang dialect, or merely an adapter registry. ZipLang keeps its own `.zl` syntax and may consume selected Doeakland capabilities through an explicit integration.

## Design rules

- Every newly introduced language keyword is at most **5 letters**.
- A keyword may be a complete word or an abbreviation.
- Preserve the accepted legacy words below; do not rename them casually.
- Keep the `-ru` identifier suffix.
- Keep syntax local-first and deterministic.
- Do not claim a syntax feature is executable until lexer, parser, semantic checks, runtime, and tests implement it.

## Accepted core vocabulary

| Keyword | Meaning | Status |
|---|---|---|
| `ut` | Print/output to the console | Accepted |
| `rit` | Conditional branch (`if`) | Accepted |
| `re` | Alternative branch (`else`) paired with `rit` | Accepted |
| `valo` | General/repeated loop | Accepted; exact loop form to specify |
| `riot` | Count/range loop; changes the counter while keeping the loop body unchanged | Accepted; exact bounds/increment rules to specify |
| `-ru` | Suffix used by Doeakland identifiers | Accepted; exact identifier grammar to specify |

The former `r` name was associated with input/output, but its final meaning and replacement name are **not** settled. Do not implement it as a keyword yet.

## Approved new vocabulary

These names are approved as the initial vocabulary for missing language constructs. Their exact grammar and semantics must be specified and tested before implementation.

| Keyword | Intended meaning |
|---|---|
| `let` | Declare a variable |
| `num` | Number type |
| `str` | String type |
| `bool` | Boolean type |
| `fun` | Define a function |
| `ret` | Return a value |
| `arr` | Array/list type or constructor |
| `obj` | Object/map type or constructor |
| `imp` | Import a module/library |
| `try` | Begin error-handling region |
| `err` | Error value/handler binding |

All proposed keywords satisfy the five-letter maximum. Avoid adding synonyms for the same operation without a compatibility reason.

## Illustrative syntax

The following examples communicate intent only. They are not yet a parser contract; punctuation, expression precedence, block termination, and exact declarations remain to be finalized against the original project history.

```text
ut("Hello")

rit (score-ru >= 50) {
    ut("Pass")
} re {
    ut("Try again")
}

riot 1 -> 100 {
    ut("Hello")
}
```

The `riot` example represents a counter that advances through the inclusive range from 1 to 100. The body is written once and runs for each counter value. Start/end inclusivity, step direction, overflow, and counter visibility must be explicitly defined.

## Language areas to specify

1. Identifier grammar and the exact role of `-ru`.
2. Variable declaration, reassignment, scope, and type inference/conversion.
3. Numeric, string, boolean, comparison, and logical operators.
4. Exact grammar and evaluation rules for `rit` / `re`.
5. Exact forms, counter scope, step, bounds, break/continue behavior for `valo` and `riot`.
6. Input operation name and standard input/output behavior.
7. Function parameters, return values, recursion, and overload policy.
8. Arrays, objects, indexing, and mutation.
9. Module import, library creation/verification, versioning, and dependency rules.
10. Error types, `try` / `err`, diagnostics, and source locations.
11. Lexer/parser grammar, AST, runtime model, standard library, and compatibility policy.

## Implementation and safety requirements

- Build a lexer and parser for Doeakland itself; do not translate the language by string replacement.
- Produce structured syntax and semantic diagnostics with file, line, and column.
- Test valid programs, invalid syntax, type errors, boundary cases, and deterministic execution.
- Keep library verification separate from executing library code.
- Run foreign-language code only through the documented isolated sandbox when sandbox execution is requested. The legacy ZipLang `calcutol:<language>(...)` adapter path is not automatically sandboxed.
- Preserve ZipLang's existing `.zl` behavior and treat `calcutol` as ZipLang-specific syntax.

## Release gate

The language is not declared stable until the grammar, lexer/parser, runtime semantics, standard library, library integration, sandbox boundary, compatibility tests, and supported-platform CI are implemented and verified. This document records the accepted design baseline, not a claim that those components already exist.
