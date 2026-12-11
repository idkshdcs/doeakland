import tempfile
import unittest
from pathlib import Path

from doeakland.language import (
    DoeaklandRuntimeError,
    DoeaklandSyntaxError,
    Interpreter,
    MAX_SOURCE_BYTES,
    MAX_TOKENS,
    Parser,
    lex,
)


class DoeaklandLanguageTests(unittest.TestCase):
    def run_source(self, source):
        output = []
        runtime = Interpreter(root=Path.cwd(), output=output.append)
        runtime.execute(source)
        return output

    def test_source_byte_limit_is_enforced(self):
        with self.assertRaisesRegex(DoeaklandSyntaxError, "source exceeds"):
            Parser(" " * (MAX_SOURCE_BYTES + 1))

    def test_token_limit_is_enforced(self):
        source = "ut(1);" * (MAX_TOKENS // 5 + 1)
        with self.assertRaisesRegex(DoeaklandSyntaxError, "token limit"):
            lex(source)

    def test_deep_parser_nesting_returns_controlled_error(self):
        source = "(" * 1500 + "1" + ")" * 1500
        runtime = Interpreter(root=Path.cwd(), output=lambda value: None)
        with self.assertRaisesRegex(DoeaklandRuntimeError, "nesting limit"):
            runtime.execute("ut(" + source + ")")

    def test_imported_source_size_is_checked_before_read(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "main.doe").write_text('imp "large.doe"', encoding="utf-8")
            (root / "large.doe").write_bytes(b" " * (MAX_SOURCE_BYTES + 1))
            runtime = Interpreter(root=root, output=lambda value: None)
            with self.assertRaisesRegex(DoeaklandRuntimeError, "imported source exceeds"):
                runtime.execute('imp "large.doe"', filename=root / "main.doe")

    def test_import_file_count_is_bounded(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            imports = []
            for index in range(257):
                imports.append(f'imp "module-{index}.doe"')
                (root / f"module-{index}.doe").write_text("", encoding="utf-8")
            runtime = Interpreter(root=root, output=lambda value: None)
            with self.assertRaisesRegex(DoeaklandRuntimeError, "import limit"):
                runtime.execute("\\n".join(imports), filename=root / "main.doe")

    def test_recursive_import_depth_is_bounded(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for index in range(66):
                next_import = f'imp "module-{index + 1}.doe"\\n' if index < 65 else ""
                (root / f"module-{index}.doe").write_text(next_import, encoding="utf-8")
            runtime = Interpreter(root=root, output=lambda value: None)
            with self.assertRaisesRegex(DoeaklandRuntimeError, "import nesting limit"):
                runtime.execute('imp "module-0.doe"', filename=root / "main.doe")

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

    def test_assignment_preserves_declared_scalar_type(self):
        with self.assertRaisesRegex(DoeaklandRuntimeError, "value does not match num"):
            self.run_source('let count-ru: num = 1\ncount-ru = "two"')

    def test_assignment_preserves_typed_array_element_type(self):
        with self.assertRaisesRegex(DoeaklandRuntimeError, "index 0 does not match str"):
            self.run_source('let names-ru: arr<str> = ["Ari"]\nnames-ru = [1]')

    def test_assignment_accepts_matching_declared_type(self):
        output = self.run_source('let count-ru: num = 1\ncount-ru = 2\nut(count-ru)')
        self.assertEqual(output, [2])

    def test_matching_typed_array_reassignment(self):
        output = self.run_source('let names-ru: arr<str> = ["Ari"]\nnames-ru = ["Bo"]\nut(names-ru[0])')
        self.assertEqual(output, ["Bo"])

    def test_loop_binding_shadows_outer_type_metadata(self):
        output = self.run_source('''
let name-ru: num = 7
let names-ru: arr<str> = ["Ari"]
valo name-ru in names-ru {
    name-ru = "Bo"
    ut(name-ru)
}
''')
        self.assertEqual(output, ["Bo"])

    def test_invalid_function_argument_does_not_leak_scope_metadata(self):
        runtime = Interpreter(root=Path.cwd(), output=lambda _: None)
        with self.assertRaisesRegex(DoeaklandRuntimeError, "value does not match num"):
            runtime.execute('''
fun identity-ru(value-ru: num) -> num { ret value-ru }
ut(identity-ru("wrong"))
''')
        self.assertEqual(runtime._env_types, {})

    def test_typed_arrays_validate_each_element(self):
        output = self.run_source('let values-ru: arr<num> = [1, 2, 3]\nut(values-ru[2])')
        self.assertEqual(output, [3])

    def test_typed_arrays_reject_mismatched_elements(self):
        with self.assertRaisesRegex(DoeaklandRuntimeError, "index 1 does not match str"):
            self.run_source('let names-ru: arr<str> = ["Ari", 42]')

    def test_typed_arrays_reject_nested_array_mismatch(self):
        with self.assertRaisesRegex(DoeaklandRuntimeError, "index 0 does not match arr"):
            self.run_source('let rows-ru: arr<arr> = [1]')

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

    def test_return_outside_function_has_diagnostic(self):
        with self.assertRaisesRegex(DoeaklandRuntimeError, "outside a function"):
            self.run_source("ret 3")

    def test_unknown_statement_is_rejected(self):
        with self.assertRaises(DoeaklandSyntaxError):
            Parser("print('not Doeakland')").parse()


if __name__ == "__main__":
    unittest.main()
