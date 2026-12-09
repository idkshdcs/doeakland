import json
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
registry = json.loads((ROOT / "registry/languages.json").read_text(encoding="utf-8"))
snippets = json.loads((ROOT / "snippets/index.json").read_text(encoding="utf-8"))
schema = json.loads((ROOT / "spec/adapter.schema.json").read_text(encoding="utf-8"))

assert registry["schemaVersion"] == 1
assert snippets["schemaVersion"] == 1
assert schema["$schema"].endswith("2020-12/schema")

languages = {}
for language in registry["languages"]:
    language_id = language["id"]
    assert language_id not in languages, f"duplicate language id: {language_id}"
    languages[language_id] = language

    upstream = language["upstream"]
    assert urlparse(upstream["repository"]).scheme == "https"
    expected_branch_url = upstream["repository"].rstrip("/") + "/tree/" + upstream["branch"]
    assert upstream["branchUrl"] == expected_branch_url, f"branch URL mismatch: {language_id}"
    assert language["runtime"]["automaticInstall"] is False
    assert language["execution"]["mode"] == "local-child-process"
    assert language["execution"]["shell"] is False
    assert 1 <= language["execution"]["timeoutSeconds"] <= 300

snippet_ids = set()
for snippet in snippets["snippets"]:
    assert snippet["id"] not in snippet_ids, f"duplicate snippet id: {snippet['id']}"
    snippet_ids.add(snippet["id"])
    assert snippet["language"] in languages or snippet["language"] == "ziplang"
    path = (ROOT / snippet["path"]).resolve()
    assert path.is_relative_to(ROOT), f"snippet path escapes repository: {snippet['path']}"
    assert path.is_file(), f"missing snippet: {snippet['path']}"

print(f"Validated {len(languages)} language(s) and {len(snippet_ids)} snippet(s).")
