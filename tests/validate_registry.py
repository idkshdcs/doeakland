import json
import re
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def github_url(value, *, repository=False):
    parsed = urlparse(value)
    require(parsed.scheme == "https", f"URL must use HTTPS: {value}")
    require(parsed.hostname == "github.com", f"URL must point to github.com: {value}")
    require(not parsed.query and not parsed.fragment, f"URL must not contain query/fragment: {value}")
    parts = [part for part in parsed.path.split("/") if part]
    require(len(parts) == 2 if repository else len(parts) >= 2,
            f"Unexpected GitHub URL path: {value}")
    require(all(part not in (".", "..") for part in parts), f"Invalid GitHub URL path: {value}")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


registry = load_json(ROOT / "registry/languages.json")
snippets = load_json(ROOT / "snippets/index.json")
schema = load_json(ROOT / "spec/adapter.schema.json")
registry_schema = load_json(ROOT / "spec/registry.schema.json")
release_version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()

require(registry.get("schemaVersion") == 2, "unsupported registry schemaVersion")
require(registry.get("version") == "0.202", "Doeakland release version must be 0.202")
require(release_version == registry.get("version"), "VERSION and registry release version must match")
require(registry_schema.get("properties", {}).get("version", {}).get("const") == "0.202",
        "registry schema must pin the current release version")
require(registry_schema.get("properties", {}).get("schemaVersion", {}).get("const") == 2,
        "registry schema must pin schema version 2")
require(registry.get("registry") == "Doeakland", "registry identity must be Doeakland")
require(snippets.get("schemaVersion") == 1, "unsupported snippets schemaVersion")
require(schema.get("$schema", "").endswith("2020-12/schema"), "adapter schema must use JSON Schema 2020-12")

languages = {}
for language in registry.get("languages", []):
    language_id = language.get("id", "")
    require(re.fullmatch(r"[a-z][a-z0-9_-]*", language_id) is not None,
            f"invalid language id: {language_id!r}")
    require(language_id not in languages, f"duplicate language id: {language_id}")
    languages[language_id] = language

    require(bool(language.get("displayName")), f"{language_id}: displayName is required")
    require(language.get("status") == "supported",
            f"{language_id}: release 0.202 adapters must be supported")

    upstream = language["upstream"]
    repository = upstream["repository"]
    github_url(repository, repository=True)
    branch = upstream["branch"]
    require(isinstance(branch, str) and branch and not branch.startswith("/") and
            ".." not in branch.split("/"), f"{language_id}: invalid upstream branch")
    require(upstream["branchUrl"] == repository.rstrip("/") + "/tree/" + branch,
            f"{language_id}: branch URL mismatch")
    github_url(upstream["branchUrl"])

    runtime = language["runtime"]
    require(runtime["automaticInstall"] is False,
            f"{language_id}: automatic runtime installation must remain disabled")
    expected_arguments = {
        "python": ["-c", "{code}"],
        "nodejs": ["-e", "{code}"],
        "java": ["-Dfile.encoding=UTF-8", "{source}"],
        "c": ["{source}", "-o", "{output}"],
        "cpp": ["-std=c++20", "{source}", "-o", "{output}"],
        "go": ["run", "{source}"],
    }
    require(runtime.get("arguments") == expected_arguments.get(language_id),
            f"{language_id}: fixed runtime argument contract mismatch")
    expected_transport = "argument" if language_id in {"python", "nodejs"} else "temporary-file"
    require(runtime.get("sourceTransport") == expected_transport,
            f"{language_id}: source transport contract mismatch")
    executables = runtime.get("executables")
    require(isinstance(executables, dict) and
            set(executables) == {"windows", "linux", "macos"},
            f"{language_id}: executable map must cover Windows, Linux, and macOS")
    expected_executables = {
        "python": {"windows": ["python"], "linux": ["python3", "python"], "macos": ["python3", "python"]},
        "nodejs": {"windows": ["node"], "linux": ["node"], "macos": ["node"]},
        "java": {"windows": ["java"], "linux": ["java"], "macos": ["java"]},
        "c": {"windows": ["gcc", "clang"], "linux": ["gcc", "clang"], "macos": ["clang", "gcc"]},
        "cpp": {"windows": ["g++", "clang++"], "linux": ["g++", "clang++"], "macos": ["clang++", "g++"]},
        "go": {"windows": ["go"], "linux": ["go"], "macos": ["go"]},
    }
    require(executables == expected_executables.get(language_id),
            f"{language_id}: platform executable allowlist mismatch")
    for platform, names in executables.items():
        require(platform in {"windows", "linux", "macos"},
                f"{language_id}: unsupported platform key {platform!r}")
        require(isinstance(names, list) and names,
                f"{language_id}: executable list for {platform} is required")
        for name in names:
            require(isinstance(name, str) and
                    re.fullmatch(r"[A-Za-z0-9_.+-]+", name) is not None,
                    f"{language_id}: executable must be a bare command name, not a path: {name!r}")

    ziplang = language["ziplang"]
    require(ziplang.get("syntax") == f"calcutol:{language_id}(code)",
            f"{language_id}: ZipLang syntax must match its canonical adapter identifier")
    require(isinstance(ziplang.get("minimumVersion"), str) and ziplang["minimumVersion"],
            f"{language_id}: minimumVersion is required")
    require(ziplang.get("adapterStatus") == "supported",
            f"{language_id}: release 0.202 ZipLang adapter must be supported")
    require(ziplang.get("minimumVersion") == "0.3.1",
            f"{language_id}: minimum ZipLang runtime must be 0.3.0")

    execution = language["execution"]
    require(execution.get("mode") == "local-child-process",
            f"{language_id}: only local-child-process mode is permitted")
    require(execution.get("shell") is False,
            f"{language_id}: shell execution must be disabled")
    timeout = execution.get("timeoutSeconds")
    require(isinstance(timeout, int) and not isinstance(timeout, bool) and 1 <= timeout <= 30,
            f"{language_id}: timeoutSeconds must be between 1 and 30")
    require(execution.get("supportsCancellation") is True,
            f"{language_id}: cancellation support is required")
    require(execution.get("inheritsUserPermissions") is True,
            f"{language_id}: permission inheritance must be explicit")
    require(execution.get("maxSourceBytes") == 65536,
            f"{language_id}: source size limit must be 64 KiB")
    require(execution.get("maxOutputBytesPerStream") == 1048576,
            f"{language_id}: output limit must be 1 MiB per stream")
    require(execution.get("outputEncoding") == "utf-8",
            f"{language_id}: output encoding must be UTF-8")
    require(execution.get("workingDirectory") == "project",
            f"{language_id}: adapter working directory must be the project")
    require(set(execution.get("captures", [])) >= {"stdout", "stderr"},
            f"{language_id}: stdout and stderr capture are required")
    expected_doc_url = f"https://github.com/idkshdcs/doeakland/blob/main/adapters/{language_id}/README.md"
    require(language.get("documentation") == expected_doc_url,
            f"{language_id}: documentation URL must match its canonical adapter page")
    github_url(language.get("documentation", ""))
    adapter_doc = ROOT / "adapters" / language_id / "README.md"
    require(adapter_doc.is_file() and
            "**Status:** Supported in Doeakland 0.202 with ZipLang 0.3.0" in adapter_doc.read_text(encoding="utf-8"),
            f"{language_id}: adapter documentation must match supported release status")


