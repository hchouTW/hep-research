#!/usr/bin/env python3
"""Fit-side against provider-side modulation at the same USINE point (cr-flux-fits plan r15 §G1 step 3, G1-1).

One case is one parameter point of the USINE provider and two USINE runs, no minimisation (a provider evaluation, not
a fit: Gate F's approval item 8 does not apply):
  provider-side  the point with phi_2011_2016_gv, want lis: USINE modulates each isotope itself (SolMod0DFF, the
                 declared modulation block of adapters/cr-propagation/adapter.json) and returns top-of-atmosphere ratios;
  fit-side       the point without phi, want lis and isotopic-lis, through propagation_fit.py's own fit-side path
                 (Evaluator with FitSideModulation): the force-field tool contract per isotope, then bin integrals,
                 isotope sums and ratios, exactly as a fit-side fit evaluates it.
Both are compared bin by bin: G1-1 passes when every relative difference is at most 1e-3 (the K2 conformance
tolerance, frozen). The observables are those of the USINE conformance block (B/C on rigidity, 10Be/9Be on ekn) and
Be/B on rigidity, in one request, so one USINE run serves all three on each side.

Cases (USINE canonical names; transport: the provider's built-in harmonized-v1 isotopic default; ILLUSTRATIVE cross
sections, so every value is SYNTHETIC):
  0  the conformance reference point: D0 3e28 cm^2/s, L 4 kpc, delta 0.5, phi 0.7312345 GV
  1  D0 5e28, L 6, delta 0.4, phi 0.35
  2  D0 2e28, L 3, delta 0.6, V_A 20 km/s, phi 1.1
Needs HEP_USINE_BIN and HEP_USINE_DATA (in a campaign: tools/crflux_job.py tool, which gives the chunk its own USINE
home); the run directories and computational-run records go to WORK/runs (HEP_USINE_RUN_DIR).

Usage:
  python3 g1_fit_side_consistency.py --case N --work DIR [--record FILE]
Output: one JSON object on stdout (status passed|failed|error, the case, both value sets, per-bin relative
differences, the largest, the tolerance, the provider evaluation records, the fit-side record); --record also writes it.
Exit codes: 0 passed; 1 a difference above the tolerance; 2 bad input, USINE not configured or a provider failure.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
for entry in (str(PLUGIN), str(PLUGIN / "skills" / "hep-statistics" / "scripts")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

PROVIDER = "usine"
PHI = "phi_2011_2016_gv"
TOLERANCE = 1e-3   # frozen G1-1 (the K2 conformance tolerance, relative, every bin)
CASES = [
    {"D0_cm2_s": 3e28, "L_kpc": 4.0, "delta": 0.5, PHI: 0.7312345},
    {"D0_cm2_s": 5e28, "L_kpc": 6.0, "delta": 0.4, PHI: 0.35},
    {"D0_cm2_s": 2e28, "L_kpc": 3.0, "delta": 0.6, "V_A_kms": 20.0, PHI: 1.1},
]
OBSERVABLES = [
    ("B/C", "rigidity", [2.0, 5.0, 20.0, 100.0, 1000.0]),
    ("10Be/9Be", "ekn", [0.1, 1.0, 10.0]),
    ("Be/B", "rigidity", [2.0, 5.0, 20.0, 100.0]),
]
AXIS = {"rigidity": ("rigidity", "GV"), "ekn": ("kinetic_energy_per_nucleon", "GeV/n")}


def dataset_record(obs_id: str, axis: str, edges: list) -> dict:
    """A SYNTHETIC dataset-record that carries only the binning the evaluator needs (its values are not fitted)."""
    from contracts import CONTRACTS_VERSION
    name, unit = AXIS[axis]
    values = [1.0] * (len(edges) - 1)
    return {"contract_version": CONTRACTS_VERSION, "artifact_id": "g1-consistency-binning",
            "artifact_type": "dataset-record", "objective": "SYNTHETIC binning of the G1-1 consistency check",
            "bindings": {"experiments": [], "theory": []},
            "versions": {"plugin": "", "contracts": CONTRACTS_VERSION, "profiles": {}},
            "provenance": {"producer_skill": "hep-statistics", "created": "2026-11-23", "evidence_ids": []},
            "inputs": [], "outputs": [], "status": ["synthetic"], "unresolved_inputs": [],
            "extension": {"dataset_id": "synthetic:g1-consistency", "source_evidence_ids": [],
                          "observable": {"quantity": "ratio", "process": f"SYNTHETIC {obs_id}",
                                         "variables": [{"name": name, "unit": unit, "edges": edges}],
                                         "bin_semantics": "bin-averaged", "unit": "1"},
                          "data": {"edges": edges, "values": values, "unit": "1",
                                   "uncertainties": [{"name": "statistical", "kind": "statistical",
                                                      "correlation": "uncorrelated", "values": [0.1] * len(values)}]},
                          "covariance": {"status": "present"}, "status": "synthetic"}}


def compare(case: int, work: Path) -> dict:
    import numpy as np
    import propagation_fit as pf
    from core.provider.registry import load_registry
    from core.provider.runner import ProviderRunner
    if not (os.environ.get("HEP_USINE_BIN") and os.environ.get("HEP_USINE_DATA")):
        raise RuntimeError("HEP_USINE_BIN and HEP_USINE_DATA are not set (USINE not configured, R4)")
    point = dict(CASES[case])
    runs = work / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    os.environ["HEP_USINE_RUN_DIR"] = str(runs)
    reg = work / "registry.json"
    proc = subprocess.run([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--write", str(reg)],
                          capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"provider_registry.py --write failed: {proc.stdout[-400:]} {proc.stderr[-400:]}")
    entry = load_registry(reg)[PROVIDER]
    datasets = [pf.Dataset(obs_id.replace("/", "_"), dataset_record(obs_id, axis, edges), obs_id, work,
                           "2011_2016") for obs_id, axis, edges in OBSERVABLES]
    with ProviderRunner(json.loads(reg.read_text(encoding="utf-8")), session="serve") as runner:
        request = {"protocol": "cr-provider/1", "provider": PROVIDER, "provider_version": entry.version,
                   "points": [point], "observables": [ds.observable_request() for ds in datasets], "want": ["lis"],
                   "seed": None}
        resp = runner.evaluate(request)
        res = (resp.get("results") or [{}])[0]
        if resp.get("status") != "ok" or res.get("status") != "ok":
            raise RuntimeError(f"provider-side evaluation failed: {res.get('reason') or resp.get('reason')} "
                               f"{res.get('detail') or resp.get('detail') or ''}")
        provider_side = {ds.name: p["values"]["values"] for ds, p in zip(datasets, res["predictions"])}
        levels = {ds.name: p["observable"].get("level") for ds, p in zip(datasets, res["predictions"])}
        provider_record = {"point": point, "input_hash": res["evaluation"]["input_hash"],
                           "computational_run_ref": res["evaluation"]["computational_run_ref"],
                           "labels": res.get("labels")}
        fit_side_mod = pf.FitSideModulation({ds.name: PHI for ds in datasets})
        try:
            ev = pf.Evaluator(runner, PROVIDER, entry.version, datasets, {}, 10, decomposable=False, per_point=True,
                              fit_side=fit_side_mod)
            comps = ev.components(point)
            fit_side = {k: [float(x) for x in v[0]] for k, v in comps.items()}
            fit_record = fit_side_mod.record()
        finally:
            fit_side_mod.close()
    rows, worst = [], 0.0
    for ds in datasets:
        for k, (lo, hi) in enumerate(zip(ds.edges, ds.edges[1:])):
            dev = abs(fit_side[ds.name][k] / provider_side[ds.name][k] - 1.0)
            worst = max(worst, dev)
            rows.append({"observable": ds.observable, "axis": ds.axis, "bin": [lo, hi],
                         "provider_side": provider_side[ds.name][k], "fit_side": fit_side[ds.name][k],
                         "relative_difference": dev})
    passed = bool(rows) and worst <= TOLERANCE and all(v == "top-of-atmosphere" for v in levels.values()) \
        and all(PHI not in r["point"] for r in ev.records)
    return {"status": "passed" if passed else "failed", "case": case, "point": point, "provider": PROVIDER,
            "provider_version": entry.version, "tolerance": TOLERANCE, "max_relative_difference": worst,
            "bins": rows, "provider_side_levels": levels, "provider_side_evaluation": provider_record,
            "fit_side_evaluations": ev.records, "fit_side": fit_record, "labels": sorted(ev.labels),
            "host": socket.gethostname(), "status_label": "synthetic"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 epilog="Exit 0 passed, 1 a difference above 1e-3, 2 bad input or provider failure.")
    ap.add_argument("--case", type=int, required=True, help=f"0 to {len(CASES) - 1}")
    ap.add_argument("--work", type=Path, required=True, help="work folder (registry, USINE runs)")
    ap.add_argument("--record", type=Path, help="also write the JSON here")
    args = ap.parse_args(argv)
    if not 0 <= args.case < len(CASES):
        print(json.dumps({"status": "error", "error": f"--case must be 0 to {len(CASES) - 1}"}))
        return 2
    try:
        out = compare(args.case, args.work)
    except Exception as exc:   # every failure is reported as JSON (the campaign keeps it as the chunk's result)
        print(json.dumps({"status": "error", "case": args.case, "error": f"{type(exc).__name__}: {exc}"}))
        return 2
    text = json.dumps(out, indent=1)
    if args.record:
        args.record.parent.mkdir(parents=True, exist_ok=True)
        args.record.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if out["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
