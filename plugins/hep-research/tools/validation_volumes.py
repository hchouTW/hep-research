#!/usr/bin/env python3
"""The validation record in volumes: docs/validation/VALIDATION-vol<N>.md (oldest first), then VALIDATION.md.

VALIDATION.md is the current volume: a preamble between the two index markers (title, the table of volumes with
their section names, the dated decision), then the sections appended since the last split. Older sections were moved
verbatim into the numbered volumes, in order, so that each file stays under the 2 MiB limit of
tools/check_packaging.py (maintainer decision of 2026-12-07, "Split into volumes"). Readers that search the record's
content use `text()` (the volumes, then VALIDATION.md without its preamble: the record as one text, in order) or
`file_with_section()`, never VALIDATION.md alone. Standard library only.

Usage: python3 tools/validation_volumes.py [--root PLUGIN_ROOT] [--section NAME]
Prints the record's files, sizes and section counts as JSON, or with --section the file that holds the section.
Exit 0 ok, 1 no such section, 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CURRENT = "VALIDATION.md"
VOLUME_DIR = "docs/validation"
VOLUME_NAME = re.compile(r"VALIDATION-vol(\d+)\.md")
INDEX_BEGIN = "<!-- validation-volumes:begin -->"
INDEX_END = "<!-- validation-volumes:end -->"
SECTION_HEADING = re.compile(r"^## (.+)$", re.M)


def volumes(root: Path = ROOT) -> list[Path]:
    """The numbered volumes, oldest first."""
    folder = Path(root) / VOLUME_DIR
    found = [(int(m.group(1)), p) for p in folder.glob("VALIDATION-vol*.md") if (m := VOLUME_NAME.fullmatch(p.name))]
    return [p for _, p in sorted(found)]


def record_files(root: Path = ROOT) -> list[Path]:
    """Every file of the record in order: the volumes, then the current volume VALIDATION.md."""
    return volumes(root) + [Path(root) / CURRENT]


def body(current_text: str) -> str:
    """VALIDATION.md without its preamble (the title, the index and the decision note up to INDEX_END and the blank
    line after it); a text without the end marker is returned unchanged."""
    marker = INDEX_END + "\n\n"
    return current_text.split(marker, 1)[1] if marker in current_text else current_text


def preamble(current_text: str) -> str:
    """The part of VALIDATION.md that body() leaves out ('' when there is none)."""
    return current_text[:len(current_text) - len(body(current_text))]


def text(root: Path = ROOT) -> str:
    """The whole record as one text: every volume, then VALIDATION.md without its preamble."""
    files = record_files(root)
    parts = [p.read_text(encoding="utf-8") for p in files[:-1]]
    return "".join(parts) + body(files[-1].read_text(encoding="utf-8"))


def section_name(heading: str) -> str:
    """The name of a section heading (the text after '## '): up to the first ' (', ' — ' or ': '."""
    return re.split(r" \(| — |: ", heading, maxsplit=1)[0]


def section_names(markdown: str) -> list[str]:
    """The names of the '## ' sections of a text, in order."""
    return [section_name(h) for h in SECTION_HEADING.findall(markdown)]


def file_with_section(name: str, root: Path = ROOT) -> Path | None:
    """The record file whose '## ' headings include a section called `name` (the last one, if several do)."""
    hit = None
    for path in record_files(root):
        own = path.read_text(encoding="utf-8")
        if path.name == CURRENT:
            own = body(own)
        if name in section_names(own):
            hit = path
    return hit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=str(ROOT), help="plugin root (default: this file's plugin)")
    parser.add_argument("--section", help="print the file that holds this section")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 2
    root = Path(args.root)
    if not (root / CURRENT).is_file():
        print(json.dumps({"status": "bad-input", "message": f"no {CURRENT} in {root}"}))
        return 2
    if args.section:
        hit = file_with_section(args.section, root)
        print(json.dumps({"status": "ok" if hit else "not-found", "section": args.section,
                          "file": hit.relative_to(root).as_posix() if hit else None}))
        return 0 if hit else 1
    rows = []
    for path in record_files(root):
        own = path.read_text(encoding="utf-8")
        rows.append({"file": path.relative_to(root).as_posix(), "bytes": path.stat().st_size,
                     "sections": len(section_names(body(own) if path.name == CURRENT else own))})
    print(json.dumps({"status": "ok", "files": rows}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
