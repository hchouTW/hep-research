#!/usr/bin/env python3
"""E-W answer runner (E0 item 1): one sandboxed `claude -p` session per (case, version, round) of a plan.

  run_answers.py plan --cases ID[,ID...] --rounds 3 --seed S --out PLAN.json
      interleaved pairing order: rounds in sequence, cases shuffled per round (seeded), odd rounds baseline first,
      even rounds candidate first
  run_answers.py run --plan PLAN.json --cases-root DIR --outputs DIR --repo REPO --model M
                     --baseline-commit C --candidate-commit C [--budget-usd 2] [--budget-cap-usd X]
                     [--start K] [--count N] [common sandbox options, see e0/cli.py]
      executes the plan in listed order; a run whose output folder holds record.json is skipped (never repeated);
      prints only status, sha256 digests and cost per run

Exit codes: 0 ok; 1 a run failed or was stopped; 2 bad input; 3 incomplete (budget cap reached, partial output).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.cli import add_common, add_cost, cost_sum, prepare_dest, resolve, summary  # noqa: E402
from e0.common import (BAD_INPUT, FAIL, INCOMPLETE, OK, VERSIONS, InputError, check_id, emit, load_case,  # noqa: E402
                       load_json, main_guard, write_json)
from e0.sandbox import Spec, build_snapshot, default_forbidden  # noqa: E402
from e0.session import NO_TOOLS, TOOLS_ANSWER, claude_cmd, execute, new_run_dir  # noqa: E402


def make_plan(cases: list, rounds: int, seed: int) -> list:
    rng = random.Random(seed)
    plan = []
    for r in range(1, rounds + 1):
        order = sorted(cases)
        rng.shuffle(order)
        first = ("baseline", "candidate") if r % 2 else ("candidate", "baseline")
        plan += [{"case": c, "version": v, "round": r} for c in order for v in first]
    return plan


def load_plan(path) -> list:
    doc = load_json(path, "plan")
    plan = doc.get("plan") if isinstance(doc, dict) else None
    if not isinstance(plan, list) or not plan:
        raise InputError("plan must be {\"plan\": [{\"case\", \"version\", \"round\"}, ...]}")
    seen = set()
    for e in plan:
        check_id(e.get("case"), "plan case")
        if e.get("version") not in VERSIONS or not isinstance(e.get("round"), int) or e["round"] < 1:
            raise InputError("plan entries need version baseline|candidate and a round >= 1")
        k = (e["case"], e["version"], e["round"])
        if k in seen:
            raise InputError("plan lists a (case, version, round) twice")
        seen.add(k)
    return plan


def run_id_of(e: dict) -> str:
    return f"{e['case']}__{e['version']}__r{e['round']}"


def case_forbidden(cases_root: Path, case: str, outputs: Path) -> list:
    """Other cases, the cases root and its private/ and outputs/ siblings, the outputs folder."""
    extra = [cases_root, outputs, cases_root.parent / "private", cases_root.parent / "outputs"]
    extra += [p for p in cases_root.iterdir() if p.is_dir() and p.name != case]
    return extra


def cmd_run(a) -> int:
    r = resolve(a)
    plan = load_plan(a.plan)
    cases_root, outputs = Path(a.cases_root).resolve(), Path(a.outputs).resolve()
    outputs.mkdir(parents=True, exist_ok=True, mode=0o700)
    commits = {"baseline": a.baseline_commit, "candidate": a.candidate_commit}
    sel = plan[a.start:a.start + a.count if a.count else None]
    for e in sel:  # check every case before the first session
        load_case(cases_root / e["case"])
    snaps = {}
    results, code = [], OK
    for e in sel:
        rid = run_id_of(e)
        dest = outputs / rid
        state = prepare_dest(dest)
        if state == "done":
            results.append({"run_id": rid, "status": "done-before"})
            continue
        if state != "run":  # reported; the rest of the plan goes on
            results.append({"run_id": rid, "status": "partial-output" if state == "partial" else "blocked"})
            code = INCOMPLETE
            continue
        spent = cost_sum(outputs)
        if a.budget_cap_usd is not None and spent >= a.budget_cap_usd:
            results.append({"run_id": rid, "status": "budget-cap-reached", "spent_usd": spent})
            code = INCOMPLETE
            break
        v = e["version"]
        if v not in snaps:
            snaps[v] = build_snapshot(Path(a.repo), commits[v], r["work"] / "snapshots")
        case = load_case(cases_root / e["case"])
        budget = float(case.get("budget_usd") or a.budget_usd)
        forb, env_forb = default_forbidden(r["wr"], [*case_forbidden(cases_root, e["case"], outputs), *a.protect])
        spec = Spec(bwrap=a.bwrap, cli=r["cli"], interp_prefix=a.interp_prefix, plugin=snaps[v],
                    case=str(cases_root / e["case"]), run_dir=new_run_dir(r["work"], dest), forbidden=forb,
                    env_forbidden=env_forb)
        cmd = claude_cmd(spec.cli_inside, a.model, case["max_turns"], budget, TOOLS_ANSWER, NO_TOOLS, True)
        meta = {"case": e["case"], "version": v, "round": e["round"], "commit": snaps[v]["commit"],
                "plugin_manifest_sha256": snaps[v]["manifest_sha256"], "model_requested": a.model,
                "budget_usd": budget, "kind": "answer"}
        rec = execute(run_id=rid, spec=spec, cmd=cmd, prompt=case["prompt"], dest=dest, credential=r["credential"],
                      python_inside=r["python_inside"], wall_s=a.wall_s, meta=meta)
        s = summary(rec)
        s["spent_usd"] = add_cost(outputs, rid, s["cost_usd"])
        results.append(s)
        if rec["status"] == "blocked":  # the credential will not recover within this job
            code = INCOMPLETE
            break
        if rec["status"] != "ok" and code == OK:
            code = FAIL
    status = {OK: "ok", FAIL: "findings", INCOMPLETE: "incomplete"}[code]
    return emit({"status": status, "runs": results, "spent_usd": cost_sum(outputs)}, code)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--cases", required=True)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--out", required=True)
    r = sub.add_parser("run")
    for n in ("--plan", "--cases-root", "--outputs", "--repo", "--model", "--baseline-commit", "--candidate-commit"):
        r.add_argument(n, required=True)
    r.add_argument("--budget-usd", type=float, default=2.0, help="per-run --max-budget-usd unless case.json sets it")
    r.add_argument("--budget-cap-usd", type=float, default=None)
    r.add_argument("--start", type=int, default=0)
    r.add_argument("--count", type=int, default=0)
    add_common(r)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        cases = [check_id(c, "case") for c in a.cases.split(",") if c]
        if not cases or a.rounds < 1:
            return emit({"status": "bad-input", "error": "need cases and rounds >= 1"}, BAD_INPUT)
        plan = make_plan(cases, a.rounds, a.seed)
        write_json(a.out, {"plan": plan, "seed": a.seed, "rule": "rounds in sequence; cases shuffled per round; odd "
                           "rounds baseline first, even rounds candidate first"})
        return emit({"status": "ok", "runs": len(plan), "plan": a.out}, OK)
    return cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
