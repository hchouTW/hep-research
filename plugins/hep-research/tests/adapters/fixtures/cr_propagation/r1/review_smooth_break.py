"""Plugin model for covariance_fit.py (cr-flux-fits R1): the review's smooth-break form of the proton flux.

Phi(R) = C (R / 45 GV)^gamma [1 + (R / R0)^(dgamma / s)]^s   (ams02:C78, Phys. Rept. 894, Section 4, Eq. 12)

theta = [C, gamma, dgamma, s, R0] in the review's own convention (C in the flux unit of the table, gamma negative,
dgamma > 0 the index change, s the review's smoothness, R0 in GV). This is not core/stats/broken_power_law.py's form
(exponent 1/s_core, positive indices, normalization at the break with a factor 1/2); s_core = s / dgamma.

bin_average(theta, edges): the (n, 2) bin edges in GV -> (1/dR) * integral of Phi over each bin (P19), Gauss-Legendre
in ln R with NODES nodes per bin. at_abscissa(theta, x): Phi at given rigidities (the representative-abscissa study
only; fits of record use bin_average).
"""
import numpy as np

R_NORM_GV = 45.0
NODES = 32


def flux(theta, r):
    c, gamma, dgamma, s, r0 = (float(v) for v in theta)
    if s <= 0.0 or r0 <= 0.0:
        raise ValueError("s and R0 must be positive")
    r = np.asarray(r, dtype=float)
    # (1 + (R/R0)^(dgamma/s))^s evaluated as exp(s * log1p(exp((dgamma/s) ln(R/R0)))) without overflow
    z = (dgamma / s) * np.log(r / r0)
    soft = np.where(z > 30.0, z + np.log1p(np.exp(-np.abs(z))), np.log1p(np.exp(np.minimum(z, 30.0))))
    return c * np.exp(gamma * np.log(r / R_NORM_GV) + s * soft)


def _average(theta, edges, nodes):
    e = np.asarray(edges, dtype=float)
    lo, hi = np.log(e[:, 0]), np.log(e[:, 1])
    t, w = np.polynomial.legendre.leggauss(nodes)
    half, mid = 0.5 * (hi - lo), 0.5 * (hi + lo)
    u = mid[:, None] + half[:, None] * t[None, :]  # ln R at the nodes
    r = np.exp(u)
    integral = np.sum(w[None, :] * flux(theta, r) * r, axis=1) * half  # integral of Phi dR = Phi R d ln R
    return integral / (e[:, 1] - e[:, 0])


def bin_average(theta, edges):
    return _average(theta, edges, NODES)


def bin_average_64(theta, edges):
    """The node-count check of rule R1-R1 (2): 64 nodes per bin."""
    return _average(theta, edges, 64)


def at_abscissa(theta, x):
    return flux(theta, np.asarray(x, dtype=float))


# ---------------------------------------------------------------- attribution study only (rule R1-R1 (8), not a fit of record)
PROTON_MASS_GEV = 0.938272  # the default proton mass of skills/hep-measurement/scripts/solar_modulation_force_field.py


def _ff_toa(theta6, r):
    """Force-field TOA flux per rigidity with Eq. 12 as the LIS, in the convention of solar_modulation_force_field.py:
    E_LIS = E_TOA + phi (Z = 1), Phi_TOA(R) = (p^2 / p_LIS^2) (beta_TOA / beta_LIS) Phi_LIS(R_LIS); theta6[5] = phi
    in GV. The review states no such term in Eq. 12; it is used only to attribute the (sol) treatment."""
    phi = float(theta6[5])
    r = np.asarray(r, dtype=float)
    m = PROTON_MASS_GEV
    e_toa = np.sqrt(r * r + m * m) - m
    e_lis = e_toa + phi
    p_lis = np.sqrt(e_lis * (e_lis + 2.0 * m))
    beta_toa = r / np.sqrt(r * r + m * m)
    beta_lis = p_lis / (e_lis + m)
    return (r * r) / (p_lis * p_lis) * (beta_toa / beta_lis) * flux(theta6[:5], p_lis)


def bin_average_force_field(theta6, edges):
    e = np.asarray(edges, dtype=float)
    lo, hi = np.log(e[:, 0]), np.log(e[:, 1])
    t, w = np.polynomial.legendre.leggauss(NODES)
    half, mid = 0.5 * (hi - lo), 0.5 * (hi + lo)
    r = np.exp(mid[:, None] + half[:, None] * t[None, :])
    integral = np.sum(w[None, :] * _ff_toa(theta6, r) * r, axis=1) * half
    return integral / (e[:, 1] - e[:, 0])
