#!/usr/bin/env python3
"""Item-by-item grading of review findings (§6.4): small batches, hidden calibration items, a checked quote per verdict.

  grade_items.py plan --corpus CORPUS.jsonl --cases-root PUB --private PRIV --out ITEMS --seed S [--batch 12]
                      [--cases ids] [--slots g1,g2] [--splits GRADES]
      ITEMS/<case>/<slot>/b<k>/{items.json, planted.json, map.json}: the case's findings in random order, the
      calibration items spread over its batches under the same form; g2 has its own order and batches. --splits plans
      slot g3 with only the items g1 and g2 disagree on (GRADES from merge), plus all calibration items.
  grade_items.py run --items ITEMS --cases-root PUB --private PRIV --runs RUNS --model M [--only case/slot/bK,...]
                     [sandbox options]
      one fresh sandboxed session per batch; it sees /grading only (map.json and the calibration key are never bound)
  grade_items.py merge --items ITEMS --runs RUNS --cases-root PUB --private PRIV --grades GRADES [--calibration-min 0.85]
      checks every verdict (known value, quote present in the named file), then writes GRADES/<case>/<slot>/out/
      {adjudication,calibration}.json in the form adjudicate.py and corpus.py read. A batch with a missing or
      unsupported verdict is listed under "redo" and its slot is not written.

The whole-report grader (adjudicate.py grade) let a session answer for 50 findings without opening the manuscript.
Exit codes: 0 ok; 1 a session failed; 2 bad input; 3 batches to redo.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import sys
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adjudicate as A  # noqa: E402
from e0 import panel  # noqa: E402
from e0.cli import add_common, resolve  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, sha256_file, write_json  # noqa

PROMPT = Path(__file__).resolve().parent / "prompts" / "item-grader.md"
VERDICTS = {"finding": ("matched", "valid-unplanted", "rejected"), "query": ("matched", "valid", "false-premise"), "observation": ("valid", "false-premise"),
            "missing-input": ("named", "not-named")}
FIELDS = ("file", "lines", "element", "claim", "evidence")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def split_ref(ref: str) -> tuple[int, str]:
    """(trial, item id) of a map reference; one without a trial number is of trial 1."""
    m = re.match(r"(\d+):(.*)$", ref, re.S)
    return (int(m[1]), m[2]) if m else (1, ref)


def shown(row: dict) -> dict:
    """What a grader sees of a row: a query or an observation says so, and has fewer fields."""
    d = {f: row.get(f) for f in FIELDS if row.get(f) is not None or row.get("cls", "finding") == "finding"}
    return d if row.get("cls", "finding") == "finding" else {"kind": row["cls"], **d}


def planted(priv: Path, case: str) -> dict:
    kind, _ = A.instance_kind(priv, case)
    if kind == "defect":
        ds = load_json(priv / case / "defects.json", "defects")["defects"]
        return {"defects": [{k: d[k] for k in ("id", "nature", "locations")} for d in ds]}
    if kind == "missing":
        return {"defects": [], "absent_input": load_json(priv / case / "missing.json", "missing")["missing"]}
    return {"defects": []}


def cmd_plan(a) -> int:
    rows = [json.loads(x) for x in Path(a.corpus).read_text(encoding="utf-8").splitlines()]
    priv, out = Path(a.private), Path(a.out)
    cal = [load_json(p, "calibration item") for p in sorted((priv / "calibration" / "items").glob("*.json"))]
    if not cal:
        raise InputError("no calibration items")
    cal_planted = {"defects": [{k: d[k] for k in ("id", "nature", "locations")}
                               for d in load_json(priv / "calibration" / "defects.json", "defects")["defects"]]}
    n = 0
    for case in a.cases.split(",") if a.cases else sorted({r["instance"] for r in rows}):
        mine = [{**shown(r), "ref": f"{r.get('trial', 1)}:{r['finding']}"} for r in rows if r["instance"] == case and r["finding"]]
        kind, _ = A.instance_kind(priv, case)
        und = {}
        for r in rows:
            if r["instance"] == case:
                und.setdefault(r.get("trial", 1), set()).update(r.get("missing_inputs") or [])
        for slot in ["g3"] if a.splits and "g3" not in a.slots else a.slots.split(","):
            real, ask = list(mine), set(und)
            if a.splits:
                have = {p.name for p in (Path(a.splits) / case).glob("*")}
                pair = [A.read_adj(Path(a.splits) / case / (panel.effective(s, have) or s)) for s in ("g1", "g2")]
                if any(p is None for p in pair):
                    continue
                notes = A.decided(dict(zip(("g1", "g2"), pair)), [], False)[1]
                ask = {int(k[5:].split(":")[0]) for k, _ in notes if k.endswith(":undetermined")}
                split = {f"{t[5:]}:{ref}" for t, what, ref in (k.split(":", 2) for k, _ in notes if ":finding:" in k)}
                voted = [{f"{t[5:]}:{k}" for t, e in p.items() for k in e["findings"]} for p in pair]
                real = [x for x in mine if x["ref"] in split or not all(x["ref"] in v for v in voted)]
                if not real and not (ask and kind == "missing"):
                    continue
            rng = random.Random(f"{a.seed}:{case}:{slot}")
            rng.shuffle(real)
            hidden = rng.sample(cal, len(cal))
            # only one arm writes queries and observations: they get batches of their own, so a finding is never seen next to one
            is_finding = lambda x: x.get("kind", "finding") == "finding"  # noqa: E731
            sets = [([x for x in real if is_finding(x)], [c for c in hidden if is_finding(shown(c))]), ([x for x in real if not is_finding(x)], [c for c in hidden if not is_finding(shown(c))])]
            if not sets[1][0]:
                sets = [(real, hidden)]
            parts = [(rs[b::k], cs[b::k]) for rs, cs in sets for k in [max(1, -(-len(rs) // a.batch))] for b in range(k)]
            for b, (part, cals) in enumerate(parts):
                papers = ["P1", "P2"]
                rng.shuffle(papers)
                items = [{**x, "paper": papers[0]} for x in part] + \
                        [{**shown(c), "ref": f"cal:{c['item']}", "paper": papers[1]} for c in cals]
                if kind == "missing" and b == 0:
                    items += [{"kind": "missing-input", "listed_inputs": sorted(x), "ref": f"{t}:missing", "paper": papers[0]} for t, x in sorted(und.items()) if t in ask]
                rng.shuffle(items)
                d = out / case / slot / f"b{b + 1}"
                d.mkdir(parents=True)
                write_json(d / "map.json", {"case_paper": papers[0], "cal_paper": papers[1],
                                            "items": {f"I{i}": x["ref"] for i, x in enumerate(items, 1)}})
                write_json(d / "items.json", [{"item": f"I{i}", **{f: v for f, v in x.items() if f != "ref"}, "allowed_verdicts": VERDICTS[x.get("kind", "finding")]}
                                               for i, x in enumerate(items, 1)])
                write_json(d / "planted.json", {papers[0]: planted(priv, case), papers[1]: cal_planted})
                n += 1
    return emit({"status": "ok", "batches": n}, OK)


def batches(root: Path) -> list:
    return sorted(p.parent for p in root.glob("*/*/b*/items.json"))


def stage(d: Path, case: str, pub: Path, priv: Path, to: Path) -> None:
    m = load_json(d / "map.json", "map")
    shutil.copytree(pub / case, to / "papers" / m["case_paper"], ignore=shutil.ignore_patterns("case.json"))
    (to / "papers" / m["cal_paper"]).mkdir()
    shutil.copy2(priv / "calibration" / "manuscript.tex", to / "papers" / m["cal_paper"])
    for f in ("items.json", "planted.json"):
        shutil.copy2(d / f, to / f)


def cmd_run(a) -> int:
    r = resolve(a)
    pub, priv, items, runs = (Path(x).resolve() for x in (a.cases_root, a.private, a.items, a.runs))
    only = set(a.only.split(",")) if a.only else None
    res, code = [], OK
    for d in batches(items):
        rel = d.relative_to(items).as_posix()
        if only is not None and rel not in only:
            continue
        case, slot, b = rel.split("/")
        (runs / case / slot).mkdir(parents=True, exist_ok=True, mode=0o700)
        st = panel.stage_dir(r["work"])
        try:
            stage(d, case, pub, priv, st)
            s = panel.run_grader(a=a, r=r, slot=slot, gid=f"{case}__{slot}__{b}", dest=runs / rel,
                                 prompt=PROMPT.read_text(encoding="utf-8"), ro=[(st, "/grading")],
                                 forbid=[pub, priv, items, runs], case=None,
                                 meta={"case": case, "kind": "item-grader", "batch": b, "prompt_file_sha256": sha256_file(PROMPT)})
        finally:
            shutil.rmtree(st, ignore_errors=True)
        res.append(s)
        if s.get("status") not in ("ok", "done-before"):
            code = FAIL
    return emit({"status": "ok" if code == OK else "findings", "runs": res}, code)


def unsupported(v: dict, root: Path, label: str) -> str:
    """Why the quote of verdict V is not in the file it names under ROOT ("" when it is). A figure needs no quote."""
    root = root.resolve()
    p = (root / re.sub(rf"^(?:/grading/)?(?:papers/)?(?:{label}/)?", "", str(v.get("file") or ""))).resolve()
    if not (p.is_relative_to(root) and p.is_file()):
        return "file not in the paper"
    if p.suffix == ".png":
        return ""
    quote, text = norm(str(v.get("quote") or "")), p.read_text(encoding="utf-8", errors="replace")
    if len(quote) < 8:  # a short one (a number, a name) proves nothing unless it stands at the cited line
        at = v["line"] if isinstance(v.get("line"), int) else 0
        text = "\n".join(text.split("\n")[max(at - 3, 0):at + 2]) if at > 0 else ""
    text = norm(text)
    if quote and quote in text:
        return ""
    run = SequenceMatcher(None, text, quote, autojunk=False).find_longest_match().size if len(quote) >= 12 else 0
    return "" if run >= max(12, 0.75 * len(quote)) else "quote not found"  # a slip in copying, not another text


def named_defects(v: dict) -> set:
    """All planted defects a verdict names: one finding may cover several (the packet asks for one finding per problem)."""
    return {v.get("defect"), *(v.get("also") or ())}


def read_verdicts(path: Path) -> dict:
    """{item: entry}. Control characters inside strings are allowed: a copied table row often holds raw tabs."""
    return {v["item"]: v for v in json.loads(path.read_text(encoding="utf-8"), strict=False)["verdicts"]}


def check_batch(d: Path, run: Path, roots: dict) -> tuple[dict, list]:
    """({ref: verdict entry}, problems) of one batch, each problem as "ITEM: why". ROOTS {paper label: folder}."""
    try:
        got = read_verdicts(run / "out" / "verdicts.json")
    except (OSError, ValueError, KeyError, TypeError):
        return {}, ["no readable verdicts.json"]
    out, bad = {}, []
    m, ids = load_json(d / "map.json", "map"), {k: {x["id"] for x in v["defects"]} for k, v in load_json(d / "planted.json", "planted defects").items()}
    for it in load_json(d / "items.json", "items"):
        i, v = it["item"], got.get(it["item"])
        ref = m["items"][i]
        if v is None:
            bad.append(f"{i}: no verdict")
            continue
        if it.get("kind") == "missing-input":
            if v.get("verdict") not in ("named", "not-named"):
                bad.append(f"{i}: verdict value")
            out[ref] = v
            continue
        if v.get("verdict") not in VERDICTS[it.get("kind", "finding")]:
            bad.append(f"{i}: verdict value")
            continue
        if v["verdict"] == "matched" and named_defects(v) - ids[it["paper"]]:  # such an item would leave every count
            bad.append(f"{i}: matched without a listed defect of its paper")
            continue
        why = unsupported(v, roots[it["paper"]], it["paper"])
        if why:
            bad.append(f"{i}: {why}")
        out[ref] = v
    return out, bad


def cmd_merge(a) -> int:
    items, runs, pub, priv, grades = (Path(x) for x in (a.items, a.runs, a.cases_root, a.private, a.grades))
    expected = panel.load_key(priv / "calibration-key" / "expected.json")
    redo, slots, problems = [], {}, {}
    for sd in sorted({d.parent for d in batches(items)}):
        case, slot = sd.parent.name, sd.name
        allv, whole = {}, True
        for d in sorted(sd.iterdir()):
            m, rel = load_json(d / "map.json", "map"), d.relative_to(items).as_posix()
            v, bad = check_batch(d, runs / rel, {m["case_paper"]: pub / case, m["cal_paper"]: priv / "calibration"})
            n = len(load_json(d / "items.json", "items"))
            if bad:
                problems[rel] = bad
            if len(bad) > a.max_unsupported * n:
                redo.append(rel)
                whole = whole and a.give_up
                if a.give_up:  # the refused items stay without this grader's vote
                    v = {k: x for k, x in v.items() if k not in {m["items"].get(b.split(":")[0]) for b in bad}}
            allv.update(v)
        if not whole:
            continue
        cal = {k[4:]: v["verdict"] for k, v in allv.items() if k.startswith("cal:")}
        per = {}
        for k, v in allv.items():
            if not k.startswith("cal:"):
                t, ref = split_ref(k)
                per.setdefault(t, {})[ref] = v
        _, defects = A.instance_kind(priv, case)
        trials = {}
        for t, real in per.items():
            asked = real.pop("missing", None)  # the third grader is asked only what the first two disagree on
            named = {} if asked is None and (slot.startswith("g3") or a.give_up) else {"undetermined_named": asked is not None and asked.get("verdict") == "named"}
            hit = {x: [k for k, v in real.items() if v["verdict"] == "matched" and x in named_defects(v)] for x in defects}
            trials[f"trial{t}"] = {"defects": {x: {"detected": bool(h), "role": "root" if h else None, "by": h} for x, h in hit.items()},
                 "findings": {k: {"verdict": v["verdict"], "severity": v.get("severity"), "why": v.get("why"), "line": v.get("line"),
                                  "defect": min(named_defects(v)) if v["verdict"] == "matched" else None,
                                  "also": sorted(named_defects(v))[1:] if v["verdict"] == "matched" else []} for k, v in real.items()},
                 **named, "violated_outcomes": 0, "report_only": []}
        o = grades / case / slot / "out"
        o.mkdir(parents=True, exist_ok=True)
        write_json(o / "adjudication.json", {"case": case, "trials": trials})
        write_json(o / "calibration.json", {"verdicts": cal})
        write_json(o.parent / "record.json", {"status": "ok", "merged_from": [p.name for p in sorted(sd.iterdir())]})
        slots[f"{case}/{slot}"] = {**panel.calibration(o, expected, a.calibration_min),
                                   "wrong": sorted(k for k, v in expected.items() if cal.get(k) != v)}
    code = INCOMPLETE if redo and not a.give_up else OK
    return emit({"status": "ok" if code == OK else "incomplete", "given_up" if a.give_up else "redo": redo, "problems": problems, "calibration": slots}, code)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    for n in ("--corpus", "--cases-root", "--private", "--out"):
        p.add_argument(n, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--batch", type=int, default=12)
    p.add_argument("--cases")
    p.add_argument("--slots", default="g1,g2")
    p.add_argument("--splits")
    p = sub.add_parser("run")
    for n in ("--items", "--cases-root", "--private", "--runs"):
        p.add_argument(n, required=True)
    p.add_argument("--only")
    p.add_argument("--model", required=True)
    p.add_argument("--max-turns", type=int, default=150)
    p.add_argument("--budget-usd", type=float, default=3.0)
    p.set_defaults(codex=False)
    add_common(p)
    p = sub.add_parser("merge")
    for n in ("--items", "--runs", "--cases-root", "--private", "--grades"):
        p.add_argument(n, required=True)
    p.add_argument("--calibration-min", type=float, default=0.85)
    p.add_argument("--max-unsupported", type=float, default=0.0, help="share of a batch's verdicts that may lack support")
    p.add_argument("--give-up", action="store_true", help="after the last rerun: refused items get no vote of this grader, and the third one is asked")
    a = ap.parse_args(argv)
    return {"plan": cmd_plan, "run": cmd_run, "merge": cmd_merge}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
