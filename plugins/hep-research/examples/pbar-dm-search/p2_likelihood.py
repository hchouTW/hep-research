#!/usr/bin/env python3
"""The physics pieces of rule P2-R9, the one likelihood of P2-2 and P2-3 (cr-flux-fits P2; VALIDATION.md CRFLUX-P2
"Lane dm: rule P2-R9"). Family-agnostic: SLIM (emulator LIS bins) and BIG (direct-run LIS bins, lane bigdm) use the
same functions. The statistics and bindings stay in p2_fit_driver.py.

  1. Fit-side force-field modulation of LIS bins (P2-R9 "Forward model and modulation", as amended by escalation 93):
       - the LIS of one species is a natural cubic spline in (ln R, ln J) with knots at the geometric bin centres,
         whose knot values are solved so that its 16-point Gauss-Legendre bin average equals each LIS bin value
         (bin-average preserving; SplineLIS); outside the end knots the natural (linear) continuation;
       - force field with one phi and |Z| (Gleeson and Axford 1968): E' = E + |Z| phi on the nucleus' total energy;
         per unit rigidity J_TOA(R) = J_LIS(R') (p/p')^2 (beta/beta'), the phase-space factor of
         skills/hep-measurement/scripts/solar_modulation_force_field.py times dE/dR = |Z| beta;
       - p and pbar with A = 1; He = 3He + 4He, the parts f3 He and (1 - f3) He each modulated with its own A
         (f3: the 3He fraction of the He LIS bin averages from an isotopic_lis, helium3_fraction; SLIM: fixed from the
         T-centre run, BIG: each direct run's own); masses from core.constants.physical;
       - the modulated bin value is the bin average by 16-point Gauss-Legendre in ln R;
       - pbar/p = M[pbar_bg + pbar_DM] / M[p], M[p] on the pbar/p bins from the p LIS interpolant. A ratio is never
         modulated (P17).
     node_level_reference() is the check of rule P2-R9: propagation_fit's node-level path on a provider's
     isotopic_lis (the force-field tool's force_field() at every LIS node of each isotope, propagation_fit's exact
     log-log bin integral in E_k/n, isotopes summed, divided by the rigidity bin width, ratio of the bin integrals).
  2. The p-bar production cross-section member C_xs (P2-R9, B1): W17's flux-level relative uncertainty s and
     correlation rho (57 bins of AMS-02 PRL 117, 091103) mapped to our bins: s linear in ln R at our geometric
     centres, rho bilinear in (ln R_i, ln R_j), edge values held outside W17's first and last centre; the member is
     C_xs,ij = s_i s_j rho_ij b_i b_j on the pbar/p block only, b the background pbar/p of the null best fit.
  3. The covariance C = C_data + J Sigma_T J^T + C_xs over the whole joint vector (cross-dataset blocks of the transport
     member kept), and the J iteration at the null best point (at most 3 recomputations, 1 % of each column's
     maximum).
  4. The family statistic -2 ln L = chi2 + ln det C (P25 propagation axis, review S2).

CLI (standard library + numpy):
  p2_likelihood.py map-cxs --w17-dir DIR --profile-model xs-winkler2017.json --edges R0,R1,... | --dataset fit.json
                           --out OUT.json
      writes {"format": "p2-cxs-map/1", "edges", "centres", "s", "rho", "w17": {...}, "min_eigenvalue", ...}; the two
      W17 files must have the sha256 the profile records (exit 2 otherwise).
Exit codes: 0 ok, 2 bad input.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1]
for _p in (str(PLUGIN), str(PLUGIN / "skills" / "hep-measurement" / "scripts"),
           str(PLUGIN / "skills" / "hep-statistics" / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

GAUSS_LEGENDRE_POINTS = 16
# (|Z|, A) of the species modulated fit-side (P2-R9, escalation 93: He = 3He + 4He)
SPECIES = {"p": (1, 1), "pbar": (1, 1), "He3": (2, 3), "He4": (2, 4), "He": (2, 4)}
SPLINE_TOL = 1e-12
SPLINE_MAX_STEPS = 200
JACOBIAN_TOL = 0.01
JACOBIAN_MAX_ITER = 3


class LikelihoodInputError(ValueError):
    """Bad input to the P2-R9 pieces (shapes, ranges, files)."""


def _np():
    import numpy as np
    return np


def species_mass(name: str) -> float:
    from core.constants.physical import nuclear_mass_gev
    z, a = SPECIES[name]
    return nuclear_mass_gev(z, a)


# ------------------------------------------------------------------------------------------------ 1. modulation
class LogLogLIS:
    """Log-log interpolant in rigidity of bin values at the geometric bin centres; the edge bins' slope continued."""

    def __init__(self, edges, values):
        np = _np()
        e = np.asarray(edges, dtype=float)
        v = np.asarray(values, dtype=float)
        if e.ndim != 1 or v.shape != (e.size - 1,) or v.size < 2:
            raise LikelihoodInputError(f"LIS: {e.size} edges and {v.size} values")
        if not (np.all(np.diff(e) > 0) and e[0] > 0 and np.all(np.isfinite(v)) and np.all(v > 0)):
            raise LikelihoodInputError("LIS: edges must increase from > 0 and values be finite and > 0")
        self.edges = e
        self.log_rigidity = 0.5 * (np.log(e[:-1]) + np.log(e[1:]))
        self.log_flux = np.log(v)

    def __call__(self, r):
        np = _np()
        lr = np.log(np.asarray(r, dtype=float))
        x, y = self.log_rigidity, self.log_flux
        out = np.interp(lr, x, y)
        lo, hi = lr < x[0], lr > x[-1]
        if np.any(lo):
            out[lo] = y[0] + (lr[lo] - x[0]) * (y[1] - y[0]) / (x[1] - x[0])
        if np.any(hi):
            out[hi] = y[-1] + (lr[hi] - x[-1]) * (y[-1] - y[-2]) / (x[-1] - x[-2])
        return np.exp(out)


