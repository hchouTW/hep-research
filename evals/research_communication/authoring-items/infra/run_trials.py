#!/usr/bin/env python3
"""E-R trial runner (E0 item 2): one headless coordinator session per (instance, trial) in the E0 sandbox, with the
candidate snapshot, Agent-tool subagents allowed, its own hep-review store on node-local disk bound at /store.

  run_trials.py plan --cases ID[,ID...] [--cases-file F.json] --trials 3 --seed S --out PLAN.json
      instances x trials; trial rounds in sequence (every instance's trial 1, then trial 2, ...), instances
      shuffled within each round by random.Random(seed); --cases-file takes {"cases": [ids]}; the seed and rule are
      written into the plan
  run_trials.py run --plan PLAN.json --cases-root DIR --outputs DIR --repo REPO --commit C --model M
                    --prompt COORDINATOR.md [--host-profile ID] [--store-root /var/tmp] [--keep-store]
                    [--budget-usd 5] [--budget-cap-usd X] [--start K] [--count N] [common sandbox options]

PLAN.json = {"plan": [{"case": id, "trial": n}, ...]}, executed in order. The coordinator prompt template may use
@CASE_PROMPT@ (the instance's case.json prompt), @STORE@ (/store), @CONTEXT@ (the trial's review context id),
@REVIEW@ (the snapshot's review.py command), @CASE@ (/case) and @OUT@ (/out). After the session the runner runs
`review.py --store <store> export --context <id>` and `verify-export` from the snapshot, keeps the export beside the
report (written by the coordinator under /out) and deletes the store. Prints only status, digests and cost.
Exit codes as run_answers.py.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.cli import add_common, add_cost, cost_sum, held, prepare_dest, resolve, summary  # noqa: E402
from e0.common import (BAD_INPUT, FAIL, INCOMPLETE, OK, InputError, check_id, emit, load_case, load_json, main_guard,  # noqa
                       sha256_file, write_json)
from e0.sandbox import PLUGIN, Spec, build_snapshot, default_forbidden  # noqa: E402
from e0 import window  # noqa: E402
from e0.session import claude_cmd, execute, new_run_dir  # noqa: E402

TOOLS_TRIAL = ["Skill", "Read", "Glob", "Grep", "Bash", "Write", "Edit", "Agent", "Task"]
NO_WEB = ["WebFetch", "WebSearch"]
REVIEW_REL = "skills/hep-review/scripts/review.py"


def render(template: str, case_prompt: str, context: str) -> str:
    subs = {"@CASE_PROMPT@": case_prompt, "@STORE@": "/store", "@CONTEXT@": context,
            "@REVIEW@": f"python3 {PLUGIN}/{REVIEW_REL}", "@CASE@": "/case", "@OUT@": "/out"}
    for k, v in subs.items():
        template = template.replace(k, v)
    return template


def make_plan(cases: list, trials: int, seed: int) -> list:
    rng = random.Random(seed)
    plan = []
    for t in range(1, trials + 1):
        order = sorted(cases)
        rng.shuffle(order)
        plan += [{"case": c, "trial": t} for c in order]
    return plan


def load_plan(path) -> list:
    doc = load_json(path, "plan")
    plan = doc.get("plan") if isinstance(doc, dict) else None
    if not isinstance(plan, list) or not plan:
        raise InputError("plan must be {\"plan\": [{\"case\", \"trial\"}, ...]}")
    seen = set()
    for e in plan:
        check_id(e.get("case"), "plan case")
        if not isinstance(e.get("trial"), int) or isinstance(e["trial"], bool) or e["trial"] < 1:
            raise InputError("plan entries need a trial >= 1")
        if (e["case"], e["trial"]) in seen:
            raise InputError("plan lists a (case, trial) twice")
        seen.add((e["case"], e["trial"]))
    return plan


def check_network(plan_file, network: str) -> None:
    if load_json(plan_file, "plan").get("held_out") and network != "api-only":
        raise InputError("a held-out plan runs with --network api-only only")


def cmd_plan(a) -> int:
    cases = [c for c in a.cases.split(",") if c] if a.cases else []
    if a.cases_file:
        doc = load_json(a.cases_file, "cases file")
        if not isinstance(doc, dict) or not isinstance(doc.get("cases"), list):
            raise InputError("cases file must be {\"cases\": [ids]}")
        cases += doc["cases"]
    cases = [check_id(c, "case") for c in cases]
    if not cases or a.trials < 1:
        return emit({"status": "bad-input", "error": "need cases and trials >= 1"}, BAD_INPUT)
    if len(set(cases)) != len(cases):
        raise InputError("a case is listed twice")
    plan = make_plan(cases, a.trials, a.seed)
    write_json(a.out, {"plan": plan, "seed": a.seed, "trials": a.trials, "instances": len(cases), **({"held_out": True} if a.held_out else {}),
                       "rule": "trial rounds in sequence; instances shuffled within each round by "
                               "random.Random(seed) over the sorted ids"})
    return emit({"status": "ok", "trials": len(plan), "plan": a.out}, OK)


def verify_status(stdout: str):
    """Status of `review.py verify-export` output: one JSON document, pretty-printed or on one line (the last line
    alone is not a document when it is pretty-printed). None when no JSON object is found."""
    s = stdout.strip()
    try:
        doc = json.loads(s)
    except ValueError:
        try:
            doc = json.loads(s.splitlines()[-1]) if s else None
        except ValueError:
            doc = None
    return doc.get("status") if isinstance(doc, dict) else None


def export_store(snapshot: Path, store: Path, context: str, side: Path) -> dict:
    """Export and verify the trial's store with the snapshot's own review.py (on the host, after the session)."""
    review = snapshot / REVIEW_REL
    out = side / "store-export.json"
    env = {"PATH": "/usr/bin:/bin", "HOME": str(side), "LANG": "C.UTF-8"}  # no shell, minimal environment
    r = subprocess.run([sys.executable, "-B", str(review), "--store", str(store), "export", "--context", context,
                        "--out", str(out)], capture_output=True, text=True, cwd=str(snapshot), timeout=600, env=env)
    res = {"export_exit": r.returncode, "exported": out.exists()}
    if out.exists():
        v = subprocess.run([sys.executable, "-B", str(review), "verify-export", str(out)], capture_output=True,
                           text=True, cwd=str(snapshot), timeout=600, env=env)
        res["verify"] = verify_status(v.stdout)
        res["verify_exit"] = v.returncode
    (side / "store-export.log").write_text(r.stdout[-4000:] + r.stderr[-4000:], encoding="utf-8")
    return res


def report_complete(rd: Path, record: dict) -> bool:
    """Both report files are written, the JSON one parses, and the store export verifies."""
    out = rd / "out"
    try:
        json.loads((out / "review-report.json").read_text(encoding="utf-8"))
        return bool((out / "review-report.md").read_text(encoding="utf-8").strip()) and \
            (record.get("store_export") or {}).get("verify") == "ok"
    except (OSError, ValueError):
        return False


def cmd_run(a) -> int:
    r = resolve(a)
    plan = load_plan(a.plan)
    check_network(a.plan, a.network)
    template = Path(a.prompt).read_text(encoding="utf-8")
    cases_root, outputs = Path(a.cases_root).resolve(), Path(a.outputs).resolve()
    outputs.mkdir(parents=True, exist_ok=True, mode=0o700)
    sel = plan[a.start:a.start + a.count if a.count else None]
    for e in sel:
        load_case(cases_root / e["case"])
    snap = build_snapshot(Path(a.repo), a.commit, r["work"] / "snapshots")
    results, code = [], OK
    for e in sel:
        rid = f"{e['case']}__trial{e['trial']}"
        dest = outputs / rid
        finished = (dest / "record.json").exists() and not {"infra_evidence", "interrupted"} & set(load_json(dest / "record.json", "record"))
        wait = None if finished else held(a, r, rid)
        if wait:
            results.append(wait)
            code = INCOMPLETE
            break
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
        case = load_case(cases_root / e["case"])
        store = Path(a.store_root) / f"pq-store-{secrets.token_hex(8)}"  # opaque: visible in mountinfo
        if store.exists():
            raise InputError(f"store folder for {rid} exists already")
        store.mkdir(parents=True, mode=0o700)
        context = check_id(f"trial-{rid}".replace("__", "-"), "context")
        budget = float(case.get("budget_usd") or a.budget_usd)
        extra = [cases_root, outputs, cases_root.parent / "private", cases_root.parent / "outputs",
                 *(p for p in cases_root.iterdir() if p.is_dir() and p.name != e["case"]), *a.protect]
        forb, env_forb = default_forbidden(r["wr"], extra)
        spec = Spec(bwrap=a.bwrap, cli=r["cli"], interp_prefix=a.interp_prefix, plugin=snap,
                    case=str(cases_root / e["case"]), run_dir=new_run_dir(r["work"], dest),
                    extra_rw=[(store, "/store")], network=a.network, forbidden=forb, env_forbidden=env_forb)
        cmd = claude_cmd(spec.cli_inside, a.model, case["max_turns"], budget, TOOLS_TRIAL, NO_WEB, True)
        env_extra = {"HEP_REVIEW_HOST_PROFILE": a.host_profile} if a.host_profile else None
        meta = {"case": e["case"], "trial": e["trial"], "commit": snap["commit"], "kind": "review-trial",
                "plugin_manifest_sha256": snap["manifest_sha256"], "model_requested": a.model, "budget_usd": budget,
                "review_context": context, "host_profile": a.host_profile,
                "coordinator_prompt_sha256": sha256_file(a.prompt), "adapter_sha256": sha256_file(__file__),
                "figures_in_case": sorted(p.relative_to(cases_root / e["case"]).as_posix()
                                          for p in (cases_root / e["case"]).rglob("*.png"))}

        def after(rd, _dest, rec, store=store, context=context):
            if rec.get("status") not in ("selftest-failed",):
                rec["store_export"] = export_store(Path(snap["path"]), store, context, rd / "side")
            if not a.keep_store:
                shutil.rmtree(store, ignore_errors=True)
                rec["store_deleted"] = not store.exists()
        try:
            rec = execute(run_id=rid, spec=spec, cmd=cmd, prompt=render(template, case["prompt"], context),
                          dest=dest, credential=r["credential"], python_inside=r["python_inside"], wall_s=a.wall_s,
                          env_extra=env_extra, meta=meta, after=after, complete=report_complete, rerun_no_response=a.rerun_no_response)
            window.note(r["wr"], (rec.get("facts") or {}).get("rate_limits") or [])
        finally:
            if not a.keep_store:
                shutil.rmtree(store, ignore_errors=True)
        s = summary(rec)
        s["spent_usd"] = add_cost(outputs, rid, s["cost_usd"])
        s["store_export_verified"] = (rec.get("store_export") or {}).get("verify") == "ok"
        results.append(s)
        if rec["status"] == "blocked":  # the credential will not recover within this job
            code = INCOMPLETE
            break
        if rec["status"] in ("interrupted", "infra-failure"):
            code = INCOMPLETE
        elif (rec["status"] != "ok" or not s["store_export_verified"]) and code == OK:
            code = FAIL
    status = {OK: "ok", FAIL: "findings", INCOMPLETE: "incomplete"}[code]
    return emit({"status": status, "runs": results, "spent_usd": cost_sum(outputs)}, code)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--cases", default="")
    p.add_argument("--cases-file", default=None)
    p.add_argument("--trials", type=int, default=3)
    p.add_argument("--held-out", action="store_true", help="the runners then refuse any network but api-only")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--out", required=True)
    r = sub.add_parser("run")
    for n in ("--plan", "--cases-root", "--outputs", "--repo", "--commit", "--model", "--prompt"):
        r.add_argument(n, required=True)
    r.add_argument("--host-profile", default=None)
    r.add_argument("--store-root", default="/var/tmp")
    r.add_argument("--keep-store", action="store_true")
    r.add_argument("--rerun-no-response", action="store_true", help="a review that ends because the API gave no response is an interruption: rerun once, two attempts in all")
    r.add_argument("--budget-usd", type=float, default=5.0)
    r.add_argument("--budget-cap-usd", type=float, default=None)
    r.add_argument("--start", type=int, default=0)
    r.add_argument("--count", type=int, default=0)
    add_common(r)
    a = ap.parse_args(argv)
    return cmd_plan(a) if a.cmd == "plan" else cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
