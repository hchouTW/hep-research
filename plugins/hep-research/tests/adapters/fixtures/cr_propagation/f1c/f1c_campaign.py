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
  pool     --config C --cache C --registry R --out POOL.json
                                          F1C-R12's pool: BIG's objective replayed to step 4 (record mode, no USINE)
                                          and evaluated at every cached point it serves; u in F1C-R11's basis
  surface  --pool POOL.json --round-minimum R1.json --out R12.json
                                          F1C-R12's ladder (M1 global cubic, M2/M3 local quadratics), each fitted
                                          and judged by its acceptance rule (exit 0 passed, 1 no rung passed)
  scan     --config C --cache C --precise-cache P --registry R --out-dir DIR
                                          F1C-R13's lines (8 whitened lines, the V_A line; L_Vc and V_A also at the
                                          raised precision from P): values from the caches, missing requests recorded
  lines    --values DIR/scan-values.json --line NAME --side A|B --out FILE
                                          F1C-R13's analysis of one line (one process per line)
  r13      --dir DIR                      F1C-R13's summary over the per-line results (roughness, class, A/B)
  r14      --dir DIR                      F1C-R14's verdict on L_phi at raised precision (scan --b-lines L_phi)
  configs-raised --work W                 F1C-R15 (dispatch 5, provider usine 0.6.0): BIG-whitened (start = F1C-R12's centre,
                                          V_A_kms held, no axis check) and SLIM-check, QUAINT-Vc0-check (start = the
                                          accepted points) with the raised numerics_* settings in 'fixed'; F1C-R16
                                          (dispatch 6): SLIM-whitened, QUAINT-Vc0-whitened refits from the accepted
                                          points, no axis check
  check    --config C --cache C --registry R --result RESULT.json --verdict V.json --out-dir DIR
                                          F1C-R15 (b): noise floor and whitened central-difference gradient at the
                                          accepted point (requests in record mode; then the pass rule)
  outcome  --ledger LEDGER.json           the F1C state of the ledger against the caps (DONE, CONTINUE, BLOCKED)
  variant-start --from ITERATIONS.json --iteration K --out START.json
                                          BIG-Vc0's start (F1C-R10): BIG's accepted point of verdict iteration K
                                          (natural units) with V_c_kms projected to its bound 0
  kkt      --config C --cache C --registry R --out DIR (--point P.json | --requests M.json --index K)
           [--noise-sigma S]              F1C-R10's boundary_kkt probes of BIG-Vc0: -2 ln L at V_c_kms = 0, h, 2h
                                          (h = 0.5 km/s), every other value at the given provider point; records
                                          the missing probes (exit 3) or judges the sign (exit 0 passed, 1 failed)

