#!/usr/bin/env python3
"""Control audit (EV5): which defect-free instances carry mistakes of their own, found before the reviews are.

  control_audit.py run --author AUTHOR_EVAL --cards DIR --runs RUNS --model M [--part K/N] [--only ids] [sandbox options]
      one fresh session per control; CARDS are the domain cards of the BASE plugin, never the candidate's
  control_audit.py collect --author AUTHOR_EVAL --runs RUNS --out FILE
      checks every quote and writes {"major": [...], "minor": [...], "clean": [ids], "unsupported": [...]}; FILE is
      AUTHOR_EVAL/private/control-audit.json, which er2_build.py sheets turns into the user's audit sheets

Controls are the instances with private/<id>/control.json (E-R2) or a C02 gold in private/gold/ (EV9). A confirmed
mistake is recorded and the instance stays (user's decision of 2026-12-24): real papers carry real mistakes, and dropping
them would leave an unusual kind of paper. After the reveal, valid findings on controls are compared with this list.
Majors are numbered so that the controls with the fewest come first: the audit sheets have room for a few only.
Exit codes: 0 ok; 1 a session failed; 2 bad input; 3 a control has no readable answer.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grade_items as G  # noqa: E402
from e0 import panel  # noqa: E402
from e0.cli import add_common, resolve  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, sha256_file, write_json  # noqa: E402

PROMPT = Path(__file__).resolve().parent / "prompts" / "control-auditor.md"


def controls(ev: Path) -> dict:
    """{instance id: folder a reviewer sees} of the defect-free instances."""
    out = {p.parent.name: ev / "public" / p.parent.name for p in sorted((ev / "private").glob("*/control.json"))}
    for p in sorted((ev / "private" / "gold").glob("*.json")):
        if load_json(p, "gold")["type"] == "C02":
            out[p.stem] = ev / "public" / "instances" / p.stem / "material"
    if not out:
        raise InputError("no control under --author")
    return out


def cmd_run(a) -> int:
    r, ev, runs, cards = resolve(a), Path(a.author).resolve(), Path(a.runs).resolve(), Path(a.cards).resolve()
    todo, (k, n) = controls(ev), a.part
    ids = [i for i in todo if a.only is None or i in a.only.split(",")][k - 1::n]
    used = [cards / f for f in a.card_files.split(",")]
    if not all(c.is_file() for c in used):
        raise InputError("a card file is missing under --cards")
    res = []
    runs.mkdir(parents=True, exist_ok=True, mode=0o700)
    for i in ids:
        st = panel.stage_dir(r["work"])
        try:
            shutil.copytree(todo[i], st / "paper", ignore=shutil.ignore_patterns("case.json"))
            (st / "cards").mkdir()
            for c in used:
                shutil.copy2(c, st / "cards" / c.name)
            res.append(panel.run_grader(a=a, r=r, slot="audit", gid=f"audit__{i}", dest=runs / i, prompt=PROMPT.read_text(encoding="utf-8"), ro=[(st, "/grading")],
                                        forbid=[ev, runs], case=None, meta={"case": i, "kind": "control-audit", "prompt_file_sha256": sha256_file(PROMPT), "cards_sha256": {c.name: sha256_file(c) for c in used}}))
        finally:
            shutil.rmtree(st, ignore_errors=True)
    bad = [x for x in res if x.get("status") not in ("ok", "done-before")]
    return emit({"status": "findings" if bad else "ok", "sessions": len(res), "not_ok": [x.get("status") for x in bad]}, FAIL if bad else OK)


def cmd_collect(a) -> int:
    todo, doc, unread = controls(Path(a.author)), {"major": [], "minor": [], "clean": [], "unsupported": []}, []
    for i, folder in todo.items():
        try:
            got = json.loads((Path(a.runs) / i / "out" / "candidates.json").read_text(encoding="utf-8"), strict=False)["candidates"]
            rows = [{f: c.get(f) for f in ("severity", "claim", "file", "line", "quote", "why")} for c in got]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            unread.append(i)
            continue
        if not rows:
            doc["clean"].append(i)
        for k, c in enumerate(rows, 1):
            c["file"] = str(c["file"] or "").removeprefix("/grading/").removeprefix("paper/")
            why = "severity" if c["severity"] not in ("major", "minor") else G.unsupported(c, folder, "paper")
            row = {"case": i, "id": f"{i}-a{k}", **{f: v for f, v in c.items() if f != "severity"}}
            doc["unsupported" if why else c["severity"]].append({**row, "problem": why} if why else row)
    load = {i: sum(m["case"] == i for m in doc["major"]) for i in todo}
    doc["major"].sort(key=lambda m: (load[m["case"]], m["case"], m["id"]))
    write_json(a.out, {**doc, "unread": unread})
    return emit({"status": "incomplete" if unread else "ok", "controls": len(todo), "clean": len(doc["clean"]), "major": len(doc["major"]), "controls_with_a_major": sum(v > 0 for v in load.values()),
                 "minor": len(doc["minor"]), "unsupported": len(doc["unsupported"]), "unread": unread}, INCOMPLETE if unread else OK)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    for n in ("--author", "--cards", "--runs", "--model"):
        p.add_argument(n, required=True)
    p.add_argument("--card-files", default="manuscript.md,citations.md,statistics.md")
    p.add_argument("--part", type=lambda v: tuple(int(x) for x in v.split("/")), default=(1, 1), metavar="K/N")
    p.add_argument("--only")
    p.add_argument("--max-turns", type=int, default=150)
    p.add_argument("--budget-usd", type=float, default=4.0)
    p.set_defaults(codex=False)
    add_common(p)
    p = sub.add_parser("collect")
    for n in ("--author", "--runs", "--out"):
        p.add_argument(n, required=True)
    a = ap.parse_args(argv)
    return {"run": cmd_run, "collect": cmd_collect}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
