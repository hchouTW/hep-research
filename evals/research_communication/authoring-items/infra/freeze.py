#!/usr/bin/env python3
"""The frozen files of E-R2, E-S1 and E-S2 (task 3.3): their digests, and the check before and after the runs.

  freeze.py write     writes FREEZE.sha256 in both evaluation folders (once, at the freeze commit; refuses to overwrite)
  freeze.py check     compares every file with them, and names files of the frozen folders that are new. Exit 1 with a difference
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from e0.common import FAIL, OK, InputError, emit, main_guard, sha256_file  # noqa: E402

TOP = HERE.parents[3]
ITEMS, DEV = "evals/research_communication/authoring-items", "plugins/hep-research/docs/dev"
SHARED = [f"{ITEMS}/infra", f"{ITEMS}/tools", f"{DEV}/review-precision/mutation-catalogue.md"]
FROZEN = {
    f"{ITEMS}/manuscript-review-2": [f"{ITEMS}/manuscript-review-2/{f}" for f in ("protocol.md", "build.json", "run-er2.sh", "sim")] + SHARED + [
        f"{ITEMS}/manuscript-review/coordinator-prompt.md", f"{ITEMS}/manuscript-review/coordinator-prompt-precision.md",
        f"{DEV}/review-precision/codebook.md", f"{DEV}/review-precision/adjudication-codebook.md"],
    f"{DEV}/hep-review/g4": [f"{DEV}/hep-review/g4/{f}" for f in ("protocol-e-s1.md", "protocol-e-s2.md", "run-stats.sh")] + SHARED + [
        f"{DEV}/hep-review/g3/run_g3.py", f"{DEV}/hep-review/g3/frozen-protocol.md", *(f"{DEV}/hep-review/pilot/{f}" for f in (
            "run_pilot.py", "make_pilot_instances.py", "grader-instructions.md", "g2", "g2h/run_g2h.py", "g2x/run_g2x.py", "g2x/grader-instructions.md"))],
}


def files(rels: list) -> list:
    out = []
    for r in rels:
        p = TOP / r
        if not p.exists():
            raise InputError(f"missing: {r}")
        out += [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    return sorted({f.relative_to(TOP).as_posix() for f in out})


@main_guard
def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv not in (["write"], ["check"]):
        raise InputError("write or check")
    bad, n = [], 0
    for folder, rels in FROZEN.items():
        now, f = {r: sha256_file(TOP / r) for r in files(rels)}, TOP / folder / "FREEZE.sha256"
        n += len(now)
        if argv == ["write"]:
            if f.exists():
                raise InputError(f"{folder}/FREEZE.sha256 exists: a change after the freeze is a new protocol")
            f.write_text("".join(f"{d}  {r}\n" for r, d in now.items()), encoding="utf-8")
            continue
        if not f.is_file():
            raise InputError(f"{folder}: not frozen")
        then = {r: d for d, r in (line.split("  ", 1) for line in f.read_text(encoding="utf-8").splitlines())}
        bad += sorted(r for r in then.keys() | now.keys() if then.get(r) != now.get(r))
    return emit({"status": "findings" if bad else "ok", "files": n, "different": bad}, FAIL if bad else OK)


if __name__ == "__main__":
    sys.exit(main())
