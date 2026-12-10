import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from doeakland.cli import DoeaklandError, MANIFEST, create_library, verify_library


class LibraryTests(unittest.TestCase):
    def test_create_and_verify(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "src"
            source.mkdir()
            (source / "main.py").write_text("print('hello')\n", encoding="utf-8")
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
            (source / "main.py").write_text("print('hello')\n", encoding="utf-8")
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
            (source / "main.py").write_text("print('hello')\n", encoding="utf-8")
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


if __name__ == "__main__":
    unittest.main()
