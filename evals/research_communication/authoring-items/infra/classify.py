#!/usr/bin/env python3
"""Causes and materiality of unplanted findings by a fresh reader (D2, D3), with the committed codebook.

  classify.py plan  --corpus GRADED.jsonl --out ITEMS --seed S --slot NAME [--kinds control,defect,missing] [--batch 14]
      every valid-unplanted and rejected finding of the graded corpus (corpus.py --grades), in random order per case
  classify.py run   --items ITEMS --cases-root PUB --codebook FILE --card FILE --runs RUNS --model M [--only ...]
  classify.py merge --items ITEMS --runs RUNS --cases-root PUB --corpus GRADED.jsonl --slot NAME --out OUT.jsonl
      adds {"cause", "changes", "cause_line", "cause_why", "verdict_doubted"} to each row; a verdict without a
      quote found in the paper, or outside the codebook, puts its batch under "redo"
Exit codes: 0 ok; 1 a session failed; 2 bad input; 3 batches to redo.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grade_items as G  # noqa: E402
from e0 import panel  # noqa: E402
from e0.cli import add_common, resolve  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, sha256_file, write_json  # noqa

PROMPT = Path(__file__).resolve().parent / "prompts" / "cause-reader.md"
CAUSES, CHANGES = set("abcdefghir"), {"number", "claim", "conclusion", "nothing"}


def rows_of(path) -> list:
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines()]


def cmd_plan(a) -> int:
    rows, n = rows_of(a.corpus), 0
    if any(r["verdict"] is None for r in rows):
        raise InputError("the corpus holds undecided findings; finish the grading first")
    todo = [r for r in rows if r["verdict"] != "matched" and r["kind"] in a.kinds.split(",")]
    for case in sorted({r["instance"] for r in todo}):
        mine = [r for r in todo if r["instance"] == case]
        random.Random(f"{a.seed}:{case}:{a.slot}").shuffle(mine)
        k = max(1, -(-len(mine) // a.batch))
        for b in range(k):
            d = Path(a.out) / case / a.slot / f"b{b + 1}"
            d.mkdir(parents=True)
            part = mine[b::k]
            write_json(d / "map.json", {"items": {f"I{i}": r["finding"] for i, r in enumerate(part, 1)}})
            write_json(d / "items.json", [{"item": f"I{i}", "verdict": r["verdict"], **{f: r.get(f) for f in G.FIELDS}} for i, r in enumerate(part, 1)])
            n += 1
    return emit({"status": "ok", "batches": n, "items": len(todo)}, OK)


def cmd_run(a) -> int:
    r = resolve(a)
    items, runs, pub = (Path(x).resolve() for x in (a.items, a.runs, a.cases_root))
    only, res, code = set(a.only.split(",")) if a.only else None, [], OK
    for d in G.batches(items):
        rel = d.relative_to(items).as_posix()
        if only is not None and rel not in only:
            continue
        case, slot, b = rel.split("/")
        (runs / case / slot).mkdir(parents=True, exist_ok=True, mode=0o700)
        st = panel.stage_dir(r["work"])
        try:
            shutil.copytree(pub / case, st / "papers" / "P1", ignore=shutil.ignore_patterns("case.json"))
            for src, name in ((d / "items.json", "items.json"), (a.codebook, "codebook.md"), (a.card, "card.md")):
                shutil.copy2(src, st / name)
            s = panel.run_grader(a=a, r=r, slot=slot, gid=f"{case}__{slot}__{b}", dest=runs / rel, prompt=PROMPT.read_text(encoding="utf-8"),
                                 ro=[(st, "/grading")], forbid=[pub, items, runs], case=None,
                                 meta={"case": case, "kind": "cause-reader", "batch": b, "prompt_file_sha256": sha256_file(PROMPT),
                                       "codebook_sha256": sha256_file(Path(a.codebook))})
        finally:
            shutil.rmtree(st, ignore_errors=True)
        res.append(s)
        if s.get("status") not in ("ok", "done-before"):
            code = FAIL
    return emit({"status": "ok" if code == OK else "findings", "runs": res}, code)


def cmd_merge(a) -> int:
    items, runs, pub = Path(a.items), Path(a.runs), Path(a.cases_root)
    got, problems = {}, {}
    for d in G.batches(items):
        case, slot, _ = rel = d.relative_to(items).parts
        if slot != a.slot:
            continue
        m = load_json(d / "map.json", "map")["items"]
        try:
            vs = {v["item"]: v for v in json.loads((runs.joinpath(*rel) / "out" / "verdicts.json").read_text(encoding="utf-8"))["verdicts"]}
        except (OSError, ValueError, KeyError, TypeError):
            problems["/".join(rel)] = ["no readable verdicts.json"]
            continue
        bad = []
        for i, ref in m.items():
            v = vs.get(i)
            if v is None or v.get("cause") not in CAUSES or v.get("changes") not in CHANGES:
                bad.append(f"{i}: value")
            elif why := G.unsupported(v, pub / case, "P1"):
                bad.append(f"{i}: {why}")
            else:
                got[(case, ref)] = v
        if bad:
            problems["/".join(rel)] = bad
    out = []
    for r in rows_of(a.corpus):
        v = got.get((r["instance"], r["finding"]))
        out.append({**r, "cause": v and v["cause"], "changes": v and v["changes"], "cause_line": v and v.get("line"),
                    "cause_why": v and v.get("why"), "verdict_doubted": v and bool(v.get("verdict_doubted"))})
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    code = INCOMPLETE if problems else OK
    return emit({"status": "ok" if code == OK else "incomplete", "classified": len(got), "redo": sorted(problems), "problems": problems}, code)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    for n in ("--corpus", "--out", "--slot"):
        p.add_argument(n, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--batch", type=int, default=14)
    p.add_argument("--kinds", default="control,defect,missing")
    p = sub.add_parser("run")
    for n in ("--items", "--cases-root", "--codebook", "--card", "--runs", "--model"):
        p.add_argument(n, required=True)
    p.add_argument("--only")
    p.add_argument("--max-turns", type=int, default=150)
    p.add_argument("--budget-usd", type=float, default=3.0)
    add_common(p)
    p = sub.add_parser("merge")
    for n in ("--items", "--runs", "--cases-root", "--corpus", "--slot", "--out"):
        p.add_argument(n, required=True)
    a = ap.parse_args(argv)
    return {"plan": cmd_plan, "run": cmd_run, "merge": cmd_merge}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