Families (VALIDATION.md CRPROP-F1, CRPROP-K1): BIG, SLIM, QUAINT-Vc0 from their K1-reported points
(tests/adapters/fixtures/cr_propagation/f1/f1-reproduction.json, best_fit), F1's configuration otherwise. Dispatch 2
(VALIDATION.md CRFLUX-F1C, F1C-R10): the declared variant BIG-Vc0 (BIG with V_c_kms fixed at its bound 0, V_A_kms held
for the verdict as in K1), from the start that variant-start writes, whitened verdict only (configs --variant-start).
Exit 0 ok, 1 a refused input or a BLOCKED outcome, 3 incomplete (record mode stopped at a stage).
"""
from __future__ import annotations

import argparse
import json
import math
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
# declared variants of dispatch 2 (F1C-R10): name -> (paper family, parameters fixed in addition), as run.VARIANTS
BOUND_VARIANTS = {"BIG-Vc0": ("BIG", {"V_c_kms": 0.0})}
# K1's judged coordinates (VALIDATION.md CRPROP-K1): BIG without V_A_kms (held as exactly flat there); BIG-Vc0 holds
# V_A_kms by declaration (optimizer.hold, F1C-R10)
K1_HELD = {"BIG": ("V_A_kms",), "SLIM": (), "QUAINT-Vc0": (), "BIG-Vc0": ("V_A_kms",)}
# K1 noise stencil budget per family (VALIDATION.md CRFLUX-F1C, rule F1C-R2): 4 evaluations per coordinate
NOISE_BUDGET = {"BIG": 32, "SLIM": 20, "QUAINT-Vc0": 20, "BIG-Vc0": 28}
# F1C-R10 boundary_kkt probes of BIG-Vc0: V_c_kms = 0, h, 2h with h = run.py STEPS["V_c_kms"] (the r3 precedent's step)
KKT_PARAMETER, KKT_STEP = "V_c_kms", 0.5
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
    num = usine_provider.numerics(point) if hasattr(usine_provider, "numerics") else {}   # 0.6.0: numerics_* (F1C-R15)
    spec = usine_provider.point_spec(transport, "conditions", obs, phi, mods, *([num] if num else []))
    return {"transport_substitutes": notes + list(spec["substitutes"])}


def variant_optimizer(family: str, variant: str, work: Path) -> dict:
    opt = {"max_iterations": 60, "max_restarts": 0, "seed": 0, "polish_steps": 0, "search": "none",
           "noise": {"mode": "measure", "max_evaluations": NOISE_BUDGET[family]}}
    if variant.startswith("diagnosis"):
        judged = None   # filled by the caller from the family's free list
        opt["diagnosis"] = {"judged": judged}
        if variant == "diagnosis-table":
            opt["diagnosis"]["plan_from"] = str(work / "results" / f"{family}-diagnosis" / "result.json")
    elif variant in ("whitened", "axis") and family in BOUND_VARIANTS:
        # F1C-R10: whitened verdict with V_A_kms held; no axis check and no step 4 (not reachable within the cap)
        opt.update(coordinates="whitened", verdict_iterations=VERDICT_ITERATIONS, axis_check=False,
                   hold=list(K1_HELD[family]))
    elif variant in ("whitened", "axis"):
        opt.update(coordinates=variant, verdict_iterations=VERDICT_ITERATIONS, axis_check=(variant == "whitened"))
        if variant == "whitened":   # step 4 (F1C-R7): every family is cause B (VALIDATION.md CRFLUX-F1C)
            opt["response_surface"] = {"rounds": 3, "seed": 41070}
            if family == "BIG":   # option (b) of escalation 21 (F1C-R11): truncated to the domain, V_c >= 0
                opt["response_surface"].update(truncate=True, boundary_step=KKT_STEP)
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
    if a.variant_start:   # dispatch 2 (F1C-R10): the declared variant BIG-Vc0 only
        run.VARIANTS.update(BOUND_VARIANTS)
        for fam in BOUND_VARIANTS:
            start = json.loads(Path(a.variant_start).read_text(encoding="utf-8"))
            if start.get("family") != fam:
                raise SystemExit(f"{a.variant_start}: a start of {start.get('family')!r}, not {fam!r}")
            free = run.free_of(fam) + list(run.NUISANCES)
            steps = {n: float(f"{STEP_FRACTION * run.STEPS[n]:.6g}") for n in free}
            base = run.config(fam, record, {}, False, restart=({n: start["point"][n] for n in free}, steps))
            for k, v in BOUND_VARIANTS[fam][1].items():
                if base["fixed"].get(k) != v or k in base["parameters"]:
                    raise SystemExit(f"{fam}: {k} is not fixed at {v}")
            base["gate_plan"]["measurement_conditions"] = provider_conditions(run, fam, base)
            cfg = json.loads(json.dumps(base))
            cfg["optimizer"] = variant_optimizer(fam, "whitened", work)
            path = folder / f"{fam}-whitened.json"
            path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
            written.append(str(path))
    for fam in (() if a.variant_start else FAMILIES):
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


def cmd_variant_start(a) -> int:
    """BIG-Vc0's start (F1C-R10): the accepted point of BIG's verdict iteration K (a record of
    _campaign_verdict: iterations[K-1].point in BIG's fit coordinates) in natural units, V_c_kms set to 0."""
    import run
    rec = json.loads(Path(a.source).read_text(encoding="utf-8"))
    names = run.free_of("BIG") + list(run.NUISANCES)
    it = rec["iterations"][a.iteration - 1]
    if it["iteration"] != a.iteration or len(it["point"]) != len(names):
        raise SystemExit(f"{a.source}: iteration {a.iteration} is not a BIG point of {len(names)} coordinates")
    point = {n: (float(math.exp(x)) if run.SCALES.get(n) == "log" else float(x)) for n, x in zip(names, it["point"])}
    projected = dict(point)
    projected.update(BOUND_VARIANTS["BIG-Vc0"][1])
    doc = {"format": "f1c-start/1", "family": "BIG-Vc0", "rule": "VALIDATION.md CRFLUX-F1C F1C-R10",
           "source": {"record": str(a.source), "iteration": a.iteration, "m2lnl": it["m2lnl"], "point": point},
           "projected": dict(BOUND_VARIANTS["BIG-Vc0"][1]), "point": projected}
    Path(a.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(doc, indent=1))
    return 0


def kkt_judge(m2lnl: list, h: float, sigma_m2lnl: float | None) -> dict:
    """F1C-R10 boundary_kkt sign test at the lower bound 0 of V_c_kms from -2 ln L at V_c = 0, h, 2h (every other
    value fixed): D1 = m(h) - m(0) (the r3 precedent's one-run difference) and the one-sided second-order gradient
    g = (-3 m(0) + 4 m(h) - m(2h)) / (2h) of -2 ln L. Passed when D1 >= 0 and g >= 0 (no noise allowance); the noise
    standard errors sigma sqrt(2) and sigma sqrt(26) / (2h) are reported beside them."""
    m0, m1, m2 = (float(x) for x in m2lnl)
    d1 = m1 - m0
    g = (-3.0 * m0 + 4.0 * m1 - m2) / (2.0 * h)
    curvature = (m0 - 2.0 * m1 + m2) / h ** 2
    out = {"rule": "VALIDATION.md CRFLUX-F1C F1C-R10", "parameter": KKT_PARAMETER, "bound": 0.0, "h": h,
           "m2lnl": [m0, m1, m2], "D1": d1, "gradient_m2lnl": g, "second_derivative_m2lnl": curvature,
           "passed": bool(d1 >= 0.0 and g >= 0.0)}
    if g < 0.0 and curvature > 0.0:   # where a quadratic through the three values has its minimum
        out["quadratic_minimum"] = -g / curvature
    if sigma_m2lnl:
        se_d1, se_g = sigma_m2lnl * math.sqrt(2.0), sigma_m2lnl * math.sqrt(26.0) / (2.0 * h)
        out.update(sigma_m2lnl=sigma_m2lnl, se_D1=se_d1, se_gradient=se_g, z_D1=d1 / se_d1, z_gradient=g / se_g)
    out["meaning"] = ("V_c = 0 accepted: -2 ln L does not fall into the allowed region V_c > 0" if out["passed"] else
                      "V_c = 0 rejected: -2 ln L falls when V_c moves from its bound 0 into V_c > 0 (a free fit "
                      "would move V_c up)")
    return out


def probe_value(sub: Path, rc: int) -> float:
    """-2 ln L of one probe (a fit with no free parameter) from its result.json. propagation_fit.py writes result.json
    first and then refuses the statistical-result artifact, which needs a parameter of interest: that refusal (exit 1,
    reason artifact-invalid at $.extension.parameters_of_interest) is the expected end of a probe; any other is not."""
    out = json.loads((sub / "stdout.json").read_text(encoding="utf-8") or "{}")
    expected = (out.get("reason") == "artifact-invalid" and "parameters_of_interest" in str(out.get("detail")))
    if rc != 0 and not (rc == 1 and expected):
        raise SystemExit(f"kkt: probe {sub.name} failed (exit {rc}, {out.get('reason')}); see {sub}")
    fit = json.loads((sub / "result.json").read_text(encoding="utf-8"))["fits"][0]
    if fit.get("free") or fit.get("chi2") is None:
        raise SystemExit(f"kkt: probe {sub.name} is not a single evaluation (free {fit.get('free')})")
    return float(fit["chi2"])


def cmd_kkt(a) -> int:
    import run
    if a.point:
        point = json.loads(Path(a.point).read_text(encoding="utf-8"))
        point = point.get("point", point)
    else:
        point = json.loads(Path(a.requests).read_text(encoding="utf-8"))["requests"][a.index]["points"][0]
    base = json.loads(Path(a.config).read_text(encoding="utf-8"))
    if base["fixed"].get(KKT_PARAMETER) != 0.0 or point.get(KKT_PARAMETER) != 0.0:
        raise SystemExit(f"kkt: {KKT_PARAMETER} must be fixed at its bound 0 in the configuration and the point")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    values, missing = [], []
    for k in range(3):
        cfg = json.loads(json.dumps(base))
        fixed = dict(point)
        fixed[KKT_PARAMETER] = k * KKT_STEP
        # every parameter fixed at the point by the family, none free (one provider request per probe; the priors
        # of the free fit drop out, a constant for the differences below)
        held = {n: fixed.pop(n) for n in list(cfg["parameters"])}
        for n, v in held.items():
            cfg["parameters"][n]["start"] = v
        cfg["fixed"] = fixed
        cfg["families"] = [{"name": f"{base['families'][0]['name']}-kkt{k}", "free": [], "fixed": held}]
        # the measurement conditions of the probe's own point, as configs states them for the start (at V_c = 0 the
        # translation adds a note that USINE's adiabatic term vanishes, so they differ between the probes)
        cfg["gate_plan"]["measurement_conditions"] = provider_conditions(run, base["families"][0]["name"], cfg)
        cfg["optimizer"] = {"max_iterations": 1, "max_restarts": 0, "seed": 0, "polish_steps": 0}
        path = out / f"probe-{k}.json"
        path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
        sub = out / f"probe-{k}"
        rc = cmd_invoke(argparse.Namespace(config=path, cache=a.cache, registry=a.registry, out=sub))
        if rc == 3:
            missing.append(str(sub / "missing.json"))
            continue
        values.append(probe_value(sub, rc))
    if missing:
        print(json.dumps({"status": "incomplete-cache", "missing": missing}, indent=1))
        return 3
    res = kkt_judge(values, KKT_STEP, a.noise_sigma)
    res["point"] = point
    (out / "kkt.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0 if res["passed"] else 1


def outcome(ledger: dict) -> dict:
    """The F1C state (plan r15 card F1C; VALIDATION.md CRFLUX-F1C rule F1C-R8) of a ledger
    {"runs": {"diagnosis": n, "step2": n, "families": {family: n}}, "families": {family: {"status":
    "converged" | "failed" | "running", "verdict_iterations": k, "response_surface_rounds": r, "cause": "A" | "B" |
    "C" | "neither", "step2": "done" | "impossible", "in_windows": bool | None}}}: BLOCKED as soon as a cap is passed
    or a family ends unconverged after every treatment that applies to it; DONE when every family converged with
    delta and K10 in the D9 windows; CONTINUE otherwise, with the next treatment per family.
    Dispatch 2 (F1C-R10): a declared variant (BIG-Vc0) shares its paper family's per-family cap (runs of BIG and
    BIG-Vc0 together <= 753); a family with "superseded_by" (BIG, by the maintainer's decision of 2026-11-26) stays in
    the ledger as evidence and is judged through its variant; a variant on a bound needs "kkt": "passed" as well
    ("failed" is BLOCKED, missing is CONTINUE with the next treatment "kkt")."""
    runs = ledger.get("runs") or {}
    fam_runs = runs.get("families") or {}
    total = int(runs.get("diagnosis", 0)) + int(runs.get("step2", 0)) + sum(int(v) for v in fam_runs.values())
    reasons, nxt = [], {}
    if total > CAPS["total"]:
        reasons.append(f"total USINE runs {total} > {CAPS['total']} (D7)")
    if int(runs.get("diagnosis", 0)) > CAPS["diagnosis"]:
        reasons.append(f"diagnosis runs {runs.get('diagnosis')} > {CAPS['diagnosis']} (step 1)")
    pooled: dict = {}
    for fam, n in fam_runs.items():
        base = BOUND_VARIANTS[fam][0] if fam in BOUND_VARIANTS else fam
        pooled[base] = pooled.get(base, 0) + int(n)
    for fam, n in pooled.items():
        if int(n) > CAPS["per_family"]:
            reasons.append(f"{fam}: {n} runs > {CAPS['per_family']} (per-family cap, declared variants included)")
    for fam, st in (ledger.get("families") or {}).items():
        if st.get("superseded_by"):   # evidence only; judged through the variant, which must be in the ledger
            if st["superseded_by"] not in (ledger.get("families") or {}):
                reasons.append(f"{fam}: superseded by {st['superseded_by']}, which is not in the ledger")
            if int(st.get("verdict_iterations", 0)) > CAPS["verdict_iterations"]:
                reasons.append(f"{fam}: {st['verdict_iterations']} verdict iterations > {CAPS['verdict_iterations']}")
            continue
        if int(st.get("verdict_iterations", 0)) > CAPS["verdict_iterations"]:
            reasons.append(f"{fam}: {st['verdict_iterations']} verdict iterations > {CAPS['verdict_iterations']}")
        if int(st.get("response_surface_rounds", 0)) > CAPS["response_surface_rounds"]:
            reasons.append(f"{fam}: {st['response_surface_rounds']} response-surface rounds > "
                           f"{CAPS['response_surface_rounds']}")
        status = st.get("status")
        if status == "converged":
            if st.get("in_windows") is False:
                reasons.append(f"{fam}: converged, but delta or K10 outside the D9 windows")
            if fam in BOUND_VARIANTS and st.get("kkt") == "failed":
                reasons.append(f"{fam}: boundary_kkt failed at the bound (F1C-R10)")
            elif fam in BOUND_VARIANTS and st.get("kkt") != "passed":
                nxt[fam] = "kkt"
            continue
        if fam in BOUND_VARIANTS and st.get("kkt") == "failed":
            reasons.append(f"{fam}: boundary_kkt failed at the bound (F1C-R10)")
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


# F1C-R12 (VALIDATION.md CRFLUX-F1C, dispatch 3): BIG's surface model from the existing runs
R12_QUANTILE = 0.99
R12_HELD_OUT_PREFIXES = ("0", "1", "2")   # held out by input hash, not by value
R12_MIN_EXTRA, R12_MIN_HELD_OUT = 20, 20
R12_LADDER = (("M1", "cubic", "union", 1.0), ("M2", "quadratic", "box", 0.25), ("M3", "quadratic", "box", 0.1))
R12_TOL = 1e-9


def cmd_pool(a) -> int:
    """Replay BIG to step 4 in-process with the step-4 method replaced by a probe that evaluates BIG's objective at
    every cached point (record mode: a point the cache cannot serve is NaN, never run) and stops."""
    import importlib.util
    import numpy as np
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    fam = cfg["families"][0]
    names = list(fam["free"])
    scales = [cfg["parameters"][n]["scale"] for n in names]
    spec = importlib.util.spec_from_file_location("propagation_fit", FIT)
    pf = importlib.util.module_from_spec(spec)
    sys.modules["propagation_fit"] = pf
    spec.loader.exec_module(pf)

    class _Stop(Exception):
        pass

    def probe(nll, x0, B, judged, lo, hi, sigma, thr, rcfg, barrier):
        x0, Binv = np.asarray(x0, dtype=float), np.linalg.inv(np.asarray(B, dtype=float))
        rows, skipped = [], {"outside-domain": 0, "not-served": 0, "held-off-value": 0}
        held = [i for i in range(len(x0)) if i not in judged]
        for f in sorted(Path(a.cache).glob("*/*.json")):
            pt = json.loads(f.read_text(encoding="utf-8"))["result"]["point"]
            t = np.array([math.log(pt[n]) if s == "log" else float(pt[n]) for n, s in zip(names, scales)])
            if not (np.all(t >= lo) and np.all(t <= hi)):
                skipped["outside-domain"] += 1
                continue
            if any(abs(t[i] - x0[i]) > 1e-12 for i in held):
                skipped["held-off-value"] += 1
                continue
            y = 2.0 * nll(t)
            if not math.isfinite(y):
                skipped["not-served"] += 1
                continue
            rows.append({"hash": f.parent.name, "t": t.tolist(), "u": (Binv @ (t[judged] - x0[judged])).tolist(),
                         "m2lnl": y})
        raise _Stop({"format": "f1c-r12-pool/1", "config": str(a.config), "cache": str(a.cache), "names": names,
                     "judged": list(judged), "x0": x0.tolist(), "B": np.asarray(B).tolist(),
                     "lo": [float(v) for v in lo], "hi": [float(v) for v in hi], "sigma_noise_16": float(sigma),
                     "edm_threshold": float(thr), "skipped": skipped, "points": rows})

    pf._response_surface_truncated = probe
    env_bin = os.environ.pop("HEP_USINE_BIN", None)   # no USINE run is possible
    try:
        pf.run(cfg, Path(a.config).resolve().parent, a.registry, cache_dir=a.cache, max_evaluations=100000,
               out_dir=None, cfg_ref=Path(a.config).name, record_missing=True)
    except _Stop as stop:
        doc = stop.args[0]
        Path(a.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"status": "ok", "points": len(doc["points"]), "skipped": doc["skipped"]}))
        return 0
    finally:
        if env_bin is not None:
            os.environ["HEP_USINE_BIN"] = env_bin
    print(json.dumps({"status": "failed", "reason": "the replay did not reach step 4"}))
    return 1


