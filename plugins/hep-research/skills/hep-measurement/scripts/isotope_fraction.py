#!/usr/bin/env python3
"""Isotope fractions per rigidity bin from mass (or 1/beta) templates built from a resolution model (M8).

Purpose: separating isotopes of one element needs a mass, m = Z R sqrt(1/beta^2 - 1), from rigidity and velocity;
the mass resolution, (sigma_m/m)^2 = (sigma_R/R)^2 + gamma^4 (sigma_beta/beta)^2, grows as gamma^2 when beta -> 1, so
the separation has a limited energy range set by the resolution (see
<plugin root>/skills/hep-measurement/references/correction-chain.md, "Nuclei and isotopes").

Method:
- templates: for each rigidity bin and isotope, seeded MC (NumPy PCG64): R drawn from a power law within the bin,
  beta_true from R, Z and the nuclear mass (core/constants: AME2020 atomic mass minus Z electrons, or a stated
  mass); measured R with a Gaussian relative resolution, measured beta with a Gaussian core plus an optional wider
  tail (fraction, scale); events outside the declared beta range of the velocity detector are dropped; the variable
  (mass or 1/beta) is histogrammed. Optional background templates are added as given;
- fit: the data histogram of each bin is fitted with the isotope (and background) templates by the extended Poisson
  likelihood with the full Barlow-Beeston treatment of the finite template statistics (core/stats/template_fit.py,
  at most 6 templates and 60 bins). The generated MC count normalizes each template, so a yield is an arriving
  (generated-equivalent) count and the fractions f_i = Y_i / sum Y are of the isotopes arriving in the bin, corrected
  for the beta-range acceptance. Errors from the fit covariance (delta method);
- identifiability (hep-statistics R7b): in a bin whose fit outcome is converged-at-boundary or covariance-warning the
  Hessian cannot judge the fractions, so each fraction is profile-scanned over [0, 1] (21 points, the other yields
  refitted; core/stats/fit_diagnostics.py profile_scan): a profile that rises by less than 0.5 means not identified
  (value and error null, "identified": false, the scan in "identifiability" is the result); otherwise the 68.27%
  profile interval ("profile_interval_68", each end located on the profile by bisection between the bracketing grid
  points) replaces the Hessian error. The scan is inconclusive ("identified": null, the Hessian error kept, a warning)
  when its lowest point lies above the best fit by more than fit_diagnostics.DNLL_TOL (the inner fits did not reach
  the profile; the best-fit fraction is a grid point), an end of its interval cannot be located, or its interval does
  not contain the fitted fraction;
- diagnostics: the Bhattacharyya overlap of each pair of normalized templates, and for each declared resolution
  nuisance the shift of every fraction when the parameter moves by +-1 sigma (templates rebuilt with the same seed);
- MC-only templates whose tails were not validated on data (tails_validated_on_data false or missing) label the
  output unvalidated whatever --status says.
Output also carries "composition_table": the fractions in the {"kind": "table", ...} composition format of
skills/hep-measurement/scripts/spectrum_transform.py (M7), and the per-bin yields for a species-migration fit
(skills/hep-detector/scripts/species_response.py).

Configuration JSON: {"variable": "mass"|"inverse_beta", "charge": Z, "isotopes": [{"name": "7Be", "mass_gev"?}],
  "rigidity_edges": [...], "rigidity_spectrum_index": g, "resolution": {"sigma_r_rel", "sigma_beta",
  "beta_tail"?: {"fraction", "scale"}, "beta_range": [lo, hi]}, "variable_edges": [...], "variable_unit"?,
  "mc_events_per_isotope": N, "tails_validated_on_data": bool, "nuisances"?: [{"name", "parameter", "relative_uncertainty"}],
  "backgrounds"?: {NAME: [[counts per variable bin] per rigidity bin]}}
Data JSON: {"bins": [[counts per variable bin] per rigidity bin]}.
Usage:
  isotope_fraction.py fit --config CFG.json --data DATA.json --seed N [--no-nuisances] [--status LABEL]
  isotope_fraction.py templates --config CFG.json --seed N [--status LABEL]
  isotope_fraction.py resolution --sigma-r-rel S --sigma-beta S --beta B [B ...] [--status LABEL]
Output JSON: status (ok, failed, rejected, missing-dependency), status_label, inputs, defaults_used, warnings, and
the result. Exit codes: 0 ok; 1 a fit failed; 2 bad input; 3 NumPy missing (fit, templates).
"""
from __future__ import annotations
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
from pathlib import Path

sys.dont_write_bytecode = True  # importing core leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core import constants  # noqa: E402
from core.stats import template_fit  # noqa: E402
from core.stats import fit_diagnostics  # noqa: E402  (identifiability profile scan; hep-statistics R7b)
from core.status import add_status_argument, exit_code  # noqa: E402

LABEL = "[General method]"
VARIABLES = ("mass", "inverse_beta")


