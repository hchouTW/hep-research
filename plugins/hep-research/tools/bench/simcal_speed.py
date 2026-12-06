#!/usr/bin/env python3
"""Wall-time benchmark of simcal on the g4sim path and of the toy bootstrap V_data (task g4sim-digi). Synthetic inputs
made here (no Geant4, no test fixture); results go only to the file named by --out (one JSON object), with a summary on
stdout. The figures are measurements, not a gate.

  python3 tools/bench/simcal_speed.py --out RESULT.json [--cases NAME,...] [--reps N] [--quick]

Cases (fixed; a case the code under test cannot run yet is recorded as "not available"):
  eval-g4sim-10k, eval-quantile-10k   one G4simEvaluator.evaluate at 10^4 events, timing off, 12 observables, couplings
                                      g4sim and quantile; the first call (cold table cache) and later calls at moved
                                      theta (warm); digitizer python, and g4sim_digi when HEP_G4SIM_DIGI_BIN names a
                                      binary and the evaluator offers it (labelled "G5 not confirmed" while the G5
                                      constant is empty; the evaluator is constructed directly, as digi-assess does)
  digitize-2k-off, digitize-2k-on     core/simulation/digitize.digitize on 2,000 events, timing off and on, and the
                                      g4sim_digi binary on the same job (binary run only)
  toy-reference-500, -1000, -2000     ToyProblem.reference (the bootstrap V_data, B = 500; 3 theta, 12 observables,
                                      5,000 MC events per run) at that exposure; scipy ppf, and the guarded fast path
                                      with 1 and 4 workers when core/simcal/toy offers it
Each event of the g4sim cases has 4 volumes x 8 bins x 4 channels and 30 dE/dx classes per (event, volume)."""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "adapters" / "geant4" / "assets"
for _folder in (str(ROOT), str(ASSETS)):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

CASES = ("eval-g4sim-10k", "eval-quantile-10k", "digitize-2k-off", "digitize-2k-on", "toy-reference-500",
         "toy-reference-1000", "toy-reference-2000")
VOLUMES, BINS, CHANNELS, CLASSES = 4, 8, 4, 30
EVAL_EVENTS, DIGI_EVENTS = 10_000, 2_000
WARM_THETAS = ({"gain": 1.1}, {"light_yield": 210.0}, {"gain": 0.95, "light_yield": 190.0})
TOY_B, TOY_MC = 500, 5000


def _par(v):
    return {"value": v, "source_of_facts": "synthetic"}


def documents(timing: bool = False) -> dict:
    """The g4sim specifications of a synthetic 4-volume, 4-channel scintillating readout."""
    scint = {"light_yield_per_MeV": _par(200.0), "resolution_scale": _par(0.6)}
    if timing:
        scint.update(decay_ns=_par(20.0), transit_ns=_par(1.5))
    pipeline = {"schema": "response-pipeline/1", "run_seed": 12345, "replica": 0, "stages": [
        {"name": "scintillation", "kind": "scintillation", "parameters": scint},
        {"name": "sensor", "kind": "sensor", "parameters": {"gain": _par(1.0), "excess_noise": _par(0.1),
                                                           "dark_rate_per_ns": _par(1e-4), "gate_ns": _par(50.0)}},
        {"name": "electronics", "kind": "electronics", "parameters": {"noise_sigma": _par(0.5), "threshold": _par(1.0),
                                                                     "lsb": _par(0.5), "bits": _par(12)}}]}
    light = {"schema": "efficiency-map/1", "channels": [f"c{k}" for k in range(CHANNELS)],
             "form": {"kind": "uniform", "value": [0.08, 0.06, 0.05, 0.04]}}
    return {"detector": {"materials": {"scint": {"ionisation": {"birks_mm_per_MeV": "0.1"}}}},
            "request": {"source": {"density": "analytic"}}, "run": {}, "pipeline": pipeline, "maps": {"light": light}}


