#!/usr/bin/env python3
"""The physics of rule R2-R2 (cr-flux-fits R2; VALIDATION.md CRFLUX-R2): the Setup 1 likelihood of Heisig,
Korsmeier and Winkler 2020 (arXiv:2005.04237) as far as the inputs exist (escalation 113, option A).

  1. Data: AMS-02 B/C 2016 (67 bins, record boron-to-carbon-2016-v2) and the AMS-02 p-bar flux 2016 (57 bins, record
     antiproton-flux-2016); covariances: H2's members heisig2020-boron-to-carbon and heisig2020-antiproton-flux
     ("with correlations") or their diagonals ("without"); on the p-bar block the Winkler 2017 flux-level production
     covariance C_xs,ij = s_i s_j rho_ij b_i b_j, b the current background p-bar prediction (Reinert and Winkler 2018
     scale their relative source covariance with the predicted flux), in both cases. No B/C source covariance exists.
  2. Modulation (Reinert and Winkler 2018, "Solar Modulation", eq:forcefield and eq:fiskpotentials), per isotope of
     the provider's unmodulated isotopic LIS (E_k/n tables):
       Phi_TOA(T) = T (T + 2 m) / ((T + d) (T + d + 2 m)) Phi_IS(T + d),  d = |Z|/A phi,  m = M/A,
     phi = phi0 for positive charges; for the antiproton phi = phi0 + phi1 (1 GV / R_IS) with R_IS the interstellar
     rigidity (the exact F = R0/R form, R0 = 1 GV), solved by fixed-point iteration T_IS = T + phi(R(T_IS)).
     A flux on a rigidity bin is the bin average (16-point Gauss-Legendre in ln R) of Phi_TOA(T(R)) dT/dR, isotopes
     summed with their own Z and A; B/C is the ratio of the bin integrals. The LIS is log-log interpolated between
     the provider's nodes.
  3. chi2 = r^T C^-1 r (the paper's statistic; C depends on the point only through C_xs).
  4. Dark matter: the p-bar LIS is background (1D run) + s E_m, E_m the 2D excess (DM on - DM off at the reference
     <sigma v>) of mass m, s = <sigma v> / <sigma v>_ref >= 0; modulated together.
  5. Linear models used by the search, the scan and the toys: ln LIS (background isotopes) and E_m (dark matter)
     linear in the provider coordinates around a centre, from forward differences of direct runs.

Standard library + numpy (scipy only in r2_driver.py).
"""
from __future__ import annotations