class InputError(ValueError):
    pass


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _num(x, where: str, lo: float | None = None, hi: float | None = None, strict: bool = False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise InputError(f"{where}: {x!r} is not a finite number")
    if lo is not None and (x < lo or (strict and x == lo)):
        raise InputError(f"{where}: must be {'>' if strict else '>='} {lo}")
    if hi is not None and x > hi:
        raise InputError(f"{where}: must be <= {hi}")
    return float(x)


def sigma_m_over_m(sigma_r_rel: float, sigma_beta: float, beta: float) -> float:
    """(sigma_m/m)^2 = (sigma_R/R)^2 + gamma^4 (sigma_beta/beta)^2."""
    g2 = 1.0 / (1.0 - beta * beta)
    return math.sqrt(sigma_r_rel ** 2 + (g2 * sigma_beta / beta) ** 2)


def isotope_masses(cfg: dict) -> dict:
    z = int(_num(cfg.get("charge"), "charge", 1))
    out = {}
    for iso in cfg.get("isotopes") or []:
        name = iso.get("name")
        if "mass_gev" in iso:
            out[name] = (_num(iso["mass_gev"], f"{name}.mass_gev", 0, strict=True), "stated", None)
            continue
        try:
            rec = constants.nuclide(name)
        except constants.ConstantsError as exc:
            raise InputError(f"isotope {name!r}: {exc}; give mass_gev") from None
        if rec["Z"] != z:
            raise InputError(f"isotope {name} has Z = {rec['Z']}, the config says {z}")
        out[name] = (constants.nuclear_mass_gev(rec["Z"], rec["A"]), "AME2020 via core/constants", rec["A"])
    if not 1 <= len(out) <= template_fit.MAX_TEMPLATES:
        raise InputError(f"give 1 to {template_fit.MAX_TEMPLATES} isotopes")
    return out


def check_config(cfg: dict) -> dict:
    if cfg.get("variable") not in VARIABLES:
        raise InputError(f"variable must be one of {VARIABLES}")
    edges = [_num(e, "rigidity_edges", 0, strict=True) for e in cfg.get("rigidity_edges") or []]
    vedges = [_num(e, "variable_edges") for e in cfg.get("variable_edges") or []]
    for name, e in (("rigidity_edges", edges), ("variable_edges", vedges)):
        if len(e) < 2 or any(b <= a for a, b in zip(e, e[1:])):
            raise InputError(f"{name}: at least two strictly increasing values")
    if len(vedges) - 1 > template_fit.MAX_BINS:
        raise InputError(f"at most {template_fit.MAX_BINS} variable bins")
    res = cfg.get("resolution") or {}
    _num(res.get("sigma_r_rel"), "resolution.sigma_r_rel", 0)
    _num(res.get("sigma_beta"), "resolution.sigma_beta", 0, strict=True)
    rng = res.get("beta_range")
    if not (isinstance(rng, list) and len(rng) == 2 and 0 < _num(rng[0], "beta_range") < _num(rng[1], "beta_range") <= 1):
        raise InputError("resolution.beta_range must be [lo, hi] with 0 < lo < hi <= 1")
    tail = res.get("beta_tail") or {}
    if tail:
        _num(tail.get("fraction"), "beta_tail.fraction", 0, 1)
        _num(tail.get("scale"), "beta_tail.scale", 1)
    n = _num(cfg.get("mc_events_per_isotope"), "mc_events_per_isotope", 1)
    if n != int(n) or n > 5e6:
        raise InputError("mc_events_per_isotope must be an integer up to 5e6")
    _num(cfg.get("rigidity_spectrum_index"), "rigidity_spectrum_index")
    return {"edges": edges, "vedges": vedges, "masses": isotope_masses(cfg)}


def build_templates(cfg: dict, seed: int, scale: dict | None = None) -> dict:
    import numpy as np  # optional: exit 3 in main when missing
    chk = check_config(cfg)
    res = dict(cfg["resolution"])
    for k, v in (scale or {}).items():
        res[k] = res[k] * v
    z, gidx, n = int(cfg["charge"]), float(cfg["rigidity_spectrum_index"]), int(cfg["mc_events_per_isotope"])
    tail = res.get("beta_tail") or {"fraction": 0.0, "scale": 1.0}
    lo_b, hi_b = res["beta_range"]
    rng = np.random.default_rng(seed)
    templates = []
    for k in range(len(chk["edges"]) - 1):
        r1, r2 = chk["edges"][k], chk["edges"][k + 1]
        row = {}
        for iso, (m, _src, _a) in chk["masses"].items():
            u = rng.random(n)
            if abs(gidx - 1.0) < 1e-12:
                r = r1 * (r2 / r1) ** u
            else:
                a = 1.0 - gidx
                r = (r1 ** a + u * (r2 ** a - r1 ** a)) ** (1.0 / a)
            beta = z * r / np.sqrt((z * r) ** 2 + m * m)
            rm = r * (1.0 + res["sigma_r_rel"] * rng.standard_normal(n))
            sb = np.where(rng.random(n) < tail["fraction"], res["sigma_beta"] * tail["scale"], res["sigma_beta"])
            bm = beta + sb * rng.standard_normal(n)
            keep = (bm > lo_b) & (bm < hi_b) & (rm > 0)
            if cfg["variable"] == "mass":
                x = z * rm[keep] * np.sqrt(1.0 / bm[keep] ** 2 - 1.0)
            else:
                x = 1.0 / bm[keep]
            counts, _ = np.histogram(x, bins=chk["vedges"])
            row[iso] = counts.astype(float).tolist()
        templates.append(row)
    return {"templates": templates, "generated": {iso: float(n) for iso in chk["masses"]},
            "masses": {iso: {"mass_gev": m, "source": s, "A": a} for iso, (m, s, a) in chk["masses"].items()}}


def bhattacharyya(p: list[float], q: list[float]) -> float:
    sp, sq = sum(p), sum(q)
    if sp <= 0 or sq <= 0:
        return 0.0
    return math.fsum(math.sqrt((a / sp) * (b / sq)) for a, b in zip(p, q))


def fit_bin(data: list[float], tmpl: dict, generated: dict, backgrounds: dict) -> dict:
    names = list(tmpl) + list(backgrounds)
    m = [tmpl[n] for n in tmpl] + [backgrounds[n] for n in backgrounds]
    mc = [generated[n] for n in tmpl] + [max(sum(backgrounds[n]), 1e-300) for n in backgrounds]
    for n, row in zip(names, m):
        if sum(row) <= 0:
            raise InputError(f"template {n} is empty in this bin (no MC inside the accepted beta range)")
    total = sum(data)
    start = [max(total / len(names), 1.0)] * len(names)
    y0 = template_fit._fit_yields_full(data, m, mc, "naive", start)[0]
    # the Barlow-Beeston fit from the naive point and from template_fit's further starts (a start that reaches a
    # deeper maximum replaces it, SFA-2026-063): one start can stop where a trapped naive fit left it
    # (hep-statistics R7a)
    y, cov, _, diag = template_fit._fit_bb(data, m, mc, [max(v, 1.0) for v in y0])
    iso = list(tmpl)
    s = sum(y[i] for i in range(len(iso)))
    fr = {}
    for i, name in enumerate(iso):
        val = y[i] / s if s > 0 else float("nan")
        err = None
        if cov is not None and s > 0:
            grad = [((s if j == i else 0.0) - y[i]) / s ** 2 for j in range(len(iso))]
            var = sum(grad[a] * grad[b] * cov[a][b] for a in range(len(iso)) for b in range(len(iso)))
            err = math.sqrt(var) if var > 0 else None
        fr[name] = {"value": val, "error": err}
    overlap = {f"{a}|{b}": bhattacharyya(tmpl[a], tmpl[b]) for i, a in enumerate(iso) for b in iso[i + 1:]}
    out = {"fractions": fr, "yields": {n: y[k] for k, n in enumerate(names)}, "overlap": overlap,
           "fit_outcome": diag["outcome"]}
    # one isotope: its fraction is 1 by definition (Y / Y), so there is nothing to scan (R7b step-8 review B1)
    if (diag["outcome"] not in template_fit.FAILED_OUTCOMES and diag["outcome"] != "converged" and s > 0
            and len(iso) > 1):
        # the Hessian cannot judge a fraction at its boundary or a covariance that does not separate the isotopes:
        # the profile scan of each fraction over [0, 1] decides whether it is identified (hep-statistics R7b, plan
        # section 3.7); an unidentified fraction has no point estimate (value and error null) and the scan is the result
        out.update(fraction_identifiability(data, m, mc, len(iso), iso, y))
        for name, sc in out["identifiability"]["scans"].items():
            if sc["identified"] is False:
                fr[name] = {"value": None, "error": None}
            elif sc["identified"] and sc.get("interval_68"):   # the profile interval replaces the Hessian error
                fr[name] = {"value": fr[name]["value"], "error": None, "profile_interval_68": sc["interval_68"]}
    return out


# the 68.27% profile interval's ends are located on the profile itself to this resolution in the fraction (R7b step-8
# re-review B1: a linear interpolation of Delta(-ln L) between the 0.05 grid points puts each end too close to the
# minimum, because the profile is convex there), or to CROSSING_RTOL of the end's distance from the best fit when that is
# finer: with 1e5 counts and more the whole interval of a fraction near 0 or 1 is narrower than CROSSING_XTOL
CROSSING_XTOL = 1e-5
CROSSING_RTOL = 1e-2


def _brackets(grid, dnll, level: float):
    """For each side of the profile minimum, the neighbouring grid points (outer, inner) between which the scanned
    profile first rises to level (dnll[outer] >= level > dnll[inner]), or None when that side never reaches level (the
    interval then ends at the range end). Returns (low side, high side)."""
    k0 = min(range(len(grid)), key=lambda k: dnll[k])
    lo = next(((grid[k - 1], grid[k]) for k in range(k0, 0, -1) if dnll[k - 1] >= level), None)
    hi = next(((grid[k + 1], grid[k]) for k in range(k0, len(grid) - 1) if dnll[k + 1] >= level), None)
    return lo, hi


def _profile_crossing(nll, z_start, base: float, level: float, bracket, fit, best: float):
    """The fraction where the profile -ln L rises to base + level, by bisection inside bracket = (outer, inner) to
    CROSSING_XTOL or, if finer, CROSSING_RTOL of its distance from the best-fit fraction. Each point is a profile
    point: the other coordinates refitted by fit (the scan's two-start inner fit), warm-started from the previous point. None when an inner fit fails (the end is then unknown)."""
    outer, inner = bracket
    start = list(z_start)
    while abs(outer - inner) > min(CROSSING_XTOL, CROSSING_RTOL * abs(0.5 * (outer + inner) - best)):
        mid = 0.5 * (outer + inner)
        if mid in (outer, inner):
            break
        r = fit(lambda z, v=mid: nll([v] + list(z)), start)
        if not r.ok or not math.isfinite(r.fval):
            return None
        start = list(r.x)
        if r.fval - base >= level:
            outer = mid
        else:
            inner = mid
    return 0.5 * (outer + inner)


def _profile_interval(nll, x_hat, sc: dict, level: float, fit):
    """([lo, hi], None) for the profile interval at Delta(-ln L) = level from the scan sc (grid, dnll measured from the
    scan's minimum, below_x_hat), each end found on the profile by _profile_crossing; (None, reason) when an end
    cannot be found."""
    f_hat = nll(list(x_hat))
    if sc.get("below_x_hat") is None or not math.isfinite(f_hat):
        return None, "the profile minimum is undefined (the likelihood at the best fit is not finite)"
    base = f_hat - sc["below_x_hat"]
    ends = []
    for side, bracket, default in zip(("lower", "upper"), _brackets(sc["grid"], sc["dnll"], level),
                                      (sc["grid"][0], sc["grid"][-1])):
        if bracket is None:
            ends.append(default)
            continue
        v = _profile_crossing(nll, x_hat[1:], base, level, bracket, fit, x_hat[0])
        if v is None:
            return None, f"an inner fit failed while locating the {side} end of the profile interval"
        ends.append(v)
    return ends, None


def _profile_point(bin_counts, m, mc, n_iso: int, i: int):
    """NLL of the fraction parametrization w = [f_i, S, shares of the other isotopes (when more than one), background
    yields] and its inverse map from yields. The fitted coordinates are reflected (|S|, |share|, |yield|), not floored:
    a floor makes the likelihood flat where a coordinate crosses zero, and an inner fit that enters that plateau stays
    there (R7b step-8 review B1). Only the final yields keep template_fit's floor of 1e-9 for the logarithm."""
    others = [j for j in range(n_iso) if j != i]
    nq = len(others) if len(others) > 1 else 0

    def yields(w):
        v = min(max(w[0], 0.0), 1.0)
        tot = abs(w[1])
        y = [0.0] * len(m)
        y[i] = tot * v
        if nq:
            q = [abs(x) for x in w[2:2 + nq]]
            sq = sum(q)
            q = [x / sq for x in q] if sq > 0 else [1.0 / nq] * nq
        else:
            q = [1.0]
        for j, qj in zip(others, q):
            y[j] = tot * (1.0 - v) * qj
        for k, b in enumerate(w[2 + nq:]):
            y[n_iso + k] = abs(b)
        return [max(v_, 1e-9) for v_ in y]

    def nll(w):
        return -template_fit._ll_bb(bin_counts, m, mc, yields(w))

    def point(y):
        tot = sum(y[:n_iso])
        rest = tot - y[i]
        q = [y[j] / rest if rest > 0 else 1.0 / len(others) for j in others] if nq else []
        return [y[i] / tot, tot] + q + list(y[n_iso:])
    return nll, point


def _simplex_fit(g, start):
    """The profile's inner fit: template_fit's simplex search in two passes, as its yield fits."""
    from types import SimpleNamespace
    i1: dict = {}
    i2: dict = {}
    x, _ = template_fit._nelder_mead(g, list(start), [0.3 * max(abs(v), 1.0) for v in start], info=i1)
    x, val = template_fit._nelder_mead(g, x, [0.05 * max(abs(v), 1.0) for v in x], info=i2)
    return SimpleNamespace(ok=bool(i2.get("converged")) and math.isfinite(val), x=list(x), fval=val)


def _two_start_fit(z_hat):
    """Inner fit for the profile scan: the simplex from the warm start and from the best fit's other coordinates
    z_hat, keeping the lower converged result (R7b step-8 review B1: a warm start alone carries a failed point's
    solution along the whole scan)."""
    def fit(g, start):
        runs = [_simplex_fit(g, start)]
        if list(start) != list(z_hat):
            runs.append(_simplex_fit(g, z_hat))
        ok = [r for r in runs if r.ok]
        return min(ok, key=lambda r: r.fval) if ok else runs[0]
    return fit


def fraction_identifiability(bin_counts, m, mc, n_iso: int, iso: list, y_hat) -> dict:
    """Profile scan of every isotope fraction over [0, 1] (core/stats/fit_diagnostics.profile_scan with the simplex
    inner fit from two starts, the other yields refitted at each of 21 points plus the best-fit fraction): identified
    when the profile -ln L rises by at least fit_diagnostics.FLAT_DELTA_NLL (0.5) in the range. Inconclusive
    (identified None, the Hessian error kept) when the lowest profile point lies above the best fit by more than
    fit_diagnostics.DNLL_TOL (the profile at the best-fit fraction must reproduce the best fit), when an end of the
    68.27% interval cannot be located (an inner fit fails), or when the interval does not contain the fitted
    fraction. The interval's ends are found on the profile by bisection between the bracketing grid points
    (CROSSING_XTOL), not interpolated on the grid. Returns {"identified": True | False | None, "identifiability":
    {"method": "profile-scan", "flat_dnll", "parameters", "flat_parameters", "inconclusive_parameters", "note",
    "scans"}}."""
    scans, flat, inconclusive = {}, [], []
    uniform = [k / 20 for k in range(21)]
    for i, name in enumerate(iso):
        nll, point = _profile_point(bin_counts, m, mc, n_iso, i)
        x_hat = point(list(y_hat))
        v_hat = min(max(x_hat[0], 0.0), 1.0)
        x_hat[0] = v_hat
        grid = sorted(set(uniform) | ({v_hat} if all(abs(v_hat - u) > 1e-9 for u in uniform) else set()))
        fit = _two_start_fit(x_hat[1:])
        sc = fit_diagnostics.profile_scan(nll, x_hat, 0, 0.0, 1.0, grid=grid, fit=fit)
        scans[name] = {k: sc[k] for k in ("grid", "dnll", "identified", "failed_points", "note")}
        scans[name]["best_fit_fraction"] = v_hat
        done = [d for d in sc["dnll"] if d is not None]
        lowest = min(done) if done else None
        reason = None
        if lowest is not None and lowest > fit_diagnostics.DNLL_TOL:
            reason = (f"the lowest profile point lies {lowest:.3g} above the best fit (more than DNLL_TOL "
                      f"{fit_diagnostics.DNLL_TOL}): the inner fits did not reach the profile")
        elif sc["identified"] and None not in sc["dnll"]:
            # the 68.27% profile interval (Delta(-ln L) = 0.5), each end located on the profile to CROSSING_XTOL
            iv, reason = _profile_interval(nll, x_hat, sc, fit_diagnostics.FLAT_DELTA_NLL, fit)
            if iv is not None:
                if all(map(math.isfinite, iv)) and iv[0] <= v_hat <= iv[1]:
                    scans[name]["interval_68"] = iv
                else:
                    reason = f"the profile interval {iv} does not contain the fitted fraction {v_hat:.6g}"
        if reason:
            scans[name]["identified"] = None
            scans[name]["note"] = "inconclusive: " + reason + "; the Hessian error is kept"
            inconclusive.append(f"fraction:{name}")
        elif sc["identified"] is False:
            flat.append(f"fraction:{name}")
    states = [s_["identified"] for s_ in scans.values()]
    identified = False if flat else (True if all(states) else None)
    note = ("unconstrained over the whole range [0, 1]: no point estimate; the profile scan is the result"
            if flat else "every fraction's profile rises by at least flat_dnll in [0, 1]" if identified
            else "a profile scan is inconclusive (a failed point, the profile above the best fit, an interval end "
                 "that cannot be located, or an interval that does not contain the fitted fraction): Hessian errors "
                 "kept; judge the fractions by the scans")
    return {"identified": identified,
            "identifiability": {"method": "profile-scan", "flat_dnll": fit_diagnostics.FLAT_DELTA_NLL,
                                "parameters": [f"fraction:{n}" for n in iso], "flat_parameters": flat,
                                "inconclusive_parameters": inconclusive, "note": note, "scans": scans}}


# ---------------------------------------------------------- boundary route (hep-statistics FIX-ISOTOPE-BOUNDARY)
# At a valid boundary minimum (plan section 3.7) the asymptotic Delta(-ln L) = 0.5 interval is joined by a
# toy-calibrated one: the Feldman-Cousins construction of the INF-1 engine (core/stats/intervals.py neyman_grid,
# ordering feldman-cousins: the two-sided profile likelihood ratio with the bounded MLE, the nuisances profiled) on
# the bin's fraction likelihood, given to the engine as a model-spec/1 model by fraction_model below.
BOUNDARY_TOYS = 100          # toys per grid value (default of --boundary-toys; 0 = not calibrated)
BOUNDARY_CL = 0.682689492    # the CL of the profile interval (Delta(-ln L) = 0.5: 1 sigma, two-sided)
BOUNDARY_GRID = 7            # coarse grid values over the asymptotic interval widened by its width on each side
BOUNDARY_BISECT = 3          # bisection steps refining each end that is not a physical bound (0 or 1)
BOUNDARY_EXTEND = 10         # grid steps added outward, one at a time, while the accepted set reaches a scan end
BOUNDARY_ENSEMBLE = "conditional-fluctuated-aux"   # data and the MC template counts regenerated in every toy
SEED_DERIVATION = ("int(sha256('isotope-boundary:<seed_base>:<bin index>:<isotope>')[:6], big-endian); toy i of each "
                   "grid value: toy_ensemble.toy_seed(seed, i)")


def bb_true_templates(n: float, p: list, m: list) -> list:
    """The Barlow-Beeston profiled true MC counts of one bin, as template_fit._bb_bin_w profiles them (unit weights;
    p_j = Y_j / mc_j). Usual case: A_j = m_j / (1 + p_j t) with (1 - t) sum_j p_j A_j = n, t in (-1 / max p_j, 1]
    (bisection), and A_j = 0 for a template with no MC count in the bin. Barlow and Beeston (1993) sec. 3.3: when the
    empty template k with the largest p_k exceeds every filled one and n > 0, the stationary point is t = -1 / p_k and
    template k takes the share nu - sum_j p_j A_j of nu = n p_k / (1 + p_k), used when that share is positive
    (A_k = share / p_k); the other empty templates stay at 0."""
    act = [j for j in range(len(p)) if m[j] > 0 and p[j] > 0]
    out = [0.0 if m[j] <= 0 else float(m[j]) for j in range(len(p))]
    empty = [j for j in range(len(p)) if m[j] <= 0 and p[j] > 0]
    if empty and n > 0:
        k = max(empty, key=lambda j: p[j])
        if not act or p[k] > max(p[j] for j in act) * (1.0 + 1e-12):
            t = -1.0 / p[k]
            nuis = {j: m[j] / (1.0 + p[j] * t) for j in act}
            share = n * p[k] / (1.0 + p[k]) - math.fsum(p[j] * nuis[j] for j in act)
            if share > 0.0:
                for j in act:
                    out[j] = nuis[j]
                out[k] = share / p[k]
                return out
    if not act:
        return out
    lo, hi = -1.0 / max(p[j] for j in act) + 1e-12, 1.0

    def g(t):
        return (1.0 - t) * math.fsum(p[j] * m[j] / (1.0 + p[j] * t) for j in act) - n
    if n <= 0:
        t = 1.0
    else:
        for _ in range(200):
            t = 0.5 * (lo + hi)
            if g(t) > 0:
                lo = t
            else:
                hi = t
            if hi - lo < 1e-15 * (1.0 + abs(t)):
                break
    for j in act:
        out[j] = m[j] / (1.0 + p[j] * t)
    return out


def fraction_model(bin_counts, m, mc, n_iso: int, i: int, y_hat, ensemble: str = BOUNDARY_ENSEMBLE):
    """model-spec/1 adapter (core/stats/model_spec.py ModelSpec, opaque) of one bin's likelihood with fraction i as the
    POI: the same profiled Barlow-Beeston -ln L as the fit (template_fit._ll_bb; yields floored at 1e-9 as in the
    profile scan), parametrized as theta = [fraction (POI, [0, 1]), the total isotope yield (>= 0), stick-breaking
    shares in [0, 1] of the other isotopes (when more than one), background yields (>= 0)]. Data blocks: observed (the
    bin's counts) and aux (the MC template counts, templates in order, flattened: the auxiliary observations of
    Barlow-Beeston). Toy generator: the nuisances at their conditional best fit on the observed counts at the
    generated fraction, the true MC counts A_jb at their profiled values there (bb_true_templates), data drawn as
    Poisson(sum_j Y_j A_jb / mc_j) and, for ensemble conditional-fluctuated-aux (the default), every MC template count
    as Poisson(A_jb); conditional-fixed-aux holds the MC counts at their measured values (kept only as the negative
    control of the tests: it leaves out the template statistics and undercovers). mc (generated counts, the
    normalization) is not regenerated. Returns (model, x_hat), x_hat the fitted yields y_hat in these coordinates."""
    from core.stats import intervals as engine
    from core.stats import model_spec as ms
    others = [j for j in range(n_iso) if j != i]
    nu = len(others) - 1
    nbkg = len(m) - n_iso
    nv = len(bin_counts)

    def yields(th):
        y = [0.0] * len(m)
        y[i] = th[1] * th[0]
        rest, left = th[1] * (1.0 - th[0]), 1.0
        for k, j in enumerate(others):
            share = left * th[2 + k] if k < nu else left
            left -= share
            y[j] = rest * share
        for k in range(nbkg):
            y[n_iso + k] = th[2 + nu + k]
        return [max(v, 1e-9) for v in y]

    def templates(aux):
        return [aux[j * nv:(j + 1) * nv] for j in range(len(m))]

    def nll(th, blocks):
        return -template_fit._ll_bb(blocks["observed"], templates(blocks["aux"]), mc, yields(th))

    tot = sum(y_hat[:n_iso])
    x_hat = [min(max(y_hat[i] / tot, 0.0), 1.0), tot]
    left = tot - y_hat[i]
    for j in others[:nu]:
        x_hat.append(min(max(y_hat[j] / left, 0.0), 1.0) if left > 0 else 0.5)
        left -= y_hat[j]
    x_hat += [max(v, 0.0) for v in y_hat[n_iso:]]
    rows = ([{"name": "fraction", "role": "poi", "init": x_hat[0], "lower": 0.0, "upper": 1.0},
             {"name": "total_yield", "role": "nuisance", "init": x_hat[1], "lower": 0.0}]
            + [{"name": f"share_{k}", "role": "nuisance", "init": x_hat[2 + k], "lower": 0.0, "upper": 1.0}
               for k in range(nu)]
            + [{"name": f"background_{k}", "role": "nuisance", "init": x_hat[2 + nu + k], "lower": 0.0}
               for k in range(nbkg)])
    aux0 = [float(v) for row in m for v in row]
    holder: list = []

    def generator(kind, th, aux_obs):
        cond = engine.Problem(holder[0], "fraction").fit(None, th[0])
        if not cond.ok:
            raise engine.IntervalsError(f"the conditional fit at the generated fraction {th[0]:.6g} failed "
                                        f"({cond.reasons}): no generation point")
        y = yields(cond.x)
        p = [y[j] / mc[j] for j in range(len(m))]
        true = [bb_true_templates(bin_counts[b], p, [m[j][b] for j in range(len(m))]) for b in range(nv)]
        mean = [math.fsum(p[j] * true[b][j] for j in range(len(m))) for b in range(nv)]
        mc_mean = [true[b][j] for j in range(len(m)) for b in range(nv)]

        def generate(rng, index):
            main = [ms.poisson_draw(rng, v) for v in mean]
            aux = ([float(ms.poisson_draw(rng, v)) for v in mc_mean] if kind == "conditional-fluctuated-aux"
                   else list(aux0))
            return ms.Toy(main, tuple(aux), tuple(cond.x))
        return generate
    doc = {"schema": ms.SCHEMA, "mode": "opaque", "parameters": rows, "ensemble": ensemble,
           "nll": {"family": "binned-poisson-bb",
                   "implementation": {"kind": "opaque", "ref": "isotope_fraction.fraction_model"}},
           "generator": {"provides": True, "kinds": [ensemble]}}
    binding = ms.Binding(nll, {"observed": [float(v) for v in bin_counts], "aux": aux0},
                         {"observed": [nv], "aux": [len(aux0)]}, None, generator, None, (ensemble,),
                         "python-random", "aux", {"family": "binned-poisson-bb",
                                                  "adapter": "isotope_fraction.fraction_model"})
    model = ms.ModelSpec(doc, ms.parameters_from(rows), binding, opaque=True)
    holder.append(model)
    return model, x_hat


def boundary_seed(base: int, k: int, name: str) -> int:
    """The toy seed of bin k's fraction name (SEED_DERIVATION)."""
    import hashlib
    return int.from_bytes(hashlib.sha256(f"isotope-boundary:{base}:{k}:{name}".encode()).digest()[:6], "big")


def _accepted(fc_row: dict) -> tuple:
    """(p, accepted) of one grid value's Feldman-Cousins test with the failed toys counted as t >= t_obs: the p-value
    is then the largest any values of the failed toys could give, so the accepted set, and the interval, contain the
    ones the construction would give with those toys' true statistics (never narrower). The data count as one more toy,
    p = (k + failed + 1) / (n + 1), n the usable and the failed toys, as in intervals.neyman_grid: without nuisances a
    finite number of toys then causes no under-coverage."""
    n = fc_row["n"] + fc_row["failed"]
    p = (fc_row["k"] + fc_row["failed"] + 1) / (n + 1) if n else None
    return p, p is not None and p > 1.0 - BOUNDARY_CL


def _bisect_end(prob, engine, acc: float, rej: float, p_rej: float, n_toys: int, seed: int, steps: int):
    """Refine an end of the accepted set between an accepted (acc) and a rejected (rej) fraction by bisection, each
    point a one-value Neyman construction with the same toy seeds; returns (end, last accepted, resolution, rows,
    failed toys, p-value at the end; p_rej is the p-value at the starting rej). The end is the outer end of the final
    bracket, the innermost rejected point (rej): the accepted set of the construction ends somewhere inside the
    bracket, so this end is never narrower than the construction, and wider by at most the resolution |acc - rej|
    (never narrower holds for the bisection, not for the Monte Carlo error of the toys: end_mc_error)."""
    rows, failed = [], 0
    for _ in range(steps):
        mid = 0.5 * (acc + rej)
        fc_row = engine.neyman_grid(prob, "feldman-cousins", BOUNDARY_CL, [mid], n_toys, seed,
                                  BOUNDARY_ENSEMBLE)["rows"][0]["tests"]["two-sided"]
        failed += fc_row["failed"]
        p, ok = _accepted(fc_row)
        rows.append({"fraction": mid, "p": p, "accepted": ok, "failed_toys": fc_row["failed"]})
        if ok:
            acc = mid
        else:
            rej, p_rej = mid, p
    return rej, acc, abs(acc - rej), rows, failed, p_rej


def end_mc_error(p_end: float, p_acc: float, p_rej: float, f_acc: float, f_rej: float, n_toys: int):
    """Monte Carlo error of a refined end (review r2 C1): the binomial error of the p-value at the end,
    sqrt(p (1 - p) / n_toys) with p clipped to [1 / n_toys, 1 - 1 / n_toys] (an end where no toy, p = 1 / (n_toys + 1),
    or every toy, p = 1, reaches the observed statistic still has an error), divided by the slope |dp/df| of the p-value
    curve between the bracketing grid values (accepted f_acc, rejected f_rej).
    None when the slope is 0 (the end is then not determined by the toys)."""
    if p_end is None or p_acc is None or p_rej is None or f_acc == f_rej:
        return None
    slope = abs(p_acc - p_rej) / abs(f_acc - f_rej)
    if slope <= 0.0:
        return None
    q = min(max(p_end, 1.0 / n_toys), 1.0 - 1.0 / n_toys)
    return math.sqrt(q * (1.0 - q) / n_toys) / slope


def toy_calibrated_interval(bin_counts, m, mc, n_iso: int, i: int, y_hat, asymptotic, n_toys: int, seed: int) -> dict:
    """The 68.27% Feldman-Cousins interval of fraction i by the INF-1 engine (comment above BOUNDARY_TOYS): a grid of
    BOUNDARY_GRID values over the asymptotic interval widened by its width on each side (clipped to [0, 1]) plus the
    engine's fitted fraction (unless a grid value lies within 1e-4 of the scanned width of it), extended outward by
    up to BOUNDARY_EXTEND grid steps while the accepted set reaches a scan end, then BOUNDARY_BISECT
    bisection steps at each end that is not 0 or 1; each refined end is the innermost rejected point (never narrower;
    "last_accepted" and "end_resolution" are recorded with the binomial p-value error at the threshold,
    "p_mc_error_at_threshold"; never narrower holds for the bisection, not for the Monte Carlo error of the toys,
    which "end_mc_error" estimates per refined end, None at a physical bound). Failed toy fits
    are counted, never dropped, as accepting (_accepted). Status incomplete (no interval used) when the accepted set
    reaches an end of the scanned range that is not a physical bound or is not contiguous, or the engine refuses."""
    from core.stats import intervals as engine
    model, _ = fraction_model(bin_counts, m, mc, n_iso, i, y_hat)
    prob = engine.Problem(model, "fraction")
    glob = prob.fit(None)
    out = {"cl": BOUNDARY_CL, "ordering": "feldman-cousins", "ensemble": BOUNDARY_ENSEMBLE,
           "toys_per_grid_value": n_toys, "seed": seed,
           "failure_policy": "a failed toy fit counts as t >= t_obs (the interval is never narrower)"}
    if not glob.ok:
        return dict(out, status="incomplete", reason=f"the engine's fit failed ({glob.reasons})")
    lo_a, hi_a = asymptotic
    w = max(hi_a - lo_a, 1e-3)
    a, b = max(0.0, lo_a - w), min(1.0, hi_a + w)
    grid = [a + (b - a) * k / (BOUNDARY_GRID - 1) for k in range(BOUNDARY_GRID)]
    if all(abs(glob.x[0] - g) > 1e-4 * (b - a) for g in grid):   # the fitted fraction, unless a grid value is it
        grid = sorted(grid + [glob.x[0]])
    out["grid"] = grid
    try:
        res = engine.neyman_grid(prob, "feldman-cousins", BOUNDARY_CL, grid, n_toys, seed, BOUNDARY_ENSEMBLE)
    except engine.IntervalsError as exc:
        return dict(out, status="incomplete", reason=f"the engine refused: {exc}")
    tests = [r["tests"]["two-sided"] for r in res["rows"]]
    pa = [_accepted(t) for t in tests]
    failed, evaluated, reasons = sum(t["failed"] for t in tests), len(grid), []
    step = (b - a) / (BOUNDARY_GRID - 1)
    for side in (0, 1):   # extend the scan outward while its end value is accepted and is not 0 or 1
        for _ in range(BOUNDARY_EXTEND):
            end = grid[0] if side == 0 else grid[-1]
            if not pa[0 if side == 0 else -1][1] or end == (0.0, 1.0)[side]:
                break
            mu = max(0.0, end - step) if side == 0 else min(1.0, end + step)
            try:
                fc_row = engine.neyman_grid(prob, "feldman-cousins", BOUNDARY_CL, [mu], n_toys, seed,
                                            BOUNDARY_ENSEMBLE)["rows"][0]["tests"]["two-sided"]
            except engine.IntervalsError as exc:
                return dict(out, status="incomplete", reason=f"the engine refused: {exc}")
            failed, evaluated = failed + fc_row["failed"], evaluated + 1
            if side == 0:
                grid, pa = [mu] + grid, [_accepted(fc_row)] + pa
            else:
                grid, pa = grid + [mu], pa + [_accepted(fc_row)]
    out["grid"], out["p_values"], out["accepted"] = grid, [p for p, _ in pa], [ok for _, ok in pa]
    idx = [k for k, (_, ok) in enumerate(pa) if ok]
    if not idx:
        return dict(out, status="incomplete", failed_toys=failed, reason="no grid value is accepted")
    if idx != list(range(idx[0], idx[-1] + 1)):
        reasons.append("the accepted grid values are not contiguous")
    ends, resolution, refine, mc_err = [grid[idx[0]], grid[idx[-1]]], [0.0, 0.0], {}, [None, None]
    last_accepted = list(ends)
    for side, (k, edge) in enumerate(((idx[0], 0.0), (idx[-1], 1.0))):
        name = ("lower", "upper")[side]
        nxt = k - 1 if side == 0 else k + 1
        if not 0 <= nxt < len(grid):
            if grid[k] != edge:
                reasons.append(f"the accepted set reaches the {name} end of the scanned range {grid[k]:.6g}, not "
                               f"the physical bound {edge:g}")
            continue
        try:
            ends[side], last_accepted[side], resolution[side], refine[name], f, p_end = _bisect_end(
                prob, engine, grid[k], grid[nxt], pa[nxt][0], n_toys, seed, BOUNDARY_BISECT)
        except engine.IntervalsError as exc:
            return dict(out, status="incomplete", failed_toys=failed, reason=f"the engine refused: {exc}")
        mc_err[side] = end_mc_error(p_end, pa[k][0], pa[nxt][0], grid[k], grid[nxt], n_toys)
        failed += f
        evaluated += BOUNDARY_BISECT
    alpha = 1.0 - BOUNDARY_CL
    out.update(interval=ends, last_accepted=last_accepted, end_resolution=resolution, end_mc_error=mc_err,
               refinement=refine,
               p_mc_error_at_threshold=math.sqrt(alpha * (1.0 - alpha) / n_toys), failed_toys=failed,
               toys_generated=evaluated * n_toys, status="incomplete" if reasons else "ok")
    if failed > 0.01 * evaluated * n_toys:   # the toy-failure-rate threshold of INF-1's contract ([Proposal])
        out["note"] = (f"{failed} of {evaluated * n_toys} toy fits failed (above 1%): counted as accepting, so the "
                       "interval is conservative")
    if reasons:
        out["reason"] = "; ".join(reasons)
    return out


def boundary_route(row: dict, bin_counts, tmpl: dict, generated: dict, backgrounds: dict, n_toys: int,
                   seed_base: int, k: int) -> None:
    """Section 3.7 route of bin k (in place). When the engine's bounded fit of the bin (core/stats/intervals.py,
    first- and second-order KKT) ends at a valid boundary minimum, every fraction with a profile interval gets the
    toy-calibrated interval ("toy_calibrated_interval_68" and "interval_68_method"; the asymptotic
    "profile_interval_68" is kept for comparison) and the row a "boundary_route" record. With two isotopes the second
    fraction's interval is the mirror [1 - hi, 1 - lo] of the first (f_B = 1 - f_A exactly). A bin without a
    valid boundary minimum is left unchanged; a converged-at-boundary bin the engine does not confirm gets a record
    with run false."""
    scans = (row.get("identifiability") or {}).get("scans") or {}
    names = [n for n in tmpl if scans.get(n, {}).get("identified") and scans[n].get("interval_68")]
    if not names:
        return
    from core.stats import intervals as engine
    iso = list(tmpl)
    m = [tmpl[n] for n in tmpl] + [backgrounds[n] for n in backgrounds]
    mc = [generated[n] for n in tmpl] + [max(sum(backgrounds[n]), 1e-300) for n in backgrounds]
    y = [row["yields"][n] for n in iso + list(backgrounds)]
    model, _ = fraction_model(bin_counts, m, mc, len(iso), 0, y)
    glob = engine.Problem(model, "fraction").fit(None)
    if not (glob.ok and glob.at_bound):
        if row["fit_outcome"] == "converged-at-boundary":
            row["boundary_route"] = {"run": False, "reason": "the engine's bounded fit does not end at a valid "
                                     f"boundary minimum (ok {glob.ok}, parameters at a bound "
                                     f"{[model.names[j] for j in glob.at_bound]}, reasons {glob.reasons}): the "
                                     "asymptotic profile intervals are kept"}
        return
    rec = {"run": n_toys > 0, "condition": "valid boundary minimum (core/stats/intervals.py bounded fit: first- and "
           "second-order KKT)", "parameters_at_bound": {model.names[j]: s for j, s in glob.at_bound.items()},
           "engine": "core/stats/intervals.py neyman_grid (INF-1), model-spec adapter isotope_fraction.fraction_model",
           "cl": BOUNDARY_CL, "ensemble": BOUNDARY_ENSEMBLE, "toys_per_grid_value": n_toys, "seed_base": seed_base,
           "seed_derivation": SEED_DERIVATION, "fractions": {}}
    row["boundary_route"] = rec
    if n_toys <= 0:
        rec["reason"] = "--boundary-toys 0: not calibrated; the asymptotic profile intervals are kept"
        return
    for name in (names[:1] if len(iso) == 2 else names):
        rec["fractions"][name] = toy_calibrated_interval(bin_counts, m, mc, len(iso), iso.index(name), y,
                                                         scans[name]["interval_68"], n_toys,
                                                         boundary_seed(seed_base, k, name))
    if len(iso) == 2 and len(names) == 2:
        src = rec["fractions"][names[0]]
        mir = {"mirrored_from": names[0], "status": src["status"]}
        if "interval" in src:
            mir["interval"] = [1.0 - src["interval"][1], 1.0 - src["interval"][0]]
            mir["end_mc_error"] = src["end_mc_error"][::-1]
            mir["end_resolution"] = src["end_resolution"][::-1]
        rec["fractions"][names[1]] = mir
    for name, det in rec["fractions"].items():
        if det["status"] == "ok":
            row["fractions"][name]["toy_calibrated_interval_68"] = det["interval"]
            row["fractions"][name]["interval_68_method"] = (
                f"toy-calibrated Feldman-Cousins, {BOUNDARY_CL:.2%} CL, {n_toys} toys per grid value, data and MC "
                "template counts regenerated (boundary_route); profile_interval_68 is the asymptotic interval")


def imprecise_ends(fractions: dict) -> list:
    """The refined ends of a boundary_route record whose end_mc_error exceeds the end's end_resolution or 10% of the
    interval width (review r2 C1), as "<fraction> <lower|upper> end <value> +- <error>" (mirrored fractions are
    skipped: their source is checked)."""
    out = []
    for name, det in fractions.items():
        if det.get("status") != "ok" or det.get("mirrored_from") or not det.get("end_mc_error"):
            continue
        width = det["interval"][1] - det["interval"][0]
        for side, err in enumerate(det["end_mc_error"]):
            if err is not None and (err > det["end_resolution"][side] or err > 0.1 * width):
                out.append(f"{name} {('lower', 'upper')[side]} end {det['interval'][side]:.4g} +- {err:.2g}")
    return out


def _uncertainty(f: dict) -> float:
    """A fraction's uncertainty for the composition table: the Hessian error, or half the toy-calibrated interval at a
    valid boundary minimum (FIX-ISOTOPE-BOUNDARY), else half the profile interval where the profile scan replaced it
    (R7b); 0 when none exists (an unidentified fraction has a null value there). A negative, non-finite or inverted
    value is an internal error, never written (R7b step-8 review B1)."""
    if f.get("error") is not None:
        e = f["error"]
        if not (math.isfinite(e) and e >= 0):
            raise ValueError(f"fraction error {e!r} is not a finite non-negative number")
        return e
    iv = f.get("toy_calibrated_interval_68") or f.get("profile_interval_68")
    if not iv:
        return 0.0
    if not (all(map(math.isfinite, iv)) and iv[0] <= iv[1]):
        raise ValueError(f"profile interval {iv!r} is not a finite [lo, hi] with lo <= hi")
    return 0.5 * (iv[1] - iv[0])


def fit_all(cfg: dict, data: dict, seed: int, nuisance_shifts: bool = True, boundary_toys: int = BOUNDARY_TOYS,
            boundary_seed_base: int | None = None) -> dict:
    chk = check_config(cfg)
    nb, nv = len(chk["edges"]) - 1, len(chk["vedges"]) - 1
    bins = data.get("bins") if isinstance(data, dict) else None
    if not isinstance(bins, list) or len(bins) != nb or any(not isinstance(b, list) or len(b) != nv for b in bins):
        raise InputError(f"data.bins must list {nb} histograms of {nv} counts")
    for b in bins:
        for v in b:
            _num(v, "data count", 0)
    bkg = cfg.get("backgrounds") or {}
    for name, rows in bkg.items():
        if not isinstance(rows, list) or len(rows) != nb or any(len(r) != nv for r in rows):
            raise InputError(f"background {name}: {nb} histograms of {nv} counts")
    if len(chk["masses"]) + len(bkg) > template_fit.MAX_TEMPLATES:
        raise InputError(f"at most {template_fit.MAX_TEMPLATES} templates in all")
    base = build_templates(cfg, seed)
    rows = []
    for k in range(nb):
        row = fit_bin([float(v) for v in bins[k]], base["templates"][k], base["generated"],
                      {n: bkg[n][k] for n in bkg})
        if row.get("identifiability"):   # section 3.7 boundary route (FIX-ISOTOPE-BOUNDARY); nominal templates only
            boundary_route(row, [float(v) for v in bins[k]], base["templates"][k], base["generated"],
                           {n: bkg[n][k] for n in bkg}, boundary_toys, seed if boundary_seed_base is None
                           else boundary_seed_base, k)
        row["rigidity_bin"] = [chk["edges"][k], chk["edges"][k + 1]]
        rows.append(row)
    if nuisance_shifts:
        for nu in cfg.get("nuisances") or []:
            par = nu.get("parameter")
            if par not in ("sigma_beta", "sigma_r_rel"):
                raise InputError(f"nuisance {nu.get('name')}: parameter must be sigma_beta or sigma_r_rel")
            rel = _num(nu.get("relative_uncertainty"), f"nuisance {nu.get('name')}", 0, 1)
            fits = {}
            for sgn in (1, -1):
                t = build_templates(cfg, seed, {par: 1.0 + sgn * rel})
                fits[sgn] = [fit_bin([float(v) for v in bins[k]], t["templates"][k], t["generated"],
                                     {n: bkg[n][k] for n in bkg}) for k in range(nb)]
            for k, row in enumerate(rows):
                row.setdefault("nuisance_shifts", {})[nu["name"]] = {
                    iso: 0.5 * (fits[1][k]["fractions"][iso]["value"] - fits[-1][k]["fractions"][iso]["value"])
                    for iso in base["masses"]}
    centers = [math.sqrt(a * b) for a, b in zip(chk["edges"], chk["edges"][1:])]
    table = {"kind": "table", "x": centers,
             "isotopes": [{"A": base["masses"][iso]["A"], "name": iso, "mass_gev": base["masses"][iso]["mass_gev"],
                           "mass_source": base["masses"][iso]["source"],
                           "fractions": [r["fractions"][iso]["value"] for r in rows],
                           "fraction_uncertainty": max(_uncertainty(r["fractions"][iso]) for r in rows)}
                          for iso in base["masses"]]}
    return {"bins": rows, "masses": base["masses"], "composition_table": table, "variable": cfg["variable"],
            "fraction_definition": "fractions of the isotopes arriving in each rigidity bin (the beta-range acceptance "
                                   "is corrected through the generated MC count)"}


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("fit", help="fit isotope fractions per rigidity bin")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--no-nuisances", action="store_true", dest="no_nuisances")
    p.add_argument("--boundary-toys", type=int, default=BOUNDARY_TOYS, dest="boundary_toys",
                   help=f"toys per grid value of the toy-calibrated interval at a valid boundary minimum (default "
                        f"{BOUNDARY_TOYS}; 0: not calibrated, the asymptotic profile interval is kept)")
    p.add_argument("--boundary-seed", type=int, default=None, dest="boundary_seed",
                   help="seed base of those toys (default: --seed)")
    add_status_argument(p)
    p = sub.add_parser("templates", help="build the templates and their overlaps")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--seed", type=int, required=True)
    add_status_argument(p)
    p = sub.add_parser("resolution", help="mass resolution from rigidity and velocity resolution")
    p.add_argument("--sigma-r-rel", type=float, required=True, dest="sigma_r_rel")
    p.add_argument("--sigma-beta", type=float, required=True, dest="sigma_beta")
    p.add_argument("--beta", type=float, nargs="+", required=True)
    add_status_argument(p)
    args = ap.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    inputs = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()}
    head = {"status_label": args.status, "inputs": inputs, "defaults_used": [k for k in ("status",) if f"--{k}" not in given]}
    warnings: list[str] = []
    status = "ok"
    try:
        if args.command == "resolution":
            _num(args.sigma_r_rel, "--sigma-r-rel", 0)
            _num(args.sigma_beta, "--sigma-beta", 0)
            pts = []
            for b in args.beta:
                _num(b, "--beta", 0, strict=True)
                if b >= 1:
                    raise InputError("--beta must be below 1")
                pts.append({"beta": b, "gamma": 1 / math.sqrt(1 - b * b), "sigma_m_over_m": sigma_m_over_m(args.sigma_r_rel, args.sigma_beta, b)})
            result = {"points": pts, "formula": "(sigma_m/m)^2 = (sigma_R/R)^2 + gamma^4 (sigma_beta/beta)^2"}
        else:
            try:
                import numpy  # noqa: F401
            except ImportError:
                print(json.dumps({"status": "missing-dependency", **head, "error": "NumPy is required for templates",
                                  "install": "pip install numpy"}, indent=1))
                return exit_code("missing-dependency")
            try:
                cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise InputError(f"cannot read {args.config}: {exc}") from None
            if not isinstance(cfg, dict):
                raise InputError("the configuration must be a JSON object")
            if args.command == "templates":
                t = build_templates(cfg, args.seed)
                iso = list(t["masses"])
                result = {"templates": t["templates"], "generated": t["generated"], "masses": t["masses"],
                          "overlap": [{f"{a}|{b}": bhattacharyya(row[a], row[b]) for i, a in enumerate(iso)
                                       for b in iso[i + 1:]} for row in t["templates"]]}
            else:
                try:
                    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    raise InputError(f"cannot read {args.data}: {exc}") from None
                if not 0 <= args.boundary_toys <= 100000:
                    raise InputError("--boundary-toys must lie in [0, 100000]")
                result = fit_all(cfg, data, args.seed, not args.no_nuisances, args.boundary_toys, args.boundary_seed)
                if any(r["fit_outcome"] in template_fit.FAILED_OUTCOMES for r in result["bins"]):
                    status = "failed"
                for k, r in enumerate(result["bins"]):   # as template_fit._overall and charge_confusion_rate (R7a)
                    if r["fit_outcome"] not in template_fit.FAILED_OUTCOMES and r["fit_outcome"] != "converged":
                        warnings.append(f"bin {k + 1}: the fit is {r['fit_outcome']}; its Hessian fraction errors are "
                                        "unreliable there (a yield at its boundary, or a covariance that does not "
                                        "separate the isotopes): judge the fractions by a profile scan")
                    flat = (r.get("identifiability") or {}).get("flat_parameters")
                    if flat:   # R7b: the profile scan found the fraction unconstrained
                        warnings.append(f"bin {k + 1}: {', '.join(flat)} not identified (profile -ln L rises by less "
                                        f"than {fit_diagnostics.FLAT_DELTA_NLL} over [0, 1]): no point estimate, "
                                        "the profile scan (identifiability.scans) is the result")
                    route = r.get("boundary_route")
                    if route:   # FIX-ISOTOPE-BOUNDARY: section 3.7 route at a valid boundary minimum
                        det = route.get("fractions", {})
                        done = [n for n in r["fractions"] if det.get(n, {}).get("status") == "ok"]
                        if done:
                            warnings.append(f"bin {k + 1}: valid boundary minimum: the 68.27% intervals of "
                                            f"{', '.join(done)} are toy-calibrated (Feldman-Cousins, "
                                            f"{route['toys_per_grid_value']} toys per grid value; "
                                            "toy_calibrated_interval_68); profile_interval_68 is the asymptotic "
                                            "interval, kept for comparison")
                        loose = imprecise_ends(det)
                        if loose:
                            warnings.append(f"bin {k + 1}: the Monte Carlo error of a toy-calibrated interval end "
                                            f"exceeds its bisection resolution or 10% of the interval width "
                                            f"({'; '.join(loose)}): the end is uncertain by about end_mc_error; "
                                            "more toys (--boundary-toys) reduce it as 1/sqrt(toys)")
                        why = [route["reason"]] if route.get("reason") else [
                            f"{n}: {d.get('reason') or 'as ' + d.get('mirrored_from', '?')}"
                            for n, d in det.items() if d.get("status") != "ok"]
                        if why:
                            warnings.append(f"bin {k + 1}: no toy-calibrated boundary interval ({'; '.join(why)}): "
                                            "the asymptotic profile_interval_68 is reported")
                    unsure = (r.get("identifiability") or {}).get("inconclusive_parameters")
                    if unsure:   # R7b: the scan could not decide; the (warned) Hessian errors are kept
                        warnings.append(f"bin {k + 1}: the profile scan of {', '.join(unsure)} is inconclusive "
                                        "(identifiability.scans notes why): the Hessian errors are kept, judge "
                                        "the fractions by the scans")
            if not cfg.get("tails_validated_on_data"):
                warnings.append("MC-only templates: the resolution tails are not validated on data, so the output is "
                                "labelled unvalidated")
                head["status_label"] = "unvalidated"
    except (InputError, template_fit.ToyError) as exc:
        print(json.dumps({"status": "rejected", **head, "error": str(exc)}, indent=1))
        print(f"isotope_fraction.py: error: {exc}", file=sys.stderr)
        return exit_code("rejected")
    print(json.dumps({"status": status, **head, "warnings": warnings, "label": LABEL, **result}, indent=1))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())
