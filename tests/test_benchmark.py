import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class LanguageBenchmarkTests(unittest.TestCase):
    def test_benchmark_emits_machine_readable_stage_results(self):
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "benchmarks" / "bench_language.py"),
                "--iterations",
                "1",
                "--statements",
                "10",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        payload = json.loads(result.stdout)

        self.assertEqual(payload["environment"]["statements"], 10)
        self.assertGreater(payload["environment"]["tokens"], 0)
        for stage in ("lex", "parse", "execute_preparsed_ast"):
            self.assertGreaterEqual(payload[stage]["median_ms"], 0)
            self.assertGreater(payload[stage]["peak_traced_bytes"], 0)
            self.assertEqual(payload[stage]["iterations"], 1)


if __name__ == "__main__":
    unittest.main()
