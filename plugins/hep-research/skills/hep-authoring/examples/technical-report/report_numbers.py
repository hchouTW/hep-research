#!/usr/bin/env python3
"""Worked example of a technical report: compute every number printed in report.tex and results-only.tex.

Usage: python3 report_numbers.py            print the numbers as JSON (the committed copy is report_numbers.json)
       python3 report_numbers.py --check    also compare with report_numbers.json, look up every number in the two LaTeX files, and
                                     compare the probabilities with the recorded output of the second program
Standard library only. The second program is not run here: its output is read from tool-output/ (commands in README.md).
Exit codes: 0 ok; 1 a check failed.
"""
from __future__ import annotations

import argparse
import cmath
import json
import math
import sys
from decimal import Decimal, getcontext
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Inputs. Parameters: Review of Particle Physics 2026, Table 14.7, second column, normal ordering, best fit.
THETA12, THETA13, THETA23, DELTA = 33.68, 8.56, 43.3, 212.0  # degrees
THETA23_UP, THETA23_DOWN = 1.0, 0.9  # degrees, one-sigma errors of THETA23
DM21, DM32, DM32_ERR = 7.49e-5, 2.438e-3, 0.021e-3  # eV^2; the larger of the two one-sigma errors of DM32
DM2 = 2.513e-3  # eV^2, DM32 + DM21 rounded; the splitting of the two-flavour formula
L_KM = 1300.0
ENERGIES = (1.0, 2.6, 4.0, 10.0)  # GeV
E_REF = 4.0
# Deliberately unfavourable values, assumed for the estimates of the neglected effects
M1_EV = 1.0  # mass of the lighter state
PACKET_M, PACKET_LONGER_M = 1e-15, 1e-14  # length of the wave packet
REGION_KM = 1.0  # extent of the region in which the neutrino is produced or detected
SPREAD = 0.10  # relative standard deviation of the energy

H, C, E_CHARGE = 6.62607015e-34, 299792458.0, 1.602176634e-19  # exact in the SI
HBARC = H / (2 * math.pi) * C / E_CHARGE  # eV m
K = 1e3 / (4e9 * HBARC)  # half phase = K dm2[eV^2] L[km] / E[GeV]


def half_phase(e_gev: float, dm2: float = DM2, l_km: float = L_KM) -> float:
    return K * dm2 * l_km / e_gev


def p2(e_gev: float, dm2: float = DM2, theta: float = THETA23) -> float:
    return math.sin(2 * math.radians(theta)) ** 2 * math.sin(half_phase(e_gev, dm2)) ** 2


def p2_amplitude(e_gev: float) -> float:
    """The same probability from the two complex amplitudes, without the trigonometric identities."""
    c, s = math.cos(math.radians(THETA23)), math.sin(math.radians(THETA23))
    return abs(-c * s + s * c * cmath.exp(-2j * half_phase(e_gev))) ** 2


def p3(e_gev: float, delta: float = DELTA, dm21: float = DM21, dm31: float = DM2) -> float:
    """Three flavours in vacuum, muon to tau; mixing matrix in the PDG parametrization."""
    s12, c12, s13, c13, s23, c23 = (f(math.radians(t)) for t in (THETA12, THETA13, THETA23) for f in (math.sin, math.cos))
    d = cmath.exp(1j * math.radians(delta))
    mu = (-s12 * c23 - c12 * s13 * s23 * d, c12 * c23 - s12 * s13 * s23 * d, c13 * s23)
    tau = (s12 * s23 - c12 * s13 * c23 * d, -c12 * s23 - s12 * s13 * c23 * d, c13 * c23)
    a = sum(complex(m).conjugate() * t * cmath.exp(-2j * half_phase(e_gev, dm))
            for m, t, dm in zip(mu, tau, (0.0, dm21, dm31)))
    return abs(a) ** 2


def averaged(e_gev: float, n: int = 4000) -> float:
    """p2 averaged over a Gaussian energy spread, midpoint rule within +-5 standard deviations."""
    num = den = 0.0
    for i in range(n):
        x = -5 + 10 * (i + 0.5) / n
        w = math.exp(-x * x / 2)
        num, den = num + w * p2(e_gev * (1 + SPREAD * x)), den + w
    return num / den


