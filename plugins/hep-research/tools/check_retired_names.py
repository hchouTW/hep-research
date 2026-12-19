#!/usr/bin/env python3
"""Fail on any maintained file that still spells a skill name retired in contracts 3.0.0 (hep-research 0.17.0).

The retired names are known only by their SHA-256 (contracts.skill_names.RETIRED_SHA256), so neither this tool nor
the contract spells them. Every hyphenated word of a maintained text file is hashed and compared. History keeps the
old names (restructuring plan 9.1) and is not scanned: CHANGELOG.md, VALIDATION.md and its older volumes under
docs/validation/, release-manifests/, docs/dev/, and evidence ledgers (profiles/*/*/evidence/, dated records).

The repository's evals/ folder (next to plugins/, so absent from the upload package and relocated copies) is
scanned too, except its dated run records: results/ and outputs/ folders, the "Runs so far" section of a Markdown
file, and the dated plan split-communication-eval-plan.md. Its hits are reported as evals/<path>.

Usage: python3 tools/check_retired_names.py [--root PLUGIN_ROOT] [--evals EVALS_DIR]
Exit 0 clean, 1 a retired name found, 2 bad input. Output: JSON with status and file, line per hit.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from contracts import skill_names  # noqa: E402

HISTORY = ("CHANGELOG.md", "VALIDATION.md", "docs/validation/", "release-manifests/", "docs/dev/")
EVIDENCE = re.compile(r"^profiles/[^/]+/[^/]+/evidence/")
SUFFIXES = (".md", ".py", ".json", ".txt", ".tex", ".sh", ".toml", ".yml", ".yaml", ".cfg", ".C", ".cpp", ".h")
WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+")
RUN = re.compile(r"[A-Za-z0-9-]+")


def words(line: str) -> list[str]:
    """WORD.findall(line), computed per run of letters, digits and hyphens that holds a hyphen: a word never crosses
    another character, and skipping hyphen-free runs keeps a long hash or base64 string (an eval export line of
    about 1 MB) from making the scan quadratic."""
    return [w for run in RUN.findall(line) if "-" in run for w in WORD.findall(run)]


def scanned(root: Path):
    """Maintained text files under root, as (relative path, path)."""
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if (not path.is_file() or "__pycache__" in path.parts or any(p.startswith(".") for p in path.parts[len(root.parts):])
                or rel.startswith(HISTORY) or EVIDENCE.match(rel) or path.suffix not in SUFFIXES):
            continue
        yield rel, path


EVALS_HISTORY_DIRS = ("results", "outputs")
EVALS_HISTORY_FILES = ("split-communication-eval-plan.md",)
RUNS_HEADING = re.compile(r"^##\s+Runs so far\s*$")


def _retired_lines(lines, skip_runs: bool = False):
    """Line numbers (from 1) that spell a retired name; with skip_runs, a Markdown "## Runs so far" section (to the
    next heading of level 2 or higher) is a dated run record and is not read."""
    in_runs = False
    for i, line in enumerate(lines, 1):
        if skip_runs and re.match(r"^#{1,2}\s", line):
            in_runs = bool(RUNS_HEADING.match(line))
        if in_runs:
            continue
        if any(skill_names.is_retired(w) for w in words(line)):
            yield i


def hits(root: Path) -> list[dict]:
    out = []
    for rel, path in scanned(root):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        out.extend({"file": rel, "line": i} for i in _retired_lines(lines))
    return out


def default_evals(root: Path) -> Path | None:
    """The repository's evals/ folder when root is plugins/<name> of a checkout that has one, else None."""
    root = root.resolve()
    evals = root.parent.parent / "evals"
    return evals.resolve() if root.parent.name == "plugins" and evals.is_dir() else None


def evals_hits(evals: Path) -> list[dict]:
    out = []
    for path in sorted(evals.rglob("*")):
        rel = path.relative_to(evals)
        parts = rel.parts
        if (not path.is_file() or "__pycache__" in parts or any(p.startswith(".") for p in parts)
                or any(p in EVALS_HISTORY_DIRS for p in parts[:-1]) or rel.as_posix() in EVALS_HISTORY_FILES
                or path.suffix not in SUFFIXES):
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        out.extend({"file": f"evals/{rel.as_posix()}", "line": i}
                   for i in _retired_lines(lines, skip_runs=path.suffix == ".md"))
    return out


def main(argv: list[str]) -> int:
    opts: dict[str, Path] = {}
    args = list(argv)
    while args:
        if args[0] in ("--root", "--evals") and len(args) >= 2 and args[0] not in opts:
            opts[args[0]] = Path(args[1]).resolve()
            args = args[2:]
        else:
            print(json.dumps({"status": "bad-input", "message": __doc__.strip().splitlines()[-2]}))
            return 2
    root = opts.get("--root", ROOT)
    evals = opts["--evals"] if "--evals" in opts else default_evals(root)
    for folder in (root, evals):
        if folder is not None and not folder.is_dir():
            print(json.dumps({"status": "bad-input", "message": f"no folder {folder}"}))
            return 2
    found = hits(root) + (evals_hits(evals) if evals is not None else [])
    print(json.dumps({"status": "fail" if found else "ok", "hits": found}, indent=1))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
