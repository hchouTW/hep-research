#!/usr/bin/env python3
"""Compare the page detector-signal-ml.md with the records of lane P1 (rows L4, N1, S1, S2 of the card).

Usage: check_records.py PLUGIN_ROOT SOURCES BASE [--page FILE] [--claims FILE] [--pulse-commit COMMIT]
SOURCES: folder with <arXiv number>/flow.txt, the text of the PDF made by pdftotext; its first page names the version.
BASE: commit of the hep-detector pages before the lane. --pulse-commit: compare with the numbers of P2 at another commit.
Prints JSON; exit 0 without problems, 1 with problems, 2 for bad input.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ARXIV = re.compile(r"arXiv:(\d{4}\.\d{4,5})(v\d+)?")
BLOCK = re.compile(r"<!-- example: source citation -->(.*?)<!-- /example -->", re.S)


def flat(text: str) -> str:
    """One line; ligatures and dashes unified; hyphens at line ends and all white space around them removed."""
    for glyph, plain in (("ﬁ", "fi"), ("ﬂ", "fl"), ("ﬀ", "ff"), ("–", "-"), ("’", "'")):
        text = text.replace(glyph, plain)
    return re.sub(r"\s+", " ", text)


def claim_problems(page: str, claims: dict, sources: Path) -> tuple[list[str], int]:
    problems, phrases = [], 0
    known = {source["arxiv"]: source for source in claims["sources"]}
    for number, version in set(ARXIV.findall(page)):
        if number not in known:
            problems.append(f"arXiv:{number} is not in the record")
        elif version != known[number]["version"]:
            problems.append(f"arXiv:{number}: version {version or 'missing'} in the page, {known[number]['version']} in the record")
    outside = BLOCK.sub("", page)
    problems += [f"arXiv:{number} outside an example block" for number, _ in ARXIV.findall(outside)]
    problems += [f"block without a date of reading: {flat(b)[:60]}" for b in BLOCK.findall(page) if not re.search(r"read \d{4}-\d\d-\d\d", flat(b), re.I)]
    for number, source in known.items():
        if number not in page:
            problems.append(f"arXiv:{number} is in the record, not in the page")
        pages = (sources / number / "flow.txt").read_text(encoding="utf-8").split("\f")
        if f"arXiv:{number}{source['version']}" not in pages[0]:
            problems.append(f"arXiv:{number}: the text is not {source['version']}")
        for claim in source["claims"]:
            text = flat(pages[claim["pdf_page"] - 1])
            for phrase in claim["phrases"]:
                phrases += 1
                if flat(phrase) not in text:
                    problems.append(f"arXiv:{number} p. {claim['pdf_page']}: not found: {phrase}")
    return problems, phrases


def number_problems(page: str, used: dict, table: str, asset: str, section) -> tuple[list[str], int]:
    problems, count = [], 0
    table = re.sub(r"\s*\[(?:was|new)[^\]]*\]", "", table)  # an old value in brackets is no source
    for entry in used["taken"]:
        body = flat(section(page, entry["page"]))
        part = re.search(rf"^## {entry['section']}\b.*?(?=^## |\Z)", table, re.S | re.M)
        # one table row, or one bullet or paragraph
        parts = re.split(r"\n(?=\||- |\n)", part.group(0)) if part else []
        row = [flat(p) for p in parts if entry["row"] in flat(p)]
        if len(row) != 1:
            problems.append(f"{entry['section']}: {len(row)} rows with {entry['row']!r}")
            continue
        for printed, source in entry["values"].items():
            count += 1
            if printed not in body:
                problems.append(f"#{entry['page']}: {printed!r} is not in the page")
            if flat(source) not in row[0]:
                problems.append(f"{entry['row']!r}: {source!r} is not in the row")
    for entry in used["headers"]:
        count += 1
        if entry["text"] not in flat(section(page, entry["page"])):
            problems.append(f"#{entry['page']}: {entry['text']!r} is not in the page")
    for entry in used["from_help"]:
        count += 1
        if entry["text"] not in flat(section(page, entry["page"])):
            problems.append(f"#{entry['page']}: {entry['text']!r} is not in the page")
        if entry["source"] not in flat(asset):
            problems.append(f"help: not found: {entry['source']}")
    listed = {}
    for entry in used["taken"]:
        listed.setdefault(entry["page"], []).extend(entry["values"])
    for anchor in ("noise", "comparing-at-equal-bias", "predicted-uncertainty", "overlapping-pulses", "splits-by-run-and-by-channel"):
        body = flat(BLOCK.sub("", section(page, anchor)))
        for found in re.findall(r"[−-]?\d+\.\d+ \(\d+\.\d+\)|\d+% \(\d+%\)|\d+\.\d+%", body):  # value (scatter): always a number of P2
            if not any(found in text for text in listed.get(anchor, [])):
                problems.append(f"#{anchor}: {found} is not in numbers-used.json")
    return problems, count


def untouched(before: str, after: str) -> bool:
    """Equal apart from links and the one clause added to the calorimeter page."""
    def bare(text):
        text = text.replace("[uncertainty and calibration](../../hep-ml/references/uncertainty-and-calibration.md)", "")
        text = re.sub(r"\s*\(?\[[^\]]*\]\([^)\s]+\)[,)]*", " ", text).replace(", and so does learned splitting", "")
        text = text.replace("and so does learned splitting", "")
        return re.sub(r"[\s,]+", "", text).replace(")", "").replace("(", "")
    return bare(before) == bare(after)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", type=Path)
    parser.add_argument("sources", type=Path)
    parser.add_argument("base")
    parser.add_argument("--page", type=Path)
    parser.add_argument("--claims", type=Path)
    parser.add_argument("--pulse-commit")
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root))
    from tests.skills.hep_ml import test_lane_p1 as lane
    folder = root / "docs/dev/hep-ml/lanes/p1"

    def at(commit, path):
        return subprocess.run(["git", "-C", str(root), "show", f"{commit}:./{path}"], check=True, capture_output=True, text=True, timeout=120).stdout
    try:
        page = (args.page or lane.PAGE).read_text(encoding="utf-8")
        claims = json.loads((args.claims or folder / "sources-and-claims.json").read_text(encoding="utf-8"))
        used = json.loads((folder / "numbers-used.json").read_text(encoding="utf-8"))
        table = at(args.pulse_commit or used["commit"], used["file"])
        problems, phrases = claim_problems(page, claims, args.sources)
        more, numbers = number_problems(page, used, table, at(args.pulse_commit or used["commit"], used["asset"]), lane.section)
        problems += more
        changed = sorted({name for name, _, anchor in lane.HANDOFFS if anchor})
        for name in changed:
            path = f"skills/hep-detector/references/{name}"
            if not untouched(at(args.base, path), (root / path).read_text(encoding="utf-8")):
                problems.append(f"{name}: text changed besides the hand-off")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    print(json.dumps({"ok": not problems, "sources": len(claims["sources"]), "phrases_checked": phrases, "numbers_checked": numbers,
                      "pages_compared": len(changed), "problems": problems}, indent=1, ensure_ascii=False))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