def r12_features(U, order: str):
    """Rows of the full quadratic (1, u_i, u_i u_j, i <= j) or cubic (adds u_i u_j u_k, i <= j <= k) in u."""
    import numpy as np
    U = np.atleast_2d(np.asarray(U, dtype=float))
    n = U.shape[1]
    cols = [np.ones(len(U))] + [U[:, i] for i in range(n)]
    cols += [U[:, i] * U[:, j] for i in range(n) for j in range(i, n)]
    if order == "cubic":
        cols += [U[:, i] * U[:, j] * U[:, k] for i in range(n) for j in range(i, n) for k in range(j, n)]
    return np.column_stack(cols)


def r12_model_minimum(beta, order: str, n: int, half: float, vc_row, vc_offset: float):
    """F1C-R12 (d): the model's minimum over the box ||u||_inf <= half with V_c >= 0 (vc_row . u + vc_offset >= 0),
    SLSQP from u = 0, and the model's Hessian there (central differences of the analytic gradient)."""
    import numpy as np
    from scipy import optimize

    def f(u):
        return float(r12_features(u, order)[0] @ beta)

    def grad(u, h=1e-6):
        e = np.eye(n)
        return np.array([(f(u + h * e[i]) - f(u - h * e[i])) / (2 * h) for i in range(n)])
    cons = [{"type": "ineq", "fun": lambda u: float(np.asarray(vc_row) @ u + vc_offset)}]
    res = optimize.minimize(f, np.zeros(n), jac=grad, method="SLSQP", bounds=[(-half, half)] * n, constraints=cons,
                            options={"maxiter": 500, "ftol": 1e-14})
    u = np.asarray(res.x, dtype=float)
    h = 1e-4
    H = np.array([(grad(u + h * np.eye(n)[i]) - grad(u - h * np.eye(n)[i])) / (2 * h) for i in range(n)])
    H = 0.5 * (H + H.T)
    eig = np.linalg.eigvalsh(H)
    on_edge = [i for i in range(n) if abs(abs(u[i]) - half) < 1e-6]
    return {"u": u.tolist(), "m2lnl": f(u), "hessian_eigenvalues": eig.tolist(), "positive_definite":
            bool(eig.min() > 0), "on_box_edge": on_edge, "on_vc_bound": bool(abs(np.asarray(vc_row) @ u + vc_offset)
                                                                               < 1e-8), "optimizer": str(res.message)}