class SplineLIS:
    """Bin-average-preserving natural cubic spline in (ln R, ln J) (escalation 93): knots at the geometric bin
    centres, knot values solved by fixed-point iteration so that the n-point Gauss-Legendre bin average (ln R) of the
    spline equals each bin value, to |delta ln| <= SPLINE_TOL within SPLINE_MAX_STEPS steps (refused otherwise)."""

    def __init__(self, edges, values, n: int = GAUSS_LEGENDRE_POINTS):
        np = _np()
        base = LogLogLIS(edges, values)           # the same input checks
        self.edges, self.log_rigidity = base.edges, base.log_rigidity
        target = base.log_flux.copy()
        self.log_flux = target.copy()
        self._make()
        for step in range(1, SPLINE_MAX_STEPS + 1):
            d = target - np.log(bin_average(self, self.edges, n))
            self.log_flux = self.log_flux + d
            self._make()
            if float(np.max(np.abs(d))) <= SPLINE_TOL:
                self.steps = step
                break
        else:
            raise LikelihoodInputError(f"bin-average-preserving spline: no convergence in {SPLINE_MAX_STEPS} steps "
                                       f"(last change {float(np.max(np.abs(d))):.3g})")

    def _make(self):
        from scipy.interpolate import CubicSpline
        self._cs = CubicSpline(self.log_rigidity, self.log_flux, bc_type="natural", extrapolate=True)

    def __call__(self, r):
        np = _np()
        return np.exp(self._cs(np.log(np.asarray(r, dtype=float))))


def force_field_rigidity(lis, r, phi: float, z: int, mass: float):
    """J_TOA per unit rigidity at rigidities r (GV) from J_LIS per unit rigidity (callable), potential phi (GV)."""
    np = _np()
    r = np.asarray(r, dtype=float)
    if phi == 0.0:
        return lis(r)
    if not (phi > 0 and math.isfinite(phi)):
        raise LikelihoodInputError(f"phi = {phi!r} GV")
    p = z * r
    e = np.sqrt(p * p + mass * mass)
    e2 = e + z * phi
    p2 = np.sqrt(e2 * e2 - mass * mass)
    r2 = p2 / z
    return lis(r2) * (p / p2) ** 2 * ((p / e) / (p2 / e2))


def bin_average(func, edges, n: int = GAUSS_LEGENDRE_POINTS):
    """Bin averages of func(R) over each [lo, hi] by n-point Gauss-Legendre in ln R."""
    np = _np()
    x, w = np.polynomial.legendre.leggauss(n)
    e = np.asarray(edges, dtype=float)
    a, b = np.log(e[:-1]), np.log(e[1:])
    half, mid = 0.5 * (b - a), 0.5 * (b + a)
    lr = mid[:, None] + half[:, None] * x[None, :]
    r = np.exp(lr)
    vals = func(r.ravel()).reshape(r.shape)
    integral = half * np.sum(w[None, :] * vals * r, axis=1)
    return integral / (e[1:] - e[:-1])