def overlap(e_gev: float, sigma_m: float) -> tuple[float, float]:
    """d^2 / 8 sigma^2 for the separation d of the packets, and the change of p2 by the damping exp(-d^2 / 8 sigma^2)."""
    d = DM2 * L_KM * 1e3 / (2 * (e_gev * 1e9) ** 2)  # m
    x = d * d / (8 * sigma_m ** 2)
    amplitude = math.sin(2 * math.radians(THETA23)) ** 2 / 2
    return x, amplitude * abs(math.cos(2 * half_phase(e_gev))) * -math.expm1(-x)


def location(e_gev: float) -> tuple[float, float]:
    """Phase 2 pi REGION_KM / oscillation length, and the change of p2 to first order in it."""
    dphi = 2 * half_phase(e_gev) * REGION_KM / L_KM
    return dphi, math.sin(2 * math.radians(THETA23)) ** 2 / 2 * abs(math.sin(2 * half_phase(e_gev))) * dphi


def p3_above_p2() -> tuple[float, float, float, float]:
    """Lower and upper end of the energy range between 1 and 2.6 GeV with p3 > p2, and the largest excess and its energy."""
    grid = [1 + 0.001 * i for i in range(1601)]
    above = [e for e in grid if p3(e) > p2(e)]
    top = max(grid, key=lambda e: p3(e) - p2(e))
    return above[0], above[-1], p3(top) - p2(top), top


def phase_choices() -> float:
    """Largest relative difference from dm2 L / 2E of the exact phase E t - p L, for equal momenta (t = L / mean
    velocity), equal energies, and equal momenta with t = L; masses M1_EV and sqrt(M1_EV^2 + DM2)."""
    getcontext().prec = 80
    m1, m2, e = Decimal(M1_EV) ** 2, Decimal(M1_EV) ** 2 + Decimal(str(DM2)), Decimal(E_REF) * 10 ** 9
    std = Decimal(str(DM2)) / (2 * e)  # per unit length
    e1, e2 = (e * e + m1).sqrt(), (e * e + m2).sqrt()
    p1, q2 = (e * e - m1).sqrt(), (e * e - m2).sqrt()
    phases = ((e2 - e1) * (e1 + e2) / (2 * e), p1 - q2, e2 - e1)
    return float(max(abs(p / std - 1) for p in phases))


def sci(x: float, digits: int) -> str:
    m, e = f"{x:.{digits}e}".split("e")
    return rf"{m}\times10^{{{int(e)}}}"


def numbers() -> dict:
    x, p, e_ev, l_m = half_phase(E_REF), p2(E_REF), E_REF * 1e9, L_KM * 1e3
    sep = DM2 * l_m / (2 * e_ev ** 2)  # m
    low, high, excess, at = p3_above_p2()
    scan, scan1 = ([p3(e, delta=float(d)) for d in range(360)] for e in (E_REF, 1.0))
    out = {
        "hbar_c_eV_m": sci(HBARC, 6), "k": f"{K:.5f}", "sin2_2theta": f"{math.sin(2 * math.radians(THETA23)) ** 2:.4f}",
        "e_first_maximum": f"{2 * K * DM2 * L_KM / math.pi:.2f}", "e_first_maximum_p3": f"{max(range(2000, 3500), key=lambda e: p3(e / 1000)) / 1000:.2f}", "l_osc_km": f"{math.pi * E_REF / (K * DM2):.0f}",
        "p2_dm2_1sigma": f"{(p2(E_REF, DM2 + DM32_ERR) - p2(E_REF, DM2 - DM32_ERR)) / 2:.3f}",
        "p2_with_dm32": f"{p2(E_REF, DM32):.3f}",
        "mass_correction": sci(M1_EV ** 2 / (2 * e_ev ** 2), 0), "phase_choices": sci(phase_choices(), 0),
        "separation_m": sci(sep, 1), "packet_exponent": sci(overlap(E_REF, PACKET_M)[0], 0), "packet_dp": sci(overlap(E_REF, PACKET_M)[1], 0),
        "packet_exponent_1GeV": f"{overlap(1.0, PACKET_M)[0]:.2f}", "packet_dp_1GeV": f"{overlap(1.0, PACKET_M)[1]:.3f}",
        "packet_dp_1GeV_two_digits": f"{overlap(1.0, PACKET_M)[1]:.2f}",
        "packet_longer_dp_1GeV": f"{overlap(1.0, PACKET_LONGER_M)[1]:.4f}",
        "region_phase": sci(location(E_REF)[0], 1), "region_dp": sci(location(E_REF)[1], 0),
        "region_dp_1GeV": f"{location(1.0)[1]:.3f}",
        "p2_theta_up": f"{p2(E_REF, theta=THETA23 + THETA23_UP) - p:.3f}",
        "p2_theta_down": f"{p - p2(E_REF, theta=THETA23 - THETA23_DOWN):.3f}",
        "p3_above_from": f"{low:.1f}", "p3_above_to": f"{high:.1f}", "p3_excess": f"{excess:.2f}", "p3_excess_at": f"{at:.2f}",
        "average_ref": f"{averaged(E_REF):.3f}", "average_1GeV": f"{averaged(1.0):.3f}",
        "cos4_theta13": f"{math.cos(math.radians(THETA13)) ** 4:.4f}",
        "p3_dm21_zero": f"{p3(E_REF, dm21=0.0):.3f}",
        "p3_delta_min": f"{min(scan):.3f}", "p3_delta_max": f"{max(scan):.3f}",
        "p3_delta_min_1GeV": f"{min(scan1):.3f}", "p3_delta_max_1GeV": f"{max(scan1):.3f}",
        "p3_minus_p2_percent": f"{100 * (1 - p3(E_REF) / p):.1f}",
        "p2_two_digits": f"{p:.2f}", "p2_three_digits": f"{p:.3f}", "p3_two_digits": f"{p3(E_REF):.2f}",
    }
    for e in ENERGIES:
        out[f"E={e:g}"] = {"half_phase": f"{half_phase(e):.4f}", "p2": f"{p2(e):.6f}", "p3": f"{p3(e):.3f}",
                           "p2_minus_p3": f"{p2(e) - p3(e):.3f}"}
    return out


