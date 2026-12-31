#!/usr/bin/env python3
"""Write the theory-spec (derivations/theory-spec.json) and the start-point prediction
(predictions/start-point.prediction.json) of theory:cr-positron-phenomenology. NumPy (for the bin averages).

The start-point prediction is the parametrization at the published parameter point [eplus:C03, eplus:C05] averaged over the bins
of benchmarks/start-point-bins.json (the 74 energy bins, 0.5-1000 GeV, of the positron flux table the parametrization
was published with [eplus:C04]); it is what the comparison gate (contracts/comparison/gate.py) checks against a
dataset record before a fit (plan step E1 (4)). `start_point_prediction(edges, theta)` builds the same artifact on
other edges.

Usage: python3 make_artifacts.py [--check]
  --check: exit 1 if a stored artifact differs from what would be written (no file written).
Exit 0 ok, 1 stale (--check).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PROFILE = HERE.parent
sys.path.insert(0, str(HERE))
import positron_model as pm  # noqa: E402

PROFILE_ID, PROFILE_VERSION = "theory:cr-positron-phenomenology", "0.1.0"
PLUGIN_VERSION, CONTRACTS = "0.100.0", "3.41.0"
CREATED = "2026-11-23"
SPEC_PATH = PROFILE / "derivations" / "theory-spec.json"
PRED_PATH = PROFILE / "predictions" / "start-point.prediction.json"
BINS_PATH = PROFILE / "benchmarks" / "start-point-bins.json"
CORE_KEYS = ("unit_system", "hbar_c_one", "metric_signature", "coupling_normalization", "renormalization_scheme",
             "scales", "energy_variable", "frame", "angle_definition", "spin_treatment", "mass_approximation")
PUBLISHED = {"C_d": 6.51e-2, "gamma_d": -4.07, "C_s": 6.80e-5, "gamma_s": -2.58, "ehat_shift_gev": 1.10,
             "inv_E_s_per_gev": 1.23e-3}  # [eplus:C03]; 1/E_s = 1.23 TeV^-1 [eplus:C05]


def _header(artifact_id, artifact_type, objective, evidence, inputs=()):
    return {"contract_version": CONTRACTS, "artifact_id": artifact_id, "artifact_type": artifact_type,
            "objective": objective,
            "bindings": {"experiments": [], "theory": [{"profile": PROFILE_ID, "version": PROFILE_VERSION}]},
            "versions": {"plugin": PLUGIN_VERSION, "contracts": CONTRACTS, "profiles": {PROFILE_ID: PROFILE_VERSION}},
            "provenance": {"producer_skill": "hep-theory", "created": CREATED, "evidence_ids": list(evidence)},
            "inputs": list(inputs), "outputs": [], "status": ["unvalidated"], "unresolved_inputs": []}


def conventions() -> dict:
    return json.loads((PROFILE / "conventions.json").read_text(encoding="utf-8"))


def theory_spec() -> dict:
    conv = conventions()
    ext = {
        "model": {"id": "eplus-diffuse-plus-source",
                  "description": "Phi(E) = (E^2 / Ehat^2) [C_d (Ehat / E1)^gamma_d + C_s (Ehat / E2)^gamma_s "
                                 "exp(-Ehat / E_s)], Ehat = E + ehat_shift_gev, E1 = 7.0 GeV, E2 = 60.0 GeV: a "
                                 "phenomenological parametrization of the positron flux at the top of the atmosphere, "
                                 "a power-law diffuse term and a source term with an exponential cutoff, both shifted "
                                 "by a force-field-like energy shift [eplus:C01]",
                  "family": "cr-positron-phenomenology"},
        "domain_profile": PROFILE_ID,
        "assumptions": [
            "the flux is the sum of two terms, each a power law in Ehat; only the source term has a cutoff",
            "one energy shift for both terms (the force-field form with an effective potential, Ehat = E + phi, "
            "e = 1, |Z| = 1) [eplus:C01]; it is part of the parametrization, not a modulation model",
            "E1 = 7.0 GeV and E2 = 60.0 GeV fixed (chosen by the authors to reduce parameter correlations) [eplus:C01]",
            "fit coordinate 1/E_s >= 0, so no cutoff (1/E_s = 0) lies inside the parameter space, on its boundary"],
        "conventions": {k: conv[k] for k in CORE_KEYS} | {k: v for k, v in conv.items() if ":" in k},
        "order": "not-applicable (phenomenological closed form, no perturbative expansion)",
        "parameters": {name: {"unit": unit, "published": PUBLISHED[name]}
                       for name, unit in zip(pm.PARAMETERS, pm.UNITS)},
        "scales": "not-applicable",
        "derivation_status": "empirical-observation",
        "validity_domain": {
            "energy_gev": "0.5-1000, the range the parametrization was fitted over [eplus:C01]; outside it the "
                          "closed form is an extrapolation",
            "physics": "time-integrated flux of one data-taking period at the top of the atmosphere; no charge-sign "
                       "or time dependence, no propagation or energy losses (a description, not a model of origin)"},
        "checks_run": [
            {"name": "bin averages: 16-node Gauss-Legendre in ln E against adaptive quadrature (scipy.integrate.quad) "
                     "on every bin of benchmarks/start-point-bins.json", "result": "pass", "tolerance": "relative 1e-10"},
            {"name": "1/E_s = 0 gives the pure power-law source term; the cutoff factor is exp(-Ehat / E_s)",
             "result": "pass", "tolerance": "exact"},
            {"name": "shift 0 removes the (E / Ehat)^2 factor; units: C_d and C_s carry the flux unit, Ehat / E1 and "
                     "Ehat / E2 dimensionless", "result": "pass", "tolerance": "exact"},
            {"name": "start-point bin averages within 15% of the published table, or two statistical errors where "
                     "larger (the last two bins), in every bin (the published parameters describe the table)",
             "result": "pass", "tolerance": "relative max(0.15, 2 sigma_stat / value)"}],
        "checks_not_run": [
            "a derivation from propagation physics (none exists: the form is phenomenological)",
            "the authors' own fit (their likelihood and its covariance treatment are not reproduced here)"],
        "references_read": [],
        "derivation_record": "derivations/derivation-record.md",
        "inapplicable": ["metric_signature", "coupling_normalization", "renormalization_scheme", "scales",
                         "angle_definition", "spin_treatment", "order"],
        "neglected": ["charge-sign dependent solar modulation (one energy shift only)",
                      "time variation within the period",
                      "energy losses and the spatial distribution of sources (no propagation)",
                      "any structure beyond a single exponential cutoff of the source term"],
        "degenerate_directions": ["E_s and gamma_s are not identifiable when C_s = 0 (Davies)",
                                  "C_d and gamma_d with ehat_shift_gev at low energy"],
    }
    doc = _header("eplus-theory-spec-diffuse-plus-source", "theory-spec",
                  "Theory spec of the diffuse-plus-source parametrization of the positron flux in "
                  "theory:cr-positron-phenomenology", ["eplus:C01", "eplus:C03", "eplus:C05"])
    doc["extension"] = ext
    return doc


def start_point_prediction(edges, theta=None) -> dict:
    theta = list(theta) if theta is not None else [PUBLISHED[p] for p in pm.PARAMETERS]
    pairs = [[float(a), float(b)] for a, b in zip(edges[:-1], edges[1:])]
    values = pm.bin_average(theta, pairs).tolist()
    conv = conventions()
    doc = _header("eplus-prediction-start-point", "prediction",
                  "The diffuse-plus-source parametrization at a parameter point (by default the published one), bin "
                  "averages on the given energy bins: the start point of a fit, checked by the comparison gate first",
                  ["eplus:C01", "eplus:C03", "eplus:C05"],
                  [{"ref": "derivations/theory-spec.json", "artifact_type": "theory-spec",
                    "artifact_id": "eplus-theory-spec-diffuse-plus-source", "status": ["unvalidated"]}])
    doc["extension"] = {
        "observable": {
            "quantity": "differential-flux",
            "process": "cosmic rays at the detector location",
            "species": [{"name": "positron"}],
            "variables": [{"name": "energy", "unit": "GeV", "edges": [float(e) for e in edges]}],
            "phase_space": {"definition": "as defined in the source paper; top of the AMS instrument", "fiducial": True},
            "level": "top-of-atmosphere",
            "frame": "detector location",
            "normalization": {"kind": "exposure", "value": "not-applicable",
                              "convention": "an absolute flux; no exposure enters a parametrization"},
            "bin_semantics": "bin-averaged",
            "unit": "m^-2 sr^-1 s^-1 GeV^-1",
            "conventions": {"energy_variable": "energy"},
            "validity_range": {"variable": "energy", "min": float(edges[0]), "max": float(edges[-1]), "unit": "GeV"}},
        "theory_spec_ref": "derivations/theory-spec.json",
        "derivation_status": "empirical-observation",
        "parameter_point": dict(zip(pm.PARAMETERS, theta)),
        "representation": "numerical",
        "values": {"edges": [float(e) for e in edges], "values": values, "unit": "m^-2 sr^-1 s^-1 GeV^-1"},
        "uncertainties": [],
        "allowed_transformations": ["level-identification", "rebin"],
        "eplus:allowed_transformations_note": ("level-identification: top-of-atmosphere with the top of an instrument "
                                               "in orbit, outside the atmosphere (declared in the gate plan); rebin: "
                                               "recompute the average, never merge averages without widths"),
        "eplus:bin_average": conv["eplus:bin_average"]}
    return doc


def build() -> dict:
    edges = json.loads(BINS_PATH.read_text(encoding="utf-8"))["edges"]
    return {SPEC_PATH: theory_spec(), PRED_PATH: start_point_prediction(edges)}


def same(a, b, rel: float = 1e-9) -> bool:
    """Structural equality with a relative tolerance on floats, as in the other theory profiles: NumPy's exp, log and
    power differ in the last bits between its SIMD paths (AVX-512 or AVX2 hosts: up to 3.4e-16 relative here)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k], rel) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y, rel) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= rel * max(abs(a), abs(b))
    return a == b


def _comparable(doc):
    d = json.loads(json.dumps(doc))
    d["versions"]["plugin"] = PLUGIN_VERSION
    d["versions"]["contracts"] = CONTRACTS
    d["contract_version"] = CONTRACTS
    return d


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    opts = ap.parse_args(argv)
    docs = build()
    if opts.check:
        stale = []
        for path, doc in docs.items():
            stored = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            if stored is None or not same(_comparable(stored), json.loads(json.dumps(doc))):
                stale.append(str(path.relative_to(PROFILE)))
        print(json.dumps({"status": "stale" if stale else "ok", "stale": stale}))
        return 1 if stale else 0
    for path, doc in docs.items():
        path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "written": [str(p.relative_to(PROFILE)) for p in docs]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
