# Doeakland performance baseline

Doeakland's language/runtime work has a **fast, lightweight, technology-focused** goal. Performance claims must be supported by measurements rather than estimates.

## Run the benchmark

From the repository root with Python 3.11 or newer:

```sh
python benchmarks/bench_language.py --iterations 9 --statements 500
```

The script reports:
- lexer median/minimum wall time and traced peak allocation;
- parser median/minimum wall time and traced peak allocation;
- execution time for a pre-parsed AST, excluding lexing and parsing;
- Python implementation/version, platform, workload size, token count, and source size.

It uses only the Python standard library. The workload and measurement settings are printed with the results so runs can be compared.

## Measurement discipline

- Compare on the same machine, Python build, power profile, and workload.
- Run at least three complete benchmark invocations; compare medians, not a single best run.
- Keep correctness tests mandatory when changing lexer/parser/interpreter code.
- Do not introduce hard timing thresholds into shared CI: hosted runners are noisy and heterogeneous.
- Treat `tracemalloc` as Python allocation telemetry, not total process RSS.
- Benchmark cold CLI startup separately from language execution before making startup-time claims.

## Current scope and limitations

This is a repeatable baseline harness, not a performance claim or a promise of a particular throughput. It measures the implemented Python prototype. It does not yet measure external adapter startup, Docker startup, process RSS, or cross-platform release binaries.
