#!/usr/bin/env python3
"""Tracker momentum and impact-parameter resolution for a stated layout, and the layouts that meet a requirement (D14).

Purpose: the design-level numbers of a tracking system from its layer positions, point resolution, field and
material, with the approximation each one uses stated. See "Detector design principles" in
<plugin root>/skills/hep-detector/references/detector-design-principles.md and the formulas in
<plugin root>/skills/hep-detector/references/tracking-and-vertexing.md.

Method:
- momentum, intrinsic term: the exact weighted least-squares fit of a parabola y = a + b x + c x^2 to the given
  layer positions, each with its own point resolution (curvature k = 2c, var(k) = 4 (X^T W X)^-1_cc, W =
  1/sigma_i^2; the positions are centred on their weighted mean and scaled by half their span first, so the result
  does not depend on the coordinate origin; solved by an orthogonal factorisation, and refused as ill-conditioned,
  exit 2, when a fit column keeps at most rho = 1e-8 of its norm after removing the earlier ones (for u^2: after
  removing 1 and u): nearly coincident positions, for example a middle layer within 7e-9 of the span of an outer one,
  or two very precise layers among coarse ones, where the resolution ratio at the edge depends on where they sit
  (the first two of an even layout: about 5.7e8 for three layers to 6.8e9 for six; the outer pair: about 7e7 for three
  layers to 1.7e8 for twelve); one precise layer among coarse ones was not refused at any ratio tried, up to 1e14;
  accepted results carry a relative rounding error of about eps / rho (eps = 2.2e-16 the double precision): up to
  about 2e-8 at the limit, about 1e-13 or less for rho >= 1e-3, the usual case; a point resolution whose 1/sigma^2
  is not a positive finite double (sigma outside about 1e-154 m to 1e154 m), or whose sum over the layers exceeds the
  double maximum (three equal layers below about 1.3e-154 m), is rejected, and so, exit 2, is a derived value that
  overflows a double (e.g. one precise layer among layers near 1e149 m) or a denominator that underflows to zero
  (e.g. lever arm below about 1e-162 m, beta or z B near the smallest double)); sigma(p_T)/p_T =
  sigma_k p_T / (0.299792458 z B) with p_T in GeV/c, B in T, lengths in m. The Gluckstern approximation sigma_k = (sigma_x/L^2) sqrt(720/(N+4)) (N equally spaced
  points over L) is reported for comparison, with the variance ratio exact/Gluckstern; for N = 3 the
  exact coefficient is 8 sqrt(3/2);
- momentum, scattering term: the PDG fit form 0.016 GeV/c / (0.299792458 beta B L) sqrt(x/X0), independent of z
  (PDG RPP, "Passage of particles through matter" / "Particle detectors at accelerators", as quoted in
  tracking-and-vertexing.md). multiple_scattering.py and toy_spectrometer.py use the Highland constant 0.0136 GeV
  without its log factor; the two terms differ by the factor 0.016 / 0.0136;
- MDR: the p_T where the intrinsic term reaches 100% (0.299792458 z B / sigma_k), and where the total does;
- impact: sigma_d0 = a (+) b / (p sin^(3/2) theta) in the transverse plane;
- scan: N equally spaced layers over each lever arm L, every combination of --n-layers and --lever-arm-m, the total
  sigma(p_T)/p_T at --pt with x/X0 = N x (per layer), against --max-relative-resolution.
Assumptions and validity: uniform field over the lever arm, track at lambda = 0 (p = p_T), Gaussian point errors,
material spread uniformly along the track; a design estimate, not a track fit. No experiment defaults: every
physical input is required (beta from --beta or --mass-gev; the lever arm defaults to the span of the positions,
and the default is reported).

Usage:
  tracker_resolution.py momentum --positions-m Z ... --point-resolution-um S [S ...] --field-tesla B
      --x-over-x0 X --charge Z (--beta B | --mass-gev M) --pt P [P ...] [--lever-arm-m L]
  tracker_resolution.py impact --a-um A --b-um-gev B --p-gev P [P ...] --theta-deg T
  tracker_resolution.py scan --n-layers N ... --lever-arm-m L ... --point-resolution-um S --field-tesla B
      --x-over-x0-per-layer X --charge Z (--beta B | --mass-gev M) --pt P --max-relative-resolution R
  every subcommand takes --status LABEL (default unvalidated), echoed as status_label.
Output JSON: status (ok, rejected), status_label, inputs, defaults_used, label "[General method]" and the results.
Exit codes: 0 ok; 2 invalid input or a missing required input (status rejected). Standard library only.
"""
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import json
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True  # importing core leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core import constants  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402
from core import repro  # noqa: E402

