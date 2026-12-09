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
    require(len(parts) == (2 if repository else 2), f"Unexpected GitHub URL path: {value}")
    if repository:
        require(all(part not in (".", "..") for part in parts), f"Invalid repository URL: {value}")
    return parsed


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


registry = load_json(ROOT / "registry/languages.json")
snippets = load_json(ROOT / "snippets/index.json")
schema = load_json(ROOT / "spec/adapter.schema.json")

require(registry.get("schemaVersion") == 1, "unsupported registry schemaVersion")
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
    require(language.get("status") in {"experimental", "supported", "deprecated"},
            f"{language_id}: invalid status")

    upstream = language["upstream"]
    repository = upstream["repository"]
    github_url(repository, repository=True)
    branch = upstream["branch"]
    require(isinstance(branch, str) and branch and not branch.startswith("/") and
            ".." not in branch.split("/"), f"{language_id}: invalid upstream branch")
    expected_branch_url = repository.rstrip("/") + "/tree/" + branch
    require(upstream["branchUrl"] == expected_branch_url,
            f"{language_id}: branch URL mismatch")

    runtime = language["runtime"]
    require(runtime["automaticInstall"] is False,
            f"{language_id}: automatic runtime installation must remain disabled")
    require(isinstance(runtime.get("arguments"), list) and
            all(isinstance(arg, str) for arg in runtime["arguments"]),
            f"{language_id}: runtime arguments must be strings")
    executables = runtime.get("executables")
    require(isinstance(executables, dict) and executables,
            f"{language_id}: executable map is required")
    for platform, names in executables.items():
        require(platform in {"windows", "linux", "macos"},
                f"{language_id}: unsupported platform key {platform!r}")
        require(isinstance(names, list) and names,
                f"{language_id}: executable list for {platform} is required")
        for name in names:
            require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.+-]+", name),
                    f"{language_id}: executable must be a bare command name, not a path: {name!r}")

    ziplang = language["ziplang"]
    require(isinstance(ziplang.get("syntax"), str) and ziplang["syntax"],
            f"{language_id}: ZipLang syntax is required")
    require(isinstance(ziplang.get("minimumVersion"), str) and ziplang["minimumVersion"],
            f"{language_id}: minimumVersion is required")
    require(ziplang.get("adapterStatus") in {"experimental", "supported", "deprecated"},
            f"{language_id}: invalid adapterStatus")

    execution = language["execution"]
    require(execution.get("mode") == "local-child-process",
            f"{language_id}: only local-child-process mode is permitted")
    require(execution.get("shell") is False,
            f"{language_id}: shell execution must be disabled")
    require(isinstance(execution.get("timeoutSeconds"), int) and
            1 <= execution["timeoutSeconds"] <= 300,
            f"{language_id}: timeoutSeconds must be between 1 and 300")
    require(execution.get("supportsCancellation") is True,
            f"{language_id}: cancellation support is required")
    require(execution.get("inheritsUserPermissions") is True,
            f"{language_id}: permission inheritance must be explicit")
    require(set(execution.get("captures", [])) >= {"stdout", "stderr"},
            f"{language_id}: stdout and stderr capture are required")

    documentation = language.get("documentation", "")
    github_url(documentation)


require(bool(languages), "registry must contain at least one language")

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

print(f"Validated {len(languages)} language(s) and {len(snippet_ids)} snippet(s).")