def check(now: dict) -> list[str]:
    bad = [] if json.loads((HERE / "report_numbers.json").read_text(encoding="utf-8")) == now else ["report_numbers.json is not current"]
    report, short = ((HERE / f).read_text(encoding="utf-8") for f in ("report.tex", "results-only.tex"))
    for name, value in now.items():
        for part, text in (value.items() if isinstance(value, dict) else [("", value)]):
            if text not in report:
                bad.append(f"report.tex: {name} {part} = {text} not found")
            if (part or name in ("p2_two_digits", "p3_two_digits")) and part != "half_phase" and text not in short:
                bad.append(f"results-only.tex: {name} {part} = {text} not found")
    for e in ENERGIES:
        rec = json.loads((HERE / "tool-output" / f"E{e:g}GeV.json").read_text(encoding="utf-8"))
        want = {"theta12": 0.0, "theta13": 0.0, "theta23": THETA23, "dm21": 0.0, "dm31": DM2, "baseline_km": L_KM,
                "energy_gev": e, "vacuum": True, "antineutrino": False, "angle_unit": "deg"}
        if any(rec["inputs"][k] != v for k, v in want.items()):
            bad.append(f"E = {e:g} GeV: the recorded run has other inputs")
        diffs = (abs(rec["probabilities"]["mu"]["tau"] - p2(e)), abs(p2_amplitude(e) - p2(e)))
        print(f"E = {e:g} GeV: difference from the second program {diffs[0]:.1e}, from the amplitudes {diffs[1]:.1e}",
              file=sys.stderr)
        if max(diffs) > 1e-12:
            bad.append(f"E = {e:g} GeV: probabilities differ by more than 1e-12")
    rec = json.loads((HERE / "tool-output" / "E4GeV-three-flavours.json").read_text(encoding="utf-8"))
    want = {"theta12": THETA12, "theta13": THETA13, "theta23": THETA23, "delta_cp": DELTA, "dm21": DM21, "dm31": DM2,
            "baseline_km": L_KM, "energy_gev": E_REF, "vacuum": True, "antineutrino": False, "angle_unit": "deg"}
    if any(rec["inputs"][k] != v for k, v in want.items()):
        bad.append("three flavours: the recorded run has other inputs")
    diff = abs(rec["probabilities"]["mu"]["tau"] - p3(E_REF))
    print(f"three flavours, E = {E_REF:g} GeV: difference from the second program {diff:.1e}", file=sys.stderr)
    if diff > 1e-12:
        bad.append("three flavours: probabilities differ by more than 1e-12")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    now = numbers()
    if not a.check:
        print(json.dumps(now, indent=1))
        return 0
    bad = check(now)
    print("\n".join(bad) if bad else "all checks passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
