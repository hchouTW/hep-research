#!/usr/bin/env python3
"""cr-provider/1 entrypoint of theory:cr-secondary-ratio: the closed-form B/C of the 1D thin-disc diffusion model.

It wraps the closed form of predict.py (thin_disc_ratio, no second implementation of the physics) behind the provider
protocol of core/provider: a request names parameter points in the canonical names and B/C bins in kinetic energy per
nucleon (axis ekn, GeV/n); each point gets one prediction per observable and, when wanted, its components.

Parameters (the profile.json 'provider' domain; canonical names, mapped to predict.py's keys): D0_cm2_s (D0, cm^2/s),
L_kpc (L, kpc), delta, R0_gv (predict.py R0_GV, GV), disc_halfwidth_pc (predict.py h_kpc = disc_halfwidth_pc / 1000).
A parameter a point omits keeps its value in benchmarks/bc-benchmark.json; the gas density n_H, the parents C and O with
their observed ratios and the nominal cross-section set (models/xs-illustrative-A.json) are fixed by that file. The
declared domain is the range the closed form is offered for, not a validated range of physics.

Values (r3 P2; cr-flux-fits work package G3, Appendix A item 5): the ratio of the bin-integrated fluxes of B and C,
bin_semantics bin-integrated. The fluxes are the model's own at the mid-plane: the reference primary C injected as
dQ/dE_k/n proportional to R^-INJECTION_GAMMA (gamma 2.3, the sources of harmonized-v1, cr-propagation plan r3
5.5) gives, in the thin disc,
N_C = q_C / (n_H v (sigma_C + D/(h n_H v L))), so Phi_C(E/n) is proportional to R_C^-gamma / (sigma_C + D/(h n_H v L))
(reference_flux); the parents keep their observed ratios r_j to C, so Phi_B = (B/C)(E/n) Phi_C at the same E/n. Only
carbon is the model's own primary: C is a pure primary (no O -> C), and O enters at the fixed observed ratio r_O to C,
not propagated with the same source (a self-consistent O/C would move the local B/C by under 1 % over 1-1000 GeV/n at
the benchmark point; review esc17 F2). Each bin's integrals of Phi_B and Phi_C over E/n (Gauss-Legendre in
ln(E/n), 8 nodes, bin_integrated_fluxes; relative normalization, the ratio does not depend on it) give the value
Int Phi_B / Int Phi_C, the C-flux weighted mean of the ratio, not its uniform ln(E/n) average (predict.py
bin_averaged, convention crsr:bin_average, kept for the grid fits and the benchmark prediction of the profile).
Axis: the values are for bins in E_k/n only (axis ekn; a request on another axis is refused by the provider protocol).
A rigidity-binned B/C (as magnetic spectrometers publish it) is a different quantity: at fixed R, B and C sit at
different E/n, so it needs per-isotope fluxes on the rigidity axis (and 10B, 11B separately); at the benchmark
point this provider's value at E/n edges mapped from 3.5-1000 GV with carbon's A/Z is about 15-20 % below it
(review esc17 F4).
Solar modulation acts on the unbinned per-isotope fluxes and cannot be applied to these binned ratios.
Energy-local weight (rule for future closed forms): Phi_C above is exact only because the transport has no
energy-changing term (no reacceleration, energy losses or convection, crsr:transport_model), so a density per unit
E_k/n stays one. A closed-form provider that adds any of them must recompute the weight from the extended transport;
this solution no longer holds (review esc17 R5).
Components (decomposable): B/C is a sum over production channels j -> B, sigma_jB r_j / (sigma_B + D/(h n_H v L)),
so each channel's Int (term_j Phi_C) / Int Phi_C is one component of kind channel in the same bins, and the components
add up to the prediction. A norm-type change of a production cross section multiplies its component; an inelastic
change needs a new evaluation. Labels: synthetic and unvalidated (ILLUSTRATIVE inputs). numerical_tolerance 1e-6: the
8-node quadrature against a 32-node one (profile test), for bins up to about one decade in E/n (every committed
binning agrees to < 1.2e-15; a single bin over the whole range 1-1000 GeV/n differs by 1.2e-6, review esc17 F8).
No external program; computational_run_ref is null. Never modulates.

Usage:
  python3 provider.py --request REQUEST.json --response RESPONSE.json [--allow-outside-validated-range]
  python3 provider.py --serve [--allow-outside-validated-range]
Exit codes: 0 ok, 1 refused or every point failed, 3 some points failed, 2 unreadable request or unwritable response.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROFILE = HERE.parent
PLUGIN_ROOT = PROFILE.parents[2]
sys.dont_write_bytecode = True
for entry in (str(PLUGIN_ROOT), str(HERE)):
    if entry not in sys.path:
        sys.path.insert(0, entry)
from core.provider.entrypoint import provider_main  # noqa: E402

import predict  # noqa: E402

CONFIG = PROFILE / "benchmarks" / "bc-benchmark.json"
NUMERICAL_TOLERANCE = 1e-6
QUADRATURE_NODES = 8
INJECTION_GAMMA = 2.3   # harmonized-v1 sources (r3 5.5): dQ/dE_k/n proportional to R^-2.3 for every primary
# canonical parameter name -> (predict.py key, factor from the canonical unit to predict.py's unit)
PARAMETER_MAP = {"D0_cm2_s": ("D0_cm2_s", 1.0), "L_kpc": ("L_kpc", 1.0), "delta": ("delta", 1.0),
                 "R0_gv": ("R0_GV", 1.0), "disc_halfwidth_pc": ("h_kpc", 1e-3)}


def declaration() -> dict:
    profile = json.loads((PROFILE / "profile.json").read_text(encoding="utf-8"))
    decl = dict(profile["provider"])
    decl.setdefault("version", profile["version"])
    return decl


def model_overrides(point: dict) -> dict:
    return {PARAMETER_MAP[name][0]: float(value) * PARAMETER_MAP[name][1] for name, value in point.items()}


def channel_terms(params: dict, e_n: float, cfg: dict, xs: dict) -> dict:
    """Per production channel 'j->B': sigma_jB r_j / (sigma_B + D/(h n_H v L)) at one E/n; their sum is
    predict.thin_disc_ratio."""
    rig, b = predict.kinematics(e_n, cfg["secondary"])
    sec = cfg["secondary"]["name"]
    sig_s = predict._sigma(xs, "inelastic_mb", sec)
    h = predict._positive(params, "h_kpc") * predict.KPC_CM
    big_l = predict._positive(params, "L_kpc") * predict.KPC_CM
    escape = predict.diffusion_coefficient(params, rig, b) / (
        h * predict._positive(params, "n_H_cm3") * b * predict.C_CM_S * big_l)
    return {f"{p['name']}->{sec}": s_js * r / (sig_s + escape) for p, s_js, r in predict._production(cfg, xs)}


def reference_flux(params: dict, e_n: float, cfg: dict, xs: dict) -> float:
    """The reference primary's (C) interstellar flux at the mid-plane at one E/n, in a relative normalization:
    R_C^-INJECTION_GAMMA / (sigma_C + D(R_C)/(h n_H v L)), the thin-disc solution N_C = q_C / (n_H v (sigma_C + escape))
    times v, with q_C proportional to R_C^-gamma per unit E/n (harmonized-v1)."""
    ref = next(p for p in cfg["parents"] if p["name"] == cfg["reference_primary"])
    rig, b = predict.kinematics(e_n, ref)
    h = predict._positive(params, "h_kpc") * predict.KPC_CM
    big_l = predict._positive(params, "L_kpc") * predict.KPC_CM
    escape = predict.diffusion_coefficient(params, rig, b) / (
        h * predict._positive(params, "n_H_cm3") * b * predict.C_CM_S * big_l)
    return rig ** -INJECTION_GAMMA / (predict._sigma(xs, "inelastic_mb", ref["name"]) + escape)


def bin_integrated_fluxes(params: dict, edges: list[float], cfg: dict, xs: dict,
                          nodes: int = QUADRATURE_NODES) -> dict:
    """Per bin, the integrals over E/n of the reference flux Phi_C and of each channel's B flux term_j Phi_C
    (Gauss-Legendre in ln(E/n), nodes per bin; dE = E d ln E), in the relative normalization of reference_flux:
    {"reference": [...], "channels": {"j->B": [...]}, "secondary": [sum of the channels]}."""
    import numpy as np
    x, w = np.polynomial.legendre.leggauss(nodes)
    ref_int: list[float] = []
    chan_int: dict[str, list[float]] = {}
    for lo, hi in zip(edges, edges[1:]):
        a, b = math.log(lo), math.log(hi)
        ref_sum, sums = 0.0, {}
        for t, wt in zip(x, w):
            e_n = math.exp(0.5 * (b - a) * t + 0.5 * (a + b))
            weight = 0.5 * (b - a) * float(wt) * e_n * reference_flux(params, e_n, cfg, xs)
            ref_sum += weight
            for key, val in channel_terms(params, e_n, cfg, xs).items():
                sums[key] = sums.get(key, 0.0) + weight * val
        ref_int.append(ref_sum)
        for key, val in sums.items():
            chan_int.setdefault(key, []).append(val)
    secondary = [sum(vals[i] for vals in chan_int.values()) for i in range(len(ref_int))]
    return {"reference": ref_int, "channels": chan_int, "secondary": secondary}


def bin_integral_ratios(params: dict, edges: list[float], cfg: dict, xs: dict,
                        nodes: int = QUADRATURE_NODES) -> tuple[list[float], dict]:
    """(B/C per bin as Int Phi_B / Int Phi_C, each channel's Int (term_j Phi_C) / Int Phi_C): r3 P2."""
    fluxes = bin_integrated_fluxes(params, edges, cfg, xs, nodes)
    ref = fluxes["reference"]
    channels = {key: [v / r for v, r in zip(vals, ref)] for key, vals in fluxes["channels"].items()}
    return [v / r for v, r in zip(fluxes["secondary"], ref)], channels


def prediction(obs: dict, edges: list[float], values: list[float], point: dict, params: dict, cfg: dict) -> dict:
    """The prediction extension (contracts ext_prediction.json) of one observable at one point."""
    return {
        "observable": {
            "quantity": "ratio",
            "process": "secondary-to-primary ratio B/C from spallation of C and O on interstellar hydrogen",
            "species": [{"name": "boron"}, {"name": "carbon"}],
            "variables": [{"name": "kinetic_energy_per_nucleon", "unit": "GeV/n", "edges": edges}],
            "phase_space": {"definition": "local interstellar ratio at the Galactic mid-plane (z = 0), before solar "
                                          "modulation", "fiducial": False},
            "level": "crsr:local-interstellar",
            "normalization": {"kind": "exposure", "value": "not-applicable",
                              "convention": "ratio of two bin-integrated fluxes; the normalization cancels"},
            "bin_semantics": "bin-integrated",
            "unit": "1",
            "conventions": {"energy_variable": "kinetic_energy_per_nucleon in GeV/n: the ratio of the bin-integrated "
                                               "fluxes of B and C (r3 P2), integrated over E/n (Gauss-Legendre in "
                                               "ln(E/n), 8 nodes per bin)",
                            "crsr:primary_spectrum": "Phi_C proportional to R_C^-2.3 / (sigma_C + D/(h n_H v L)): the "
                                                     "model's thin-disc carbon flux for a source dQ/dE_k/n "
                                                     "proportional to R^-2.3 (harmonized-v1, r3 5.5), a weight per "
                                                     "unit E_k/n for E_k/n bins only; C is a pure primary, O enters at "
                                                     "the fixed observed ratio r_O to C, not propagated with the same "
                                                     "source; Phi_B = (B/C) Phi_C at the same E/n",
                            "crsr:transport_model": "diffusion-1d thin disc, D(R) = D0 beta (R/R0)^delta, no "
                                                    "convection, reacceleration, losses or decay"},
            "validity_range": {"variable": "kinetic_energy_per_nucleon", "min": 1.0, "max": 1000.0, "unit": "GeV/n"},
        },
        "theory_spec_ref": "derivations/theory-spec.json",
        "derivation_status": "analytic-derivation",
        "parameter_point": {**{k: float(v) for k, v in point.items()},
                            "model_parameters": params, "cross_section_set": cfg["cross_section_set"]},
        "representation": "numerical",
        "values": {"edges": edges, "values": values, "unit": "1"},
        "uncertainties": [],
        "allowed_transformations": ["rebin (recompute the bin integrals; never merge ratios)"],
    }


def evaluate_point(request: dict, point: dict, context: dict) -> dict:
    cfg = dict(predict.load_json(CONFIG), model="diffusion-1d")
    params = predict.model_parameters(cfg, model_overrides(point))
    xs = predict.load_cross_sections(cfg)
    predictions, components = [], []
    for obs in request["observables"]:
        edges = [float(obs["bins"][0][0])] + [float(hi) for _, hi in obs["bins"]]
        totals, channels = bin_integral_ratios(params, edges, cfg, xs)
        predictions.append(prediction(obs, edges, totals, point, params, cfg))
        for key, vals in sorted(channels.items()):
            parent, daughter = key.split("->")
            components.append({"observable": obs["id"], "id": key, "kind": "channel", "parent": parent,
                               "daughter": daughter, "values": vals, "unit": "1"})
    out = {"labels": ["synthetic", "unvalidated"], "numerical_tolerance": NUMERICAL_TOLERANCE,
           "computational_run_ref": None}
    if "lis" in context["want"]:
        out["predictions"] = predictions
    if "components" in context["want"]:
        out["components"] = components
    return out


def main(argv=None) -> int:
    return provider_main(declaration(), evaluate_point, argv, description=__doc__.splitlines()[0])


if __name__ == "__main__":
    sys.exit(main())