def surface_rule(pool: dict, u_r1) -> dict:
    """F1C-R12's ladder on a pool document (cmd_pool's format)."""
    import numpy as np
    from scipy.stats import chi2 as chi2d
    pts = pool["points"]
    U = np.array([p["u"] for p in pts], dtype=float)
    y = np.array([p["m2lnl"] for p in pts], dtype=float)
    held = np.array([p["hash"].startswith(R12_HELD_OUT_PREFIXES) for p in pts])
    sigma = float(pool["sigma_noise_16"])
    n = U.shape[1]
    judged = pool["judged"]
    vc = pool["names"].index("V_c_kms")
    B = np.asarray(pool["B"], dtype=float)
    vc_row, vc_offset = B[judged.index(vc), :], float(pool["x0"][vc] - pool["lo"][vc])
    u_r1 = np.asarray(u_r1, dtype=float)
    out = {"rule": "VALIDATION.md CRFLUX-F1C F1C-R12", "points": len(pts), "held_out": int(held.sum()),
           "sigma_noise_16": sigma, "rungs": []}
    for name, order, kind, half in R12_LADDER:
        if kind == "union":
            inside = (np.max(np.abs(U), axis=1) <= half + R12_TOL) | (np.max(np.abs(U - u_r1), axis=1) <= half + R12_TOL)
        else:
            inside = np.max(np.abs(U), axis=1) <= half + R12_TOL
        tr, ho = inside & ~held, inside & held
        Xt, Xh = r12_features(U[tr], order), r12_features(U[ho], order)
        p = Xt.shape[1]
        rank = int(np.linalg.matrix_rank(Xt)) if len(Xt) else 0
        rec = {"model": name, "order": order, "support": kind, "half_width": half, "coefficients": p,
               "n_train": int(tr.sum()), "n_held_out": int(ho.sum()), "rank": rank}
        c_ok = rec["n_train"] >= p + R12_MIN_EXTRA and rec["n_held_out"] >= R12_MIN_HELD_OUT and rank == p
        rec["c_counts_and_rank"] = bool(c_ok)
        if rank == 0 or rec["n_train"] <= p:
            rec.update(passed=False, reason="too few training points or rank deficient")
            out["rungs"].append(rec)
            continue
        beta, *_ = np.linalg.lstsq(Xt, y[tr], rcond=None)
        cov = sigma ** 2 * np.linalg.pinv(Xt.T @ Xt)
        rt = y[tr] - Xt @ beta
        rh = y[ho] - Xh @ beta
        var_h = np.einsum("ij,jk,ik->i", Xh, cov, Xh)
        chi_t = float(np.sum(rt ** 2) / sigma ** 2)
        chi_h = float(np.sum(rh ** 2 / (sigma ** 2 + var_h)))
        dof_t = rec["n_train"] - p
        q_t = float(chi2d.ppf(R12_QUANTILE, dof_t)) if dof_t > 0 else float("nan")
        q_h = float(chi2d.ppf(R12_QUANTILE, max(rec["n_held_out"], 1)))
        rec.update(chi2_train=chi_t, dof_train=dof_t, q99_train=q_t, a_train=bool(dof_t > 0 and chi_t < q_t),
                   chi2_held_out=chi_h, q99_held_out=q_h, b_held_out=bool(rec["n_held_out"] > 0 and chi_h < q_h),
                   rms_train_m2lnl=float(np.sqrt(np.mean(rt ** 2))),
                   rms_held_out_m2lnl=float(np.sqrt(np.mean(rh ** 2))) if len(rh) else None,
                   max_abs_held_out_m2lnl=float(np.max(np.abs(rh))) if len(rh) else None)
        mn = r12_model_minimum(beta, order, n, half, vc_row, vc_offset)
        rec["minimum"] = mn
        rec["d_positive_definite"] = mn["positive_definite"]
        rec["passed"] = bool(rec["a_train"] and rec["b_held_out"] and c_ok and mn["positive_definite"])
        rec["coefficients_values"] = beta.tolist()
        out["rungs"].append(rec)
    first = next((r for r in out["rungs"] if r["passed"]), None)
    out["status"] = "passed" if first else "failed"
    out["model"] = first["model"] if first else None
    return out


