#!/usr/bin/env python3
"""Attribution of R2's absolute-chi2 differences (cr-flux-fits R2, VALIDATION.md CRFLUX-R2 "Comparison and
attribution", escalations 113 and 115). Every number is a sensitivity at a converged fit, computed without new runs:

  - production covariance: chi2 with the W17 production covariance C_xs removed from the p-bar block (its sign is the
    direction a source covariance moves chi2 at a fixed point; Reinert and Winkler's B/C analogue does not exist);
  - primaries (escalation 115): the p-bar LIS rescaled by f(T) = q_RW(T) / q_USINE(T), the ratio of the secondary
    p-bar source terms computed with Reinert and Winkler's input fluxes (eq:primariesFit, tab:primariesFit) and with
    the run's own p and He LIS, both folded with the same production table (Setup 1's Winkler 2017 table, USINE
    format) on H and He targets (n_He / n_H = 1/9);
  - geometry: predictions multiplied bin by bin by the 2D / 1D ratio of the r2-bench runs (c0002 / c0000);
  - B/C bin selection: chi2_B/C without the four lowest bins (1.92-2.97 GV), the paper's 63-bin count;
  - AMS/PAMELA: the paper's own chi2_AMS/PAM, not evaluable here (escalation 113).
Each changed chi2 is profiled again over phi0 and phi1 (and s for a DM fit) at the fit's transport.
"""
from __future__ import annotations

import copy
import json
import os
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# R2: numerical libraries use at most 2 threads unless the caller sets more (login-node rule, R2-r14 approver)
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")
import numpy as np  # noqa: E402
import r2_model as m  # noqa: E402

HELIUM_TO_HYDROGEN = 1.0 / 9.0
LOW_BORON_CARBON_BINS = 4
PAPER_CHI2 = {"with": {"B/C": 67.3, "pbar": 58.9, "AMS/PAM": 11.3, "total": 137.6},
              "without": {"B/C": 41.4, "pbar": 28.8, "AMS/PAM": 11.4, "total": 81.7}}   # Table II, no dark matter


def flux_per_ekn(ekn_nodes, flux_nodes, t):
    """Log-log interpolation of a LIS table in E_k/n, continued as a power law beyond its last two nodes."""
    le, lf = np.log(np.asarray(ekn_nodes, dtype=float)), np.log(np.asarray(flux_nodes, dtype=float))
    lt = np.log(np.asarray(t, dtype=float))
    out = np.interp(lt, le, lf)
    hi, lo = lt > le[-1], lt < le[0]
    out[hi] = lf[-1] + (lt[hi] - le[-1]) * (lf[-1] - lf[-2]) / (le[-1] - le[-2])
    out[lo] = lf[0] + (lt[lo] - le[0]) * (lf[1] - lf[0]) / (le[1] - le[0])
    return np.exp(out)


def reinert_winkler_flux_per_ekn(species: str, t, z: int, a: int):
    """Reinert and Winkler's input flux of a species (eq:primariesFit, per GV) as a flux per GeV/n of one isotope
    (Z, A): Phi(T) = Phi(R) dR/dT."""
    import r2_driver as drv
    aa, rl, g, _ = drv.REINERT_WINKLER_PRIMARIES[species]
    mn = m.nucleon_mass(z, a)
    t = np.asarray(t, dtype=float)
    r = m.rigidity_of_ekn(t, z, a, mn)
    dr_dt = (a / z) * (t + mn) / np.sqrt(t * (t + 2 * mn))
    return np.array([drv.reinert_winkler_lis(x, aa, rl, g) for x in r]) * dr_dt


def source_term(table: dict, flux_h, flux_he) -> np.ndarray:
    """q(T_frag) = sum over projectiles and targets n_t int dT' dsigma/dT(T' -> T) Phi(T') (relative units: n_H = 1),
    trapezoid in ln T' on the table's projectile grid."""
    tp = np.asarray(table["proj"], dtype=float)
    w = np.array([1.0, HELIUM_TO_HYDROGEN])
    q = np.zeros(len(table["frag"]))
    for name, phi in (("1H -> 1H-bar", flux_h), ("4He -> 1H-bar", flux_he)):
        if name not in table["blocks"]:
            continue
        ds = np.asarray(table["blocks"][name], dtype=float) @ w[:len(table["targets"])]     # (proj, frag)
        integrand = ds * (phi * tp)[:, None]
        q += np.trapezoid(integrand, np.log(tp), axis=0)
    return q


def source_ratio(table: dict, iso: dict) -> tuple[np.ndarray, np.ndarray]:
    """(fragment E_k/n, q_RW / q_USINE): the run's 1H and 3He + 4He LIS against Reinert and Winkler's p and He."""
    tp = np.asarray(table["proj"], dtype=float)
    h = flux_per_ekn(np.exp(iso["1H"].le), np.exp(iso["1H"].lf), tp)
    he = sum(flux_per_ekn(np.exp(iso[k].le), np.exp(iso[k].lf), tp) for k in ("3He", "4He") if k in iso)
    rw_h = reinert_winkler_flux_per_ekn("p", tp, 1, 1)
    # He as 4He (Reinert and Winkler's 3He share changes A/Z little)
    rw_he = reinert_winkler_flux_per_ekn("He", tp, 2, 4)
    qu, qr = source_term(table, h, he), source_term(table, rw_h, rw_he)
    good = qu > 0
    frag = np.asarray(table["frag"], dtype=float)
    return frag[good], qr[good] / qu[good]