def batch(seed: int, first: int, n: int, use: str) -> dict:
    """cells.csv and primaries.csv rows (g4sim's bin layout: edep_by_dedx_class classes, and edep_visible_ly_split bin
    2b = E^L_b with n^L_b summands, 2b + 1 = E^S_b) of n synthetic events, drawn by NumPy from the seed."""
    import numpy as np
    import g4sim_simulate as simulate
    r = np.random.default_rng([seed, first, n])
    energy = r.uniform(300.0, 700.0, n)
    dep = energy[:, None, None] * 1e-3 * r.uniform(0.05, 0.4, (n, VOLUMES, 1)) * r.dirichlet(np.ones(CLASSES),
                                                                                             (n, VOLUMES))
    share = r.dirichlet(np.ones(BINS), (n, VOLUMES))
    steps = r.integers(2, 20, (n, VOLUMES, BINS))
    classes = list(range(40, 40 + CLASSES))
    cells, prim = [], []
    for i in range(n):
        e = first + i
        prim.append([e, float(energy[i]), 0, 0, 0, 0, 0, 1])
        for v in range(VOLUMES):
            rows = [(c, float(dep[i, v, k])) for k, c in enumerate(classes)]
            cells.extend([e, "classes", v, c, x, 1, x] for c, x in rows)
            vis = simulate.reweighted(rows, 0.1)
            for b in range(BINS):
                cells.append([e, "split", v, 2 * b, 0.8 * vis * float(share[i, v, b]), int(steps[i, v, b]), 0.0])
                cells.append([e, "split", v, 2 * b + 1, 0.2 * vis * float(share[i, v, b]), 1, 0.0])
    return {"logical_run_seed": seed, "first_event": first, "events": n, "cells": cells, "primaries": prim, "use": use}


OBSERVABLES = [{"name": "pe_mean", "quantity": "photoelectrons", "functional": "mean"},
               {"name": "pe_std", "quantity": "photoelectrons", "functional": "std"},
               {"name": "pe_v0", "quantity": "photoelectrons", "functional": "mean", "volumes": [0]},
               {"name": "pe_v3", "quantity": "photoelectrons", "functional": "mean", "volumes": [3]},
               {"name": "pe_c0", "quantity": "photoelectrons", "functional": "mean", "channels": [0]},
               {"name": "q_mean", "quantity": "charge", "functional": "mean"},
               {"name": "q_std", "quantity": "charge", "functional": "std"},
               {"name": "code_mean", "quantity": "code", "functional": "mean"},
               {"name": "code_frac", "quantity": "code", "functional": "fraction", "threshold": 20.0},
               {"name": "vis_mean", "quantity": "edep_visible", "functional": "mean"},
               {"name": "vis_std", "quantity": "edep_visible", "functional": "std"},
               {"name": "e_mean", "quantity": "primary_energy", "functional": "mean"}]
BINDINGS = {"light_yield": {"document": "pipeline", "pointer": "/stages/0/parameters/light_yield_per_MeV/value"},
            "gain": {"document": "pipeline", "pointer": "/stages/1/parameters/gain/value"},
            "birks": {"document": "detector", "pointer": "/materials/scint/ionisation/birks_mm_per_MeV"}}


def g4sim_plan(coupling: str, events: int) -> dict:
    spec = {"kind": "g4sim", "documents": documents(), "readout": "bench", "map": "light",
            "scorers": {"split": "split", "dedx": "classes"}, "coupling": coupling,
            "batches": {"nominal": batch(101, 0, events, "fit")}, "nominal": "nominal", "observables": OBSERVABLES}
    return {"schema": "simcal-plan/1", "kernels": {}, "evaluator": spec, "node_binding": {"parameters": BINDINGS}}


def _digitizer_available(module) -> str | None:
    """Why the g4sim_digi path cannot be timed here, or None."""
    if not os.environ.get("HEP_G4SIM_DIGI_BIN"):
        return "HEP_G4SIM_DIGI_BIN is not set"
    if not hasattr(module, "G5_CONFIRMED_SOURCE_SHA256"):
        return "this evaluator has no g4sim_digi path"
    return None