def cmd_surface(a) -> int:
    pool = json.loads(Path(a.pool).read_text(encoding="utf-8"))
    r1 = json.loads(Path(a.round_minimum).read_text(encoding="utf-8"))
    import numpy as np
    t_r1 = np.asarray(r1["rounds"][0]["minimum"], dtype=float)
    J = pool["judged"]
    u_r1 = np.linalg.solve(np.asarray(pool["B"], dtype=float), t_r1[J] - np.asarray(pool["x0"], dtype=float)[J])
    res = surface_rule(pool, u_r1)
    res["u_round1_minimum"] = u_r1.tolist()
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"status": res["status"], "model": res["model"],
                      "rungs": [{k: r.get(k) for k in ("model", "n_train", "n_held_out", "rank", "chi2_train",
                                                       "q99_train", "chi2_held_out", "q99_held_out",
                                                       "rms_train_m2lnl", "rms_held_out_m2lnl", "passed")}
                                for r in res["rungs"]]}, indent=1))
    return 0 if res["status"] == "passed" else 1


# F1C-R13 (VALIDATION.md CRFLUX-F1C, dispatch 4): the diagnosis of BIG's roughness
R13_K = tuple(range(-10, 11))
R13_STEP_U, R13_STEP_ALFVEN_SPEED = 0.01, 0.1   # whitened sigma per k; km/s per k on the V_A line
R13_LINES = ("L_D0", "L_delta", "L_Vc", "L_Rbreak", "L_deltabelow", "L_phi", "L_xsnorm", "L_xsslope")
R13_AB = ("L_Vc", "L_VA")
R13_NUMERICS = {"points_per_decade": 80, "usine_tolerances": {"EPS_ITERCONV": 1e-9, "EPS_INTEGR": 1e-7,
                                                              "EPS_NORMDATA": 1e-12}, "write_digits": 17}
R13_MC, R13_SEED, R13_P = 20000, 41313, 0.01


def _model_of(nll):
    """The propagation_fit Model behind fit_family's nll closure (resid -> model)."""
    stack, seen = [nll], set()
    while stack:
        f = stack.pop()
        for cell in (getattr(f, "__closure__", None) or ()):
            v = cell.cell_contents
            if hasattr(v, "ev") and hasattr(v, "profiled"):
                return v
            if callable(v) and id(v) not in seen:
                seen.add(id(v))
                stack.append(v)
    raise RuntimeError("the model behind the objective was not found")


def r13_points(x0, B, judged, names):
    """{line: [t_k for k in R13_K]} of F1C-R13 (natural fit coordinates)."""
    import numpy as np
    x0, B = np.asarray(x0, dtype=float), np.asarray(B, dtype=float)
    out = {}
    for j, line in enumerate(R13_LINES):
        pts = []
        for k in R13_K:
            t = x0.copy()
            t[judged] = x0[judged] + B[:, j] * (R13_STEP_U * k)
            pts.append(t)
        out[line] = pts
    iva = names.index("V_A_kms")
    pts = []
    for k in R13_K:
        t = x0.copy()
        t[iva] = x0[iva] + R13_STEP_ALFVEN_SPEED * k
        pts.append(t)
    out["L_VA"] = pts
    return out