LABEL = "[General method]"
K_FIELD = constants.constant("speed_of_light").value * 1e-9  # GeV/c per (T m): p_T = K z B R
PDG_MS = 0.016  # GeV/c, the PDG coefficient of the scattering term of a curvature fit
HIGHLAND = 0.0136  # GeV, the Highland constant without its log factor (multiple_scattering.py)


class InputError(ValueError):
    """Invalid or missing input (status rejected, exit 2)."""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=2))
        self.print_usage(sys.stderr)
        self.exit(exit_code("rejected"), f"{self.prog}: error: {message}\n")


def _pos(x, name):
    if not math.isfinite(x) or x <= 0:
        raise InputError(f"{name} must be a finite number > 0")
    return x


def _quotient(numerator, denominator, what):
    """numerator / denominator, refused (InputError) when the denominator is zero: inputs at the edge of the
    floating-point range can make a product of positive numbers underflow to 0. Otherwise exactly numerator /
    denominator."""
    if denominator == 0.0:
        raise InputError(f"{what} cannot be computed: its denominator underflows to zero (inputs at the edge of the "
                         "floating-point range); no result is given")
    return numerator / denominator


CONDITION_LIMIT = 1e-8  # smallest kept fraction of a fit column's norm (Gram-Schmidt); results lose about eps / it


def _gram_schmidt_last_norm(columns):
    """Orthogonalise the columns in order (modified Gram-Schmidt, each column twice) and return the norm of the last
    column's part that the earlier columns do not explain, R_nn of the thin QR factorisation. Each column must keep
    more than CONDITION_LIMIT of its norm, else the fit is refused as ill-conditioned: the test is scale-free (a ratio
    of norms of the same column), so it does not depend on the units, the overall weight or the coordinate origin."""
    basis, kept = [], 0.0
    for column in columns:
        norm = math.sqrt(math.fsum(value * value for value in column))
        if not norm > 0.0:  # only reachable when weights underflow; curvature_sigma rejects those first
            raise InputError("a fit column vanishes: the point resolutions are outside the floating-point range of "
                             "the fit")
        rest = list(column)
        for _ in range(2):  # a second pass restores orthogonality lost to rounding ("twice is enough")
            for unit in basis:
                projection = math.fsum(a * b for a, b in zip(unit, rest))
                rest = [a - projection * b for a, b in zip(rest, unit)]
        kept = math.sqrt(math.fsum(value * value for value in rest))
        if not kept > CONDITION_LIMIT * norm:
            raise InputError(
                "the curvature fit is ill-conditioned: the layers barely constrain a curvature beyond a straight line "
                f"(kept fraction {kept / norm:.3g} of the fit column, limit {CONDITION_LIMIT:g}); positions nearly "
                "coincident, or point resolutions so different that the curvature rests on layers with negligible "
                "weight (two very precise layers among coarse ones)")
        basis.append([value / kept for value in rest])
    return kept


