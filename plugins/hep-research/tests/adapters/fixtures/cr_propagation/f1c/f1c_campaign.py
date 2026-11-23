#!/usr/bin/env python3
"""cr-flux-fits F1C: the campaign driver of r3 F1 convergence (plan r15 card F1C; rules in VALIDATION.md CRFLUX-F1C).

It runs on the login node and never starts USINE: every propagation_fit.py call here uses --record-missing (a point
not in the provider cache is recorded, never evaluated), and the cache is filled only by batch campaigns of
tools/crflux_job.py provider-batch on compute nodes, or by reading kept USINE run folders again (reread, with
HEP_USINE_BIN unset, so a point without a kept run fails instead of running). Everything it writes goes to --work
($CRFLUX_OUT/f1c), never into the repository.

  configs  --work W                       data stage of examples/bc-usine-reproduction/run.py (dataset record and
                                          model-supplied covariance read in place from HEP_USINE_DATA) and one
                                          configuration per family and variant under W/configs/usine-<version>/
  invoke   --work W --config NAME --cache C --registry R --out DIR
                                          propagation_fit.py fit --record-missing DIR/missing.json --out DIR
  collect  --missing FILE ... --out REQUESTS.json
                                          the union of recorded requests (deduplicated) as a provider-batch list
  merge-cache --campaign DIR --into C     copies the campaign's per-chunk provider caches into C
  reread   --requests FILE --runs DIR --cache C --registry R [--reading table|macro]
                                          the requests through core/provider with HEP_USINE_RUN_DIR=DIR (kept runs)
                                          and HEP_USINE_BIN unset (no USINE run is possible)
  outcome  --ledger LEDGER.json           the F1C state of the ledger against the caps (DONE, CONTINUE, BLOCKED)

Families (VALIDATION.md CRPROP-F1, CRPROP-K1): BIG, SLIM, QUAINT-Vc0 from their K1-reported points
(tests/adapters/fixtures/cr_propagation/f1/f1-reproduction.json, best_fit), F1's configuration otherwise.
Exit 0 ok, 1 a refused input or a BLOCKED outcome, 3 incomplete (record mode stopped at a stage).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[4]
sys.dont_write_bytecode = True
for p in (str(PLUGIN), str(PLUGIN / "examples" / "bc-usine-reproduction"), str(PLUGIN / "adapters" / "cr-propagation"
                                                                              / "assets")):
    if p not in sys.path:
        sys.path.insert(0, p)
FIT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "propagation_fit.py"
RUNNER = PLUGIN / "core" / "provider" / "runner.py"
F1_RECORD = HERE.parent / "f1" / "f1-reproduction.json"

FAMILIES = ("BIG", "SLIM", "QUAINT-Vc0")
# K1's judged coordinates (VALIDATION.md CRPROP-K1): BIG without V_A_kms (held as exactly flat there)
K1_HELD = {"BIG": ("V_A_kms",), "SLIM": (), "QUAINT-Vc0": ()}
# K1 noise stencil budget per family (VALIDATION.md CRFLUX-F1C, rule F1C-R2): 4 evaluations per coordinate
NOISE_BUDGET = {"BIG": 32, "SLIM": 20, "QUAINT-Vc0": 20}
STEP_FRACTION = 0.1   # forward-difference Jacobian steps: 0.1 x run.py STEPS (rule F1C-R1)
VERDICT_ITERATIONS = 3

# caps (plan r15 card F1C, D7)
CAPS = {"total": 2600, "diagnosis": 200, "per_family": 753, "verdict_iterations": 3, "response_surface_rounds": 3}


def k1_points() -> dict:
    doc = json.loads(F1_RECORD.read_text(encoding="utf-8"))
    return {f: dict(doc["families"][f]["best_fit"]) for f in FAMILIES}


def provider_conditions(run, family: str, cfg: dict) -> dict:
    """transport_substitutes of the start point, as the USINE provider writes them (no run: the translation only);
    {} with a provider before 0.4.0 (no point_spec: its configurations only record points, the gate is skipped)."""
    import usine_provider
    if not hasattr(usine_provider, "point_spec"):
        return {}
    point = dict(cfg["fixed"])
    point.update({n: p["start"] for n, p in cfg["parameters"].items()})
    req = {"transport": cfg["transport"]}
    transport, notes = usine_provider.transport_for(req, point)
    phi, mods = usine_provider.run_options(point)
    obs = [{"id": "B/C", "axis": "rigidity", "unit": "GV",
            "bins": [[a, b] for a, b in zip(cfg["datasets"][0]["measurement"]["extension"]["data"]["edges"][:-1],
                                            cfg["datasets"][0]["measurement"]["extension"]["data"]["edges"][1:])]}]
    spec = usine_provider.point_spec(transport, "conditions", obs, phi, mods)
    return {"transport_substitutes": notes + list(spec["substitutes"])}


def variant_optimizer(family: str, variant: str, work: Path) -> dict:
    opt = {"max_iterations": 60, "max_restarts": 0, "seed": 0, "polish_steps": 0, "search": "none",
           "noise": {"mode": "measure", "max_evaluations": NOISE_BUDGET[family]}}
    if variant.startswith("diagnosis"):
        judged = None   # filled by the caller from the family's free list
        opt["diagnosis"] = {"judged": judged}
        if variant == "diagnosis-table":
            opt["diagnosis"]["plan_from"] = str(work / "results" / f"{family}-diagnosis" / "result.json")
    elif variant in ("whitened", "axis"):
        opt.update(coordinates=variant, verdict_iterations=VERDICT_ITERATIONS, axis_check=(variant == "whitened"))
        if variant == "whitened":   # step 4 (F1C-R7): every family is cause B (VALIDATION.md CRFLUX-F1C)
            opt["response_surface"] = {"rounds": 3, "seed": 41070}
    else:
        raise SystemExit(f"unknown variant {variant}")
    return opt


def cmd_configs(a) -> int:
    import run
    work = Path(a.work)
    out = work / "repro"
    out.mkdir(parents=True, exist_ok=True)
    data_stage = run.stage_data(out)
    record = json.loads((out / "data" / "bc-observed.json").read_text())
    for comp in record["extension"]["data"]["uncertainties"]:
        if comp.get("covariance_ref"):
            comp["covariance_ref"] = str(out / "data" / comp["covariance_ref"])
    record["extension"]["covariance"]["ref"] = str(out / "data" / record["extension"]["covariance"]["ref"])
    starts = k1_points()
    folder = work / "configs" / f"usine-{run.PROVIDER_VERSION}"
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for fam in FAMILIES:
        free = run.free_of(fam) + list(run.NUISANCES)
        steps = {n: float(f"{STEP_FRACTION * run.STEPS[n]:.6g}") for n in free}
        base = run.config(fam, record, {}, False, restart=({n: starts[fam][n] for n in free}, steps))
        base["gate_plan"]["measurement_conditions"] = provider_conditions(run, fam, base)
        for variant in ("diagnosis", "diagnosis-table", "whitened", "axis"):
            cfg = json.loads(json.dumps(base))
            cfg["optimizer"] = variant_optimizer(fam, variant, work)
            if "diagnosis" in cfg["optimizer"]:
                cfg["optimizer"]["diagnosis"]["judged"] = [n for n in free if n not in K1_HELD[fam]]
                cfg["optimizer"]["diagnosis"]["coordinate_lines"] = fam == "BIG"   # card: 8 + 2 lines, 2, 2
            path = folder / f"{fam}-{variant}.json"
            path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
            written.append(str(path))
    print(json.dumps({"status": "ok", "provider_version": run.PROVIDER_VERSION, "configs": written,
                      "data": {k: data_stage[k] for k in ("record", "validate_exit", "covariance_model")}}, indent=1))
    return 0


def cmd_invoke(a) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("HEP_USINE_BIN",)}
    proc = subprocess.run([sys.executable, str(FIT), "fit", "--input", str(a.config), "--provider-registry",
                           str(a.registry), "--cache-dir", str(a.cache), "--out", str(out), "--record-missing",
                           str(out / "missing.json"), "--max-evaluations", "100000"],
                          capture_output=True, text=True, env=env, timeout=6 * 3600)
    (out / "stdout.json").write_text(proc.stdout, encoding="utf-8")
    (out / "stderr.log").write_text(proc.stderr, encoding="utf-8")
    try:
        doc = json.loads(proc.stdout)
    except ValueError:
        doc = {"status": "error", "stdout": proc.stdout[-500:], "stderr": proc.stderr[-1500:]}
    summary = {"exit": proc.returncode, "status": doc.get("status"), "stage": doc.get("stage"),
               "missing_points": doc.get("missing_points"), "reason": doc.get("reason"), "error": doc.get("error"),
               "detail": doc.get("detail")}
    print(json.dumps(summary, indent=1))
    return proc.returncode


def cmd_collect(a) -> int:
    seen, items, sources = set(), [], {}
    for f in a.missing:
        doc = json.loads(Path(f).read_text(encoding="utf-8"))
        n = 0
        for req in doc["requests"]:
            key = json.dumps(req, sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            items.append(req)
            n += 1
        sources[str(f)] = {"stage": doc.get("stage"), "requests": len(doc["requests"]), "new": n}
    Path(a.out).write_text(json.dumps({"format": "f1c-provider-requests/1", "items": items, "sources": sources},
                                      indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "items": len(items), "sources": sources}, indent=1))
    return 0


def cmd_merge_cache(a) -> int:
    into = Path(a.into)
    copied = same = 0
    for chunk in sorted((Path(a.campaign) / "provider-cache").glob("*")):
        for f in chunk.glob("*/*.json"):
            target = into / f.parent.name / f.name
            if target.is_file():
                same += 1
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
            copied += 1
    print(json.dumps({"status": "ok", "copied": copied, "already_present": same}, indent=1))
    return 0


def cmd_reread(a) -> int:
    reqs = json.loads(Path(a.requests).read_text(encoding="utf-8"))["items"]
    env = {k: v for k, v in os.environ.items() if k not in ("HEP_USINE_BIN",)}
    env.update(HEP_USINE_RUN_DIR=str(a.runs), HEP_USINE_READ=a.reading)
    work = Path(a.cache).parent / f"reread-{Path(a.cache).name}"
    work.mkdir(parents=True, exist_ok=True)
    ok = failed = 0
    reasons: dict = {}
    for k, req in enumerate(reqs):
        rq, rs = work / f"req-{k:04d}.json", work / f"resp-{k:04d}.json"
        rq.write_text(json.dumps(req), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(RUNNER), "--provider-registry", str(a.registry), "--request",
                               str(rq), "--response", str(rs), "--cache-dir", str(a.cache)],
                              capture_output=True, text=True, env=env, timeout=600)
        res = (json.loads(rs.read_text(encoding="utf-8")).get("results") or [{}])[0] if rs.is_file() else {}
        if res.get("status") == "ok":
            ok += 1
        else:
            failed += 1
            reasons[str(res.get("reason"))] = reasons.get(str(res.get("reason")), 0) + 1
    print(json.dumps({"status": "ok" if not failed else "failed", "ok": ok, "failed": failed, "reasons": reasons}))
    return 0 if not failed else 1


def outcome(ledger: dict) -> dict:
    """The F1C state (plan r15 card F1C; VALIDATION.md CRFLUX-F1C rule F1C-R8) of a ledger
    {"runs": {"diagnosis": n, "step2": n, "families": {family: n}}, "families": {family: {"status":
    "converged" | "failed" | "running", "verdict_iterations": k, "response_surface_rounds": r, "cause": "A" | "B" |
    "C" | "neither", "step2": "done" | "impossible", "in_windows": bool | None}}}: BLOCKED as soon as a cap is passed
    or a family ends unconverged after every treatment that applies to it; DONE when every family converged with
    delta and K10 in the D9 windows; CONTINUE otherwise, with the next treatment per family."""
    runs = ledger.get("runs") or {}
    fam_runs = runs.get("families") or {}
    total = int(runs.get("diagnosis", 0)) + int(runs.get("step2", 0)) + sum(int(v) for v in fam_runs.values())
    reasons, nxt = [], {}
    if total > CAPS["total"]:
        reasons.append(f"total USINE runs {total} > {CAPS['total']} (D7)")
    if int(runs.get("diagnosis", 0)) > CAPS["diagnosis"]:
        reasons.append(f"diagnosis runs {runs.get('diagnosis')} > {CAPS['diagnosis']} (step 1)")
    for fam, n in fam_runs.items():
        if int(n) > CAPS["per_family"]:
            reasons.append(f"{fam}: {n} runs > {CAPS['per_family']} (per-family cap)")
    for fam, st in (ledger.get("families") or {}).items():
        if int(st.get("verdict_iterations", 0)) > CAPS["verdict_iterations"]:
            reasons.append(f"{fam}: {st['verdict_iterations']} verdict iterations > {CAPS['verdict_iterations']}")
        if int(st.get("response_surface_rounds", 0)) > CAPS["response_surface_rounds"]:
            reasons.append(f"{fam}: {st['response_surface_rounds']} response-surface rounds > "
                           f"{CAPS['response_surface_rounds']}")
        status = st.get("status")
        if status == "converged":
            if st.get("in_windows") is False:
                reasons.append(f"{fam}: converged, but delta or K10 outside the D9 windows")
            continue
        if status == "running":
            nxt[fam] = "verdict"
            continue
        # failed after the verdict iterations of steps 2-3
        cause, step2 = st.get("cause"), st.get("step2")
        rs_allowed = (cause == "B" or (cause == "C" and step2 == "done"))
        if rs_allowed and st.get("response_surface") == "impossible":   # F1C-R7a: its design leaves the domain
            reasons.append(f"{fam}: unconverged after steps 2-3, and step 4 cannot be evaluated "
                           f"({st.get('response_surface_detail', 'design outside the provider domain')})")
            continue
        if rs_allowed and int(st.get("response_surface_rounds", 0)) < CAPS["response_surface_rounds"]:
            nxt[fam] = "response-surface"
        else:
            why = ("cause A with step 2 done" if cause == "A" else "cause C with step 2 impossible"
                   if cause == "C" else "response-surface rounds used up" if rs_allowed else f"cause {cause}")
            reasons.append(f"{fam}: unconverged after the treatments that apply ({why})")
    if reasons:
        return {"state": "BLOCKED", "reasons": reasons, "total_runs": total}
    if nxt:
        return {"state": "CONTINUE", "next": nxt, "total_runs": total}
    return {"state": "DONE", "total_runs": total}


def cmd_outcome(a) -> int:
    res = outcome(json.loads(Path(a.ledger).read_text(encoding="utf-8")))
    print(json.dumps(res, indent=1))
    return 1 if res["state"] == "BLOCKED" else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("configs")
    p.add_argument("--work", required=True)
    p = sub.add_parser("invoke")
    for k in ("--config", "--cache", "--registry", "--out"):
        p.add_argument(k, required=True)
    p = sub.add_parser("collect")
    p.add_argument("--missing", nargs="+", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("merge-cache")
    p.add_argument("--campaign", required=True)
    p.add_argument("--into", required=True)
    p = sub.add_parser("reread")
    for k in ("--requests", "--runs", "--cache", "--registry"):
        p.add_argument(k, required=True)
    p.add_argument("--reading", default="table", choices=("table", "macro"))
    p = sub.add_parser("outcome")
    p.add_argument("--ledger", required=True)
    a = ap.parse_args(argv)
    return {"configs": cmd_configs, "invoke": cmd_invoke, "collect": cmd_collect, "merge-cache": cmd_merge_cache,
            "reread": cmd_reread, "outcome": cmd_outcome}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