def cmd_scan(a) -> int:
    import importlib.util
    import numpy as np
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    names = list(cfg["families"][0]["free"])
    spec = importlib.util.spec_from_file_location("propagation_fit", FIT)
    pf = importlib.util.module_from_spec(spec)
    sys.modules["propagation_fit"] = pf
    spec.loader.exec_module(pf)
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    class _Stop(Exception):
        pass

    def probe(nll, x0, B, judged, lo, hi, sigma, thr, rcfg, barrier):
        model = _model_of(nll)
        ev = model.ev
        lines = r13_points(x0, B, list(judged), names)
        res = {"format": "f1c-r13-scan/1", "names": names, "judged": list(judged), "x0": list(map(float, x0)),
               "B": np.asarray(B).tolist(), "sigma_noise_16": float(sigma), "k": list(R13_K),
               "step_u": R13_STEP_U, "step_va": R13_STEP_ALFVEN_SPEED, "numerics_B": R13_NUMERICS, "A": {}, "B_side": {}}
        ev.missing.clear()
        for line, pts in lines.items():
            res["A"][line] = {"t": [p.tolist() for p in pts],
                              "m2lnl": [(lambda y: y if math.isfinite(y) else None)(2.0 * nll(p)) for p in pts]}
        miss_a = list(ev.missing.values())
        ev.missing.clear()
        ev.memo.clear()
        ev.runner.cache_dir = Path(a.precise_cache)
        Path(a.precise_cache).mkdir(parents=True, exist_ok=True)
        for line in (a.b_lines.split(",") if a.b_lines else R13_AB):   # F1C-R14: --b-lines L_phi
            pts = lines[line]
            res["B_side"][line] = {"t": [p.tolist() for p in pts],
                                   "m2lnl": [(lambda y: y if math.isfinite(y) else None)(2.0 * nll(p)) for p in pts]}
        miss_b = list(ev.missing.values())
        raise _Stop((res, miss_a, miss_b))

    pf._response_surface_truncated = probe
    env_bin = os.environ.pop("HEP_USINE_BIN", None)
    os.environ.pop("HEP_USINE_NUMERICS", None)
    try:
        pf.run(cfg, Path(a.config).resolve().parent, a.registry, cache_dir=a.cache, max_evaluations=100000,
               out_dir=None, cfg_ref=Path(a.config).name, record_missing=True)
    except _Stop as stop:
        res, miss_a, miss_b = stop.args[0]
        (out_dir / "scan-values.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        for tag, miss in (("A", miss_a), ("B", miss_b)):
            (out_dir / f"missing-{tag}.json").write_text(json.dumps({"stage": f"f1c-r13-{tag}", "requests": miss},
                                                                    indent=1) + "\n", encoding="utf-8")
        cached = {line: sum(v is not None for v in d["m2lnl"]) for line, d in res["A"].items()}
        cached_b = {line: sum(v is not None for v in d["m2lnl"]) for line, d in res["B_side"].items()}
        print(json.dumps({"status": "ok", "missing_A": len(miss_a), "missing_B": len(miss_b),
                          "cached_A_per_line": cached, "cached_B_per_line": cached_b}))
        return 0
    finally:
        if env_bin is not None:
            os.environ["HEP_USINE_BIN"] = env_bin
    print(json.dumps({"status": "failed", "reason": "the replay did not reach step 4"}))
    return 1


def _poly_rss(k, y, degree):
    import numpy as np
    X = np.vander(np.asarray(k, dtype=float), degree + 1, increasing=True)
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    r = y - X @ beta
    return float(r @ r), r


def _r13_stats(r):
    import numpy as np
    d = np.diff(r)
    med = float(np.median(np.abs(d)))
    jump = float(np.max(np.abs(d)) / (1.4826 * med)) if med > 0 else float("inf")
    rc = r - r.mean()
    rho = float((rc[:-1] @ rc[1:]) / (rc @ rc)) if rc @ rc > 0 else 0.0
    return jump, rho


def r13_line(y, sigma: float, mc: int = R13_MC, seed: int = R13_SEED) -> dict:
    """F1C-R13's analysis of one line of 21 values at k = -10..10."""
    import numpy as np
    from scipy.stats import chi2 as chi2d
    k = np.array(R13_K, dtype=float)
    y = np.asarray(y, dtype=float)
    out = {"scales": {}}
    for name, half, deg in (("k<=3", 3, 2), ("k<=5", 5, 2), ("k<=10", 10, 4)):
        m = np.abs(k) <= half
        rss, r = _poly_rss(k[m], y[m], deg)
        dof = int(m.sum()) - (deg + 1)
        out["scales"][name] = {"degree": deg, "points": int(m.sum()), "dof": dof, "R": math.sqrt(rss / dof) / sigma,
                               "chi2": rss / sigma ** 2, "q99": float(chi2d.ppf(0.99, dof))}
    rss, r = _poly_rss(k, y, 4)
    top = out["scales"]["k<=10"]
    out["rough"] = bool(top["chi2"] > top["q99"])
    out["sigma_line"] = math.sqrt(rss / 16.0)
    jump, rho = _r13_stats(r)
    rng = np.random.default_rng(seed)
    nj = nr = 0
    for _ in range(mc):
        _, rr = _poly_rss(k, rng.normal(size=len(k)), 4)
        j0, r0 = _r13_stats(rr)
        nj += j0 >= jump
        nr += r0 >= rho
    out.update(jump=jump, rho1=rho, p_jump=(nj + 1) / (mc + 1), p_rho=(nr + 1) / (mc + 1),
               residuals=r.tolist())
    if not out["rough"]:
        out["class"] = "at-noise"
    elif out["p_jump"] < R13_P:
        out["class"] = "steps"
    elif out["p_rho"] < R13_P:
        out["class"] = "correlated"
    else:
        out["class"] = "white-scatter"
    return out


def cmd_lines(a) -> int:
    doc = json.loads(Path(a.values).read_text(encoding="utf-8"))
    side = doc["A"] if a.side == "A" else doc["B_side"]
    vals = side[a.line]["m2lnl"]
    if any(v is None for v in vals):
        print(json.dumps({"status": "incomplete", "line": a.line, "side": a.side,
                          "missing": sum(v is None for v in vals)}))
        return 3
    res = dict(r13_line(vals, float(doc["sigma_noise_16"])), line=a.line, side=a.side, m2lnl=vals)
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("line", "side", "rough", "class", "sigma_line", "p_jump", "p_rho")}))
    return 0


def r13_summary(results: dict, sigma: float) -> dict:
    """results: {(line, side): r13_line output}. The A/B verdict of F1C-R13 and the recommendation it maps to."""
    scan = {line: results[(line, "A")] for line in R13_LINES + ("L_VA",) if (line, "A") in results}
    any_rough = any(r["rough"] for r in scan.values())
    ab = {}
    for line in R13_AB:
        a_, b_ = results.get((line, "A")), results.get((line, "B"))
        if a_ is None or b_ is None:
            continue
        mean_diff = sum(x - y for x, y in zip(a_["m2lnl"], b_["m2lnl"])) / len(a_["m2lnl"])
        ab[line] = {"A_rough": a_["rough"], "A_sigma_line": a_["sigma_line"], "B_sigma_line": b_["sigma_line"],
                    "B_within_2_sigma": bool(b_["sigma_line"] <= 2.0 * sigma), "mean_A_minus_B": mean_diff,
                    "B_class": b_["class"]}
    judged = [v for v in ab.values() if v["A_rough"]]
    if not any_rough:
        verdict = "not-judged (no line is rough)"
    elif not judged:
        verdict = "not-informative (neither A/B line is rough on its A side)"
    else:
        verdict = "removed" if all(v["B_within_2_sigma"] for v in judged) else "not-removed"
    classes = {line: r["class"] for line, r in scan.items()}
    if verdict == "removed":
        rec = "(i) rerun F1C-R11 at the raised precision"
    elif any(c == "steps" for c in classes.values()):
        rec = "(iii) Gate F on SLIM and QUAINT-Vc0 only, or Gate F closed"
    elif any_rough:
        rec = "(ii) a noise-at-scale criterion for CP1"
    else:
        rec = "no roughness found on the lines: no rule for a recommendation (report to CP1)"
    return {"rule": "VALIDATION.md CRFLUX-F1C F1C-R13", "any_rough": any_rough, "classes": classes,
            "ab": ab, "ab_verdict": verdict, "recommendation": rec}