import hashlib
import json
import os
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1]
for _p in (str(PLUGIN), str(PLUGIN / "examples" / "pbar-dm-search")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# R2: numerical libraries use at most 2 threads unless the caller sets more (login-node rule, R2-r14 approver)
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")
import numpy as np  # noqa: E402

GAUSS_LEGENDRE_POINTS = 16
FP_ITER = 30
FP_TOL = 1e-12
BORON_CARBON_ISOTOPES = (["10B", "11B"], ["12C", "13C", "14C"])
PBAR = "1H-bar"
DATASETS = {"B/C": "boron-to-carbon-2016-v2", "pbar": "antiproton-flux-2016"}
MEMBERS = {"B/C": "heisig2020-boron-to-carbon", "pbar": "heisig2020-antiproton-flux"}
W17_DIR_DEFAULT = "p1/raw/1701.04866/anc"     # under $CRFLUX_OUT (P1's copy of the W17 ancillary files)


class ModelInputError(ValueError):
    pass


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------------ 1. data
def load_record(name: str) -> dict:
    p = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets" / f"{name}.json"
    rec = json.loads(p.read_text(encoding="utf-8"))
    if "observed" not in rec.get("status", []):
        raise ModelInputError(f"{name}: not an observed record")
    d = rec["extension"]["data"]
    return {"edges": [float(x) for x in d["edges"]], "values": [float(x) for x in d["values"]], "sha256": sha256(p),
            "record": name}


def load_member(name: str, n: int) -> np.ndarray:
    p = PLUGIN / "skills" / "hep-statistics" / "assets" / "crflux-covariance" / "third-party" / f"{name}.json"
    m = json.loads(p.read_text(encoding="utf-8"))
    if m.get("kind") != "absolute" or m.get("covariance_label") != "third-party":
        raise ModelInputError(f"{name}: kind {m.get('kind')}, label {m.get('covariance_label')}")
    c = np.asarray(m["matrix"], dtype=float)
    if c.shape != (n, n):
        raise ModelInputError(f"{name}: {c.shape} for {n} bins")
    return 0.5 * (c + c.T)


def load_production_covariance(edges, w17_dir) -> dict:
    """W17's relative uncertainty and correlation on our p-bar bins, through P2's reader and mapping (called, not
    copied; sha256 checked against the profile model)."""
    import p2_likelihood as p2l
    prof = json.loads((PLUGIN / "profiles" / "theory" / "cr-secondary-antiprotons" / "models" /
                       "xs-winkler2017.json").read_text(encoding="utf-8"))
    w17 = p2l.read_w17(w17_dir, prof)
    mapped = p2l.map_cross_section_covariance(w17, edges)
    if np.max(np.abs(np.asarray(w17["edges"]) - np.asarray(edges))) > 1e-9:
        raise ModelInputError("W17 bins differ from the p-bar record's bins")
    return {"s": np.asarray(mapped["s"]), "rho": np.asarray(mapped["rho"]), "sha256": w17["sha256"]}


class Setup1Data:
    """y, edges and the fixed covariance blocks of both cases."""

    def __init__(self, w17_dir):
        self.boron_carbon = load_record(DATASETS["B/C"])
        self.antiproton = load_record(DATASETS["pbar"])
        nb, npb = len(self.boron_carbon["values"]), len(self.antiproton["values"])
        if (nb, npb) != (67, 57):
            raise ModelInputError(f"bins B/C {nb}, pbar {npb}; 67 and 57 expected")
        self.y = np.array(self.boron_carbon["values"] + self.antiproton["values"])
        self.nb, self.npb = nb, npb
        cb, cp = load_member(MEMBERS["B/C"], nb), load_member(MEMBERS["pbar"], npb)
        self.blocks = {"with": (cb, cp), "without": (np.diag(np.diag(cb)), np.diag(np.diag(cp)))}
        self.production_covariance = load_production_covariance(self.antiproton["edges"], w17_dir)

    def covariance(self, case: str, pbar_background) -> np.ndarray:
        cb, cp = self.blocks[case]
        sb = self.production_covariance["s"] * np.asarray(pbar_background, dtype=float)
        c = np.zeros((self.nb + self.npb,) * 2)
        c[:self.nb, :self.nb] = cb
        c[self.nb:, self.nb:] = cp + self.production_covariance["rho"] * np.outer(sb, sb)
        return c

    def chi2(self, mu, case: str, pbar_background, split: bool = False):
        r = self.y - np.asarray(mu, dtype=float)
        c = self.covariance(case, pbar_background)
        L = np.linalg.cholesky(c)
        w = np.linalg.solve(L, r)
        tot = float(w @ w)
        if not split:
            return tot
        # per dataset with its own block (the paper's per-dataset chi2; the blocks are uncorrelated here)
        out = {"total": tot}
        for name, sl in (("B/C", slice(0, self.nb)), ("pbar", slice(self.nb, None))):
            cc = c[sl, sl]
            rr = r[sl]
            out[name] = float(rr @ np.linalg.solve(cc, rr))
        return out


# ------------------------------------------------------------------------------------------------ 2. modulation
_GL = {}


def _gl(n=GAUSS_LEGENDRE_POINTS):
    if n not in _GL:
        _GL[n] = np.polynomial.legendre.leggauss(n)
    return _GL[n]


def nucleon_mass(z: int, a: int) -> float:
    from core.constants.physical import nuclear_mass_gev
    return nuclear_mass_gev(z, a) / a


class IsotopeLIS:
    """Log-log interpolant of an isotope's LIS table (E_k/n in GeV/n, flux per GeV/n)."""

    def __init__(self, ekn, flux, z: int, a: int):
        e, f = np.asarray(ekn, dtype=float), np.asarray(flux, dtype=float)
        if e.ndim != 1 or e.shape != f.shape or e.size < 2 or not np.all(np.diff(e) > 0):
            raise ModelInputError("LIS table: increasing E_k/n nodes and as many fluxes")
        if np.any(f <= 0):
            f = np.maximum(f, 1e-300)
        self.le, self.lf, self.z, self.a = np.log(e), np.log(f), abs(int(z)), int(a)
        if self.z < 1:
            raise ModelInputError("a charged isotope is needed")
        self.m = nucleon_mass(self.z, self.a)

    def __call__(self, t):
        lt = np.log(np.asarray(t, dtype=float))
        if np.any(lt < self.le[0] - 1e-9) or np.any(lt > self.le[-1] + 1e-9):
            raise ModelInputError(f"LIS read outside its nodes [{math.exp(self.le[0]):.4g}, "
                                  f"{math.exp(self.le[-1]):.4g}] GeV/n")
        return np.exp(np.interp(lt, self.le, self.lf))


def pbar_mass() -> float:
    from core.constants.physical import constant
    return constant("proton_mass_energy", unit="GeV").value


def ekn_of_rigidity(r, z: int, a: int, m: float):
    return np.sqrt((np.asarray(r) * z / a) ** 2 + m * m) - m


def rigidity_of_ekn(t, z: int, a: int, m: float):
    t = np.asarray(t)
    return np.sqrt(t * (t + 2 * m)) * a / z


def toa_flux_ekn(lis, t, phi0: float, phi1: float = 0.0, z: int | None = None, a: int | None = None,
                 m: float | None = None, negative: bool = False):
    """Phi_TOA(T) per GeV/n (Reinert and Winkler eq:forcefield; phi1 term only for the negative charge); Z, A and
    the nucleon mass default to the isotope's."""
    t = np.asarray(t, dtype=float)
    m = lis.m if m is None else m
    z = lis.z if z is None else z
    a = lis.a if a is None else a
    if negative:
        if a != 1 or z != 1:
            raise ModelInputError("the charge-breaking term is defined here for the antiproton only")
        ti = t + phi0 + phi1 / rigidity_of_ekn(t + phi0, 1, 1, m)
        for _ in range(FP_ITER):
            t_next = t + phi0 + phi1 / rigidity_of_ekn(ti, 1, 1, m)
            if np.max(np.abs(t_next - ti)) <= FP_TOL * np.max(t_next):
                ti = t_next
                break
            ti = t_next
        else:
            raise ModelInputError("charge-breaking modulation: the fixed point did not converge")
    else:
        ti = t + z / a * phi0
    return t * (t + 2 * m) / (ti * (ti + 2 * m)) * lis(ti)


def bin_flux_rigidity(edges, flux_of_r):
    x, w = _gl()
    e = np.asarray(edges, dtype=float)
    lo, hi = np.log(e[:-1]), np.log(e[1:])
    half, mid = 0.5 * (hi - lo), 0.5 * (hi + lo)
    r = np.exp(mid[:, None] + half[:, None] * x[None, :])
    vals = flux_of_r(r.ravel()).reshape(r.shape)
    return half * np.sum(w[None, :] * vals * r, axis=1)          # bin integral in R


def isotope_bin_integrals(lis: IsotopeLIS, edges, phi0, phi1=0.0, negative=False):
    z, a, m = lis.z, lis.a, lis.m

    def f(r):
        t = ekn_of_rigidity(r, z, a, m)
        dtdr = (z / a) ** 2 * r / (t + m)
        return toa_flux_ekn(lis, t, phi0, phi1, z, a, m, negative) * dtdr
    return bin_flux_rigidity(edges, f)


def lis_tables(isotopic_lis: dict) -> dict:
    """{isotope: IsotopeLIS} from a provider result's isotopic_lis block."""
    out = {}
    for name, t in isotopic_lis["isotopes"].items():
        z, a = int(t["charge"]), int(t["mass_number"])
        out[name] = IsotopeLIS(t["ekn"], t["flux"], abs(z), a)
    return out


def predict(lis: dict, setup1: Setup1Data, phi0: float, phi1: float, dm_excess=None, s: float = 0.0):
    """(mu = [B/C ; pbar], pbar background) at the modulation (phi0, phi1); dm_excess an E_k/n table pair
    (ekn, flux) of the 2D excess at the reference <sigma v>, scaled by s >= 0."""
    eb = setup1.boron_carbon["edges"]
    num = sum(isotope_bin_integrals(lis[i], eb, phi0) for i in BORON_CARBON_ISOTOPES[0])
    den = sum(isotope_bin_integrals(lis[i], eb, phi0) for i in BORON_CARBON_ISOTOPES[1])
    ep = np.asarray(setup1.antiproton["edges"])
    width = ep[1:] - ep[:-1]
    bgl = lis[PBAR]
    bg = isotope_bin_integrals(bgl, ep, phi0, phi1, negative=True) / width
    pb = bg
    if dm_excess is not None and s != 0.0:
        if s < 0:
            raise ModelInputError("s = <sigma v>/<sigma v>_ref must be >= 0")
        ex = np.interp(bgl.le, np.log(np.asarray(dm_excess[0], dtype=float)), np.asarray(dm_excess[1], dtype=float),
                       left=0.0, right=0.0)
        tot = IsotopeLIS(np.exp(bgl.le), np.exp(bgl.lf) + s * ex, 1, 1)
        pb = isotope_bin_integrals(tot, ep, phi0, phi1, negative=True) / width
    return np.concatenate([num / den, pb]), bg


# ------------------------------------------------------------------------------------------------ 5. linear models
class LinearLIS:
    """ln LIS of each needed isotope linear in the provider coordinates u (whatever coordinates the caller uses),
    around a centre: lnF(u) = lnF0 + sum_k (u - u0)_k dlnF_k, dlnF_k from forward differences of direct runs."""

    def __init__(self, centre: dict, steps: list, u0, du):
        self.u0, self.du = np.asarray(u0, dtype=float), np.asarray(du, dtype=float)   # du: (k, n) step vectors
        self.names = sorted(set(BORON_CARBON_ISOTOPES[0] + BORON_CARBON_ISOTOPES[1] + [PBAR]))
        self.c = {n: centre[n] for n in self.names}
        D = np.asarray(self.du)
        self.Dinv = np.linalg.pinv(D)          # columns of the step matrix -> derivative in u
        self.d = {}
        for n in self.names:
            g = np.array([steps[k][n].lf - centre[n].lf for k in range(len(steps))])   # (k, nodes)
            self.d[n] = self.Dinv @ g          # (n_u, nodes)

    def at(self, u) -> dict:
        du = np.asarray(u, dtype=float) - self.u0
        out = {}
        for n in self.names:
            c = self.c[n]
            t = IsotopeLIS(np.exp(c.le), np.exp(c.lf + du @ self.d[n]), c.z, c.a)
            out[n] = t
        return out


class LinearTemplate:
    """E_m(u) = E0 + sum_k (u - u0)_k dE_k (absolute excess, linear), from forward differences of 2D runs."""

    def __init__(self, ekn, e0, e_steps, u0, du):
        self.ekn = np.asarray(ekn, dtype=float)
        self.e0 = np.asarray(e0, dtype=float)
        self.u0 = np.asarray(u0, dtype=float)
        g = np.array([np.asarray(e, dtype=float) - self.e0 for e in e_steps])
        self.d = np.linalg.pinv(np.asarray(du, dtype=float)) @ g

    def at(self, u):
        return self.ekn, self.e0 + (np.asarray(u, dtype=float) - self.u0) @ self.d


def excess_table(on_lis: dict, off_lis: dict):
    """(ekn, on - off) of the antiproton on the DM-on run's nodes (both 2D runs share the grid)."""
    a, b = on_lis[PBAR], off_lis[PBAR]
    if a.le.shape != b.le.shape or np.max(np.abs(a.le - b.le)) > 1e-12:
        raise ModelInputError("DM on and off runs have different E_k/n grids")
    return np.exp(a.le), np.exp(a.lf) - np.exp(b.lf)


def z_local(delta_chi2: float) -> float:
    """Local significance of the paper (Delta chi2 test for one degree of freedom): sqrt(Delta chi2), 0 if <= 0."""
    return math.sqrt(delta_chi2) if delta_chi2 > 0 else 0.0


def z_from_p(p: float) -> float:
    """One-sided Gaussian significance of a p-value."""
    from statistics import NormalDist
    if p <= 0:
        return float("inf")
    if p >= 1:
        return -float("inf")
    return NormalDist().inv_cdf(1.0 - p)
