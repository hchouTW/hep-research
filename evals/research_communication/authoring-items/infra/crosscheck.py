#!/usr/bin/env python3
"""Two checks of the E-R2 materiality judgements (protocol, section 5).

Materiality has no known answers, and arm B's packet asks for the consequence of a finding, so the same problem may be judged
material in B's words and immaterial in A's.

  crosscheck.py groups-plan --items ITEMS.jsonl --out DIR --seed S      per control one shuffled list of both arms' findings
  crosscheck.py groups-run --groups DIR --cases-root PUB --model M [sandbox options]      one session per control
  crosscheck.py groups-score --items ITEMS.jsonl --trials TRIALS.jsonl --groups DIR --out OUT.json
      the burden with one judgement per problem: a valid finding counts as immaterial when most of its group's findings, of both
      arms together, were judged so (a tie counts as material); rejected findings stay rejected. Exit 3 if a control has no valid grouping
  crosscheck.py sheets --items ITEMS.jsonl --trials TRIALS.jsonl --cases-root PUB --out DIR --seed S [--per-cell 4]
      findings on controls for the user, PER_CELL from each arm and outcome (rejected, immaterial, material), without arm or outcome
  crosscheck.py collect --sheets DIR --out OUT.json
      agreement on empty (rejected or immaterial) against not empty, weighted by the size of each cell, and per arm. Exit 3 with
      unanswered sheets
"""
from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import grade_items as G  # noqa: E402
import score as S  # noqa: E402
from e0 import panel  # noqa: E402
from e0.cli import add_common, resolve  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, sha256_file, write_json  # noqa: E402
from er2_build import sheet  # noqa: E402

PROMPT = HERE / "prompts" / "problem-grouper.md"


def valid_findings(rows: list) -> list:
    """Findings on controls that a report presents and the graders did not reject."""
    return [r for r in rows if r.get("finding") and r["kind"] == "control" and r.get("cls", "finding") == "finding"
            and r.get("adoption") != "not-adopted" and r["verdict"] == "valid-unplanted"]


def ref(r: dict) -> str:
    return f"{r['trial']}:{r['finding']}"


def cmd_plan(a) -> int:
    by, out = defaultdict(list), Path(a.out)
    for r in valid_findings(S.rows(a.items)):
        by[r["instance"]].append(r)
    for case, rs in sorted(by.items()):
        random.Random(f"{a.seed}:{case}:groups").shuffle(rs)
        d = out / case
        d.mkdir(parents=True)
        write_json(d / "items.json", [{"item": f"X{k}", **G.shown(r)} for k, r in enumerate(rs, 1)])
        write_json(d / "map.json", {f"X{k}": ref(r) for k, r in enumerate(rs, 1)})
    return emit({"status": "ok", "controls": len(by), "items": sum(map(len, by.values()))}, OK)


def cmd_run(a) -> int:
    r, root, pub, code, res = resolve(a), Path(a.groups).resolve(), Path(a.cases_root).resolve(), OK, []
    for d in sorted(p.parent for p in root.glob("*/items.json")):
        old = len(list(d.glob("run.refused-*")))
        if (d / "run").exists() and groups_of(d) is None and not limit_stop(d / "run"):  # an invalid grouping, or a job that died
            if old >= 4:
                continue
            (d / "run").rename(d / f"run.refused-{old + 1}")
        st = panel.stage_dir(r["work"])
        try:
            shutil.copytree(pub / d.name, st / "papers" / "P1", ignore=shutil.ignore_patterns("case.json"))
            shutil.copy2(d / "items.json", st / "items.json")
            s = panel.run_grader(a=a, r=r, slot="g1", gid=f"groups__{d.name}", dest=d / "run", prompt=PROMPT.read_text(encoding="utf-8"), ro=[(st, "/grading")],
                                 forbid=[pub, root], case=None, meta={"kind": "problem-grouper", "case": d.name, "prompt_file_sha256": sha256_file(PROMPT)})
        finally:
            shutil.rmtree(st, ignore_errors=True)
        res.append(s)
        code = code if s.get("status") in ("ok", "done-before") else FAIL
    return emit({"status": "ok" if code == OK else "findings", "runs": res}, code)


def limit_stop(run: Path) -> bool:
    """Stopped before or by a usage limit: run_grader itself repeats such a session."""
    f = run / "record.json"
    return f.exists() and bool({"infra_evidence", "interrupted"} & set(load_json(f, "record")))


def groups_of(d: Path) -> list | None:
    try:
        m, g = load_json(d / "map.json", "map"), json.loads((d / "run/out/groups.json").read_text(encoding="utf-8"))["groups"]
        flat = [x for y in g for x in y]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return [[m[x] for x in y] for y in g] if sorted(flat) == sorted(m) else None