def r14_verdict(a_res: dict, b_res: dict) -> dict:
    """F1C-R14: raised precision removes the phi roughness when L_phi (B) has R <= 2 at k <= 5 and k <= 10."""
    rb = {s: b_res["scales"][s]["R"] for s in ("k<=3", "k<=5", "k<=10")}
    ra = {s: a_res["scales"][s]["R"] for s in ("k<=3", "k<=5", "k<=10")}
    removed = bool(rb["k<=5"] <= 2.0 and rb["k<=10"] <= 2.0)
    return {"rule": "VALIDATION.md CRFLUX-F1C F1C-R14", "R_A": ra, "R_B": rb, "class_A": a_res["class"],
            "class_B": b_res["class"], "sigma_line_A": a_res["sigma_line"], "sigma_line_B": b_res["sigma_line"],
            "removed": removed, "outcome": ("(i) rerun F1C-R11 at the raised settings" if removed else
                                            "(ii) a noise-at-scale criterion for CP1")}


def cmd_r14(a) -> int:
    d = Path(a.dir)
    res = r14_verdict(json.loads((d / "line-L_phi-A.json").read_text(encoding="utf-8")),
                      json.loads((d / "line-L_phi-B.json").read_text(encoding="utf-8")))
    (d / "r14-result.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


def cmd_r13(a) -> int:
    d = Path(a.dir)
    results = {}
    for f in sorted(d.glob("line-*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        results[(r["line"], r["side"])] = r
    sigma = json.loads((d / "scan-values.json").read_text(encoding="utf-8"))["sigma_noise_16"]
    res = r13_summary(results, sigma)
    res["lines"] = {f"{line}/{side}": {"rough": r["rough"], "class": r["class"], "sigma_line": r["sigma_line"],
                                       "R": {s: v["R"] for s, v in r["scales"].items()}, "p_jump": r["p_jump"],
                                       "p_rho": r["p_rho"]} for (line, side), r in sorted(results.items())}
    (d / "r13-result.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


# F1C-R15 (VALIDATION.md CRFLUX-F1C, dispatch 5): raised numerics as declared point parameters of usine 0.6.0
RAISED_NUMERICS = {"numerics_points_per_decade": 80, "numerics_eps_iterconv": 1e-9, "numerics_eps_integr": 1e-7,
                   "numerics_eps_normdata": 1e-12, "numerics_write_digits": 17}
CHECK_STEP = 0.1   # whitened step of the SLIM / QUAINT-Vc0 gradient (the dispatch-1 verdicts' a = 0.1)


def cmd_configs_raised(a) -> int:
    import math as _m
    work = Path(a.work)
    src, dst = work / "configs" / "usine-0.5.0", work / "configs" / "usine-0.6.0-raised"
    dst.mkdir(parents=True, exist_ok=True)
    import usine_provider
    version = usine_provider.declaration()["version"]
    pool = json.loads((work / "r12" / "pool.json").read_text(encoding="utf-8"))
    written = []
    for fam, kind in (("BIG", "whitened"), ("SLIM", "check"), ("QUAINT-Vc0", "check"), ("SLIM", "whitened"),
                      ("QUAINT-Vc0", "whitened")):
        cfg = json.loads((src / f"{fam}-whitened.json").read_text(encoding="utf-8"))
        cfg["provider"]["version"] = version
        cfg["fixed"].update(RAISED_NUMERICS)
        if fam == "BIG":
            start = {n: (_m.exp(v) if cfg["parameters"][n]["scale"] == "log" else v)
                     for n, v in zip(pool["names"], pool["x0"])}
            cfg["optimizer"].update(axis_check=False, hold=["V_A_kms"])
        else:
            fit = json.loads((work / "results" / f"{fam}-whitened" / "result.json").read_text(encoding="utf-8"))
            start = {p["name"]: p["best_fit"] for p in fit["fits"][0]["parameters"]}
        if fam != "BIG" and kind == "whitened":   # F1C-R16: the refit from the accepted point, no axis check
            cfg["optimizer"].update(axis_check=False)
            if fam == "QUAINT-Vc0":   # F1C-R17 (escalation 50): one step-4 round, truncated to the domain (F1C-R11)
                cfg["optimizer"]["response_surface"] = {"rounds": 1, "seed": 41070, "truncate": True,
                                                        "boundary_step": KKT_STEP}
        elif fam != "BIG":
            cfg["optimizer"] = {"max_iterations": 60, "max_restarts": 0, "seed": 0, "polish_steps": 0,
                                "search": "none", "noise": {"mode": "measure",
                                                            "max_evaluations": NOISE_BUDGET[fam]}}
        for n, v in start.items():
            cfg["parameters"][n]["start"] = float(v)
        cfg["gate_plan"]["measurement_conditions"] = provider_conditions(None, fam, cfg)
        path = dst / f"{fam}-{kind}.json"
        path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
        written.append(str(path))
    print(json.dumps({"status": "ok", "provider_version": version, "configs": written}, indent=1))
    return 0


def check_rule(sigma_new: float, g, lam_min: float, hdiag, n: int) -> dict:
    """F1C-R15 (b): EDM bound g^T g / (2 lambda_min) on -ln L (lambda_min the dispatch-1 stencil Hessian's smallest
    eigenvalue in whitened coordinates), threshold max(1e-5, sigma_new / 2); valid when the verdict step rule gives
    a = 0.1 at sigma_new (2 sqrt(sigma_new / 2 * n) <= 0.1) and every raised Hessian diagonal is positive."""
    import numpy as np
    g = np.asarray(g, dtype=float)
    thr = max(1e-5, 0.5 * sigma_new)
    edm_bound = float(g @ g / (2.0 * lam_min))
    edm_diag = float(np.sum(g ** 2 / (2.0 * np.asarray(hdiag, dtype=float)))) if all(h > 0 for h in hdiag) else None
    step_ok = 2.0 * math.sqrt(0.5 * sigma_new * n) <= CHECK_STEP
    passed = bool(step_ok and all(h > 0 for h in hdiag) and edm_bound <= thr)
    return {"sigma_m2lnl": sigma_new, "edm_threshold": thr, "edm_bound": edm_bound, "edm_diagonal": edm_diag,
            "lambda_min_dispatch1": lam_min, "hessian_diagonal": list(map(float, hdiag)), "step_rule_ok": step_ok,
            "passed": passed}


def cmd_check(a) -> int:
    import importlib.util
    import numpy as np
    spec = importlib.util.spec_from_file_location("propagation_fit", FIT)
    pf = importlib.util.module_from_spec(spec)
    sys.modules["propagation_fit"] = pf
    spec.loader.exec_module(pf)
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    fit = json.loads(Path(a.result).read_text(encoding="utf-8"))["fits"][0]
    verdict = json.loads(Path(a.verdict).read_text(encoding="utf-8"))
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    class _Stop(Exception):
        pass

    def jac_probe(fun, steps, lo, hi):
        def jac(t):
            raise _Stop((fun, np.asarray(t, dtype=float), np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)))
        return jac

    pf._difference_jacobian = jac_probe
    env_bin = os.environ.pop("HEP_USINE_BIN", None)
    try:
        pf.run(cfg, Path(a.config).resolve().parent, a.registry, cache_dir=a.cache, max_evaluations=100000,
               out_dir=None, cfg_ref=Path(a.config).name, record_missing=True)
        print(json.dumps({"status": "failed", "reason": "the fit did not reach its Jacobian"}))
        return 1
    except _Stop as stop:
        resid, t0, lo, hi = stop.args[0]
    finally:
        if env_bin is not None:
            os.environ["HEP_USINE_BIN"] = env_bin
    model = _model_of(resid)

    def nll(t):
        r = resid(np.clip(np.asarray(t, dtype=float), lo, hi))
        return 0.5 * float(r @ r)
    F = np.asarray(fit["fisher"]["matrix"], dtype=float)
    held = set(fit["convergence"].get("held") or [])
    judged = [i for i in range(len(t0)) if i not in held]
    bounds = list(zip(lo, hi))
    noise = pf._noise_floor(nll, t0, F, held, bounds, {"mode": "measure", "max_evaluations": a.noise_budget})
    L = np.linalg.cholesky(F[np.ix_(judged, judged)])
    B = np.linalg.inv(L.T)
    f0 = nll(t0)
    fp, fm = [], []
    for j in range(len(judged)):
        for sgn, store in ((1.0, fp), (-1.0, fm)):
            t = t0.copy()
            t[judged] = t0[judged] + B[:, j] * (sgn * CHECK_STEP)
            store.append(nll(t))
    missing = list(model.ev.missing.values())
    (out_dir / "missing.json").write_text(json.dumps({"stage": "f1c-r15-check", "requests": missing}, indent=1) + "\n",
                                          encoding="utf-8")
    if missing:
        print(json.dumps({"status": "incomplete-cache", "missing_points": len(missing)}))
        return 3
    g = (np.array(fp) - np.array(fm)) / (2 * CHECK_STEP)            # on -ln L, per whitened unit
    hdiag = (np.array(fp) + np.array(fm) - 2 * f0) / CHECK_STEP ** 2
    lam = min(verdict["iterations"][-1]["hessian_eigenvalues"])
    res = dict(check_rule(float(noise["sigma_m2lnl"]), g, lam, hdiag, len(judged)), family=fit["family"],
               point=t0.tolist(), m2lnl=2 * f0, gradient=g.tolist(), noise=noise,
               rule="VALIDATION.md CRFLUX-F1C F1C-R15 (b)")
    (out_dir / "check.json").write_text(json.dumps(res, indent=1, default=float) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("family", "m2lnl", "sigma_m2lnl", "edm_threshold", "edm_bound",
                                          "edm_diagonal", "step_rule_ok", "passed")}, indent=1))
    return 0 if res["passed"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("configs")
    p.add_argument("--work", required=True)
    p.add_argument("--variant-start", default=None)
    p = sub.add_parser("variant-start")
    p.add_argument("--from", dest="source", required=True)
    p.add_argument("--iteration", type=int, required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("kkt")
    for k in ("--config", "--cache", "--registry", "--out"):
        p.add_argument(k, required=True)
    p.add_argument("--point", default=None)
    p.add_argument("--requests", default=None)
    p.add_argument("--index", type=int, default=0)
    p.add_argument("--noise-sigma", type=float, default=None)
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
    p = sub.add_parser("pool")
    for k in ("--config", "--cache", "--registry", "--out"):
        p.add_argument(k, required=True)
    p = sub.add_parser("surface")
    for k in ("--pool", "--round-minimum", "--out"):
        p.add_argument(k, required=True)
    p = sub.add_parser("scan")
    for k in ("--config", "--cache", "--precise-cache", "--registry", "--out-dir"):
        p.add_argument(k, required=True)
    p.add_argument("--b-lines", default=None, help="comma list of lines at raised precision (default L_Vc,L_VA)")
    p = sub.add_parser("lines")
    for k in ("--values", "--line", "--out"):
        p.add_argument(k, required=True)
    p.add_argument("--side", choices=("A", "B"), default="A")
    p = sub.add_parser("r13")
    p.add_argument("--dir", required=True)
    p = sub.add_parser("configs-raised")
    p.add_argument("--work", required=True)
    p = sub.add_parser("check")
    for k in ("--config", "--cache", "--registry", "--result", "--verdict", "--out-dir"):
        p.add_argument(k, required=True)
    p.add_argument("--noise-budget", type=int, default=20)
    p = sub.add_parser("r14")
    p.add_argument("--dir", required=True)
    a = ap.parse_args(argv)
    return {"configs": cmd_configs, "invoke": cmd_invoke, "collect": cmd_collect, "merge-cache": cmd_merge_cache,
            "reread": cmd_reread, "outcome": cmd_outcome, "variant-start": cmd_variant_start, "kkt": cmd_kkt,
            "pool": cmd_pool, "surface": cmd_surface,
            "scan": cmd_scan, "lines": cmd_lines, "r13": cmd_r13,
            "r14": cmd_r14, "configs-raised": cmd_configs_raised, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