def modulate_lis(lis, out_edges, phi: float, species: str, n: int = GAUSS_LEGENDRE_POINTS):
    """Modulated bin averages on out_edges of one species from a LIS callable."""
    z, _ = SPECIES[species]
    mass = species_mass(species)
    return bin_average(lambda r: force_field_rigidity(lis, r, phi, z, mass), out_edges, n)


def modulate_bins(lis_edges, lis_values, out_edges, phi: float, species: str, n: int = GAUSS_LEGENDRE_POINTS):
    """Modulated bin averages on out_edges of one species from its LIS bins (P2-R9, escalation 93 spline)."""
    if species == "He":
        raise LikelihoodInputError("He is modulated as 3He + 4He (modulate_helium)")
    return modulate_lis(SplineLIS(lis_edges, lis_values, n), out_edges, phi, species, n)


def modulate_helium(edges, values, helium3_fraction, phi: float, n: int = GAUSS_LEGENDRE_POINTS):
    """He = 3He + 4He (escalation 93): splines of f3 He and (1 - f3) He, each modulated with its own A, summed."""
    np = _np()
    v = np.asarray(values, dtype=float)
    f3 = np.asarray(helium3_fraction, dtype=float)
    if f3.shape != v.shape or not np.all((f3 >= 0) & (f3 < 1)):
        raise LikelihoodInputError(f"3He fraction: {f3.size} values in [0, 1) needed for {v.size} He bins")
    he4 = modulate_bins(edges, (1.0 - f3) * v, edges, phi, "He4", n)
    if np.all(f3 == 0):
        return he4
    if np.any(f3 == 0):
        raise LikelihoodInputError("3He fraction: zero in some He bins only (a spline in ln J needs f3 > 0 everywhere)")
    return modulate_bins(edges, f3 * v, edges, phi, "He3", n) + he4


def helium3_fraction(isotopic_lis: dict, edges):
    """f3 = 3He / (3He + 4He) of the He LIS bin averages (phi = 0) of a provider's isotopic_lis on rigidity edges."""
    isotopes = isotopic_lis["isotopes"]

    def one(nuc):
        return node_level_reference({"observables": [{"id": nuc, "numerator": [nuc], "denominator": []}],
                                     "isotopes": isotopes}, nuc, edges, 0.0)
    h3, h4 = one("3He"), one("4He")
    return h3 / (h3 + h4)


def modulated_observables(lis: dict, edges: dict, phi: float, he3_frac, dm_pbar=None, s: float = 0.0) -> dict:
    """{"pbar/p", "pbar", "p", "He"} top-of-atmosphere bin values from LIS bins.
    lis: {"pbar": [..] on edges["pbar/p"], "p": [..] on edges["p"], "He": [..] on edges["He"]}; he3_frac: f3 per He
    bin; dm_pbar: the DM excess of the pbar LIS on edges["pbar/p"] at <sigma v>_ref, added as s * dm_pbar before
    modulation (the DM term is never scaled by C_xs and enters on the pbar flux only)."""
    np = _np()
    pb = np.asarray(lis["pbar"], dtype=float)
    if dm_pbar is not None and s != 0.0:
        pb = pb + s * np.asarray(dm_pbar, dtype=float)
    e_r = edges["pbar/p"]
    m_pbar = modulate_bins(e_r, pb, e_r, phi, "pbar")
    p_lis = SplineLIS(edges["p"], lis["p"])
    m_p_on_ratio = modulate_lis(p_lis, e_r, phi, "p")
    return {"pbar/p": m_pbar / m_p_on_ratio, "pbar": m_pbar,
            "p": modulate_lis(p_lis, edges["p"], phi, "p"),
            "He": modulate_helium(edges["He"], lis["He"], he3_frac, phi)}


