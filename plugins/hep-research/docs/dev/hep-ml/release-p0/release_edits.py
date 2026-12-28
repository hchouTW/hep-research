"""The edits of the release commit, as in 0.93.0. Works in the current folder, plugins/hep-research of a separate checkout.
Called by 4-release-commit.sh. Usage: release_edits.py NEW_VERSION YYYY-MM-DD PR_NUMBER"""
import json
import re
import sys
from pathlib import Path

new_version, day, pull_request = sys.argv[1:]
old = json.loads(Path(".claude-plugin/plugin.json").read_text())["version"]
files = """.claude-plugin/plugin.json .codex-plugin/plugin.json README.md adapters/cr-propagation/assets/usine_translate.py examples/bc-usine-reproduction/run.py
profiles/theory/cr-positron-phenomenology/scripts/make_artifacts.py profiles/theory/cr-secondary-antiprotons/scripts/make_artifacts.py
profiles/theory/cr-secondary-ratio/scripts/make_artifacts.py profiles/theory/dis-parton-model/scripts/make_artifacts.py
profiles/theory/drell-yan-lo/scripts/make_artifacts.py profiles/theory/heliospheric-modulation/scripts/make_artifacts.py
profiles/theory/tmd-gaussian-lo/scripts/make_artifacts.py pyproject.toml skills/hep-citations/assets/reading-notes-record-template.json
skills/hep-detector/assets/response-synthetic.example.json""".split()
for name in files:
    text = Path(name).read_text(encoding="utf-8")
    assert text.count(old) == 1, (name, text.count(old))
    Path(name).write_text(text.replace(old, new_version), encoding="utf-8")
path = Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
assert text.count("## Unreleased\n") == 1
path.write_text(text.replace("## Unreleased\n", f"## {new_version} ({day})\n\nRelease with PR #{pull_request}. **Changed results** in three hep-ml scripts (details below).\n"), encoding="utf-8")
path = Path(".gitattributes")
lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
window = [i for i, t in enumerate(lines) if re.fullmatch(r"/release-manifests/[\d.]+\.json -export-ignore\n", t)]
lines.insert(window[-1] + 1, f"/release-manifests/{new_version}.json -export-ignore\n")
del lines[window[0]]
path.write_text("".join(lines), encoding="utf-8")
path = Path("docs/evidence/sci-fixes.json")
ledger = json.loads(path.read_text(encoding="utf-8"))
shipped = set()
for e in ledger["fixes"]:
    if e["changelog"]["kind"] == "unreleased":
        shipped.add(e["id"])
        e["changelog"] = {"kind": "release", "release": new_version, **{k: v for k, v in e["changelog"].items() if k == "detail"}}
path.write_text(json.dumps(ledger, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
for path in sorted(Path("docs/evidence/advisories").glob("SFA-*.json")):
    a = json.loads(path.read_text(encoding="utf-8"))
    if set(a["ledger"]) <= shipped:
        for block in a["affected"]:
            for r in block["ranges"]:
                r["events"].append({"fixed": new_version})
            block["database_specific"]["fixed_basis"] = f"fixed with PR #{pull_request}, released in {new_version}"
        path.write_text(json.dumps(a, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("fixed in", new_version, path.stem)
print(old, "->", new_version, sorted(shipped))