def curvature_sigma(positions, sigmas_m):
    """sigma of k = 2c from the weighted least-squares parabola fit. The positions are centred on their weighted mean
    m and scaled by half their span h (u = (x - m) / h, y = a + b u + c_u u^2, k = 2 c_u / h^2), so the result does
    not depend on where the coordinate origin is: PDG eq. (35.69) is written with covariances about the weighted mean.
    The fit is solved by an orthogonal (QR) factorisation of the weighted design matrix rows sqrt(w_i / sum w) (1, u_i,
    u_i^2), whose rounding error grows as the condition number, not its square as with the normal matrix:
    var(c_u) = 1 / (R_33^2 sum w)."""
    if len(positions) < 3 or len(set(positions)) < 3:
        raise InputError("give at least three distinct layer positions")
    ws = [1.0 / (sg * sg) if sg * sg > 0.0 else math.inf for sg in sigmas_m]
    try:  # math.fsum raises OverflowError (it does not return inf) when finite terms sum beyond the double maximum
        wsum = math.fsum(ws) if all(0.0 < w < math.inf for w in ws) else math.inf
        mean = math.fsum(w * x for w, x in zip(ws, positions)) / wsum if wsum < math.inf else math.inf
    except OverflowError:
        wsum = mean = math.inf
    if not wsum < math.inf:
        raise InputError("a point resolution is outside the floating-point range of the fit: 1/sigma^2 must be a "
                         "positive finite double (sigma between about 1e-154 m and 1e154 m, sum of 1/sigma^2 finite)")
    if not math.isfinite(mean):  # V-H-E2-OVF-4: the resolutions are fine here; the positions overflow the mean
        raise InputError("a layer position is outside the floating-point range of the fit: the 1/sigma^2-weighted "
                         "mean of the positions is not a finite double")
    half = (max(positions) - min(positions)) / 2.0
    roots = [math.sqrt(w / wsum) for w in ws]
    us = [(x - mean) / half for x in positions]
    r33 = _gram_schmidt_last_norm([roots, [r * u for r, u in zip(roots, us)], [r * u * u for r, u in zip(roots, us)]])
    return _quotient(2.0, r33 * math.sqrt(wsum) * half * half, "the curvature error (positions or resolutions)")


def _beta(args, p):
    if args.beta is not None:
        if not 0 < args.beta <= 1:
            raise InputError("--beta must be in (0, 1]")
        return args.beta
    m = _pos(args.mass_gev, "--mass-gev")
    return p / math.hypot(p, m)


def _need_beta(args):
    if (args.beta is None) == (args.mass_gev is None):
        raise InputError("give exactly one of --beta or --mass-gev")


def momentum(args, defaults):
    _need_beta(args)
    n_in = len(args.positions_m)
    if len(args.point_resolution_um) not in (1, n_in):
        raise InputError("--point-resolution-um takes one value or one per position")
    sig_in = [_pos(s, "--point-resolution-um") * 1e-6 for s in args.point_resolution_um] * (n_in if len(args.point_resolution_um) == 1 else 1)
    pairs = sorted(zip(args.positions_m, sig_in))  # each resolution stays with its own position (PDG eq. 35.69)
    z = [p for p, _ in pairs]
    sig = [s for _, s in pairs]
    b, x0, q = _pos(args.field_tesla, "--field-tesla"), args.x_over_x0, abs(args.charge)
    if x0 < 0 or q == 0:
        raise InputError("--x-over-x0 must be >= 0 and --charge nonzero")
    span = z[-1] - z[0]
    if args.lever_arm_m is None:
        defaults.append("lever_arm_m: the span of the positions")
    lever = _pos(args.lever_arm_m if args.lever_arm_m is not None else span, "lever arm")
    sk = curvature_sigma(z, sig)
    try:
        return _momentum_results(args, z, sig, sk, lever, q, b, x0)
    except OverflowError:
        raise InputError("a derived result is outside the floating-point range: the point resolutions (or the lever "
                         "arm or field) span so many orders of magnitude that a value such as the exact/Gluckstern "
                         "variance ratio overflows a double; no result is given") from None


