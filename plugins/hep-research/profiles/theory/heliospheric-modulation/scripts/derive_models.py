#!/usr/bin/env python3
"""Derivation checks for the modulation model library (cr-flux-fits M1) in theory:heliospheric-modulation (SymPy):
the energy-dependent force field of Corti et al. 2016 and the charge-sign- and rigidity-dependent potential of Cholis,
Hooper and Linden 2016, as implemented by skills/hep-measurement/scripts/solar_modulation_models.py.

Every model is the force field (derive.py, helmod:C01) with phi replaced by an effective potential phi_eff evaluated at
the top-of-atmosphere (TOA) point; this script checks the effective potentials, their units and their limits.

1. Corti et al. 2016, Sec. 3, Eq. (7) [helmod:C06]: phi(T) = phi_L (T < T_L), f(T) (T_L <= T <= T_H), phi_H (T > T_H),
   f = phi_L + (phi_H - phi_L) t^2 (3 - 2t), t = (T - T_L) / (T_H - T_L), with T_L = 0.125 GeV and T_H = 4.65 GeV fixed
   [helmod:C07] and T the kinetic energy of the nucleus of their Eq. (1) [helmod:C08]. Checked: f(T_L) = phi_L,
   f(T_H) = phi_H, f'(T_L) = f'(T_H) = 0 (the property the paper asks of f), f' = 6 (phi_H - phi_L) t (1 - t) /
   (T_H - T_L) (monotonic between the two), phi_L = phi_H gives a constant phi (the force field), and t is
   dimensionless while |Z| e phi is an energy (units).
2. Cholis et al. 2016, Eq. (12) (= Eq. (2); Eq. (7) with g = |B|/4 nT and f = (alpha/(pi/2))^4) [helmod:C09]:
   Phi(R, t) = phi0 g + phi1 H(-qA) g (1 + (R/R0)^2) / (beta (R/R0)^3) f. Checked: H = 0 (qA > 0) or phi1 = 0 gives the
   rigidity-independent force field phi0 |B| / 4 nT; alpha = 0 removes the drift term; the drift shape
   (1 + x^2) / (beta x^3), x = R / R0, is dimensionless and depends on R and R0 only through x; g and f are
   dimensionless ratios (nT / nT, rad / rad); at large R the drift term falls as phi1 g f R0 / R (beta -> 1), and below
   R0 it grows as (R0 / R)^3 / beta (the paper applies the form for R >~ R0 [helmod:C10]); beta = R Z / sqrt((R Z)^2 +
   m^2); the per-period form phi_gv + drift_gv H(-qA) shape equals Eq. (12) with phi_gv = phi0 g and drift_gv =
   phi1 g f; d/dR of the drift shape is negative, so the LIS-side reading T_LIS = T + |Z| Phi(R(T_LIS)) (rigidity_side
   lis) has exactly one root.
Status: analytic derivation of the stated forms (not a formal proof; SymPy checks the algebra). The forms themselves
are empirical parametrizations from their sources, not derived from the transport equation.

Usage: python3 derive_models.py [--out ../derivations/models-derivation.json]
Exit 0 all checks pass, 1 a check fails, 2 SymPy is missing (JSON failed status on stdout).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import sympy as sp
    from sympy.physics import units as u
except ImportError as exc:  # run as a script: explain the missing package; imported: the caller sees the error
    if __name__ != "__main__":
        raise
    if {"-h", "--help"} & set(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    print(json.dumps({"status": "failed", "error": f"missing required package: {exc.name or 'sympy'}",
                      "hint": "run with a Python that has SymPy (skills/hep-computing/scripts/find_python.py "
                              "finds one), or install requirements-core.txt"}))
    sys.exit(2)

pos = {"positive": True}
T, t_low, t_high, phi_low, phi_high = sp.symbols("T T_L T_H phi_L phi_H", **pos)
R, R0, m, Z, B, alpha, phi0, phi1 = sp.symbols("R R_0 m Z B alpha phi_0 phi_1", **pos)
H = sp.symbols("H", nonnegative=True)
CORTI_T_LOW, CORTI_T_HIGH = sp.Rational(125, 1000), sp.Rational(465, 100)   # GeV (Corti et al. 2016, Sec. 3)


def corti_transition():
    t = (T - t_low) / (t_high - t_low)
    return phi_low + (phi_high - phi_low) * t ** 2 * (3 - 2 * t)


def beta_of(rig, charge, mass):
    p = rig * charge
    return p / sp.sqrt(p ** 2 + mass ** 2)


def drift_shape(rig, ref, beta):
    x = rig / ref
    return (1 + x ** 2) / (beta * x ** 3)


def cholis_phi(h=H, rig=R):
    g = B / 4                       # B in nT: |B_tot| / 4 nT
    f = (alpha / (sp.pi / 2)) ** 4  # alpha in rad
    return phi0 * g + phi1 * h * g * drift_shape(rig, R0, beta_of(rig, Z, m)) * f


def unit_checks() -> dict:
    """Dimensions with sympy.physics.units: t of Eq. (7) and the ratios of Eq. (12) are dimensionless; |Z| e phi is
    an energy (e phi with phi in GV is GeV)."""
    gev = u.giga * u.electronvolt
    gv = u.giga * u.volt
    nt = u.nano * u.tesla
    t_dim = sp.simplify(u.convert_to((2 * gev - CORTI_T_LOW * gev) / ((CORTI_T_HIGH - CORTI_T_LOW) * gev), u.joule))
    shift = u.convert_to(3 * u.elementary_charge * sp.Rational(1, 2) * gv, gev)
    x_dim = sp.simplify((2 * gv) / (sp.Rational(1, 2) * gv))
    g_dim = sp.simplify((5 * nt) / (4 * nt))
    f_dim = sp.simplify((sp.pi / 3 * u.radian) / (sp.pi / 2 * u.radian))
    return {
        "corti_t_dimensionless": t_dim.free_symbols == set() and not t_dim.has(u.Quantity),
        "z_e_phi_is_an_energy_in_gev": sp.simplify(shift - sp.Rational(3, 2) * gev) == 0,
        "cholis_R_over_R0_dimensionless": not x_dim.has(u.Quantity),
        "cholis_B_over_4nT_dimensionless": not g_dim.has(u.Quantity),
        "cholis_alpha_over_half_pi_dimensionless": not f_dim.has(u.Quantity),
    }


def derive() -> dict:
    f = corti_transition()
    df = sp.diff(f, T)
    t = (T - t_low) / (t_high - t_low)
    checks = {}
    checks["corti_f_at_T_L_is_phi_L"] = sp.simplify(f.subs(T, t_low) - phi_low) == 0
    checks["corti_f_at_T_H_is_phi_H"] = sp.simplify(f.subs(T, t_high) - phi_high) == 0
    checks["corti_zero_derivative_at_T_L"] = sp.simplify(df.subs(T, t_low)) == 0
    checks["corti_zero_derivative_at_T_H"] = sp.simplify(df.subs(T, t_high)) == 0
    checks["corti_derivative_6_dphi_t_1_minus_t_over_dT"] = sp.simplify(
        df - 6 * (phi_high - phi_low) * t * (1 - t) / (t_high - t_low)) == 0
    checks["corti_equal_potentials_is_the_force_field"] = sp.simplify(f.subs(phi_high, phi_low) - phi_low) == 0
    checks["corti_cubic_is_the_unique_one_with_these_four_conditions"] = _cubic_unique()
    checks["corti_T_L_below_T_H"] = bool(CORTI_T_LOW < CORTI_T_HIGH)
    ff = phi0 * B / 4
    phi = cholis_phi()
    checks["cholis_qA_positive_is_the_force_field"] = sp.simplify(phi.subs(H, 0) - ff) == 0
    checks["cholis_phi1_zero_is_the_force_field"] = sp.simplify(phi.subs(phi1, 0) - ff) == 0
    checks["cholis_flat_current_sheet_is_the_force_field"] = sp.simplify(phi.subs(alpha, 0) - ff) == 0
    checks["cholis_rigidity_dependence_only_through_R_over_R0"] = sp.simplify(
        drift_shape(R, R0, sp.Symbol("b", positive=True)) - drift_shape(1000 * R, 1000 * R0,
                                                                         sp.Symbol("b", positive=True))) == 0
    drift = sp.simplify(phi.subs(H, 1) - ff)
    lead = sp.limit(drift * R, R, sp.oo)
    checks["cholis_large_R_drift_falls_as_R0_over_R"] = sp.simplify(
        lead - phi1 * (B / 4) * (alpha / (sp.pi / 2)) ** 4 * R0) == 0
    checks["cholis_drift_vanishes_as_R_to_infinity"] = sp.limit(drift, R, sp.oo) == 0
    small = sp.limit(drift * R ** 3 * beta_of(R, Z, m), R, 0)
    checks["cholis_small_R_drift_grows_as_R0_cubed_over_beta_R_cubed"] = sp.simplify(
        small - phi1 * (B / 4) * (alpha / (sp.pi / 2)) ** 4 * R0 ** 3) == 0
    checks["cholis_beta_is_p_over_E_of_the_nucleus"] = sp.simplify(
        beta_of(R, Z, m) - (Z * R) / sp.sqrt((Z * R) ** 2 + m ** 2)) == 0
    pg, dg = sp.symbols("phi_gv drift_gv", nonnegative=True)
    per_period = pg + dg * H * drift_shape(R, R0, beta_of(R, Z, m))
    checks["per_period_form_equals_eq_12"] = sp.simplify(
        per_period.subs({pg: phi0 * B / 4, dg: phi1 * (B / 4) * (alpha / (sp.pi / 2)) ** 4}) - phi) == 0
    checks["per_period_zero_drift_is_the_force_field"] = sp.simplify(per_period.subs(dg, 0) - pg) == 0
    # rigidity_side lis (review F1): T_LIS = T + Z Phi(R(T_LIS)) has one root because Phi falls with R
    slope = sp.simplify(sp.diff(drift_shape(R, R0, beta_of(R, Z, m)), R))
    checks["cholis_drift_shape_falls_with_R_so_the_lis_reading_has_one_root"] = bool(slope.is_negative)
    checks.update(unit_checks())
    return {
        "label": f"theory:heliospheric-modulation modulation model library, M1 (SymPy {sp.__version__})",
        "status": "analytic-derivation",
        "assumptions": [
            "every model is the force field (derive.py) with phi replaced by phi_eff at the TOA point",
            "Corti 2016 Eq. (7): T the TOA kinetic energy of the nucleus (their Eq. (1)); T_L = 0.125 GeV, T_H = 4.65 GeV",
            "Cholis 2016 Eq. (12): R and beta at TOA or at the LIS (rigidity_side, model alternatives), beta = p / E of "
            "the nucleus, H(-qA) in {0, 1}",
            "units: phi in GV, |Z| e phi in GeV (e = 1), |B| in nT, alpha in rad (tilt_deg / 90 = alpha / (pi/2))"],
        "results": {
            "corti_phi_transition": sp.sstr(f),
            "corti_phi_derivative": sp.sstr(sp.factor(df)),
            "corti_fixed_gev": {"T_L": float(CORTI_T_LOW), "T_H": float(CORTI_T_HIGH)},
            "cholis_phi": sp.sstr(phi),
            "cholis_large_R_drift": sp.sstr(sp.simplify(lead / R)),
            "per_period_phi": sp.sstr(per_period),
            "cholis_drift_shape_slope": sp.sstr(slope)},
        "checks": {k: bool(v) for k, v in checks.items()},
    }


def _cubic_unique() -> bool:
    """The cubic with f(T_L) = phi_L, f(T_H) = phi_H and zero derivative at both ends is unique and is Eq. (7)'s."""
    c = sp.symbols("c0:4")
    s = sp.symbols("s")   # s = t
    poly = sum(ci * s ** i for i, ci in enumerate(c))
    sol = sp.solve([poly.subs(s, 0) - phi_low, poly.subs(s, 1) - phi_high, sp.diff(poly, s).subs(s, 0),
                    sp.diff(poly, s).subs(s, 1)], c, dict=True)
    return len(sol) == 1 and sp.simplify(poly.subs(sol[0]) - (phi_low + (phi_high - phi_low) * s ** 2 * (3 - 2 * s))) == 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=None, help="write the derivation JSON here")
    opts = ap.parse_args(argv)
    out = derive()
    text = json.dumps(out, indent=1) + "\n"
    if opts.out:
        opts.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if all(out["checks"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
