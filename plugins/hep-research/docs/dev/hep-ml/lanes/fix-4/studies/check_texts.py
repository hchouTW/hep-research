"""Checks of the closing texts (unit FIX-4): T1 to T4, T9 and T10 of the card. Standard library only.

Usage: python3 check_texts.py [--root PLUGIN_ROOT] [--refuse-open-marks]
--refuse-open-marks: open marks are a fault. Prints JSON; exit 1 when something is wrong. broken_variants.py runs it on damaged copies.
"""
import argparse
import getpass
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEXTS = {"changelog": "CHANGELOG.md", "readme": "skills/hep-ml/README.md", "matrix": "docs/capability-matrix.md",
         "map": "docs/capability-map.json", "validation": "VALIDATION.md", "follow_ups": "docs/dev/hep-ml/follow-ups.md"}
STALE = re.compile(r"in preparation|registered only|not-implemented|headings only|stays under 8 KiB|no `bdt` job", re.I)
PARKED = re.compile(r"omnifold_train|omnifold-training")  # a lane that is not merged leaves no trace
MARK = re.compile(r"OPEN-(?:JN-6|FIX-2|FIX-5|Q3|K|H)\b")
PRIVATE = re.compile(r"/(?:ceph|home|scratch)/|\b\w+-wn\d+|" + re.escape(getpass.getuser()), re.I)  # shared paths, nodes, the user
P0_SHA256 = "b93721d3271e65c13c275cae9a6d13687bebbc84a2f85f086ea9aeaec78a3056"  # the P0 entries as on the release branch, ae6ebad46


def between(text, name):
    found = re.search(rf"<!-- {re.escape(name)} begin.*?-->\n(.*?)<!-- {re.escape(name)} end -->", text, re.S)
    if not found:
        raise SystemExit(f"no marks {name}")
    return found.group(1)


def sources(root):
    """name -> path of every script, asset, page and test module of the plugin."""
    files = {}
    for path in root.rglob("*"):
        if path.suffix in (".py", ".md") and "docs/dev" not in path.as_posix():
            files.setdefault(path.name, []).append(path)
    return files


def names_and_options(where, text, files):
    """Every *.py and *.md that a paragraph names exists, and each option stands in a file that the same paragraph names."""
    problems = []
    for part in re.split(r"\n(?=- )|\n(?=\| )", text):
        named = {Path(n).name for n in re.findall(r"[\w./-]+\.(?:py|md)\b", part)}
        missing = {n for n in named if n not in files}
        problems += [f"{where}: {n} does not exist" for n in sorted(missing)]
        known = "".join(p.read_text(encoding="utf-8") for n in named - missing if n.endswith(".py") for p in files[n])
        for option in sorted(set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", part))):
            if not re.search(re.escape(option) + r"(?![\w-])", known):
                problems.append(f"{where}: option {option} is in none of {sorted(named)}")
    return problems


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--root", type=Path, default=HERE.parents[5])
    p.add_argument("--refuse-open-marks", action="store_true")
    a = p.parse_args()
    root = a.root
    text = {k: (root / v).read_text(encoding="utf-8") for k, v in TEXTS.items()}
    unreleased = text["changelog"].split("\n## ")[1]
    tool_entries = between(unreleased, "HEP-ML-STRENGTHENING")
    rows = "\n".join(line for line in text["matrix"].split("\n") if "| hep-ml |" in line)
    section = text["validation"].split("\n## HEP-ML-STRENGTHENING")[1].split("\n## ")[0]
    problems, files = [], sources(root)
    for where, body in (("changelog", unreleased), ("readme", text["readme"]), ("matrix", rows), ("map", text["map"])):
        problems += [f"{where}: {m.group(0)}" for rule in (STALE, PARKED) for m in rule.finditer(body)]
    problems += names_and_options("changelog", tool_entries, files)
    problems += names_and_options("readme", text["readme"].split("Script notes:")[1].split("\n## ")[0], files)
    problems += names_and_options("matrix", "\n".join(x for x in rows.split("\n") if "E6" in x), files)
    if hashlib.sha256(between(unreleased, "HEP-ML-P0").encode()).hexdigest() != P0_SHA256:
        problems.append("changelog: the P0 entries differ from the base")
    numbers = json.loads((HERE / "numbers.json").read_text(encoding="utf-8"))
    for row in numbers:
        if row["text"] not in section:
            problems.append(f"validation: {row['text']!r} is not in the section")
        record = (root / "docs/dev/hep-ml/lanes" / row["record"]).read_text(encoding="utf-8")
        if row["record_text"] not in record:
            problems.append(f"validation: {row['record_text']!r} is not in {row['record']}")
    marks = [f"{k}: {m}" for k in text for m in MARK.findall(text[k])]
    if a.refuse_open_marks:
        problems += [f"open mark, {m}" for m in marks]
    for where, body in (("changelog", tool_entries), ("readme", text["readme"]), ("matrix", rows), ("validation", section), ("follow_ups", text["follow_ups"])):
        problems += [f"{where}: private text {m.group(0)!r}" for m in PRIVATE.finditer(body)]
    print(json.dumps({"problems": problems, "numbers": len(numbers), "open_marks": marks}, indent=1))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