def _momentum_results(args, z, sig, sk, lever, q, b, x0):
    n = len(z)
    sig_eff = (sum(1 / s ** 2 for s in sig) / n) ** -0.5
    g_coef = math.sqrt(720.0 / (n + 4))
    sk_g = _quotient(sig_eff * g_coef, lever ** 2, "the Gluckstern curvature error (lever arm squared)")
    bend = K_FIELD * q * b
    if bend == 0.0:
        raise InputError("0.299792458 z B underflows to zero (--charge times --field-tesla at the edge of the "
                         "floating-point range); no result is given")
    intrinsic = {"sigma_curvature_per_m": sk, "exact_coefficient": sk * lever ** 2 / sig_eff,
                 "gluckstern_coefficient": g_coef, "gluckstern_sigma_curvature_per_m": sk_g,
                 "exact_over_gluckstern_variance": _quotient(sk, sk_g, "the exact/Gluckstern variance ratio") ** 2,
                 "slope_per_gev": sk / bend, "gluckstern_slope_per_gev": sk_g / bend,
                 "note": "Gluckstern assumes N equally spaced points over the lever arm; the exact fit uses the given positions"}
    points = []
    for p in args.pt:
        p = _pos(p, "--pt")
        beta = _beta(args, p)
        intr = sk * p / bend
        ms = _quotient(PDG_MS * math.sqrt(x0), K_FIELD * beta * b * lever,
                       "the scattering term (beta, field and lever arm)")
        points.append({"pt_gev": p, "beta": beta, "intrinsic_relative": intr, "scattering_relative": ms,
                       "scattering_relative_highland": ms * HIGHLAND / PDG_MS, "total_relative": math.hypot(intr, ms)})
    mdr = _quotient(bend, sk, "the maximum detectable rigidity (curvature error)")
    ms1 = _quotient(PDG_MS * math.sqrt(x0), K_FIELD * b * lever, "the scattering term (field and lever arm)")  # beta = 1
    return {"n_layers": n, "lever_arm_m": lever, "intrinsic": intrinsic, "points": points,
            "mdr_intrinsic_gev": mdr, "mdr_total_gev_beta1": (math.sqrt(1 - ms1 ** 2) * mdr if ms1 < 1 else None),
            "scattering_convention": "PDG 0.016 GeV/c; the Highland form (0.0136 GeV) is scattering_relative_highland"}


def impact(args, defaults):
    a, b = args.a_um, args.b_um_gev
    if a is None or b is None or args.theta_deg is None:
        raise InputError("--a-um, --b-um-gev and --theta-deg are required")
    th = math.radians(args.theta_deg)
    if not 0 < th < math.pi:
        raise InputError("--theta-deg must be in (0, 180)")
    rows = [{"p_gev": p, "sigma_d0_um": math.hypot(a, _quotient(b, _pos(p, "--p-gev") * math.sin(th) ** 1.5,
                                                                "the impact-parameter scattering term (p sin^(3/2) theta)"))}
            for p in args.p_gev]
    return {"form": "sigma_d0 = a (+) b / (p sin^(3/2) theta)", "points": rows}


def scan(args, defaults):
    _need_beta(args)
    b, req, p = _pos(args.field_tesla, "--field-tesla"), _pos(args.max_relative_resolution, "--max-relative-resolution"), _pos(args.pt, "--pt")
    sig = _pos(args.point_resolution_um, "--point-resolution-um") * 1e-6
    beta, q = _beta(args, p), abs(args.charge)
    if q == 0 or args.x_over_x0_per_layer < 0:
        raise InputError("--charge nonzero and --x-over-x0-per-layer >= 0")
    grid, best = [], {}
    for n in args.n_layers:
        if n < 3:
            raise InputError("--n-layers values must be >= 3")
        for lever in args.lever_arm_m:
            lever = _pos(lever, "--lever-arm-m")
            z = [lever * i / (n - 1) for i in range(n)]
            sk = curvature_sigma(z, [sig] * n)
            intr = _quotient(sk * p, K_FIELD * q * b, "the intrinsic term (0.299792458 z B)")
            ms = _quotient(PDG_MS * math.sqrt(n * args.x_over_x0_per_layer), K_FIELD * beta * b * lever,
                           "the scattering term (beta, field and lever arm)")
            tot = math.hypot(intr, ms)
            grid.append({"n_layers": n, "lever_arm_m": lever, "intrinsic_relative": intr, "scattering_relative": ms,
                         "total_relative": tot, "meets": tot <= req})
            if tot <= req and (str(n) not in best or lever < best[str(n)]):
                best[str(n)] = lever
    return {"requirement": f"sigma(p_T)/p_T <= {req} at p_T = {p} GeV/c", "grid": grid,
            "minimal_lever_arm_m": {str(n): best.get(str(n)) for n in args.n_layers}}


