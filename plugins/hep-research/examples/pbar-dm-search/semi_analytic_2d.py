#!/usr/bin/env python3
"""Semi-analytic steady-state 2D thin-disc solution for antiprotons from dark-matter annihilation in the halo.

cr-flux-fits P2, rule P2-R3 criterion (c) (VALIDATION.md): an INDEPENDENT solution (it does not call USINE and does not
import the usine provider) of the excess D - E of the antiproton LIS of a usine 0.8.0 run with a dark_matter block,
with the same physics inputs: the run's K(R) as written in translation.json, constant V_c away from the disc,
annihilation on H and He in the thin disc with the annihilating cross sections of the run's USINE table (Donato et al.
2001, USINE file XS_ANTINUC/sigInelANN_pbar+HHe_Donato01.dat), the same rho^2 with the same core, the same channel
spectrum table and the same normalisation q. No energy losses, no reacceleration, no tertiaries: the solution is the
transport part only.

Formula (source: Barrau, Boudoul, Donato, Maurin, Salati, Taillet, A&A 388 (2002) 676, arXiv:astro-ph/0112486,
read in its arXiv LaTeX source; equation numbers counted in that source: eqs. 4, 6, 7, 8 and appendix A eqs. A.3 and
A.7; the same solution, written with r_w = 2K/V_c and r_sp = K/(h Gamma), is Donato, Fornengo, Maurin, Salati, Taillet,
PRD 69 (2004) 063501, arXiv:astro-ph/0306207, eqs. 10, 14, 15, 16, 17). In a cylinder of radius R and half-height L
(N = 0 at r = R and |z| = L), with the thin disc of half-height h at z = 0,

    -K (d2/dz2 + (1/r) d/dr r d/dr) N + V_c d/dz N + 2 h delta(z) Gamma_ann N = q(r, z, E)      (Barrau eq. 4 with
                                                                                                the halo source, A.1)
    N(r, 0, E) = sum_i N_i(0, E) J0(zeta_i r / R),           zeta_i the i-th zero of J0,
    q_i(z, E)  = 2 / (R^2 J1(zeta_i)^2) int_0^R r q(r, z, E) J0(zeta_i r / R) dr                    (A.3)
    N_i(0, E)  = exp(-V_c L / 2K) y_i(L) / (A_i sinh(S_i L / 2))                                  (eq. 7 = A.7)
    y_i(L)     = 2 int_0^L exp(V_c (L - z') / 2K) sinh(S_i (L - z') / 2) q_i(z') dz'                (eq. 8)
    S_i        = sqrt(V_c^2 / K^2 + 4 zeta_i^2 / R^2),
    A_i        = 2 h Gamma_ann + V_c + K S_i coth(S_i L / 2)                                         (eq. 6)
    Gamma_ann  = v (n_H sigma_ann(pbar H) + n_He sigma_ann(pbar He))

which is computed in the overflow-free form (Donato et al. 2004 eq. 14)

    N_i(0, E)  = (2 / A_i) int_0^L exp(-V_c z / 2K) [sinh(S_i (L - z) / 2) / sinh(S_i L / 2)] q_i(z) dz.

The flux is Phi = v / (4 pi) N(r_obs, 0, E) (Donato et al. 2004 eq. 10). The convective term carries the jump
2 V_c delta(z) N of d/dz(V_c sign(z) N), which is the V_c in A_i (the derivation is redone in the tests, which compare
with the exact 1D slab solution and with a direct numerical solution of the mode equation).

Source (as the usine provider 0.8.0 writes it for USINE; usine_translate.py, _dark_matter):
    q(r, z, E_k) = f <sigma v> (rho_sun / M)^2 (rho(R_sph) / rho_sun)^2 dN/dE_k,  R_sph = max(sqrt(r^2+z^2), r_core),
rho normalised at r_sun (not at the observer), f the annihilation_factor, dN/dE_k = dN/dlog10 x / (E_k ln 10) with
x = E_k / M from the declared dm-channel-spectrum/1 table, log-log interpolated between its tabulated nodes and 0
outside them.

Units: E_k (= E_k per nucleon, A = 1) in GeV; K in kpc^2/Myr; V_c in kpc/Myr (from km/s with the IAU parsec and the
Julian year); lengths in kpc; densities in cm^-3; cross sections in mb; q in (GeV m^3 Myr)^-1; N in (GeV m^3)^-1; the
flux in (GeV m^2 s sr)^-1, the unit of USINE's local_fluxes_1HBAR_Ekn_*.out tables ('TOA [GeV/n m^{2} s sr]^{-1}' at
phi = 0, i.e. the LIS).

Conventions: c = 299792458 m/s, m_pbar = m_p = 0.93827208816 GeV (CODATA 2018), rigidity R = p (|Z| = 1),
beta = p / E_tot. The halo beyond |z| = L or r = R is not a source (both here and in USINE).

Usage:
  semi_analytic_2d.py describe --translation T.json [--usine-inputs DIR]
  semi_analytic_2d.py compute  --translation T.json [--usine-inputs DIR] --ekn 10 20 50
  semi_analytic_2d.py compare  --translation D/translation.json --run-d D --run-e E [--translation-e E/translation.json]
                               [--usine-inputs DIR] [--out result.json]
USINE's inputs folder defaults to $HEP_USINE_DATA (the cross-section table named in translation.json usine_inputs).
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import operator
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
from scipy import special

# --- constants (r3 P1 conventions of the usine provider: IAU 2012 parsec, Julian year) ---------------------------
KPC_CM = 648000.0 / math.pi * 1.495978707e13 * 1e3
MYR_S = 1e6 * 365.25 * 86400.0
C_M_S = 299792458.0
KM_S_TO_KPC_MYR = 1e5 * MYR_S / KPC_CM
M_P_GEV = 0.93827208816
MB_CM2 = 1e-27
CM3_PER_M3 = 1e6

TOLERANCE = 0.05            # P2-R3 (c): |ratio - 1| <= 0.05
JUDGED_RANGE_GEV = (10.0, 100.0)
SPECTRUM_FORMAT = "dm-channel-spectrum/1"
LIS_PATTERN = "local_fluxes_1HBAR_Ekn_Model2DKisoVc_SolMod0DFF_phi0_00GV.out"


# --- kinematics -------------------------------------------------------------------------------------------------
def momentum_gev(ekn):
    ekn = np.asarray(ekn, dtype=float)
    return np.sqrt(ekn * (ekn + 2.0 * M_P_GEV))


def beta_of(ekn):
    ekn = np.asarray(ekn, dtype=float)
    return momentum_gev(ekn) / (ekn + M_P_GEV)


# --- restricted formula evaluator for translation.json's K_formula (fparser syntax: ^ is the power) ------------
_BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.Pow: operator.pow}
_UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"exp": np.exp, "log": np.log, "sqrt": np.sqrt, "abs": np.abs, "max": np.maximum, "min": np.minimum}


def eval_formula(formula: str, variables: dict):
    """Evaluate an arithmetic formula (numbers, names, + - * / ^, exp log sqrt abs max min) with numpy semantics.
    Anything else is refused (no eval of arbitrary code)."""
    tree = ast.parse(formula.replace("^", "**"), mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in variables:
                raise ValueError(f"formula variable {node.id!r} is not known")
            return variables[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            return _BINOPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](ev(node.operand))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS
                and not node.keywords):
            return _FUNCS[node.func.id](*[ev(a) for a in node.args])
        raise ValueError(f"formula element {ast.dump(node)[:60]} is not allowed")
    return ev(tree)


def diffusion_from_translation(tr: dict) -> Callable:
    """K(E_k) in kpc^2/Myr from translation.json's K_formula and transport_pars (USINE's variables beta, Rig, Ekn,
    Etot, the transport parameters)."""
    formula, pars = tr["K_formula"], dict(tr["transport_pars"])

    def K(ekn):
        ekn = np.asarray(ekn, dtype=float)
        return np.asarray(eval_formula(formula, {**pars, "beta": beta_of(ekn), "Rig": momentum_gev(ekn), "Ekn": ekn,
                                                 "Ek": ekn, "Etot": ekn + M_P_GEV, "p": momentum_gev(ekn)}),
                          dtype=float) * np.ones_like(ekn)
    return K


# --- annihilating cross sections (USINE table format) -----------------------------------------------------------
@dataclass
class CrossSectionTable:
    """sigma(E_k) per target in mb on USINE's log grid; interpolated linearly in ln E_k, 0 below the grid and constant
    above it (USINE's kLOGLIN_INFNULL_SUPCST, TUXSections.cc LoadOrUpdateTotInel)."""
    ekn: np.ndarray
    sigma_mb: dict
    sha256: str = ""

    def __call__(self, ekn, target: str):
        x = np.atleast_1d(np.asarray(ekn, dtype=float))
        y = np.interp(np.log(x), np.log(self.ekn), self.sigma_mb[target])
        y = np.where(x < self.ekn[0], 0.0, y)
        return y


def read_usine_xs_table(path: Path, species: str = "1H-bar") -> CrossSectionTable:
    """USINE XS_ANTINUC table: '#' comments, 'sigma <unit> <targets>', 'EknMIN EknMAX nEk', then per CR its name and
    nEk lines of one value per target, Ekn(i) = EknMIN (EknMAX/EknMIN)^(i/(nEk-1))."""
    raw = Path(path).read_bytes()
    lines = [ln.split("#", 1)[0].strip() for ln in raw.decode("utf-8").splitlines()]
    lines = [ln for ln in lines if ln]
    kind, unit, targets = lines[0].split()[:3]
    if kind != "sigma" or unit not in ("mb", "cm2"):
        raise ValueError(f"{path}: first line {lines[0]!r} is not 'sigma mb|cm2 targets'")
    targets = targets.split(",")
    emin, emax, n = lines[1].split()[:3]
    emin, emax, n = float(emin), float(emax), int(n)
    grid = emin * (emax / emin) ** (np.arange(n) / (n - 1))
    i = 2
    while i < len(lines):
        name = lines[i]
        rows = [[float(v) for v in ln.split()] for ln in lines[i + 1:i + 1 + n]]
        if name.lower() == species.lower():
            arr = np.array(rows)
            if arr.shape != (n, len(targets)):
                raise ValueError(f"{path}: {name} block has shape {arr.shape}, expected {(n, len(targets))}")
            scale = 1.0 if unit == "mb" else 1.0 / MB_CM2
            return CrossSectionTable(grid, {t: arr[:, k] * scale for k, t in enumerate(targets)},
                                     hashlib.sha256(raw).hexdigest())
        i += 1 + n
    raise ValueError(f"{path}: no block for {species}")


# --- the channel spectrum ---------------------------------------------------------------------------------------
@dataclass
class ChannelSpectrum:
    """dN/dE_k (GeV^-1) at one DM mass from a dm-channel-spectrum/1 table: dN/dlog10 x / (E_k ln 10), x = E_k / M,
    log-log between consecutive positive nodes, 0 outside them and on any interval touching a zero."""
    kinetic_gev: np.ndarray
    dnde: np.ndarray
    sha256: str = ""
    channel: str = ""

    def __call__(self, ekn):
        x = np.atleast_1d(np.asarray(ekn, dtype=float))
        out = np.zeros_like(x)
        j = np.searchsorted(self.kinetic_gev, x, side="right") - 1
        inside = (j >= 0) & (j < len(self.kinetic_gev) - 1)
        exact_last = x == self.kinetic_gev[-1]
        jj = np.where(inside, j, 0)
        y0, y1 = self.dnde[jj], self.dnde[jj + 1]
        ok = inside & (y0 > 0) & (y1 > 0)
        e0, e1 = self.kinetic_gev[jj], self.kinetic_gev[jj + 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            b = np.log(np.where(ok, y1 / y0, 1.0)) / np.log(e1 / e0)
            val = y0 * np.exp(b * np.log(x / e0))
        out = np.where(ok, val, 0.0)
        return np.where(exact_last, self.dnde[-1], out)


def read_channel_spectrum(path: Path, mass_gev: float, rtol: float = 1e-9) -> ChannelSpectrum:
    raw = Path(path).read_bytes()
    doc = json.loads(raw.decode("utf-8"))
    if doc.get("format") != SPECTRUM_FORMAT or doc.get("x_definition") != "E_k/m":
        raise ValueError(f"{path}: not a {SPECTRUM_FORMAT} table with x = E_k/m")
    hits = [k for k, m in enumerate(doc["masses_gev"]) if abs(float(m) - mass_gev) <= rtol * mass_gev]
    if len(hits) != 1:
        raise ValueError(f"{path}: mass {mass_gev} GeV is not tabulated (no interpolation in mass)")
    lx = np.asarray(doc["log10x"], dtype=float)
    row = np.asarray(doc["dN_dlog10x"][hits[0]], dtype=float)
    row = np.where(np.isfinite(row) & (row > 0), row, 0.0)
    kinetic_gev = mass_gev * 10.0 ** lx
    return ChannelSpectrum(kinetic_gev, row / (kinetic_gev * math.log(10.0)), hashlib.sha256(raw).hexdigest(), doc.get("channel", ""))


# --- halo -------------------------------------------------------------------------------------------------------
@dataclass
class Halo:
    profile: str                 # 'nfw' or 'einasto'
    scale_radius_kpc: float
    rho_sun_gev_cm3: float
    r_sun_kpc: float
    r_core_kpc: float
    mass_gev: float
    sigmav_cm3_s: float
    annihilation_factor: float
    einasto_alpha: float | None = None

    def shape(self, rsph):
        x = np.asarray(rsph, dtype=float) / self.scale_radius_kpc
        if self.profile == "nfw":
            return 1.0 / (x * (1.0 + x) ** 2)
        if self.profile == "einasto":
            return np.exp(-(2.0 / self.einasto_alpha) * (x ** self.einasto_alpha - 1.0))
        raise ValueError(f"halo profile {self.profile!r}")

    def rho2_rel(self, r, z):
        """(rho(R_sph) / rho_sun)^2, R_sph = max(sqrt(r^2 + z^2), r_core): dimensionless."""
        rsph = np.maximum(np.hypot(r, z), self.r_core_kpc)
        return (self.shape(rsph) / float(self.shape(self.r_sun_kpc))) ** 2

    def q_norm_per_gev_m3_myr(self) -> float:
        """f <sigma v> (rho_sun / M)^2 in m^-3 Myr^-1 (times dN/dE_k in GeV^-1 gives q in (GeV m^3 Myr)^-1)."""
        return (self.annihilation_factor * self.sigmav_cm3_s * (self.rho_sun_gev_cm3 / self.mass_gev) ** 2
                * CM3_PER_M3 * MYR_S)


# --- geometry and transport -------------------------------------------------------------------------------------
@dataclass
class Transport:
    K: Callable                  # E_k [GeV] -> K [kpc^2/Myr]
    wind_kpc_myr: float
    L_kpc: float
    R_kpc: float
    h_kpc: float
    n_cm3: dict                  # target -> number density, e.g. {'H': 0.9, 'He': 0.1}
    sigma_ann: Callable | None   # (E_k, target) -> mb; None: no annihilation
    targets: list = field(default_factory=lambda: ["H", "He"])

    def gamma_ann_per_myr(self, ekn):
        ekn = np.atleast_1d(np.asarray(ekn, dtype=float))
        if self.sigma_ann is None:
            return np.zeros_like(ekn)
        v_cm_myr = beta_of(ekn) * C_M_S * 100.0 * MYR_S
        s = sum(self.n_cm3.get(t, 0.0) * self.sigma_ann(ekn, t) for t in self.targets)
        return v_cm_myr * s * MB_CM2


# --- quadrature -------------------------------------------------------------------------------------------------
def _gauss_panels(edges, order: int = 8):
    edges = np.unique(np.asarray(edges, dtype=float))
    x, w = np.polynomial.legendre.leggauss(order)
    a, b = edges[:-1, None], edges[1:, None]
    nodes = 0.5 * (b - a) * x[None, :] + 0.5 * (b + a)
    weights = 0.5 * (b - a) * w[None, :]
    return nodes.ravel(), weights.ravel()


def radial_grid(R: float, extra=(), n_lin: int = 200, order: int = 8):
    edges = np.concatenate([np.linspace(0.0, R, n_lin + 1), np.geomspace(1e-5, min(1.0, R), 25),
                            [e for e in extra if 0.0 < e < R]])
    return _gauss_panels(edges, order)


def vertical_grid(L: float, extra=(), n_lin: int = 50, order: int = 8):
    edges = np.concatenate([np.linspace(0.0, L, n_lin + 1), np.geomspace(1e-5, L, 60),
                            [e for e in extra if 0.0 < e < L]])
    return _gauss_panels(edges, order)


def bessel_zeros(n: int) -> np.ndarray:
    return special.jn_zeros(0, n)


def hankel_coefficients(func, R: float, z_nodes, n_bessel: int, r_breaks: Callable | None = None,
                        n_lin: int = 200, order: int = 8, r_inner: float = 0.0) -> np.ndarray:
    """q_i(z) = 2 / (R^2 J1(zeta_i)^2) int_0^R r func(r, z) J0(zeta_i r / R) dr (Barrau et al. 2002 eq. A.3), shape
    (len(z_nodes), n_bessel); r_breaks(z) lists radii where func has a kink (the core edge), all below r_inner when
    r_inner > 0: [0, r_inner] then gets its own panels per z and [r_inner, R] one fixed grid (faster, same rule)."""
    zeta = bessel_zeros(n_bessel)
    norm = 2.0 / (R ** 2 * special.j1(zeta) ** 2)
    out = np.empty((len(z_nodes), n_bessel))
    cache = {}
    if r_inner > 0:
        edges = np.concatenate([np.linspace(0.0, R, n_lin + 1), np.geomspace(1e-5, min(1.0, R), 25), [r_inner]])
        r_out, w_out = _gauss_panels(edges[edges >= r_inner], order)
        j0_out = special.j0(np.outer(r_out / R, zeta))
    for k, z in enumerate(z_nodes):
        extra = tuple(np.round(r_breaks(z), 12)) if r_breaks else ()
        if extra not in cache:
            if r_inner > 0:
                if any(not 0.0 <= e <= r_inner for e in extra):
                    raise ValueError("r_breaks must lie in [0, r_inner]")
                inner = np.concatenate([np.linspace(0.0, r_inner, 9), np.geomspace(1e-5 * r_inner, r_inner, 12),
                                        extra])
                r, w = _gauss_panels(inner, order)
                cache[extra] = (r, w, special.j0(np.outer(r / R, zeta)))
            else:
                r, w = radial_grid(R, extra, n_lin, order)
                cache[extra] = (r, w, special.j0(np.outer(r / R, zeta)))
        r, w, j0 = cache[extra]
        out[k] = norm * ((w * r * func(r, z)) @ j0)
        if r_inner > 0:
            out[k] += norm * ((w_out * r_out * func(r_out, z)) @ j0_out)
    return out


# --- the solution -----------------------------------------------------------------------------------------------
def mode_density_z0(qiz, z_nodes, z_weights, K, vc, L, R, h, gamma_ann, n_bessel: int | None = None):
    """N_i(0) per unit source normalisation (Myr times the units of q_i) for one energy:
    (2 / A_i) int_0^L exp(-V_c z / 2K) sinh(S_i (L - z)/2) / sinh(S_i L/2) q_i(z) dz, with
    S_i = sqrt(V_c^2/K^2 + 4 zeta_i^2/R^2) and A_i = 2 h Gamma + V_c + K S_i coth(S_i L/2)."""
    n = qiz.shape[1] if n_bessel is None else n_bessel
    zeta = bessel_zeros(n)
    S = np.sqrt((vc / K) ** 2 + 4.0 * zeta ** 2 / R ** 2)
    a = 0.5 * S
    exp_two_al = np.exp(-2.0 * a * L)
    coth = (1.0 + exp_two_al) / (1.0 - exp_two_al)
    A = 2.0 * h * gamma_ann + vc + K * S * coth
    z = np.asarray(z_nodes)[:, None]
    ratio = np.exp(-a[None, :] * z) * (1.0 - np.exp(-2.0 * a[None, :] * (L - z))) / (1.0 - exp_two_al)[None, :]
    integrand = np.exp(-vc * z / (2.0 * K)) * ratio * qiz[:, :n]
    return 2.0 / A * (np.asarray(z_weights) @ integrand)


@dataclass
class HaloExpansion:
    """The halo's rho^2 Fourier-Bessel coefficients on a z quadrature grid (energy independent)."""
    z: np.ndarray
    weights_z: np.ndarray
    qiz: np.ndarray
    R: float
    L: float


def expand_halo(halo: Halo, R: float, L: float, n_bessel: int, n_lin_r: int = 200, n_lin_z: int = 50,
                order: int = 8) -> HaloExpansion:
    rc = halo.r_core_kpc
    z, weights_z = vertical_grid(L, (rc,) if rc > 0 else (), n_lin_z, order)

    def breaks(zz):
        return [math.sqrt(rc * rc - zz * zz)] if zz < rc else []
    qiz = hankel_coefficients(halo.rho2_rel, R, z, n_bessel, breaks, n_lin_r, order, r_inner=rc)
    return HaloExpansion(z, weights_z, qiz, R, L)


def pbar_lis_flux(ekn, transport: Transport, halo: Halo, spectrum: Callable, r_obs_kpc: float, n_bessel: int,
                  expansion: HaloExpansion | None = None, n_lin_r: int = 200, n_lin_z: int = 50) -> np.ndarray:
    """Antiproton LIS flux from the halo source at (r_obs, z = 0), in (GeV m^2 s sr)^-1, at kinetic energies ekn (GeV).
    The first n_bessel orders are summed (an expansion with more orders may be passed and is truncated). The default
    quadrature (8-point Gauss-Legendre on 200 radial and 50 + 60 geometric vertical panels) agrees with 4 times as many
    panels to 7 significant digits at 1-100 GeV on the P2-R3 transport point (checked 2026-12-02)."""
    ekn = np.atleast_1d(np.asarray(ekn, dtype=float))
    if expansion is None:
        expansion = expand_halo(halo, transport.R_kpc, transport.L_kpc, n_bessel, n_lin_r, n_lin_z)
    zeta = bessel_zeros(n_bessel)
    j0_obs = special.j0(zeta * r_obs_kpc / transport.R_kpc)
    K = np.asarray(transport.K(ekn), dtype=float) * np.ones_like(ekn)
    gam = transport.gamma_ann_per_myr(ekn)
    spatial = np.array([mode_density_z0(expansion.qiz, expansion.z, expansion.weights_z, K[k], transport.wind_kpc_myr,
                                        transport.L_kpc, transport.R_kpc, transport.h_kpc, gam[k], n_bessel) @ j0_obs
                        for k in range(len(ekn))])                  # Myr (the halo factor is dimensionless)
    density = halo.q_norm_per_gev_m3_myr() * np.asarray(spectrum(ekn)) * spatial          # (GeV m^3)^-1
    return beta_of(ekn) * C_M_S / (4.0 * math.pi) * density                               # (GeV m^2 s sr)^-1


# --- translation.json -------------------------------------------------------------------------------------------
def _declared_path(value: str) -> tuple[Path, str]:
    if not value.startswith("declared:"):
        raise ValueError(f"{value!r} is not 'declared:<sha256>:<path>'")
    _, digest, path = value.split(":", 2)
    return Path(path), digest


def _checked(path: Path, digest: str) -> Path:
    got = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if got != digest:
        raise ValueError(f"{path}: sha256 {got}, translation.json declares {digest}")
    return path


def inputs_from_translation(tr: dict, usine_inputs: Path | None, spectrum_table: Path | None = None):
    """(Transport, Halo or None, spectrum or None, observer kpc, n_bessel, notes) from a usine provider
    translation.json."""
    if tr.get("model") != "Model2DKisoVc":
        raise ValueError(f"model {tr.get('model')!r}: the solution is the 2D thin-disc model (Model2DKisoVc)")
    geo, pars, gas = tr["geometry"], tr["transport_pars"], tr["gas_cm3"]
    notes = []
    n = {"H": gas.get("HI", 0.0) + gas.get("HII", 0.0) + 2.0 * gas.get("H2", 0.0), "He": gas.get("He", 0.0)}
    sigma = None
    if tr.get("switches", {}).get("IsDestruction", True):
        rel = tr["usine_inputs"]["pbar_inelastic_ann"]
        if rel.startswith("declared:"):
            path = _checked(*_declared_path(rel))
        else:
            if usine_inputs is None:
                raise ValueError("USINE's inputs folder is needed for the annihilating cross sections "
                                 f"({rel}): give --usine-inputs or set HEP_USINE_DATA")
            path = Path(usine_inputs) / rel
        sigma = read_usine_xs_table(path)
        notes.append(f"annihilating cross sections {path.name} (sha256 {sigma.sha256[:12]}...)")
    else:
        notes.append("IsDestruction false: no annihilation")
    transport = Transport(K=diffusion_from_translation(tr), wind_kpc_myr=float(pars.get("Vc", 0.0)) * KM_S_TO_KPC_MYR,
                          L_kpc=float(geo["L"]), R_kpc=float(geo["R"]), h_kpc=float(geo["h"]), n_cm3=n,
                          sigma_ann=sigma, targets=list(tr.get("targets", ["H", "He"])))
    if float(geo.get("rhole", 0.0)) > 0:
        notes.append(f"local bubble rhole {geo['rhole']} kpc ignored (it acts only on radioactive species)")
    halo = spectrum = None
    dm = tr.get("dark_matter")
    if dm:
        halo = Halo(dm["halo_profile"], float(dm["rs_kpc"]), float(dm["rho_sun_gev_cm3"]), float(dm["r_sun_kpc"]),
                    float(dm["r_core_kpc"]), float(dm["mass_gev"]), float(dm["sigmav_cm3_s"]),
                    float(dm["annihilation_factor"]),
                    float(dm["einasto_alpha"]) if dm.get("einasto_alpha") is not None else None)
        digest = dm["spectrum_file"]["sha256"]
        if spectrum_table is None:
            spectrum_table, _ = _declared_path(tr["transport"]["dark_matter"]["spectrum_file"])
        spectrum = read_channel_spectrum(_checked(Path(spectrum_table), digest), halo.mass_gev)
        q_tr = dm.get("q_per_gev_m3_myr")
        if q_tr:
            notes.append(f"q: translation {q_tr:.9g}, this code {halo.q_norm_per_gev_m3_myr():.9g} (GeV m^3 Myr)^-1")
    return transport, halo, spectrum, float(tr["observer_kpc"]), int(tr["n_bessel"]), notes


def read_lis(path: Path) -> tuple[np.ndarray, np.ndarray]:
    path = Path(path)
    if path.is_dir():
        hits = sorted(path.rglob(LIS_PATTERN))
        if len(hits) != 1:
            raise ValueError(f"{path}: {len(hits)} files {LIS_PATTERN}, expected 1")
        path = hits[0]
    rows = [ln.split() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    arr = np.array([[float(r[0]), float(r[1])] for r in rows])
    return arr[:, 0], arr[:, 1]


def _half_ulp6(value) -> float:
    """Half a unit in the last place of a value written with 6 significant digits."""
    v = abs(float(value))
    return 0.0 if v == 0 else 0.5 * 10.0 ** (math.floor(math.log10(v)) - 5)


def preconditions(tr_d: dict, tr_e: dict | None) -> dict:
    """The comparison point of P2-R3 (c): V_A = 0 (no reacceleration) and no tertiaries in both runs, DM in D only,
    same transport otherwise."""
    out = {"D has a dark_matter block": bool(tr_d.get("dark_matter")),
           "D: V_A = 0": float(tr_d["transport_pars"].get("Va", 0.0)) == 0.0,
           "D: no tertiaries": not tr_d.get("switches", {}).get("IsTertiaries", False)}
    if tr_e is not None:
        out["E has no dark_matter block"] = not tr_e.get("dark_matter")
        out["E: V_A = 0"] = float(tr_e["transport_pars"].get("Va", 0.0)) == 0.0
        out["E: no tertiaries"] = not tr_e.get("switches", {}).get("IsTertiaries", False)
        for key in ("geometry", "transport_pars", "K_formula", "gas_cm3", "observer_kpc", "n_bessel", "usine_inputs"):
            out[f"same {key} in D and E"] = tr_d.get(key) == tr_e.get(key)
    return out


def compare(tr_d: dict, run_d: Path, run_e: Path, usine_inputs: Path | None, tr_e: dict | None = None,
            spectrum_table: Path | None = None, tolerance: float = TOLERANCE, judged=JUDGED_RANGE_GEV,
            convergence_factor: int = 2) -> dict:
    transport, halo, spectrum, r_obs, n_bessel, notes = inputs_from_translation(tr_d, usine_inputs, spectrum_table)
    if halo is None:
        raise ValueError("translation.json of run D has no dark_matter block")
    e_d, f_d = read_lis(run_d)
    e_e, f_e = read_lis(run_e)
    if len(e_d) != len(e_e) or np.max(np.abs(e_d / e_e - 1.0)) > 1e-5:
        raise ValueError("runs D and E have different energy grids")
    expansion = expand_halo(halo, transport.R_kpc, transport.L_kpc, convergence_factor * n_bessel)
    model = pbar_lis_flux(e_d, transport, halo, spectrum, r_obs, n_bessel, expansion)
    model_more = pbar_lis_flux(e_d, transport, halo, spectrum, r_obs, convergence_factor * n_bessel, expansion)
    rows = []
    for k, kinetic_gev in enumerate(e_d):
        kinetic_gev, excess, m = float(kinetic_gev), float(f_d[k] - f_e[k]), float(model[k])
        ratio = excess / m if m > 0 else float("nan")
        judged_bin = bool(judged[0] <= kinetic_gev <= judged[1])
        rows.append({"ekn_gev": kinetic_gev, "lis_D": float(f_d[k]), "lis_E": float(f_e[k]), "excess_D_minus_E": excess,
                     "semi_analytic": m, "ratio": ratio,
                     "bessel_truncation_rel": float(model_more[k]) / m - 1.0 if m > 0 else float("nan"),
                     # bound on |delta (D - E)| / (D - E) from the tables' 6 significant digits (USINE writes %.5e)
                     "output_rounding_rel": (_half_ulp6(f_d[k]) + _half_ulp6(f_e[k])) / abs(excess)
                     if excess != 0 else float("inf"),
                     "judged": judged_bin,
                     "within_tolerance": bool(math.isfinite(ratio) and abs(ratio - 1.0) <= tolerance)})
    judged_rows = [r for r in rows if r["judged"]]
    pre = preconditions(tr_d, tr_e)
    bins_ok = bool(judged_rows) and all(r["within_tolerance"] for r in judged_rows)
    worst = max(judged_rows, key=lambda r: abs(r["ratio"] - 1.0) if math.isfinite(r["ratio"]) else math.inf,
                default=None)
    return {"criterion": "P2-R3 (c): |(D - E) / semi-analytic - 1| <= %g in every antiproton bin with %g <= E_k <= %g "
                         "GeV; other bins reported, not judged" % (tolerance, *judged),
            "verdict": "pass" if bins_ok and all(pre.values()) else "fail",
            "bins_within_tolerance": bins_ok, "preconditions": pre,
            "n_judged_bins": len(judged_rows),
            "worst_judged_bin": worst,
            # a judged bin where the channel spectrum is 0 (e.g. E_k >= M, x >= 1) has no ratio: it fails and is listed
            "judged_bins_without_model_flux": [r["ekn_gev"] for r in judged_rows if not r["semi_analytic"] > 0],
            "max_judged_output_rounding_rel": max((r["output_rounding_rel"] for r in judged_rows), default=None),
            "max_judged_bessel_truncation_rel": max((abs(r["bessel_truncation_rel"]) for r in judged_rows),
                                                    default=None),
            "observer_kpc": r_obs, "n_bessel": n_bessel, "convergence_check_n_bessel": convergence_factor * n_bessel,
            "q_norm_per_gev_m3_myr": halo.q_norm_per_gev_m3_myr(),
            "spectrum_sha256": spectrum.sha256, "notes": notes,
            "units": "flux in (GeV m^2 s sr)^-1, E_k in GeV (A = 1)",
            "formula": "Barrau et al. A&A 388 (2002) 676 eqs. 6-8, A.3, A.7 (arXiv:astro-ph/0112486); "
                       "Donato et al. PRD 69 (2004) 063501 eqs. 10, 14-17 (arXiv:astro-ph/0306207)",
            "rows": rows}


def _default_inputs(arg):
    if arg:
        return Path(arg)
    env = os.environ.get("HEP_USINE_DATA")
    return Path(env) if env else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("describe", "compute", "compare"):
        p = sub.add_parser(name)
        p.add_argument("--translation", required=True, type=Path)
        p.add_argument("--usine-inputs", default=None)
        p.add_argument("--spectrum-table", default=None, type=Path)
        if name == "compute":
            p.add_argument("--ekn", nargs="+", type=float, required=True)
        if name == "compare":
            p.add_argument("--run-d", required=True, type=Path)
            p.add_argument("--run-e", required=True, type=Path)
            p.add_argument("--translation-e", default=None, type=Path)
            p.add_argument("--out", default=None, type=Path)
    a = ap.parse_args(argv)
    tr = json.loads(a.translation.read_text(encoding="utf-8"))
    inputs = _default_inputs(a.usine_inputs)
    if a.cmd == "describe":
        transport, halo, spectrum, r_obs, nb, notes = inputs_from_translation(tr, inputs, a.spectrum_table)
        grid = np.array([1.0, 10.0, 100.0, 1000.0])
        desc = {"L_kpc": transport.L_kpc, "R_kpc": transport.R_kpc, "h_kpc": transport.h_kpc,
                "wind_kpc_myr": transport.wind_kpc_myr, "n_cm3": transport.n_cm3, "observer_kpc": r_obs, "n_bessel": nb,
                "ekn_gev": grid.tolist(), "K_kpc2_myr": transport.K(grid).tolist(),
                "gamma_ann_per_myr": transport.gamma_ann_per_myr(grid).tolist(),
                "halo": None if halo is None else halo.__dict__,
                "q_norm_per_gev_m3_myr": None if halo is None else halo.q_norm_per_gev_m3_myr(),
                "spectrum": None if spectrum is None else {"sha256": spectrum.sha256, "channel": spectrum.channel},
                "notes": notes}
        print(json.dumps(desc, indent=1))
        return 0
    if a.cmd == "compute":
        transport, halo, spectrum, r_obs, nb, notes = inputs_from_translation(tr, inputs, a.spectrum_table)
        if halo is None:
            raise SystemExit("translation.json has no dark_matter block")
        flux = pbar_lis_flux(a.ekn, transport, halo, spectrum, r_obs, nb)
        print("# E_k [GeV]   flux [(GeV m^2 s sr)^-1]  (semi-analytic 2D thin disc, halo source only)")
        for e, f in zip(a.ekn, flux):
            print(f"{e:.6e}  {f:.6e}")
        return 0
    tr_e = json.loads(a.translation_e.read_text(encoding="utf-8")) if a.translation_e else None
    res = compare(tr, a.run_d, a.run_e, inputs, tr_e, a.spectrum_table)
    text = json.dumps(res, indent=1)
    if a.out:
        a.out.write_text(text + "\n", encoding="utf-8")
    unmet = [k for k, v in res["preconditions"].items() if not v]
    print(f"verdict {res['verdict']}: {res['n_judged_bins']} judged bins, worst ratio "
          f"{res['worst_judged_bin']['ratio'] if res['worst_judged_bin'] else float('nan'):.5f}; preconditions "
          f"{unmet or 'all met'}")
    print("# E_k[GeV]  D-E  semi-analytic  ratio  judged  truncation(2n)  rounding bound")
    for r in res["rows"]:
        print(f"{r['ekn_gev']:.4e}  {r['excess_D_minus_E']:.5e}  {r['semi_analytic']:.5e}  {r['ratio']:.5f}  "
              f"{'J' if r['judged'] else '-'}  {r['bessel_truncation_rel']:+.2e}  {r['output_rounding_rel']:.2e}")
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
