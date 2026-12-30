#!/usr/bin/env python3
"""Causes and materiality of unplanted findings by a fresh reader (D2, D3), with the committed codebook.

  classify.py plan  --corpus GRADED.jsonl --out ITEMS --seed S --slot NAME [--kinds control,defect,missing] [--batch 14]
      every valid-unplanted and rejected finding of the graded corpus (corpus.py --grades), in random order per case
  classify.py run   --items ITEMS --cases-root PUB --codebook FILE --card FILE --runs RUNS --model M [--only ...]
  classify.py merge --items ITEMS --runs RUNS --cases-root PUB --corpus GRADED.jsonl --slot NAME --out OUT.jsonl
      adds {"cause", "changes", "cause_line", "cause_why", "verdict_doubted"} to each row; a verdict without a
      quote found in the paper, or outside the codebook, puts its batch under "redo"
  classify.py plan  ... --splits A.jsonl,B.jsonl       only the items whose materiality the two readers disagree on
  classify.py combine --readers A.jsonl,B.jsonl[,C.jsonl] --out ITEMS.jsonl
      materiality by majority (cause r and changes not nothing); cause and changes are those of the first reader on the
      deciding side; "material_votes" keeps the votes. Where the first two do not agree or one has no vote,
      the third reader decides; an item it did not decide either gives exit code 3.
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


def key(r: dict) -> tuple:
    return r["instance"], r.get("trial", 1), r["finding"]


def material(r: dict) -> bool | None:
    """Whether a reader called the row material; None when the reader did not judge it."""
    return None if not r.get("cause") else r["cause"] == "r" and r["changes"] != "nothing"


def cmd_combine(a) -> int:
    readers = [{key(r): r for r in rows_of(p)} for p in a.readers.split(",")]
    if len(readers) not in (2, 3) or any(set(x) != set(readers[0]) for x in readers[1:]):
        raise InputError("two or three readers of the same corpus are needed")
    arm_of = {(t["instance"], t["trial"]): t["arm"] for t in rows_of(a.trials)} if a.open_against else {}
    out, n, open_ = [], {"agree": 0, "split": 0, "too_few_readers": 0}, 0
    for k, r in readers[0].items():
        votes = [(material(x[k]), x[k]) for x in readers]
        said = [(m, x) for m, x in votes if m is not None]
        if not r["finding"] or r.get("how") == "open" or r["verdict"] == "matched" or r.get("cls") == "observation" or r["kind"] not in a.kinds.split(","):
            out.append(r)
            continue
        first, third = votes[:2], votes[2] if len(votes) == 3 else (None, None)
        agree = first[0][0] is not None and first[0][0] == first[1][0]
        n["agree" if agree else "split" if all(m is not None for m, _ in first) else "too_few_readers"] += 1
        # two first readers who agree, else the third one alone, also when a first vote is missing
        won = first[0][1] if agree else None if third[0] is None else next(x for m, x in said if m == third[0])
        open_ += won is None
        if won is None and a.open_against:  # empty in that arm, not empty in the other one
            won = {"cause": "r", "changes": "nothing" if arm_of[k[:2]] == a.open_against else "claim"}
            r = {**r, "materiality_open": True}
        out.append({**r, "cause": won and won["cause"], "changes": won and won["changes"], "material_votes": [m for m, _ in votes]})
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    left = open_ and not a.open_against
    return emit({"status": "incomplete" if left else "ok", **n, "undecided": open_, "counted_against": a.open_against}, INCOMPLETE if left else OK)


def cmd_plan(a) -> int:
    rows, n = rows_of(a.corpus), 0
    if any(r["verdict"] is None and r["finding"] for r in rows):
        raise InputError("the corpus holds undecided findings; finish the grading first")
    todo = [r for r in rows if r["finding"] and r.get("how") != "open" and r.get("cls") != "observation" and r["verdict"] != "matched" and r["kind"] in a.kinds.split(",")]
    if a.splits:
        x, y = ({key(r): material(r) for r in rows_of(p)} for p in a.splits.split(","))
        todo = [r for r in todo if x[key(r)] != y[key(r)] or x[key(r)] is None]
    for case in sorted({r["instance"] for r in todo}):
        mine = [r for r in todo if r["instance"] == case]
        random.Random(f"{a.seed}:{case}:{a.slot}").shuffle(mine)
        # only one arm writes queries: a finding is never judged beside one
        sets = [[r for r in mine if (r.get("cls", "finding") == "finding") == f] for f in (True, False)]
        for b, part in enumerate(rs[b::k] for rs in sets for k in [-(-len(rs) // a.batch)] for b in range(k)):
            d = Path(a.out) / case / a.slot / f"b{b + 1}"
            d.mkdir(parents=True)
            write_json(d / "map.json", {"items": {f"I{i}": f"{r.get('trial', 1)}:{r['finding']}" for i, r in enumerate(part, 1)}})
            write_json(d / "items.json", [{"item": f"I{i}", "verdict": r["verdict"], **G.shown(r)} for i, r in enumerate(part, 1)])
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
            for src, name in ((d / "items.json", "items.json"), (a.card, "card.md")):
                shutil.copy2(src, st / name)
            (st / "codebook.md").write_text("\n\n".join(Path(p).read_text(encoding="utf-8") for p in a.codebook.split(",")), encoding="utf-8")
            s = panel.run_grader(a=a, r=r, slot=slot, gid=f"{case}__{slot}__{b}", dest=runs / rel, prompt=PROMPT.read_text(encoding="utf-8"),
                                 ro=[(st, "/grading")], forbid=[pub, items, runs], case=None,
                                 meta={"case": case, "kind": "cause-reader", "batch": b, "prompt_file_sha256": sha256_file(PROMPT),
                                       "codebook_sha256": [sha256_file(Path(p)) for p in a.codebook.split(",")]})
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
            vs = G.read_verdicts(runs.joinpath(*rel) / "out" / "verdicts.json")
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
                got[(case, *G.split_ref(ref))] = v
        if bad:
            problems["/".join(rel)] = bad
    out = []
    for r in rows_of(a.corpus):
        if r.get("how") == "open":
            out.append(r)
            continue
        v = got.get((r["instance"], r.get("trial", 1), r["finding"]))
        out.append({**r, "cause": v and v["cause"], "changes": v and v["changes"], "cause_line": v and v.get("line"),
                    "cause_why": v and v.get("why"), "verdict_doubted": v and bool(v.get("verdict_doubted"))})
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    code = INCOMPLETE if problems and not a.give_up else OK
    return emit({"status": "ok" if code == OK else "incomplete", "classified": len(got), "given_up" if a.give_up else "redo": sorted(problems), "problems": problems}, code)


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
    p.add_argument("--splits")
    p = sub.add_parser("combine")
    p.add_argument("--readers", required=True)
    p.add_argument("--kinds", default="control,defect,missing", help="the kinds that were read; the others pass through unread")
    p.add_argument("--out", required=True)
    p.add_argument("--open-against", metavar="ARM", help="an item no two readers decide counts against this arm (needs --trials)")
    p.add_argument("--trials")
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
    p.add_argument("--give-up", action="store_true", help="after the last rerun: refused items get no vote of this reader, and the third one is asked")
    a = ap.parse_args(argv)
    if getattr(a, "open_against", None) and not a.trials:
        raise InputError("--open-against needs --trials")
    return {"plan": cmd_plan, "run": cmd_run, "merge": cmd_merge, "combine": cmd_combine}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