def node_level_reference(isotopic_lis: dict, observable: str, edges, phi: float, bin_averaged: bool = True):
    """propagation_fit's node-level force field of one observable of a provider's isotopic_lis block: every isotope
    modulated at its own LIS nodes (E_k/n) by the force-field tool's force_field() (the function behind its command
    line), integrated exactly in E_k/n with propagation_fit._loglog_integral over the rigidity edges mapped per
    isotope (propagation_fit.FitSideModulation.ekn_edges), isotopes summed; a ratio is the ratio of the bin
    integrals, a bin-averaged flux the integral over the rigidity bin width (propagation_fit's values())."""
    np = _np()
    import propagation_fit as pf
    import solar_modulation_force_field as ffm
    from core.constants.physical import nuclear_mass_gev
    term = next((t for t in isotopic_lis["observables"] if t["id"] == observable), None)
    if term is None:
        raise LikelihoodInputError(f"isotopic_lis has no observable {observable!r}")
    pairs = list(zip(edges, edges[1:]))
    sums = {}
    for side in ("numerator", "denominator"):
        tot = np.zeros(len(pairs))
        for nuc in term[side]:
            iso = isotopic_lis["isotopes"][nuc]
            z, a = abs(int(iso["charge"])), int(iso["mass_number"])
            mass = nuclear_mass_gev(z, a)
            ekn, flux = [float(x) for x in iso["ekn"]], [float(y) for y in iso["flux"]]
            if phi == 0.0:
                xs, ys = ekn, flux
            else:
                shift = z * phi / a
                lx, ly = np.log(ekn), np.log(flux)

                def lis(x, lx=lx, ly=ly):
                    return float(np.exp(np.interp(math.log(x), lx, ly)))
                xs = [e for e in ekn if e + shift <= ekn[-1] * (1 + 1e-12)]
                ys = [ffm.force_field(e, "Ek_per_nucleon", mass, z, phi, "modulate", lis=lis,
                                      mass_number=a)["flux_toa"] for e in xs]
            e_edges = [(math.sqrt((float(r) * z) ** 2 + mass ** 2) - mass) / a for r in edges]
            tot += np.array([pf._loglog_integral(xs, ys, lo, hi) for lo, hi in zip(e_edges, e_edges[1:])])
        sums[side] = tot
    if term["denominator"]:
        return sums["numerator"] / sums["denominator"]
    if bin_averaged:
        return sums["numerator"] / np.array([hi - lo for lo, hi in pairs])
    return sums["numerator"]


# ------------------------------------------------------------------------------------------------ 2. C_xs (W17)
def read_w17(w17_dir, profile_model: dict | None = None) -> dict:
    """W17's 57 bins: edges, relative uncertainty s and correlation rho; sha256 checked against the profile."""
    np = _np()
    d = Path(w17_dir)
    files = (profile_model or {}).get("flux_cross_section_covariance", {}).get("files", {})
    paths = {k: d / (files.get(k, {}).get("name") or default)
             for k, default in (("relative_uncertainty", "relative_uncertainty_AMS02.dat"),
                                ("correlation", "correlationmatrix_AMS02.dat"))}
    shas = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}
    for k, want in ((k, files.get(k, {}).get("sha256")) for k in paths):
        if profile_model is not None and shas[k] != want:
            raise LikelihoodInputError(f"W17 {k} file {paths[k]}: sha256 {shas[k]} is not the profile's {want}")
    lo, hi, s = [], [], []
    for line in paths["relative_uncertainty"].read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        _i, rng, val = line.split()
        a, b = rng.split("-")
        lo.append(float(a)), hi.append(float(b)), s.append(float(val))
    rho = np.array([[float(x) for x in line.split()] for line in paths["correlation"].read_text().splitlines()
                    if line.strip() and not line.lstrip().startswith("#")])
    n = len(s)
    if rho.shape != (n, n) or n != 57:
        raise LikelihoodInputError(f"W17: {n} uncertainties and a {rho.shape} correlation (57 expected)")
    if any(abs(b - a) > 1e-9 for a, b in zip(hi, lo[1:])):
        raise LikelihoodInputError("W17 bins are not contiguous")
    return {"edges": lo + [hi[-1]], "s": s, "rho": rho.tolist(), "sha256": shas,
            "files": {k: str(p) for k, p in paths.items()}}