def _timed(fn):
    t = time.perf_counter()
    out = fn()
    return time.perf_counter() - t, out


def case_eval(coupling: str, reps: int, events: int) -> dict:
    import g4sim_simcal_eval as E
    out = {}
    for impl in ("python", "g4sim_digi"):
        why = None if impl == "python" else _digitizer_available(E)
        if why:
            out[impl] = {"status": "not available", "reason": why}
            continue
        plan = g4sim_plan(coupling, events)
        if impl != "python":
            plan["evaluator"]["digitizer"] = "g4sim_digi"
        e = E.G4simEvaluator(plan["evaluator"], plan)
        first, _ = _timed(lambda: e.evaluate({"gain": 1.05}))
        warm = [_timed(lambda th=th: e.evaluate(th))[0] for th in (WARM_THETAS * reps)[:reps]]
        out[impl] = {"status": "ok", "first_s": first, "warm_s": warm, "warm_median_s": statistics.median(warm)}
        if impl != "python" and not getattr(E, "G5_CONFIRMED_SOURCE_SHA256", ""):
            out[impl]["label"] = "G5 not confirmed"
    return out


def digi_job(timing: bool, events: int):
    from core.simcal import design_g4sim as DG
    docs = documents(timing)
    b = batch(301, 0, events, "fit")
    import g4sim_simcal_eval as E
    tab = E.batch_tables(b, {"split": "split", "dedx": "classes"})
    tab_rows = tab["split"]
    job = DG.job_from_documents(docs["pipeline"], docs["maps"]["light"], "bench", sorted({r[2] for r in tab_rows}),
                                301)
    return job, tab_rows


def case_digitize(timing: bool, reps: int, events: int) -> dict:
    from core.simulation import digitize
    job, rows = digi_job(timing, events)
    out = {}
    py = [_timed(lambda: digitize.digitize(job, rows))[0] for _ in range(reps)]
    out["python"] = {"status": "ok", "seconds": py, "median_ms_per_event": 1e3 * statistics.median(py) / events}
    binary = os.environ.get("HEP_G4SIM_DIGI_BIN")
    if not binary:
        out["g4sim_digi"] = {"status": "not available", "reason": "HEP_G4SIM_DIGI_BIN is not set"}
        return out
    with tempfile.TemporaryDirectory() as folder:
        jp, bp, cp, tp = (Path(folder) / n for n in ("job.json", "bins.csv", "channels.csv", "times.csv"))
        jp.write_text(json.dumps(digitize.job_with_keys(job)), encoding="utf-8")
        with bp.open("w", encoding="utf-8") as fh:
            for e, v, b, L, S, k in rows:
                fh.write(f"{e},{v},{b},{float(L).hex()},{float(S).hex()},{k}\n")
        cmd = [binary, str(jp), str(bp), str(cp)] + ([str(tp)] if timing else [])
        cc = [_timed(lambda: subprocess.run(cmd, check=True, capture_output=True))[0] for _ in range(reps)]
    out["g4sim_digi"] = {"status": "ok", "seconds": cc, "median_ms_per_event": 1e3 * statistics.median(cc) / events,
                         "note": "binary run only (job and bin files written outside the timing)"}
    return out


def toy_problem(exposure: int):
    from core.simcal import toy
    from core.simcal.toy_problem import ToyProblem
    fx = json.loads((ROOT / "core" / "simcal" / "data" / "toy_detector_design.json").read_text(encoding="utf-8"))
    bounds = {p["name"]: {"bounds": tuple(p["physical_bounds"]), "prior": tuple(p["sampling_bounds"])}
              for p in fx["contract"]["parameters"] if p["role"] == "theta"}
    theta = {k: bounds[k] for k in ("light_yield", "gain", "enf")}
    names = [f"beam{e}_e_{m}" for e in (1, 2, 3, 4) for m in ("mean", "width")] + \
        ["spe_e_mean", "spe_e_width", "light_e_mean", "light_e_width"]
    return ToyProblem(lambda n: toy.build_toy(n, "full"), names, theta, exposure, TOY_MC, 20261201, None, None, None,
                      TOY_B, 20261202)