def rescaled_pbar(iso: dict, frag, ratio) -> dict:
    """The isotopic LIS with the antiproton scaled by the source ratio (log-interpolated; 1 outside its range)."""
    out = dict(iso)
    pb = iso[m.PBAR]
    f = np.exp(np.interp(pb.le, np.log(frag), np.log(ratio), left=math.log(ratio[0]), right=math.log(ratio[-1])))
    out[m.PBAR] = m.IsotopeLIS(np.exp(pb.le), np.exp(pb.lf) * f, pb.z, pb.a)
    return out


def without_production(setup1):
    """A copy of the data model whose p-bar block has no C_xs."""
    s2 = copy.copy(setup1)
    s2.production_covariance = dict(setup1.production_covariance, s=np.zeros_like(setup1.production_covariance["s"]))
    return s2


def chi2_boron_carbon_above_low_bins(setup1, mu, case: str, bg, n_low: int = LOW_BORON_CARBON_BINS) -> float:
    """chi2_B/C over the B/C bins above the n_low lowest (its own block of the covariance)."""
    c = setup1.covariance(case, bg)[:setup1.nb, :setup1.nb][n_low:, n_low:]
    r = (setup1.y - np.asarray(mu))[:setup1.nb][n_low:]
    return float(r @ np.linalg.solve(c, r))


def attribute(iso: dict, setup1, case: str, table: dict, geometry_ratio=None, dm=None) -> dict:
    """The attribution rows at one converged fit (iso: its run's isotopic LIS; dm: the template table pair)."""
    import r2_driver as drv
    rows = {}
    c0, x0 = drv.profiled_chi2(iso, setup1, case, None, dm)
    s0 = x0[2] if dm is not None else 0.0
    mu0, bg0 = m.predict(iso, setup1, x0[0], x0[1], dm, s0)
    split0 = setup1.chi2(mu0, case, bg0, split=True)
    rows["fit"] = {"chi2": c0, "split": split0, "phi0": x0[0], "phi1": x0[1], "s": s0}
    cx, _ = drv.profiled_chi2(iso, without_production(setup1), case, None, dm)
    rows["production_covariance_removed"] = {"chi2": cx, "delta": cx - c0}
    frag, ratio = source_ratio(table, iso)
    iso_rw = rescaled_pbar(iso, frag, ratio)
    cp, xp = drv.profiled_chi2(iso_rw, setup1, case, None, dm)
    mup, bgp = m.predict(iso_rw, setup1, xp[0], xp[1], dm, xp[2] if dm is not None else 0.0)
    rows["primaries_rescaled"] = {"chi2": cp, "delta": cp - c0, "split": setup1.chi2(mup, case, bgp, split=True),
                                  "source_ratio_range": [float(ratio.min()), float(ratio.max())]}
    if geometry_ratio is not None:
        mug = mu0 * np.asarray(geometry_ratio, dtype=float)
        cg = setup1.chi2(mug, case, bg0 * np.asarray(geometry_ratio)[setup1.nb:], split=True)
        rows["geometry_2d"] = {"chi2_fixed_phi": cg["total"], "delta": cg["total"] - split0["total"], "split": cg}
    rows["bc_63_bins"] = {"chi2_bc": chi2_boron_carbon_above_low_bins(setup1, mu0, case, bg0),
                          "chi2_bc_67": split0["B/C"]}
    paper = PAPER_CHI2[case]
    rows["paper"] = paper
    rows["ams_pam_not_evaluable"] = paper["AMS/PAM"]
    rows["difference_bc_pbar_part"] = split0["total"] - (paper["B/C"] + paper["pbar"])
    return rows


def geometry_ratio_from_bench(bench_campaign: str, setup1) -> np.ndarray:
    """2D / 1D (r2-bench c0002 / c0000) of the B/C and p-bar bins (LIS level) on the fit's bins."""
    import r2_driver as drv
    res = drv.responses(bench_campaign)
    one, two = res["r2-bench-1d"], res["r2-bench-2d-dmoff"]

    def vals(r, names):
        for p in r["predictions"]:
            if tuple(s["name"] for s in p["observable"]["species"]) == names:
                return np.asarray(p["values"]["values"], dtype=float)
        raise KeyError(names)
    bc = vals(two, ("boron", "carbon")) / vals(one, ("boron", "carbon"))
    pb = vals(two, ("antiproton",)) / vals(one, ("antiproton",))
    if bc.size != setup1.nb or pb.size != setup1.npb:
        raise ValueError("bench bins differ from the fit's bins")
    return np.concatenate([bc, pb])
