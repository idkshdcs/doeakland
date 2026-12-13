from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from typing import Any

from .language import DoeaklandRuntimeError, DoeaklandSyntaxError, Interpreter, Parser, run_file
from .keys import EntitlementError, load_token, remove_token, require_entitlement, save_token, verify_online

VERSION = "0.202"
MANIFEST = "doeakland.library.json"
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_LIBRARY_FILES = 10_000
MAX_SOURCE_BYTES = 1 * 1024 * 1024
MAX_OUTPUT_BYTES = 1 * 1024 * 1024
LIBRARY_NAME = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
LANGUAGES: dict[str, tuple[str, list[str], list[str]]] = {
    "python": ("python:3.13-alpine", ["python", "{source}"], [".py"]),
    "nodejs": ("node:22-alpine", ["node", "{source}"], [".js", ".mjs", ".cjs"]),
    "java": ("eclipse-temurin:21-jdk-alpine", ["java", "-Dfile.encoding=UTF-8", "{source}"], [".java"]),
    "c": ("gcc:14", ["sh", "-c", 'gcc "/src/$SRC" -O2 -o /tmp/program && /tmp/program'], [".c"]),
    "cpp": ("gcc:14", ["sh", "-c", 'g++ -std=c++20 "/src/$SRC" -O2 -o /tmp/program && /tmp/program'], [".cc", ".cpp", ".cxx"]),
    "go": ("golang:1.24-alpine", ["go", "run", "{source}"], [".go"]),
}


class DoeaklandError(Exception):
    pass


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _safe_relative(raw: str) -> str:
    if not isinstance(raw, str) or not raw or "\\" in raw or "\x00" in raw:
        raise DoeaklandError(f"Invalid library path: {raw!r}")
    path = PurePosixPath(raw)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise DoeaklandError(f"Unsafe library path: {raw!r}")
    normalized = path.as_posix()
    if normalized == MANIFEST or normalized.startswith(MANIFEST + "/"):
        raise DoeaklandError(f"Reserved library path: {raw!r}")
    return normalized


def _collect_sources(root: Path, output: Path) -> list[tuple[str, Path]]:
    root = root.resolve(strict=True)
    output_resolved = output.resolve()
    records: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for current, dirs, names in os.walk(root, followlinks=False):
        base = Path(current)
        kept_dirs = []
        for name in dirs:
            item = base / name
            if item.is_symlink():
                raise DoeaklandError(f"Symbolic links are not allowed in libraries: {item}")
            if item.resolve() == output_resolved or output_resolved in item.resolve().parents:
                continue
            kept_dirs.append(name)
        dirs[:] = kept_dirs
        for name in names:
            item = base / name
            if item.is_symlink() or not item.is_file():
                raise DoeaklandError(f"Only regular files are allowed: {item}")
            relative = _safe_relative(item.relative_to(root).as_posix())
            folded = relative.casefold()
            if folded in seen:
                raise DoeaklandError(f"Case-insensitive duplicate path: {relative}")
            seen.add(folded)
            if item.stat().st_size > MAX_FILE_BYTES:
                raise DoeaklandError(f"File exceeds {MAX_FILE_BYTES} bytes: {relative}")
            records.append((relative, item))
            if len(records) > MAX_LIBRARY_FILES:
                raise DoeaklandError(f"Library exceeds {MAX_LIBRARY_FILES} files")
    return sorted(records, key=lambda x: x[0])


def create_library(source: Path, destination: Path, name: str, version: str) -> None:
    if not LIBRARY_NAME.fullmatch(name):
        raise DoeaklandError("Library name must use 1-64 letters, digits, dots, underscores, or hyphens.")
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?", version):
        raise DoeaklandError("Library version must be semantic version X.Y.Z (optional prerelease suffix).")
    if destination.exists():
        raise DoeaklandError(f"Destination already exists: {destination}")
    records = _collect_sources(source, destination)
    if not records:
        raise DoeaklandError("Cannot create an empty library.")
    destination.mkdir(parents=True)
    payload = destination / "files"
    payload.mkdir()
    entries = []
    for relative, original in records:
        target = payload.joinpath(*PurePosixPath(relative).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, target)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        entries.append({"path": relative, "size": target.stat().st_size, "sha256": digest})
    manifest = {
        "format": "doeakland-library",
        "formatVersion": 1,
        "producer": {"name": "Doeakland", "version": VERSION},
        "name": name,
        "version": version,
        "files": entries,
    }
    (destination / MANIFEST).write_bytes(_json_bytes(manifest))
    verify_library(destination)


