import hashlib
import json
import subprocess
import time
import tempfile
import unittest
import sys
from pathlib import Path
from unittest.mock import patch

from doeakland.cli import DoeaklandError, MANIFEST, _capture_bounded, _docker_mount_source, create_library, sandbox_run, verify_library


class LibraryTests(unittest.TestCase):
    def test_create_and_verify(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "src"
            source.mkdir()
            (source / "main.py").write_text("print('hello')\n", encoding="utf-8", newline="\n")
            output = root / "example.dlib"
            create_library(source, output, "example", "1.2.3")
            self.assertEqual(verify_library(output), 1)
            manifest = json.loads((output / MANIFEST).read_text(encoding="utf-8"))
            self.assertEqual(manifest["files"][0]["sha256"], hashlib.sha256(b"print('hello')\n").hexdigest())

    def test_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "src"
            source.mkdir()
            (source / "main.py").write_text("print('hello')\n", encoding="utf-8", newline="\n")
            output = root / "example.dlib"
            create_library(source, output, "example", "1.2.3")
            (output / "files" / "main.py").write_text("tampered", encoding="utf-8")
            with self.assertRaisesRegex(DoeaklandError, "Size mismatch|SHA-256 mismatch"):
                verify_library(output)

    def test_unmanifested_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "src"
            source.mkdir()
            (source / "main.py").write_text("print('hello')\n", encoding="utf-8", newline="\n")
            output = root / "example.dlib"
            create_library(source, output, "example", "1.2.3")
            (output / "files" / "extra.txt").write_text("extra", encoding="utf-8")
            with self.assertRaisesRegex(DoeaklandError, "Unmanifested"):
                verify_library(output)

    def test_destination_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "src"
            source.mkdir()
            (source / "main.py").write_text("x", encoding="utf-8")
            output = root / "exists.dlib"
            output.mkdir()
            with self.assertRaisesRegex(DoeaklandError, "already exists"):
                create_library(source, output, "example", "1.0.0")

    def test_bounded_capture_keeps_normal_stdout_and_stderr(self):
        code = "import sys; print('out'); print('err', file=sys.stderr)"
        returncode, stdout, stderr = _capture_bounded([sys.executable, "-c", code], 5)
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout.replace(b"\r\n", b"\n"), b"out\n")
        self.assertEqual(stderr.replace(b"\r\n", b"\n"), b"err\n")

    def test_bounded_capture_calls_cleanup_on_output_overflow(self):
        code = "import sys; sys.stdout.write('x' * (1024 * 1024 + 1)); sys.stdout.flush()"
        cleanup_calls = []
        with self.assertRaisesRegex(DoeaklandError, "output exceeded 1 MiB"):
            _capture_bounded([sys.executable, "-c", code], 5, on_abort=lambda: cleanup_calls.append(True))
        self.assertEqual(cleanup_calls, [True])

    def test_bounded_capture_stops_stdout_overflow(self):
        code = "import sys; sys.stdout.write('x' * (1024 * 1024 + 1)); sys.stdout.flush()"
        with self.assertRaisesRegex(DoeaklandError, "output exceeded 1 MiB"):
            _capture_bounded([sys.executable, "-c", code], 5)

    def test_bounded_capture_stops_stderr_overflow(self):
        code = "import sys; sys.stderr.write('x' * (1024 * 1024 + 1)); sys.stderr.flush()"
        with self.assertRaisesRegex(DoeaklandError, "output exceeded 1 MiB"):
            _capture_bounded([sys.executable, "-c", code], 5)

    def test_bounded_capture_cleans_up_on_keyboard_interrupt(self):
        code = "import time; time.sleep(30)"
        original_popen = subprocess.Popen
        processes = []

        def tracked_popen(*args, **kwargs):
            process = original_popen(*args, **kwargs)
            processes.append(process)
            return process

        cleanup_calls = []
        original_sleep = time.sleep
        interrupt_pending = [True]

        def interrupt_once(seconds):
            if interrupt_pending[0]:
                interrupt_pending[0] = False
                raise KeyboardInterrupt
            original_sleep(seconds)

        with patch("doeakland.cli.subprocess.Popen", side_effect=tracked_popen):
            with patch("doeakland.cli.time.sleep", side_effect=interrupt_once):
                with self.assertRaises(KeyboardInterrupt):
                    _capture_bounded(
                        [sys.executable, "-c", code],
                        30,
                        on_abort=lambda: cleanup_calls.append(True),
                    )

        self.assertEqual(cleanup_calls, [True])
        self.assertEqual(len(processes), 1)
        self.assertIsNotNone(processes[0].poll())

    def test_bounded_capture_enforces_timeout(self):
        with self.assertRaisesRegex(DoeaklandError, "timed out"):
            _capture_bounded([sys.executable, "-c", "import time; time.sleep(5)"], 0.1)

    def test_docker_mount_source_rejects_comma_and_control_characters(self):
        with self.assertRaisesRegex(DoeaklandError, "Docker --mount"):
            _docker_mount_source(Path("folder" + chr(10) + "/main.py"))
        with self.assertRaisesRegex(DoeaklandError, "Docker --mount"):
            _docker_mount_source(Path("folder" + chr(13) + "/main.py"))

    def test_docker_mount_source_preserves_paths_with_spaces(self):
        path = Path("folder with spaces/main.py")
        self.assertEqual(_docker_mount_source(path), str(path))

    def test_sandbox_uses_init_and_read_only_single_file_mount(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "main.py"
            source.write_text("print('isolated')", encoding="utf-8")
            with patch("doeakland.cli.shutil.which", return_value="docker"):
                with patch("doeakland.cli._capture_bounded", return_value=(0, b"", b"")) as capture:
                    self.assertEqual(sandbox_run("python", source, 5), 0)

            command = capture.call_args.args[0]
            self.assertIn("--init", command)
            self.assertIn("--network=none", command)
            mount = command[command.index("--mount") + 1]
            self.assertIn("readonly", mount)
            self.assertIn(f"src={source.resolve()}", mount)

    def test_sandbox_refuses_host_execution_when_docker_missing(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "main.py"
            source.write_text("print('must stay isolated')", encoding="utf-8")
            with patch("doeakland.cli.shutil.which", return_value=None):
                with self.assertRaisesRegex(DoeaklandError, "Docker is required"):
                    sandbox_run("python", source, 5)

    def test_sandbox_rejects_symlink_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            actual = root / "actual.py"
            actual.write_text("print('x')", encoding="utf-8")
            alias = root / "alias.py"
            alias.symlink_to(actual)
            with self.assertRaisesRegex(DoeaklandError, "symbolic link"):
                sandbox_run("python", alias, 5)


if __name__ == "__main__":
    unittest.main()