def main(argv=None):
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    m = sub.add_parser("momentum", help="momentum resolution of a given layout")
    m.add_argument("--positions-m", type=float, nargs="+", required=True)
    m.add_argument("--point-resolution-um", type=float, nargs="+", required=True)
    m.add_argument("--field-tesla", type=float, required=True)
    m.add_argument("--x-over-x0", type=float, required=True, help="total material along the track, x/X0")
    m.add_argument("--charge", type=float, required=True)
    m.add_argument("--beta", type=float)
    m.add_argument("--mass-gev", type=float)
    m.add_argument("--pt", type=float, nargs="+", required=True)
    m.add_argument("--lever-arm-m", type=float, help="default: the span of the positions (reported)")
    i = sub.add_parser("impact", help="impact-parameter resolution a (+) b/(p sin^1.5 theta)")
    i.add_argument("--a-um", type=float, required=True)
    i.add_argument("--b-um-gev", type=float, required=True)
    i.add_argument("--p-gev", type=float, nargs="+", required=True)
    i.add_argument("--theta-deg", type=float, required=True)
    s = sub.add_parser("scan", help="layouts that meet a momentum-resolution requirement")
    s.add_argument("--n-layers", type=int, nargs="+", required=True)
    s.add_argument("--lever-arm-m", type=float, nargs="+", required=True)
    s.add_argument("--point-resolution-um", type=float, required=True)
    s.add_argument("--field-tesla", type=float, required=True)
    s.add_argument("--x-over-x0-per-layer", type=float, required=True)
    s.add_argument("--charge", type=float, required=True)
    s.add_argument("--beta", type=float)
    s.add_argument("--mass-gev", type=float)
    s.add_argument("--pt", type=float, required=True)
    s.add_argument("--max-relative-resolution", type=float, required=True)
    for sp in (m, i, s):
        add_status_argument(sp)
    args = ap.parse_args(argv)
    given = {a.split("=")[0] for a in (sys.argv[1:] if argv is None else argv) if a.startswith("--")}
    defaults = ["status"] if "--status" not in given else []
    inputs = {k: v for k, v in vars(args).items() if k != "status"}
    try:
        res = {"momentum": momentum, "impact": impact, "scan": scan}[args.command](args, defaults)
        out = {"status": "ok", "status_label": args.status, "label": LABEL, "inputs": inputs,
               "defaults_used": defaults, **res}
    except InputError as exc:
        out = {"status": "rejected", "status_label": args.status, "inputs": inputs, "error": str(exc)}
    except (OverflowError, ZeroDivisionError) as exc:  # last resort; each known route has its own check above
        where = traceback.extract_tb(exc.__traceback__)[-1]
        out = {"status": "rejected", "status_label": args.status, "inputs": inputs,
               "error": f"an input is outside the floating-point range of the {args.command} calculation "
                        f"({type(exc).__name__} in {where.name}, line {where.lineno}); no result is given"}
    try:
        text = json.dumps(repro.maybe_round(out), indent=2, allow_nan=False)
    except ValueError:
        out = {"status": "rejected", "status_label": args.status, "error": "a result is not finite"}
        text = json.dumps(out, indent=2)
    print(text)
    return exit_code(out["status"])


if __name__ == "__main__":
    raise SystemExit(main())