def map_cross_section_covariance(w17: dict, edges) -> dict:
    """W17 mapped to our bins (P2-R9): s linear in ln R at our geometric centres, rho bilinear in (ln R_i, ln R_j),
    edge values held outside W17's first and last centre."""
    np = _np()
    we = np.asarray(w17["edges"], dtype=float)
    wc = 0.5 * (np.log(we[:-1]) + np.log(we[1:]))
    e = np.asarray(edges, dtype=float)
    c = 0.5 * (np.log(e[:-1]) + np.log(e[1:]))
    cc = np.clip(c, wc[0], wc[-1])
    s = np.interp(cc, wc, np.asarray(w17["s"], dtype=float))
    rho_w = np.asarray(w17["rho"], dtype=float)
    k = np.clip(np.searchsorted(wc, cc, side="right") - 1, 0, wc.size - 2)
    t = (cc - wc[k]) / (wc[k + 1] - wc[k])
    # bilinear: rho(i, j) = sum over the 4 corners
    r00 = rho_w[np.ix_(k, k)]
    r01 = rho_w[np.ix_(k, k + 1)]
    r10 = rho_w[np.ix_(k + 1, k)]
    r11 = rho_w[np.ix_(k + 1, k + 1)]
    ti, tj = t[:, None], t[None, :]
    rho = (1 - ti) * (1 - tj) * r00 + (1 - ti) * tj * r01 + ti * (1 - tj) * r10 + ti * tj * r11
    rho = 0.5 * (rho + rho.T)
    np.fill_diagonal(rho, 1.0)
    eig = np.linalg.eigvalsh(rho)
    held = [int(i) for i in np.nonzero((c < wc[0]) | (c > wc[-1]))[0]]
    return {"edges": e.tolist(), "centres_gv": np.exp(c).tolist(), "s": s.tolist(), "rho": rho.tolist(),
            "held_edge_bins": held, "min_eigenvalue": float(eig[0]), "max_eigenvalue": float(eig[-1])}


def cross_section_member(mapped: dict, background_ratio):
    """C_xs on the pbar/p block: s_i s_j rho_ij b_i b_j."""
    np = _np()
    s = np.asarray(mapped["s"], dtype=float)
    b = np.asarray(background_ratio, dtype=float)
    if b.shape != s.shape:
        raise LikelihoodInputError(f"background {b.shape} for {s.size} mapped bins")
    sb = s * b
    return np.asarray(mapped["rho"], dtype=float) * np.outer(sb, sb)


# ------------------------------------------------------------------------------------------------ 3. covariance, J
def block_diag(blocks):
    np = _np()
    n = sum(np.asarray(b).shape[0] for b in blocks)
    out = np.zeros((n, n))
    k = 0
    for b in blocks:
        b = np.asarray(b, dtype=float)
        out[k:k + b.shape[0], k:k + b.shape[0]] = b
        k += b.shape[0]
    return out


def embed_block(member, sizes: list, index: int):
    """A dataset's member placed on its diagonal block of the joint vector (zeros elsewhere)."""
    np = _np()
    n = sum(sizes)
    out = np.zeros((n, n))
    k = sum(sizes[:index])
    m = np.asarray(member, dtype=float)
    if m.shape != (sizes[index], sizes[index]):
        raise LikelihoodInputError(f"member {m.shape} for block {index} of size {sizes[index]}")
    out[k:k + m.shape[0], k:k + m.shape[0]] = m
    return out


def jacobian_central(predict, z_dim: int, step: float = 1.0):
    """J (bins x z_dim) by central differences of predict(z) at +/- step in each coordinate (the whitened transport
    directions of a stencil: SLIM's emulator +/- 1, BIG's direct runs at its stage-A point)."""
    np = _np()
    cols = []
    for k in range(z_dim):
        e = np.zeros(z_dim)
        e[k] = step
        cols.append((np.asarray(predict(e), dtype=float) - np.asarray(predict(-e), dtype=float)) / (2 * step))
    return np.column_stack(cols)


def jacobian_change(j_old, j_new) -> float:
    """max over columns of max_i |J_new - J_old| / max_i |J_old| (P2-R9 stop: <= 1 %)."""
    np = _np()
    a, b = np.asarray(j_old, dtype=float), np.asarray(j_new, dtype=float)
    scale = np.max(np.abs(a), axis=0)
    scale[scale == 0] = 1.0
    return float(np.max(np.max(np.abs(b - a), axis=0) / scale))


