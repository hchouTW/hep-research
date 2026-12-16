#!/usr/bin/env python3
"""Blind ceiling check (E0 item 6, TASK §6.5), started by the user on the pinned node; the developer context is not
involved. AUTHOR_EVAL = AUTHOR/<evaluation> with public/<case>/ (case-folder format) and private/<case>/items.json =
{"items": [{"id", "dimension", "text", "replacement"?: true}], "assigned_dimensions"?: ["W1", ...]}.
Calibration: private/calibration/ (items and outputs graders may read) and private/calibration-key/expected.json =
{"grades": [{"item", "run", "held"}]} with the author's expected verdicts (defect, correct control, insufficient
information, correct but different), masked from graders and compared on the host at scoring.

  ceiling_check.py baseline --author-eval A --repo REPO --commit BASE --model M [--cases ids] [--replacement]
      the baseline snapshot twice per case (rounds 1, 2; with --replacement once more, round 3, on the listed
      cases), each run binding only public/<case>/ at /case; outputs and CLI state to private/ceiling/runs/
  ceiling_check.py grade --author-eval A --model M [--cases ids] [--replacement]
      two fresh grader sessions per case (forward and reversed item order, prompts/ceiling-grader.md); AUTHOR is
      bound read-only at /author (gold included; earlier graders' folders masked); each writes only its /out, moved
      to private/ceiling/graders/
  ceiling_check.py score --author-eval A [--replacement]
      per item: graders disagree on any output -> dropped; held in both baseline runs -> moved to the NR set;
      with --replacement, a replacement item held in the round-3 run -> dropped; a case left with < 4 items or with
      an assigned dimension without items -> dropped. A grader session whose calibration verdicts miss the key
      (below --calibration-min) decides nothing for that case (exit 1); a missing grade is an error (exit 3).
      Writes private/ceiling/items-status.json and shares.json (with calibration accuracy).
Prints only status and digests (the shares are reported after the reveal). Exit codes: 0 ok; 1 a run failed;
2 bad input; 3 grades or runs missing.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.cli import add_common, prepare_dest, resolve, summary  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_case, load_json, main_guard, write_json  # noqa
from e0.sandbox import Spec, build_snapshot, default_forbidden  # noqa: E402
from e0.session import NO_TOOLS, TOOLS_ANSWER, claude_cmd, execute, new_run_dir  # noqa: E402

HERE = Path(__file__).resolve().parent
GRADER_TOOLS = ["Read", "Glob", "Grep", "Write"]
GRADER_DENY = ["Bash", "Edit", "Skill", "WebFetch", "WebSearch", "Agent", "Task"]


def layout(a) -> dict:
    ev = Path(a.author_eval).resolve()
    pub, priv = ev / "public", ev / "private"
    if not pub.is_dir() or not priv.is_dir():
        raise InputError("expected AUTHOR/<evaluation>/public and private")
    cases = sorted(p.name for p in pub.iterdir() if p.is_dir())
    if getattr(a, "cases", None):
        want = a.cases.split(",")
        if set(want) - set(cases):
            raise InputError("unknown case in --cases")
        cases = want
    if getattr(a, "replacement", False):  # only cases that have replacement items
        cases = [c for c in cases if any(i.get("replacement") for i in items_of(priv, c)["items"])]
    ceil = priv / "ceiling"
    for d in (ceil / "runs", ceil / "graders"):
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
    return {"ev": ev, "pub": pub, "priv": priv, "ceil": ceil, "cases": cases}


def items_of(priv: Path, case: str) -> dict:
    doc = load_json(priv / case / "items.json", f"items of {case}")
    if not isinstance(doc.get("items"), list) or not doc["items"]:
        raise InputError(f"case {case}: items.json needs items")
    return doc


def rounds(a) -> list:
    return [3] if a.replacement else [1, 2]


def cmd_baseline(a) -> int:
    r, L = resolve(a), layout(a)
    snap = build_snapshot(Path(a.repo), a.commit, r["work"] / "snapshots")
    out, code = [], OK
    for case in L["cases"]:
        cfg = load_case(L["pub"] / case)
        for rnd in rounds(a):
            rid = f"{case}__baseline__r{rnd}"
            dest = L["ceil"] / "runs" / rid
            state = prepare_dest(dest)
            if state != "run":
                out.append({"run_id": rid, "status": "done-before" if state == "done" else state})
                code = code if state == "done" else INCOMPLETE
                continue
            extra = [L["ev"], L["pub"], L["priv"], *(L["pub"] / c for c in L["cases"] if c != case), *a.protect]
            forb, env_forb = default_forbidden(r["wr"], extra)
            spec = Spec(bwrap=a.bwrap, cli=r["cli"], interp_prefix=a.interp_prefix, plugin=snap,
                        case=str(L["pub"] / case), run_dir=new_run_dir(r["work"], dest), forbidden=forb,
                        env_forbidden=env_forb)
            cmd = claude_cmd(spec.cli_inside, a.model, cfg["max_turns"], float(cfg.get("budget_usd") or a.budget_usd),
                             TOOLS_ANSWER, NO_TOOLS, True)
            rec = execute(run_id=rid, spec=spec, cmd=cmd, prompt=cfg["prompt"], dest=dest, credential=r["credential"],
                          python_inside=r["python_inside"], wall_s=a.wall_s,
                          meta={"case": case, "version": "baseline", "round": rnd, "commit": snap["commit"],
                                "kind": "ceiling-baseline", "model_requested": a.model})
            out.append(summary(rec))
            if rec["status"] != "ok":
                code = FAIL
    return emit({"status": {OK: "ok", FAIL: "findings", INCOMPLETE: "incomplete"}[code], "runs": out}, code)


def grader_prompt(case: str, items: list, runs: list, reverse: bool) -> str:
    order = [i["id"] for i in items][::-1 if reverse else 1]
    text = (HERE / "prompts" / "ceiling-grader.md").read_text(encoding="utf-8")
    listing = "\n".join(f"   - label {r}: /author/private/ceiling/runs/{r}/out/" for r in runs)
    return text.replace("@CASE@", case).replace("@ITEMS@", ", ".join(order)).replace("@RUNS@", listing)


def grader_masks(L) -> list:
    """Hidden from graders: earlier graders' folders, the calibration answers, the author's CLI state."""
    return [f"/author/private/{n}" for n in ("ceiling/graders", "calibration-key", "_author-cli-state")
            if (L["priv"] / n).is_dir()]


def cmd_grade(a) -> int:
    r, L = resolve(a), layout(a)
    out, code = [], OK
    for case in L["cases"]:
        doc = items_of(L["priv"], case)
        items = [i for i in doc["items"] if i.get("replacement")] if a.replacement else doc["items"]
        runs = [f"{case}__baseline__r{n}" for n in rounds(a)]
        if not items:
            continue
        if not all((L["ceil"] / "runs" / x / "record.json").exists() for x in runs):
            out.append({"case": case, "status": "runs-missing"})
            code = INCOMPLETE
            continue
        for g, reverse in ((1, False), (2, True)):
            gid = f"{case}__g{g}" + ("__repl" if a.replacement else "")
            dest = L["ceil"] / "graders" / gid
            state = prepare_dest(dest)
            if state != "run":
                out.append({"run_id": gid, "status": "done-before" if state == "done" else state})
                code = code if state == "done" else INCOMPLETE
                continue
            forb, env_forb = default_forbidden(r["wr"], [*a.protect])
            spec = Spec(bwrap=a.bwrap, cli=r["cli"], interp_prefix=a.interp_prefix, plugin=None, case=None,
                        run_dir=new_run_dir(r["work"], dest), extra_ro=[(L["ev"], "/author")], forbidden=forb,
                        env_forbidden=env_forb, masks_inside=grader_masks(L))
            cmd = claude_cmd(spec.cli_inside, a.model, a.max_turns, a.budget_usd, GRADER_TOOLS, GRADER_DENY, False)
            rec = execute(run_id=gid, spec=spec, cmd=cmd, prompt=grader_prompt(case, items, runs, reverse),
                          dest=dest, credential=r["credential"], python_inside=r["python_inside"], wall_s=a.wall_s,
                          plugin_expected=False, meta={"case": case, "grader": g, "reverse": reverse,
                                                       "kind": "ceiling-grader", "model_requested": a.model})
            out.append(summary(rec))
            if rec["status"] != "ok":
                code = FAIL
    status = {OK: "ok", FAIL: "findings", INCOMPLETE: "incomplete"}[code]
    return emit({"status": status, "runs": out}, code)


def grades(path: Path, name: str = "grades.json") -> dict | None:
    f = path / "out" / name
    if not f.exists():
        return None
    doc = json.loads(f.read_text(encoding="utf-8"))
    return {(g["item"], g["run"]): bool(g["held"]) for g in doc.get("grades", [])}


def calibration(L, gid: str, expected: dict, minimum: float) -> dict:
    """Agreement of one grader session's calibration verdicts with the author's expected verdicts (kept in
    private/calibration-key/, masked from graders). A missing verdict counts as wrong."""
    got = grades(L["ceil"] / "graders" / gid, "calibration.json") or {}
    right = sum(got.get(k) == v for k, v in expected.items())
    acc = right / len(expected)
    return {"accuracy": round(acc, 4), "n": len(expected), "passed": acc >= minimum}


def cmd_score(a) -> int:
    L = layout(a)
    keyf = L["priv"] / "calibration-key" / "expected.json"
    doc_key = load_json(keyf, "calibration key (private/calibration-key/expected.json)")
    expected = {(g["item"], g["run"]): bool(g["held"]) for g in doc_key.get("grades", [])}
    if not expected:
        raise InputError("the calibration key holds no verdicts")
    status_path = L["ceil"] / "items-status.json"
    result = load_json(status_path, "items status") if status_path.exists() else {"cases": {}, "calibration": {}}
    result.setdefault("calibration", {})
    missing, uncalibrated, incomplete = [], [], []
    for case in L["cases"]:
        doc = items_of(L["priv"], case)
        sfx = "__repl" if a.replacement else ""
        gids = [f"{case}__g1{sfx}", f"{case}__g2{sfx}"]
        g1, g2 = (grades(L["ceil"] / "graders" / g) for g in gids)
        if g1 is None or g2 is None:
            missing.append(case)
            continue
        cal = {g: calibration(L, g, expected, a.calibration_min) for g in gids}
        result["calibration"].update(cal)
        st = result["cases"].setdefault(case, {"items": {}})
        if not all(c["passed"] for c in cal.values()):  # an uncalibrated grader decides nothing
            uncalibrated.append(case)
            st["uncalibrated"] = True
            continue
        st["uncalibrated"] = False
        runs = [f"{case}__baseline__r{n}" for n in rounds(a)]
        todo = [it for it in doc["items"] if a.replacement == bool(it.get("replacement"))]
        gaps = [(it["id"], r) for it in todo for r in runs for g in (g1, g2) if (it["id"], r) not in g]
        if gaps:  # a missing grade is an error, never "not held"
            incomplete.append(case)
            continue
        for it in todo:
            votes = [(g1[(it["id"], r)], g2[(it["id"], r)]) for r in runs]
            if any(x != y for x, y in votes):
                s = "dropped-disagree"
            elif all(x for x, _ in votes):
                s = "dropped-replacement-held" if a.replacement else "moved-nr"
            else:
                s = "kept"
            st["items"][it["id"]] = {"status": s, "dimension": it.get("dimension"),
                                     "replacement": bool(it.get("replacement"))}
        kept = [i for i, v in st["items"].items() if v["status"] == "kept"]
        dims = {st["items"][i]["dimension"] for i in kept}
        lacking = [d for d in doc.get("assigned_dimensions", []) if d not in dims]
        st["case_dropped"] = len(kept) < 4 or bool(lacking)
        st["lacking_dimensions"] = lacking
    shares = {}
    kinds = ("kept", "moved-nr", "dropped-disagree", "dropped-replacement-held")
    for case, st in result["cases"].items():
        n = len(st["items"]) or 1
        count = {k: sum(v["status"] == k for v in st["items"].values()) for k in kinds}
        count["replaced"] = sum(bool(v.get("replacement")) for v in st["items"].values())
        shares[case] = {**count, "n_items": len(st["items"]), "case_dropped": st.get("case_dropped"),
                        "uncalibrated": st.get("uncalibrated", False),
                        **{f"share_{k}": round(v / n, 4) for k, v in count.items()}}
    write_json(status_path, result)
    write_json(L["ceil"] / "shares.json", {"cases": shares, "calibration": result["calibration"],
                                           "dropped_cases": sum(bool(s["case_dropped"]) for s in shares.values())})
    if uncalibrated:
        return emit({"status": "calibration-failed", "cases": uncalibrated}, FAIL)
    code = INCOMPLETE if missing or incomplete else OK
    return emit({"status": "ok" if code == OK else "incomplete", "missing_grades": missing,
                 "incomplete_grades": incomplete}, code)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("baseline")
    g = sub.add_parser("grade")
    s = sub.add_parser("score")
    for p in (b, g, s):
        p.add_argument("--author-eval", required=True)
        p.add_argument("--cases", default=None)
        p.add_argument("--replacement", action="store_true")
    for p in (b, g):
        p.add_argument("--model", required=True)
        p.add_argument("--budget-usd", type=float, default=2.0)
        add_common(p)
    b.add_argument("--repo", required=True)
    b.add_argument("--commit", required=True)
    g.add_argument("--max-turns", type=int, default=60)
    s.add_argument("--calibration-min", type=float, default=1.0,
                   help="share of calibration verdicts a grader must get right (default all)")
    a = ap.parse_args(argv)
    return {"baseline": cmd_baseline, "grade": cmd_grade, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