def verify_library(library: Path) -> int:
    root = library.resolve(strict=True)
    manifest_path = root / MANIFEST
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise DoeaklandError(f"Missing or unsafe {MANIFEST}")
    if manifest_path.stat().st_size > 2 * 1024 * 1024:
        raise DoeaklandError("Library manifest exceeds 2 MiB.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DoeaklandError(f"Invalid library manifest: {exc}") from exc
    if not isinstance(manifest, dict) or set(manifest) != {"format", "formatVersion", "producer", "name", "version", "files"}:
        raise DoeaklandError("Manifest fields do not match the Doeakland library v1 contract.")
    if set(item.name for item in root.iterdir()) != {MANIFEST, "files"}:
        raise DoeaklandError("Library root must contain only the manifest and files/ payload.")
    if manifest["format"] != "doeakland-library" or manifest["formatVersion"] != 1:
        raise DoeaklandError("Unsupported library format or version.")
    if manifest["producer"] != {"name": "Doeakland", "version": VERSION}:
        raise DoeaklandError("Library producer identity/version mismatch.")
    if not isinstance(manifest["name"], str) or not LIBRARY_NAME.fullmatch(manifest["name"]):
        raise DoeaklandError("Invalid library name.")
    if not isinstance(manifest["version"], str) or not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?", manifest["version"]):
        raise DoeaklandError("Invalid library semantic version.")
    entries = manifest["files"]
    if not isinstance(entries, list) or not entries or len(entries) > MAX_LIBRARY_FILES:
        raise DoeaklandError("Invalid library file list.")
    expected: dict[str, tuple[int, str]] = {}
    folded: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"path", "size", "sha256"}:
            raise DoeaklandError("Malformed library file record.")
        relative = _safe_relative(entry["path"])
        if relative in expected or relative.casefold() in folded:
            raise DoeaklandError(f"Duplicate library path: {relative}")
        folded.add(relative.casefold())
        if type(entry["size"]) is not int or entry["size"] < 0 or entry["size"] > MAX_FILE_BYTES:
            raise DoeaklandError(f"Invalid size for {relative}")
        if not isinstance(entry["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            raise DoeaklandError(f"Invalid SHA-256 for {relative}")
        expected[relative] = (entry["size"], entry["sha256"])
    for relative in expected:
        parts = PurePosixPath(relative).parts
        for index in range(1, len(parts)):
            if PurePosixPath(*parts[:index]).as_posix() in expected:
                raise DoeaklandError(f"File/directory path collision: {relative}")
    actual: set[str] = set()
    payload = root / "files"
    if not payload.is_dir() or payload.is_symlink():
        raise DoeaklandError("Library payload directory 'files/' is missing or unsafe.")
    for current, dirs, names in os.walk(payload, followlinks=False):
        base = Path(current)
        for directory in dirs:
            if (base / directory).is_symlink():
                raise DoeaklandError("Library contains a symbolic-link directory.")
        for filename in names:
            file_path = base / filename
            if file_path.is_symlink() or not file_path.is_file():
                raise DoeaklandError("Library contains a non-regular file.")
            relative = file_path.relative_to(payload).as_posix()
            relative = _safe_relative(relative)
            if relative in actual or relative.casefold() in {x.casefold() for x in actual}:
                raise DoeaklandError(f"Duplicate payload path: {relative}")
            actual.add(relative)
            if relative not in expected:
                raise DoeaklandError(f"Unmanifested payload file: {relative}")
            size, digest = expected[relative]
            if file_path.stat().st_size != size:
                raise DoeaklandError(f"Size mismatch: {relative}")
            if hashlib.sha256(file_path.read_bytes()).hexdigest() != digest:
                raise DoeaklandError(f"SHA-256 mismatch: {relative}")
    if actual != set(expected):
        missing = sorted(set(expected) - actual)
        raise DoeaklandError(f"Missing payload files: {', '.join(missing[:10])}")
    return len(actual)


def _capture_bounded(
    command: list[str],
    timeout: int,
    on_abort=None,
) -> tuple[int, bytes, bytes]:
    """Capture child output without allowing unbounded host-memory growth."""
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        bufsize=0,
    )
    stdout = bytearray()
    stderr = bytearray()
    output_exceeded = threading.Event()

    def drain(stream, target: bytearray) -> None:
        try:
            while True:
                chunk = stream.read(64 * 1024)
                if not chunk:
                    return
                remaining = MAX_OUTPUT_BYTES - len(target)
                if len(chunk) > remaining:
                    if remaining > 0:
                        target.extend(chunk[:remaining])
                    output_exceeded.set()
                else:
                    target.extend(chunk)
        finally:
            stream.close()

    readers = [
        threading.Thread(target=drain, args=(process.stdout, stdout), daemon=True),
        threading.Thread(target=drain, args=(process.stderr, stderr), daemon=True),
    ]
    for reader in readers:
        reader.start()

    def abort_child() -> None:
        if on_abort is not None:
            try:
                on_abort()
            except (OSError, subprocess.SubprocessError):
                pass
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

    deadline = time.monotonic() + timeout
    timed_out = False
    try:
        while process.poll() is None:
            if output_exceeded.is_set():
                break
            if time.monotonic() >= deadline:
                timed_out = True
                break
            time.sleep(0.01)
    except KeyboardInterrupt:
        # Ctrl+C must not leave the Docker CLI/container running in the background.
        abort_child()
        for reader in readers:
            reader.join(timeout=2)
        raise

    if output_exceeded.is_set() or timed_out:
        abort_child()

    process.wait()
    for reader in readers:
        reader.join(timeout=2)

    if any(reader.is_alive() for reader in readers):
        process.kill()
        raise DoeaklandError("Unable to close sandbox output streams after process termination.")
    if output_exceeded.is_set():
        raise DoeaklandError("Sandbox output exceeded 1 MiB on stdout or stderr; execution was stopped.")
    if timed_out:
        raise DoeaklandError(f"Sandbox timed out after {timeout} seconds.")
    return process.returncode, bytes(stdout), bytes(stderr)


def _docker_mount_source(source: Path) -> str:
    value = os.fspath(source)
    # Docker's --mount parser uses commas as field separators even though
    # subprocess receives an argument list (there is no shell to quote here).
    if "," in value or any(ord(character) < 32 for character in value):
        raise DoeaklandError("Sandbox source path contains a character unsupported by Docker --mount (comma or control character).")
    return value


def sandbox_run(language: str, source: Path, timeout: int) -> int:
    language = language.lower()
    if language not in LANGUAGES:
        raise DoeaklandError(f"Unsupported language: {language}")
    image, command_template, extensions = LANGUAGES[language]
    if source.is_symlink():
        raise DoeaklandError("Sandbox input must not be a symbolic link.")
    source = source.resolve(strict=True)
    if not source.is_file():
        raise DoeaklandError("Sandbox input must be a regular source file.")
    if source.suffix.lower() not in extensions:
        raise DoeaklandError(f"{language} source must use one of: {', '.join(extensions)}")
    if source.stat().st_size > MAX_SOURCE_BYTES:
        raise DoeaklandError(f"Source exceeds {MAX_SOURCE_BYTES} bytes.")
    docker = shutil.which("docker")
    if not docker:
        raise DoeaklandError("Docker is required. Doeakland will not fall back to unsandboxed host execution.")
    filename = source.name
    container_source = f"/src/{filename}"
    container_name = f"doeakland-{uuid.uuid4().hex}"
    mount_source = _docker_mount_source(source)
    command = [docker, "run", "--rm", "--init", "--name", container_name, "--pull=never", "--network=none",
               "--read-only", "--memory=256m", "--memory-swap=256m", "--cpus=1",
               "--pids-limit=64", "--cap-drop=ALL", "--security-opt=no-new-privileges",
               "--user=65534:65534", "--tmpfs", "/tmp:rw,nosuid,nodev,size=128m,mode=1777",
               "--mount", f"type=bind,src={mount_source},dst={container_source},readonly",
               "--workdir", "/tmp", "--env", "HOME=/tmp", "--env", "TMPDIR=/tmp"]
    if language in ("c", "cpp"):
        command += ["--env", f"SRC={filename}"]
    elif language == "go":
        command += ["--env", "GOTOOLCHAIN=local", "--env", "GOPROXY=off",
                    "--env", "GOSUMDB=off", "--env", "GOCACHE=/tmp/go-cache"]
    command.append(image)
    if language in ("c", "cpp"):
        command.extend(command_template)
    else:
        command.extend([container_source if item == "{source}" else item for item in command_template])

    def stop_container() -> None:
        try:
            stopped = subprocess.run(
                [docker, "stop", "--time=1", container_name],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=5, check=False,
            )
            if stopped.returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
        # If graceful stop fails or times out, make a best-effort hard stop.
        try:
            subprocess.run(
                [docker, "kill", container_name],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=5, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    returncode, stdout, stderr = _capture_bounded(command, timeout, on_abort=stop_container)
    if stdout:
        sys.stdout.buffer.write(stdout)
    if stderr:
        sys.stderr.buffer.write(stderr)
    return returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="doeakland", description=f"Doeakland {VERSION} language and library tools")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version")
    language_run = sub.add_parser("run", help="Run a Doeakland .doe source file")
    language_run.add_argument("source", type=Path)
    language_check = sub.add_parser("check", help="Parse and validate a Doeakland .doe source file")
    language_check.add_argument("source", type=Path)
    library = sub.add_parser("library", help="Create and verify content-addressed Doeakland libraries")
    library_sub = library.add_subparsers(dest="library_command", required=True)
    create = library_sub.add_parser("create")
    create.add_argument("source", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--name", required=True)
    create.add_argument("--version", required=True)
    verify = library_sub.add_parser("verify")
    verify.add_argument("library", type=Path)
    key = sub.add_parser("key", help="Manage the Doeakland monthly entitlement")
    key_sub = key.add_subparsers(dest="key_command", required=True)
    key_sub.add_parser("install", help="Install a signed key into the OS credential store")
    key_sub.add_parser("status", help="Show entitlement status without revealing the key")
    key_sub.add_parser("remove", help="Remove the locally stored key")
    sandbox = sub.add_parser("sandbox", help="Run supported foreign-language source inside Docker isolation")
    sandbox_sub = sandbox.add_subparsers(dest="sandbox_command", required=True)
    run = sandbox_sub.add_parser("run")
    run.add_argument("--language", required=True, choices=sorted(LANGUAGES))
    run.add_argument("source", type=Path)
    run.add_argument("--timeout", type=int, default=10)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "key":
            if args.key_command == "install":
                import getpass
                token = getpass.getpass("Paste Doeakland monthly key (input hidden): ").strip()
                claims = verify_online(token)
                save_token(token)
                print(f"Installed Doeakland entitlement; expires at Unix time {claims['exp']}.")
                return 0
            if args.key_command == "status":
                token = load_token()
                if not token:
                    print("No Doeakland key installed.")
                    return 1
                claims = verify_online(token)
                print(f"VALID: Doeakland entitlement; expires at Unix time {claims['exp']}.")
                return 0
            if args.key_command == "remove":
                remove_token()
                print("Removed the locally stored Doeakland key.")
                return 0
        if args.command == "version":
            print(f"Doeakland {VERSION}")
            return 0
        if args.command == "check":
            source = args.source.resolve(strict=True)
            if source.suffix.lower() != ".doe":
                raise DoeaklandSyntaxError("Doeakland source files must use the .doe extension")
            Parser(source.read_text(encoding="utf-8")).parse()
            print(f"Syntax OK: {source}")
            return 0
        if args.command == "run":
            require_entitlement()
            run_file(args.source)
            return 0
        if args.command == "library" and args.library_command == "create":
            require_entitlement()
            create_library(args.source, args.destination, args.name, args.version)
            count = verify_library(args.destination)
            print(f"Verified Doeakland library {args.name}@{args.version}: {count} files")
            return 0
        if args.command == "library" and args.library_command == "verify":
            require_entitlement()
            count = verify_library(args.library)
            print(f"VERIFIED: {args.library} ({count} files)")
            return 0
        if args.command == "sandbox" and args.sandbox_command == "run":
            require_entitlement()
            if not 1 <= args.timeout <= 60:
                raise DoeaklandError("Sandbox timeout must be between 1 and 60 seconds.")
            return sandbox_run(args.language, args.source, args.timeout)
        parser.error("Unknown command")
    except (DoeaklandError, DoeaklandRuntimeError, DoeaklandSyntaxError, EntitlementError, OSError, ValueError) as exc:
        print(f"[Doeakland Error] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
