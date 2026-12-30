"""Checks of the closing texts (unit FIX-4): T1 to T4, T9 and T10 of the card. Standard library only.

Usage: python3 check_texts.py [--root PLUGIN_ROOT] [--refuse-open-marks] [--accept-numbers]
--refuse-open-marks: open marks are a fault. Prints JSON; exit 1 when something is wrong. broken_variants.py runs it on damaged copies.

Numbers, two checks. (1) numbers.json: measured numbers with the words of the record that they come from; text and record must hold them.
(2) numbers-read.json: every number of the CHANGELOG block, the README of the skill and the VALIDATION section, in order. Any change, also a
new, missing or exchanged number, is a fault until somebody has read it against its record and runs --accept-numbers, which writes the list.
Not seen by any check: what a sentence says about its numbers (numbers.json compares text with text: both can agree and the sentence still
be wrong, as "2,080 of them" was); a wrong number that was accepted; whether a record is right; numbers written as words, except the counts
of scripts and pages; numbers outside the three texts. The parked lane is searched by script name and by a few phrases, not by meaning.
"""
import argparse
import difflib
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
# a lane that is not merged leaves no trace; the page section on the method OmniFold itself ("ML unfolding (training side)") stays allowed
PARKED = re.compile(r"omnifold[\s_-]+train|omnifold\s+(?:tool|script)|\bWP-H\b|\blane H\b", re.I)
NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?:e-?\d+)?(?![\d])")
UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {20: "twenty", 30: "thirty", 40: "forty", 50: "fifty", 60: "sixty"}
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


def in_words(count):
    if count < 20:
        return UNITS[count]
    return TENS[count // 10 * 10] + (f"-{UNITS[count % 10]}" if count % 10 else "")


def counts(root, readme, entries):
    """The counts of scripts and pages that the README and the CHANGELOG write as words."""
    skill, problems = root / "skills/hep-ml", []
    announced = len(set(re.findall(r"new `scripts/(\w+\.py)`", entries)))
    for where, body, wanted in (("readme", readme, f"{in_words(len(list((skill / 'scripts').glob('*.py'))))} helpers"),
                                ("readme", readme, f"{in_words(len(list((skill / 'references').glob('*.md'))))} references"),
                                ("changelog", entries, f"{in_words(announced)} new scripts")):
        if not re.search(rf"(?<![\w-]){wanted}", body):
            problems.append(f"{where}: {wanted!r} expected")
    return problems


def changed_numbers(where, seen, body):
    """Differences between the numbers of a text and the list that was read against the records."""
    found, problems = NUMBER.findall(body), []
    for kind, a, b, c, d in difflib.SequenceMatcher(None, seen, found, autojunk=False).get_opcodes():
        if kind != "equal":
            problems.append(f"{where}: numbers {seen[a:b]} were read, the text has {found[c:d]} after {found[max(c - 3, 0):c]}")
    return problems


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
    p.add_argument("--accept-numbers", action="store_true", help="write numbers-read.json; only after reading the changed sentences against their records")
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
    skill_files = [f for folder in ("skills", "tests/skills/hep_ml") for f in (root / folder).rglob("*") if f.suffix in (".md", ".py", ".json", ".yaml")]
    for where, body in [("validation", section)] + [(f.relative_to(root).as_posix(), f.read_text(encoding="utf-8")) for f in skill_files]:
        if where != TEXTS["readme"]:
            problems += [f"{where}: {m.group(0)}" for m in PARKED.finditer(body)]
    bodies = {"changelog": tool_entries, "readme": text["readme"], "validation": section}
    problems += counts(root, text["readme"], tool_entries)
    listed = HERE / "numbers-read.json"
    if a.accept_numbers:
        lines = [f' "{k}": {json.dumps(NUMBER.findall(v))}' for k, v in bodies.items()]
        listed.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    seen = json.loads(listed.read_text(encoding="utf-8"))
    for where, body in bodies.items():
        problems += changed_numbers(where, seen[where], body)
    numbers = json.loads((HERE / "numbers.json").read_text(encoding="utf-8"))
    for row in numbers:
        where = row.get("in", "validation")
        if row["text"] not in " ".join(bodies[where].split()):
            problems.append(f"{where}: {row['text']!r} is not in the text")
        record = (root / "docs/dev/hep-ml/lanes" / row["record"]).read_text(encoding="utf-8")
        if row["record_text"] not in record:
            problems.append(f"{where}: {row['record_text']!r} is not in {row['record']}")
    marks = [f"{k}: {m}" for k in text for m in MARK.findall(text[k])]
    if a.refuse_open_marks:
        problems += [f"open mark, {m}" for m in marks]
    for where, body in (("changelog", tool_entries), ("readme", text["readme"]), ("matrix", rows), ("validation", section), ("follow_ups", text["follow_ups"])):
        problems += [f"{where}: private text {m.group(0)!r}" for m in PRIVATE.finditer(body)]
    print(json.dumps({"problems": problems, "numbers": len(numbers), "numbers_read": {k: len(v) for k, v in seen.items()}, "open_marks": marks}, indent=1))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
