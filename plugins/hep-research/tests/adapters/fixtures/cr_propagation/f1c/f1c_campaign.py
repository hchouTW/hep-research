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
    a = ap.parse_args(argv)
    return {"configs": cmd_configs, "invoke": cmd_invoke, "collect": cmd_collect, "merge-cache": cmd_merge_cache,
            "reread": cmd_reread, "outcome": cmd_outcome, "variant-start": cmd_variant_start, "kkt": cmd_kkt}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
