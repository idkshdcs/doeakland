import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from doeakland.cli import (
    DoeaklandError,
    MANIFEST,
    MAX_FILE_BYTES,
    MAX_LIBRARY_BYTES,
    VERSION,
    _safe_relative,
    create_library,
    verify_library,
)


class LibraryPathSecurityTests(unittest.TestCase):
    def test_normalizes_unicode_paths_to_nfc(self):
        self.assertEqual(_safe_relative("cafe\u0301.txt"), "café.txt")

    def test_rejects_unsafe_and_nonportable_paths(self):
        invalid = [
            "../outside.txt",
            "/rooted.txt",
            "C:/outside.txt",
            "folder//file.txt",
            "folder/./file.txt",
            "folder/../file.txt",
            "folder\\file.txt",
            "file.txt:stream",
            "CON.txt",
            "LPT1.log",
            "NUL",
            "folder./file.txt",
            "folder /file.txt",
            "folder/name?.txt",
            "DOEAKLAND.LIBRARY.JSON",
            "DOEAKLAND.LIBRARY.JSON/child.txt",
            "bad" + chr(10) + ".txt",
        ]
        for candidate in invalid:
            with self.subTest(candidate=candidate):
                with self.assertRaises(DoeaklandError):
                    _safe_relative(candidate)

    @unittest.skipIf(os.name == "nt", "Windows cannot create reserved device filenames")
    def test_create_library_rejects_nonportable_source_filename(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()
            (source / "CON.txt").write_text("reserved", encoding="utf-8")
            destination = root / "sample.dlib"
            with self.assertRaisesRegex(DoeaklandError, "Reserved Windows device"):
                create_library(source, destination, "sample", "1.0.0")
            self.assertFalse(destination.exists())

    def _write_manifest_only_library(self, root: Path, entries: list[dict]) -> Path:
        root.mkdir()
        (root / "files").mkdir()
        manifest = {
            "format": "doeakland-library",
            "formatVersion": 1,
            "producer": {"name": "Doeakland", "version": VERSION},
            "name": "sample",
            "version": "1.0.0",
            "files": entries,
        }
        (root / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
        return root

    def test_verify_rejects_casefolded_file_directory_collision(self):
        digest = hashlib.sha256(b"").hexdigest()
        with tempfile.TemporaryDirectory() as temporary:
            library = self._write_manifest_only_library(Path(temporary) / "sample.dlib", [
                {"path": "Readme", "size": 0, "sha256": digest},
                {"path": "README/child.txt", "size": 0, "sha256": digest},
            ])
            with self.assertRaisesRegex(DoeaklandError, "File/directory path collision"):
                verify_library(library)

    def test_verify_rejects_unicode_normalization_aliases(self):
        digest = hashlib.sha256(b"").hexdigest()
        with tempfile.TemporaryDirectory() as temporary:
            library = self._write_manifest_only_library(Path(temporary) / "sample.dlib", [
                {"path": "caf\u00e9.txt", "size": 0, "sha256": digest},
                {"path": "cafe\u0301.txt", "size": 0, "sha256": digest},
            ])
            with self.assertRaisesRegex(DoeaklandError, "Duplicate library path"):
                verify_library(library)

    def test_verify_rejects_aggregate_size_over_limit_before_reading_payload(self):
        digest = hashlib.sha256(b"").hexdigest()
        count = MAX_LIBRARY_BYTES // MAX_FILE_BYTES + 1
        entries = [
            {"path": f"file-{index:03d}.bin", "size": MAX_FILE_BYTES, "sha256": digest}
            for index in range(count)
        ]
        with tempfile.TemporaryDirectory() as temporary:
            library = self._write_manifest_only_library(Path(temporary) / "sample.dlib", entries)
            with self.assertRaisesRegex(DoeaklandError, "total bytes"):
                verify_library(library)


if __name__ == "__main__":
    unittest.main()