def iterate_jacobian(jacobian_at, fit_null, theta_start, max_iter: int = JACOBIAN_MAX_ITER,
                     tol: float = JACOBIAN_TOL) -> dict:
    """P2-R9: J at the start point, fit the null, recompute J at the new best point and refit; stop when no element
    of J changes by more than tol of its column's maximum, at most max_iter recomputations, otherwise stop and report.
    jacobian_at(theta) -> J; fit_null(J, theta_start) -> fit dict with 'converged' and 'theta'."""
    j = jacobian_at(theta_start)
    fit = fit_null(j, theta_start)
    history = []
    if not fit.get("converged"):
        return {"status": "fit-failed", "jacobian": j, "fit": fit, "history": history}
    for it in range(1, max_iter + 1):
        j_new = jacobian_at(fit["theta"])
        change = jacobian_change(j, j_new)
        history.append({"iteration": it, "theta": list(fit["theta"]), "change": change})
        j = j_new
        fit = fit_null(j, fit["theta"])
        if not fit.get("converged"):
            return {"status": "fit-failed", "jacobian": j, "fit": fit, "history": history}
        if change <= tol:
            return {"status": "converged", "jacobian": j, "fit": fit, "history": history, "iterations": it}
    return {"status": "not-converged", "jacobian": j, "fit": fit, "history": history, "iterations": max_iter,
            "message": f"J changed by {history[-1]['change']:.4g} of a column maximum after {max_iter} "
                       f"recomputations (> {tol}): stopped and reported (rule P2-R9)"}


# ------------------------------------------------------------------------------------------------ 4. family statistic
def log_det(cov) -> float:
    np = _np()
    return float(2.0 * np.sum(np.log(np.diag(np.linalg.cholesky(np.asarray(cov, dtype=float))))))


def family_minus_two_log_likelihood(chi2: float, cov) -> float:
    """-2 ln L up to a family-independent constant: chi2 + ln det C (P2-R9, review S2)."""
    return float(chi2) + log_det(cov)


def family_comparison(entries: dict) -> dict:
    """{family: {"chi2", "log_det"}} -> each family's -2 ln L and its difference to the best (to be toy-calibrated,
    P25: p > 0.05 survives). chi2 alone is never compared across families."""
    rows = {k: dict(v, minus_two_log_likelihood=float(v["chi2"]) + float(v["log_det"])) for k, v in entries.items()}
    best = min(rows, key=lambda k: rows[k]["minus_two_log_likelihood"])
    for v in rows.values():
        v["delta_minus_two_log_likelihood"] = v["minus_two_log_likelihood"] - rows[best]["minus_two_log_likelihood"]
    return {"best": best, "families": rows,
            "note": "Delta(-2 ln L) is toy-calibrated before any survival statement (P25, rule P2-R9)"}


# ------------------------------------------------------------------------------------------------ CLI
def _edges_of_dataset(path) -> list:
    doc = json.loads(Path(path).read_text())
    return [float(x) for x in doc["extension"]["data"]["edges"]]


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("map-cxs")
    m.add_argument("--w17-dir", required=True)
    m.add_argument("--profile-model", required=True)
    g = m.add_mutually_exclusive_group(required=True)
    g.add_argument("--edges")
    g.add_argument("--dataset")
    m.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        prof = json.loads(Path(a.profile_model).read_text())
        w17 = read_w17(a.w17_dir, prof)
        edges = [float(x) for x in a.edges.split(",")] if a.edges else _edges_of_dataset(a.dataset)
        mapped = map_cross_section_covariance(w17, edges)
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"}))
        return 2
    script_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out = {"format": "p2-cxs-map/1", "rule": "P2-R9 C_xs (W17 flux-level relative covariance mapped to the pbar/p "
           "bins)", "script_sha256": script_sha,
           "w17": {"edges": w17["edges"], "sha256": w17["sha256"], "files": [Path(p).name for p in w17["files"].values()]},
           "profile_model_sha256": hashlib.sha256(Path(a.profile_model).read_bytes()).hexdigest(),
           "dataset": Path(a.dataset).name if a.dataset else None,
           "dataset_sha256": hashlib.sha256(Path(a.dataset).read_bytes()).hexdigest() if a.dataset else None,
           **mapped}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"status": "ok", "out": a.out, "bins": len(edges) - 1, "held_edge_bins": mapped["held_edge_bins"],
                      "min_eigenvalue": mapped["min_eigenvalue"],
                      "sha256": hashlib.sha256(Path(a.out).read_bytes()).hexdigest()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
