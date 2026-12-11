import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from pathlib import Path

from doeakland.language import (
    DoeaklandRuntimeError,
    DoeaklandSyntaxError,
    Interpreter,
    Parser,
    _batch_command,
)


class DoeaklandLanguageTests(unittest.TestCase):
    def run_source(self, source):
        output = []
        runtime = Interpreter(root=Path.cwd(), output=output.append)
        runtime.execute(source)
        return output

    def test_direct_runtime_timeout_terminates_descendant_processes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            marker = root / "descendant-survived.txt"
            child_code = (
                "import time; "
                "time.sleep(2); "
                f"open({str(marker)!r}, 'w', encoding='utf-8').write('survived')"
            )
            parent_code = (
                "import subprocess, sys, time; "
                f"subprocess.Popen([sys.executable, '-c', {child_code!r}]); "
                "time.sleep(30)"
            )
            (root / "parent.py").write_text(parent_code, encoding="utf-8")
            runtime = Interpreter(root=root, output=lambda _: None)

            with patch("doeakland.language.DIRECT_RUNTIME_TIMEOUT_SECONDS", 1):
                with self.assertRaisesRegex(DoeaklandRuntimeError, "process tree was terminated"):
                    runtime.execute('run python "parent.py"', filename=root / "main.doe")

            time.sleep(2.5)
            self.assertFalse(marker.exists(), "descendant process survived the runtime timeout")

    def test_variables_and_output(self):
        output = self.run_source('''
let score-ru: num = 40
score-ru = score-ru + 2
ut("score")
ut(score-ru)
''')
        self.assertEqual(output, ["score", 42])

    def test_condition_and_else(self):
        output = self.run_source('''
let ok-ru: bool = true
rit (ok-ru) {
    ut("yes")
} re {
    ut("no")
}
''')
        self.assertEqual(output, ["yes"])

    def test_inclusive_range_and_array_iteration(self):
        output = self.run_source('''
riot i-ru: 1 -> 3 {
    ut(i-ru)
}
let names-ru: arr<str> = ["Ari", "Bo"]
valo name-ru in names-ru {
    ut(name-ru)
}
''')
        self.assertEqual(output, [1, 2, 3, "Ari", "Bo"])

    def test_function_and_return(self):
        output = self.run_source('''
fun add-ru(a-ru: num, b-ru: num) -> num {
    ret a-ru + b-ru
}
let total-ru: num = add-ru(2, 5)
ut(total-ru)
''')
        self.assertEqual(output, [7])

    def test_object_and_array_access(self):
        output = self.run_source('''
let profile-ru: obj = {
    name: "Alex",
    age: 18
}
let nums-ru: arr<num> = [4, 9]
ut(profile-ru.name)
ut(nums-ru[1])
''')
        self.assertEqual(output, ["Alex", 9])

    def test_try_err_catches_language_error(self):
        output = self.run_source('''
try {
    let value-ru: num = 1 / 0
} err problem-ru {
    ut(problem-ru.code)
}
''')
        self.assertEqual(output, ["DOE100"])

    def test_zero_range_step_is_rejected(self):
        with self.assertRaises(DoeaklandRuntimeError):
            self.run_source('riot i-ru: 1 -> 3 step 0 { ut(i-ru) }')

    def test_fractional_range_is_inclusive(self):
        output = self.run_source('riot i-ru: 0 -> 0.3 step 0.1 { ut(i-ru) }')
        self.assertEqual(len(output), 4)
        self.assertAlmostEqual(output[-1], 0.3)


    def test_logical_operators_short_circuit(self):
        output = self.run_source("""
fun side_effect() -> bool {
    ut("evaluated")
    ret true
}
let and_result: bool = false && side_effect()
let or_result: bool = true || side_effect()
ut(and_result)
ut(or_result)
""")
        self.assertEqual(output, [False, True])

    def test_logical_operators_require_boolean_operands(self):
        with self.assertRaisesRegex(DoeaklandRuntimeError, "requires bool operands"):
            self.run_source("let invalid-ru: bool = 1 && true")

    def test_logical_right_operand_is_checked_when_evaluated(self):
        with self.assertRaisesRegex(DoeaklandRuntimeError, "requires bool operands"):
            self.run_source("let invalid-ru: bool = true && 1")

    def test_batch_command_quotes_full_path(self):
        target = Path("C:/Program Files/project/safe & file.cmd")
        command = _batch_command(target)
        self.assertEqual(command, f'cmd.exe /d /v:off /s /c ""{target}""')

    def test_batch_command_rejects_percent_expansion_paths(self):
        with self.assertRaisesRegex(DoeaklandRuntimeError, "containing '%'"):
            _batch_command(Path("C:/project/%TEMP%/script.cmd"))

    @unittest.skipUnless(os.name == "nt", "cmd.exe integration test is Windows-only")
    def test_batch_command_treats_filename_metacharacters_as_literal(self):
        with tempfile.TemporaryDirectory(prefix="doeakland & path ") as temporary:
            script = Path(temporary) / "safe ^!& echo INJECTED.cmd"
            script.write_text("@echo off\\necho SAFE_BATCH_EXECUTION\\n", encoding="utf-8")
            result = subprocess.run(
                _batch_command(script), cwd=temporary, capture_output=True,
                text=True, timeout=10, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("SAFE_BATCH_EXECUTION", result.stdout)
            self.assertNotIn("INJECTED", result.stdout)

    def test_return_outside_function_has_diagnostic(self):
        with self.assertRaisesRegex(DoeaklandRuntimeError, "outside a function"):
            self.run_source("ret 3")

    def test_unknown_statement_is_rejected(self):
        with self.assertRaises(DoeaklandSyntaxError):
            Parser("print('not Doeakland')").parse()


if __name__ == "__main__":
    unittest.main()