expected_languages = {"python", "nodejs", "java", "c", "cpp", "go"}
require(list(languages) == ["python", "nodejs", "java", "c", "cpp", "go"],
        "supported adapters must use the canonical deterministic registry order")
require(set(languages) == expected_languages,
        f"release 0.202 must publish exactly these six adapters: {sorted(expected_languages)}")

snippet_ids = set()
for snippet in snippets.get("snippets", []):
    snippet_id = snippet.get("id", "")
    require(isinstance(snippet_id, str) and snippet_id and snippet_id not in snippet_ids,
            f"invalid or duplicate snippet id: {snippet_id!r}")
    snippet_ids.add(snippet_id)
    require(snippet.get("language") in languages or snippet.get("language") == "ziplang",
            f"{snippet_id}: unknown snippet language")
    relative = PurePosixPath(snippet.get("path", ""))
    require(not relative.is_absolute() and relative.parts and
            all(part not in ("", ".", "..") for part in relative.parts),
            f"{snippet_id}: snippet path must be a clean relative path")
    path = (ROOT / Path(*relative.parts)).resolve()
    require(path == ROOT or ROOT in path.parents,
            f"{snippet_id}: snippet path escapes repository (including symlinks)")
    require(path.is_file(), f"{snippet_id}: missing snippet file: {relative}")

ziplang_examples = {
    snippet.get("id", "").removeprefix("ziplang-calcutol-"): snippet
    for snippet in snippets.get("snippets", [])
    if snippet.get("format") == "ziplang-source"
}
require(set(ziplang_examples) >= expected_languages,
        "every supported language must have a ZipLang calcutol example")
for language_id in expected_languages:
    example = ziplang_examples[language_id]
    example_path = ROOT / Path(*PurePosixPath(example["path"]).parts)
    require(f"calcutol:{language_id}(" in example_path.read_text(encoding="utf-8"),
            f"{language_id}: ZipLang example must call its matching adapter")

print(f"Validated {len(languages)} language(s) and {len(snippet_ids)} snippet(s).")
