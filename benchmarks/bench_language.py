#!/usr/bin/env python3
"""Reproducible microbenchmarks for the Doeakland language prototype.

Run from the repository root:
    python benchmarks/bench_language.py --iterations 9

Results are diagnostic, not CI pass/fail thresholds. Compare runs on the same
machine, Python build, power profile, and workload.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from doeakland.language import Interpreter, Parser, lex  # noqa: E402


def make_workload(statements: int) -> str:
    lines = ["let value0: num = 0"]
    for index in range(1, statements):
        lines.append(f"let value{index}: num = value{index - 1} + 1")
    lines.append(f"ut(value{statements - 1})")
    return "\n".join(lines)


def measure(operation, iterations: int) -> dict[str, float | int]:
    for _ in range(2):
        operation()

    samples = []
    for _ in range(iterations):
        start = time.perf_counter_ns()
        operation()
        samples.append((time.perf_counter_ns() - start) / 1_000_000)

    tracemalloc.start()
    operation()
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return {
        "median_ms": round(statistics.median(samples), 4),
        "min_ms": round(min(samples), 4),
        "peak_traced_bytes": peak_bytes,
        "iterations": iterations,
    }


def main() -> int:
    arg_parser = argparse.ArgumentParser(description=__doc__)
    arg_parser.add_argument("--iterations", type=int, default=9)
    arg_parser.add_argument("--statements", type=int, default=500)
    args = arg_parser.parse_args()
    if args.iterations < 1 or args.statements < 2:
        arg_parser.error("--iterations must be >= 1 and --statements must be >= 2")

    source = make_workload(args.statements)
    tokens = lex(source)
    ast = Parser(source).parse()
    filename = ROOT / "benchmarks" / "generated.doe"

    def execute_ast() -> None:
        runtime = Interpreter(root=ROOT, output=lambda _: None)
        runtime._exec(ast, runtime.globals, filename)

    results = {
        "environment": {
            "python": sys.version.split()[0],
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "statements": args.statements,
            "tokens": len(tokens),
            "source_bytes": len(source.encode("utf-8")),
        },
        "lex": measure(lambda: lex(source), args.iterations),
        "parse": measure(lambda: Parser(source).parse(), args.iterations),
        "execute_preparsed_ast": measure(execute_ast, args.iterations),
    }
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