def cmd_score(a) -> int:
    rows, trials, bad, own, shared = S.rows(a.items), S.rows(a.trials), [], {}, Counter()
    arm_of = {(t["instance"], t["trial"]): t["arm"] for t in trials}
    got = {(r["instance"], ref(r)): r for r in valid_findings(rows)}
    for case in sorted({c for c, _ in got}):
        gs = groups_of(Path(a.groups) / case)
        if gs is None:
            bad.append(case)
            continue
        for g in gs:
            rs = [got[case, x] for x in g]
            votes = [S.material(r) for r in rs]
            for r in rs:
                own[case, ref(r)] = sum(votes) * 2 >= len(votes)
            said = {x: any(S.material(r) for r in rs if arm_of[case, r["trial"]] == x) for x in "AB" if any(arm_of[case, r["trial"]] == x for r in rs)}
            if len(said) == 2:
                shared["both" if all(said.values()) else "only_a" if said["A"] else "only_b" if said["B"] else "neither"] += 1
    if bad and not a.without_invalid:
        return emit({"status": "incomplete", "no_valid_grouping": bad}, INCOMPLETE)
    rows, trials = ([x for x in xs if x["instance"] not in bad] for xs in (rows, trials))
    new = [{**r, "cause": "r", "changes": "claim" if own[r["instance"], ref(r)] else "nothing"} if r.get("finding") and (r["instance"], ref(r)) in own else r for r in rows]

    def per(rs, arm):
        by = defaultdict(list)
        for r in rs:
            if r.get("finding"):
                by[r["instance"], r["trial"]].append({"cls": "finding", "adoption": "unverified", "material_flag": None, "defect": None, **r})
        ts = [t for t in trials if t["arm"] == arm and t["kind"] == "control" and t["status"] == "ok"]
        return S.mean(S.counts(by[t["instance"], t["trial"]])["burden"] for t in ts)
    res = {f"burden_{n}": {x: per(rs, x) for x in "AB"} for n, rs in (("as_judged", rows), ("per_problem", new))}
    for v in res.values():
        v["ratio"] = v["B"] / v["A"] if v["A"] else None
    res["problems_of_both_arms_judged_material"] = {k: shared[k] for k in ("both", "only_a", "only_b", "neither")}
    res["controls_without_a_valid_grouping"] = bad
    write_json(a.out, res)
    return emit({"status": "ok", **res}, OK)


def outcome(r: dict) -> str:
    return "rejected" if r["verdict"] == "rejected" else "material" if S.material(r) else "immaterial"


def cmd_sheets(a) -> int:
    arm_of = {(t["instance"], t["trial"]): t["arm"] for t in S.rows(a.trials)}
    cells = defaultdict(list)
    for r in S.rows(a.items):
        if r.get("finding") and r["kind"] == "control" and r.get("cls", "finding") == "finding" and r.get("adoption") != "not-adopted" and r["verdict"] in ("rejected", "valid-unplanted"):
            cells[arm_of[r["instance"], r["trial"]], outcome(r)].append(r)
    rng, pick = random.Random(f"{a.seed}:rejudge"), []
    for c in sorted(cells):
        pick += [(c, r) for r in rng.sample(cells[c], min(a.per_cell, len(cells[c])))]
    rng.shuffle(pick)
    out = Path(a.out)
    out.mkdir(parents=True)
    for k, (_, r) in enumerate(pick, 1):
        sheet(out / f"{k:02d}.txt", f"Finding {k} of {len(pick)}", [("The finding", r["claim"]), ("Its evidence", r.get("evidence") or "none given"),
              ("Place", f"{Path(a.cases_root) / r['instance']}: {r.get('file')} line {r.get('lines')}, {r.get('element')}")],
              "Is it true of the paper, and would correcting it change a number, a claim or a conclusion?", "matters / true but changes nothing / false")
    write_json(out / "key.json", {"cells": {"/".join(c): len(v) for c, v in sorted(cells.items())}, "sheets": {f"{k:02d}": "/".join(c) for k, (c, _) in enumerate(pick, 1)}})
    return emit({"status": "ok", "sheets": len(pick)}, OK)


def cmd_collect(a) -> int:
    key, said, open_ = load_json(Path(a.sheets) / "key.json", "key"), defaultdict(list), []
    for k, cell in key["sheets"].items():
        m = re.search(r"^ANSWER:[ \t]*(.*)$", (Path(a.sheets) / f"{k}.txt").read_text(encoding="utf-8"), re.M)
        v = (m.group(1).strip().lower() if m else "")
        if not v.startswith(("matters", "true", "false")):
            open_.append(k)
            continue
        said[cell].append(v.startswith("matters") == (cell.split("/")[1] == "material"))
    if open_:
        return emit({"status": "incomplete", "unanswered": open_}, INCOMPLETE)

    def agree(cells):
        n = sum(key["cells"][c] for c in cells)
        return sum(key["cells"][c] * sum(said[c]) / len(said[c]) for c in cells) / n if n else None
    res = {"agreement": agree(list(said)), "by_arm": {x: agree([c for c in said if c[0] == x]) for x in "AB"},
           "by_cell": {c: {"agree": sum(v), "n": len(v), "of": key["cells"][c]} for c, v in sorted(said.items())}}
    write_json(a.out, res)
    return emit({"status": "ok", **res}, OK)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    need = {"groups-plan": ("items", "out", "seed"), "groups-run": ("groups", "cases-root", "model"), "groups-score": ("items", "trials", "groups", "out"),
            "sheets": ("items", "trials", "cases-root", "out", "seed"), "collect": ("sheets", "out")}
    p = {}
    for c, names in need.items():
        p[c] = sub.add_parser(c)
        for n in names:
            p[c].add_argument(f"--{n}", required=True)
    p["groups-run"].add_argument("--max-turns", type=int, default=100)
    p["groups-run"].add_argument("--budget-usd", type=float, default=3.0)
    add_common(p["groups-run"])
    p["groups-score"].add_argument("--without-invalid", action="store_true", help="after the last rerun: leave out, and name, controls without a valid grouping")
    p["sheets"].add_argument("--per-cell", type=int, default=4)
    a = ap.parse_args(argv)
    return {"groups-plan": cmd_plan, "groups-run": cmd_run, "groups-score": cmd_score, "sheets": cmd_sheets, "collect": cmd_collect}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