def _toy_fast_path():
    """The toy module when it has the guarded fast path (its PpfTestHook switch), else None (the benchmark commit)."""
    from core.simcal import toy
    return toy if hasattr(toy, "PpfTestHook") else None


def case_toy(exposure: int, reps: int) -> dict:
    import numpy as np
    out = {}
    p = toy_problem(exposure)
    beta = p.initial_beta()
    tp = beta
    toy = _toy_fast_path()
    saved = (toy.PPF_TEST_HOOK, toy.PPF_FAST_PAIRS) if toy is not None else None
    for label in ("scipy", "fast-1", "fast-4"):
        if label != "scipy" and toy is None:
            out[label] = {"status": "not available", "reason": "core/simcal/toy has no guarded fast path"}
            continue
        env = dict(os.environ)
        try:
            os.environ["HEP_SIMCAL_PPF_WORKERS"] = "1" if label == "scipy" else label.split("-")[1]
            if toy is not None:
                # scipy: the plain call whatever the version list says; fast-N: the guarded path forced, N workers
                toy.PPF_FAST_PAIRS = frozenset() if label == "scipy" else saved[1]
                toy.PPF_TEST_HOOK = None if label == "scipy" else toy.PpfTestHook(force=True)
            secs, refs = [], []
            for _ in range(reps):
                s, ref = _timed(lambda: p.reference(tp, beta))
                secs.append(s)
                refs.append(np.asarray(ref.V_std))
            out[label] = {"status": "ok", "seconds": secs, "median_s": statistics.median(secs),
                          "V_std_sha_first": __import__("hashlib").sha256(refs[0].tobytes()).hexdigest()}
        finally:
            if toy is not None:
                toy.PPF_TEST_HOOK, toy.PPF_FAST_PAIRS = saved
            os.environ.clear()
            os.environ.update(env)
    return out


def environment() -> dict:
    import numpy as np
    import scipy
    cpu = ""
    try:
        cpu = next((ln.split(":", 1)[1].strip() for ln in Path("/proc/cpuinfo").read_text().splitlines()
                    if ln.startswith("model name")), "")
    except OSError:
        pass
    try:
        commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                                check=False).stdout.strip()
    except OSError:
        commit = ""
    return {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
            "machine": platform.machine(), "cpu": cpu, "host": platform.node(), "commit": commit,
            "affinity": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, help="the result file (JSON)")
    ap.add_argument("--cases", default=",".join(CASES))
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--quick", action="store_true", help="tiny sizes, for a smoke test of the script")
    args = ap.parse_args(argv)
    cases = [c for c in args.cases.split(",") if c]
    unknown = sorted(set(cases) - set(CASES))
    if unknown:
        ap.error(f"unknown cases {unknown}; the cases are {list(CASES)}")
    ev_n, dg_n = (200, 100) if args.quick else (EVAL_EVENTS, DIGI_EVENTS)
    result = {"schema": "simcal-speed/1", "environment": environment(), "reps": args.reps, "quick": args.quick,
              "sizes": {"eval_events": ev_n, "digitize_events": dg_n, "toy_B": TOY_B, "toy_mc_events": TOY_MC},
              "cases": {}}
    for c in cases:
        t0 = time.perf_counter()
        if c.startswith("eval-"):
            r = case_eval(c.split("-")[1], args.reps, ev_n)
        elif c.startswith("digitize-"):
            r = case_digitize(c.endswith("-on"), args.reps, dg_n)
        else:
            r = case_toy(int(c.rsplit("-", 1)[1]) // (10 if args.quick else 1), args.reps)
        result["cases"][c] = r
        print(f"{c}: {json.dumps(r)[:400]} ({time.perf_counter() - t0:.1f} s)", flush=True)
    Path(args.out).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
