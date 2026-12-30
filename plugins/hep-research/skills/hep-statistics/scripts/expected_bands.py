"""Expected results and sensitivity: expected-limit bands, expected-significance bands, power curves and the
sensitivity definitions (median expected limit, Feldman-Cousins average upper limit, discovery potential, Punzi
figure of merit). hep-statistics UNC-4: the single owner of these definitions and computations.

A front end over the existing expected-limit bands (core/stats poisson_diagnostics.py cls-limit,
likelihood_limits.py multibin-limit, profile-cls --expected-toys, shape-limit --cls-toys) and the median Asimov
significance (sensitivity_and_gof.py asimov-z). New code only for the toy bands of a counting experiment with a
known background, toy-based expected-significance bands, the comparison of asymptotic and toy bands, power curves and
the sensitivity summary.

Subcommands:
  asymptotic-limit-bands  (--b B [--sigma-b SB] | --input FILE) [--n N] [--cl CL]
            Median and 1/2-sigma expected CLs limits from the background-only Asimov data set (Cowan, Cranmer, Gross,
            Vitells 2011, sec. 4.3): a counting experiment (one bin of multibin-limit; --sigma-b: independent Gaussian
            constraint), a multibin-limit JSON or a shape-limit JSON (a "nuisances" list). Below the
            asymptotic-band-counts threshold (smallest expected background of a bin with signal) the run is routed to
            toy-limit-bands (method switched; needs --toys and --seed). The route cannot complete, and the run is
            rejected (exit 2), for a multibin-limit JSON with a background_uncertainty other than "none" (give it
            as a shape-limit JSON with a background_norm nuisance) and for --sigma-b without --n (the toys need the
            observed count). Agreement of the Asimov bands with toys is validated for b >= 50 for a single-bin
            counting experiment with a known background at 95% CL (relative tolerance 0.15, VALIDATION
            HEPSTATS-UNC4; a fine scan gives at most 8.6% there). Between the threshold and b = 50 the bands can
            be up to about 20% off (-2 sigma band -19% at b = 10.4, +2 sigma band +11% at b = 10.5).
  toy-limit-bands         (--b B [--n N] [--sigma-b SB --n N] | --input FILE) --toys T --seed S [--cl CL]
            Known background: T background-only pseudo-experiments n ~ Pois(b), the exact CLs limit of each, bands as
            lower empirical quantiles, with the exact enumerated band beside them. --sigma-b: profile-cls with
            T pseudo-experiments (10..2000). --input (shape-limit JSON): shape-limit --cls-toys T.
  compare-bands           --b B --toys T --seed S [--cl CL]
            Asymptotic against toy (and exact) bands for a counting experiment with a known background: relative
            differences, and the bands that collapse onto the n = 0 limit (-ln(1 - CL) for CLs; 2.996 at CL 0.95).
  significance-bands      --s S --b B [--sigma-b SB] --toys T --seed S
            Expected discovery significance under signal plus background: median Asimov Z and toy quantiles of Z.
            Known background: Z = Phi^-1(1 - P(N >= n | b)) (exact Poisson tail; exact enumeration beside the toys).
            --sigma-b: Z = sqrt(q0) with the background profiled under a Gaussian constraint, the auxiliary
            measurement redrawn per toy (asymptotic sqrt(q0) per toy, labeled). Z is clipped at 0 (q0 = 0 for a
            negative fitted signal).
  power-curve             --s-values S1,S2,... --b B [--sigma-b SB] [--z Z] [--toys T --seed S]
            Discovery probability P(Z >= z | s + b) against the signal: exact for a known background, toys (with Wilson
            intervals) with --sigma-b.
  sensitivity             --b B [--sigma-b SB] [--cl CL] [--fc-cl CL] [--z Z] [--power P] [--efficiency E]
            The sensitivity definitions side by side: median expected CLs limit, Feldman-Cousins average upper limit
            (sum over n of P(n | b) times the FC upper end), discovery potential (smallest s with P(Z >= z) >= power,
            exact Poisson tail, and the Asimov s with Z_A = z) and the Punzi figure eps / (a/2 + sqrt(b)) with a = z.

Every band output carries "band_definition": the construction (asimov, toys or exact-enumeration), the nuisance
treatment and the values the nuisances take (pre-fit or background-only post-fit), and the quantile convention.
Toy bands of a discrete distribution use lower empirical quantiles (Hyndman-Fan type 1: the smallest toy value x with
F_N(x) >= Phi(k)); at low counts the lower bands coincide with the n = 0 limit, which "bands_at_n0_limit" names. The
Monte Carlo spread of a toy quantile is the half width of the distribution-free order-statistic interval at ranks
N q -+ sqrt(N q (1 - q)) (boundary-safe: it uses the target q, never an estimated fraction).

Usage (from the skill directory):
  python3 scripts/expected_bands.py asymptotic-limit-bands --b 100
  python3 scripts/expected_bands.py toy-limit-bands --b 0.5 --toys 2000 --seed 1
  python3 scripts/expected_bands.py compare-bands --b 0.5 --toys 2000 --seed 1
  python3 scripts/expected_bands.py significance-bands --s 10 --b 20 --toys 2000 --seed 1
  python3 scripts/expected_bands.py power-curve --s-values 2,5,10 --b 3 --z 3
  python3 scripts/expected_bands.py sensitivity --b 3 --efficiency 0.5
Applicability (hep-statistics R6b): every subcommand checks the conditions declared in
contracts/tool_contracts/expected_bands.json (through core/stats/applicability_table.json) and prints them as
"assumption_ledger"; --applicability FILE gives overrides and declarations (references/applicability.md).
Exit codes: 0 ok; 1 failed (a limit not bracketed, or a fit on the data failed); 2 rejected input; 3 incomplete (toy
fits failed, or the applicability declaration is missing). Standard library only.
Importable: counting_toy_bands, exact_band, asymptotic_bands, compare_bands, significance_bands, power_curve,
sensitivity, punzi_fom, cls_counting_limit, quantile_band.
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
import random
import sys
from pathlib import Path
from statistics import NormalDist

try:  # importing this module changes sys.path only when the plugin root is not importable yet
    import core.stats  # noqa: F401
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from core import trace  # noqa: E402
from core.stats import _poisson, applicability  # noqa: E402
from core.stats import likelihood_limits as limits_mod  # noqa: E402
from core.stats import poisson_diagnostics as poisson_mod  # noqa: E402
from core.stats._linalg import bisect  # noqa: E402

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/expected_bands.py"  # key of the declarations in the applicability table
BANDS = (("-2sigma", -2), ("-1sigma", -1), ("median", 0), ("+1sigma", 1), ("+2sigma", 2))
QUANTILE_CONVENTION = ("lower empirical quantile (Hyndman-Fan type 1): the smallest value x with F(x) >= Phi(k) for "
                       "band k; exact Phi(k) = 0.02275, 0.15866, 0.5, 0.84134, 0.97725")
MAX_TOYS = 1_000_000
MAX_B = 200.0      # the counting backends (multibin-limit, profile-cls) accept b <= 200
TAIL_MASS = 1e-9   # enumeration over n stops once the remaining Poisson mass is below this
_ND = NormalDist()


class BandsError(ValueError):
    """Rejected input (exit 2)."""


class BandsFailed(RuntimeError):
    """A limit could not be bracketed or a backend fit failed (exit 1)."""


# ---------------------------------------------------------------- input checks
def _num(x, name, low=None, high=None, strict_low=False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise BandsError(f"{name} must be a finite number, got {x!r}")
    if low is not None and (x <= low if strict_low else x < low):
        raise BandsError(f"{name} must be {'>' if strict_low else '>='} {low}, got {x!r}")
    if high is not None and x > high:
        raise BandsError(f"{name} must be <= {high}, got {x!r}")
    return float(x)


def _cl(cl) -> float:
    cl = _num(cl, "cl", 0.0, 1.0, strict_low=True)
    if cl >= 1.0:
        raise BandsError("cl must lie strictly between 0 and 1")
    return cl


def _toys_seed(toys, seed, low=100) -> tuple[int, int]:
    if isinstance(toys, bool) or not isinstance(toys, int) or not low <= toys <= MAX_TOYS:
        raise BandsError(f"toys must be an integer in [{low}, {MAX_TOYS}], got {toys!r}")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise BandsError("seed must be an integer and must be recorded")
    return toys, seed


def _count(n, name="n") -> int:
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise BandsError(f"{name} must be a non-negative integer, got {n!r}")
    return n


# ---------------------------------------------------------------- quantiles of discrete toy distributions
def quantile_band(sorted_values: list[float]) -> dict:
    """The five band values (lower empirical quantiles) of sorted toy values, each with its Monte Carlo spread: the
    half width of the order-statistic interval at ranks N q -+ sqrt(N q (1 - q)) (68%, distribution-free; 0 when
    both ranks fall on the same atom, as at the n = 0 limit)."""
    n = len(sorted_values)
    out, spread = {}, {}
    for name, k in BANDS:
        q = _ND.cdf(k)
        idx = max(0, min(n - 1, math.ceil(q * n - 1e-9) - 1))
        half = math.sqrt(n * q * (1.0 - q))
        lo = max(0, min(n - 1, math.floor(q * n - half) - 1))
        hi = max(0, min(n - 1, math.ceil(q * n + half) - 1))
        out[name] = sorted_values[idx]
        spread[name] = 0.5 * (sorted_values[hi] - sorted_values[lo])
    return {"bands": out, "mc_sigma": spread}


def _enumerated_quantiles(values_by_n, pmf) -> dict:
    """Exact lower quantiles of a function of a Poisson count: values_by_n(m) for m = 0, 1, ... weighted by pmf(m),
    with the convention of quantile_band (the value is non-decreasing in m)."""
    cum, out, m = 0.0, {}, 0
    targets = [(name, _ND.cdf(k)) for name, k in BANDS]
    while len(out) < len(targets):
        cum += pmf(m)
        for name, q in targets:
            if name not in out and cum >= q - 1e-15:
                out[name] = values_by_n(m)
        m += 1
        if m > 10_000_000:
            raise BandsFailed("the enumeration over n did not reach the +2 sigma quantile")
    return out


# ---------------------------------------------------------------- counting experiment, known background
def cls_counting_limit(n: int, b: float, cl: float) -> float:
    """CLs upper limit on s for n observed events and a known background b: P(N <= n | s + b) / P(N <= n | b) = 1 - cl
    (the observed limit of poisson_diagnostics.py cls-limit, without its band)."""
    alpha = 1.0 - cl
    clb = poisson_mod.poisson_cdf(n, b)
    top = min(_poisson.MAX_MEAN - b, n + 40.0 * math.sqrt(n + 1.0) + 60.0)
    return bisect(lambda s: poisson_mod.poisson_cdf(n, s + b) / clb - alpha, 0.0, top, 200, increasing=False,
                  error=BandsFailed, what="the CLs limit")


def n0_limit(cl: float) -> float:
    """The CLs limit at n = 0, whatever b: exp(-s) = 1 - cl."""
    return -math.log(1.0 - cl)


def _at_n0(bands: dict, cl: float) -> list[str]:
    ref = n0_limit(cl)
    return [name for name, _ in BANDS if bands.get(name) is not None and abs(bands[name] - ref) <= 1e-6 * ref]


def exact_band(b: float, cl: float = 0.95) -> dict:
    """The expected CLs band of a known-background counting experiment by exact enumeration of n ~ Pois(b) (the band of
    poisson_diagnostics.py cls-limit), with the bands that collapse onto the n = 0 limit."""
    b, cl = _num(b, "b", 0.0, MAX_B), _cl(cl)
    cache: dict[int, float] = {}

    def lim(m):
        if m not in cache:
            cache[m] = cls_counting_limit(m, b, cl)
        return cache[m]
    bands = _enumerated_quantiles(lim, lambda m: math.exp(_poisson.log_pmf(m, b)))
    return {"bands": bands, "bands_at_n0_limit": _at_n0(bands, cl), "n0_limit": n0_limit(cl),
            "band_definition": {"construction": "exact-enumeration", "statistic": "CLs of the count n (known b)",
                                "nuisances": "none (known background)", "nuisance_values": "not applicable",
                                "quantile_convention": QUANTILE_CONVENTION}}


def counting_toy_bands(b: float, cl: float, toys: int, seed: int, record: list | None = None) -> dict:
    """Toy expected CLs band of a known-background counting experiment: n ~ Pois(b) drawn by CDF inversion from
    random.Random(seed), the exact CLs limit of each n, lower empirical quantiles and their order-statistic spread."""
    b, cl = _num(b, "b", 0.0, MAX_B), _cl(cl)
    toys, seed = _toys_seed(toys, seed)
    rng = random.Random(seed)
    cache: dict[int, float] = {}
    values = []
    for _ in range(toys):
        m = _poisson.ppf(rng.random(), b)
        if m not in cache:
            cache[m] = cls_counting_limit(m, b, cl)
        values.append(cache[m])
    if record is not None:
        record.extend([[0.0]] * min(toys, 50))
    values.sort()
    qb = quantile_band(values)
    return {"bands": qb["bands"], "mc_sigma": qb["mc_sigma"], "bands_at_n0_limit": _at_n0(qb["bands"], cl),
            "n0_limit": n0_limit(cl), "toys": toys, "seed": seed,
            "band_definition": {"construction": "toys", "statistic": "CLs of the count n (known b)",
                                "nuisances": "none (known background)", "nuisance_values": "not applicable",
                                "generation": f"background only, n ~ Poisson({b:g}), CDF inversion of random.Random(seed)",
                                "quantile_convention": QUANTILE_CONVENTION,
                                "mc_sigma": "half width of the order-statistic interval at ranks N q -+ sqrt(N q (1 - q))"}}


# ---------------------------------------------------------------- asymptotic bands (front end)
def _read_json(path) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise BandsError(f"cannot read {path}: {exc}") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("bins"), list) or not doc["bins"]:
        raise BandsError(f"{path}: a JSON object with a non-empty 'bins' list is required")
    return doc


def _min_background(doc: dict) -> float | None:
    vals = [x.get("b") for x in doc["bins"] if isinstance(x, dict) and isinstance(x.get("s"), (int, float))
            and x.get("s", 0) > 0]
    vals = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return min(vals) if vals else None


def _uncertainty_kind(doc: dict) -> str:
    """The kind of a document's background_uncertainty ("none" when absent); a non-object is rejected (exit 2)."""
    unc = doc.get("background_uncertainty")
    if unc is None:
        return "none"
    if not isinstance(unc, dict):
        raise BandsError("background_uncertainty must be an object with a \"kind\"")
    return unc.get("kind", "none")


def doc_nuisances(doc: dict) -> str:
    """The nuisance treatment of a multibin-limit or shape-limit document: "none", or "profiled (...)" naming what is
    profiled (declared nuisances, the background uncertainty, per-bin MC statistics as Barlow-Beeston-lite factors)."""
    parts = []
    if doc.get("nuisances"):
        parts.append("declared nuisances")
    kind = _uncertainty_kind(doc)
    if kind != "none" and "nuisances" not in doc:   # shape-limit ignores background_uncertainty
        parts.append(f"background uncertainty ({kind})")

    def _positive(v) -> bool:
        try:
            return float(v) > 0
        except (TypeError, ValueError):
            return True   # the backend rejects it; never call a bad value "none"
    if any(isinstance(x, dict) and _positive(x.get("mc_stat", 0)) for x in doc.get("bins") or []):
        parts.append("MC statistics, Barlow-Beeston-lite")
    return "profiled (" + ", ".join(parts) + ")" if parts else "none"


def asymptotic_bands(b: float | None = None, sigma_b: float = 0.0, n: int | None = None, cl: float = 0.95,
                     doc: dict | None = None) -> dict:
    """Asimov expected CLs (and CLs+b) bands: a counting experiment through one bin of multibin-limit, or a multibin-limit
    or shape-limit document (shape-limit when it has a "nuisances" list)."""
    cl = _cl(cl)
    if doc is None:
        b = _num(b, "b", 0.0, MAX_B, strict_low=True)
        sigma_b = _num(sigma_b, "sigma_b", 0.0, 100.0)
        n_obs = _count(n) if n is not None else int(round(b))
        doc = {"bins": [{"n": n_obs, "b": b, "s": 1.0}],
               "background_uncertainty": ({"kind": "independent", "sigma": [sigma_b]} if sigma_b > 0
                                          else {"kind": "none"})}
        backend, nuis = "likelihood_limits.py multibin-limit (one bin)", ("profiled (Gaussian constraint)" if sigma_b
                                                                          else "none (known background)")
    else:
        backend = "likelihood_limits.py " + ("shape-limit" if "nuisances" in doc else "multibin-limit")
        nuis = doc_nuisances(doc)
    try:
        if "nuisances" in doc:
            res = limits_mod.shape_limit(doc, cl, 0, 0)
        else:
            res = limits_mod.multibin_limit(doc, cl, 0, 0)
    except limits_mod.LikelihoodError as exc:
        raise BandsError(str(exc)) from None
    exp = res["asymptotic_expected_limits"]
    out = {"bands": exp["cls"], "clsb_bands": exp["clsb"], "backend": backend,
           "band_definition": {"construction": "asimov", "statistic": "CLs with the one-sided q-tilde",
                               "nuisances": nuis,
                               "nuisance_values": ("pre-fit: the background-only Asimov data set uses the nominal "
                                                   "backgrounds and auxiliary measurements at their nominal values"
                                                   if nuis != "none" and not nuis.startswith("none") else "not applicable"),
                               "quantile_convention": "asymptotic: band k solves sqrt(q_A(mu)) = Phi^-1(1 - alpha Phi(k)) + k "
                                                      "(Cowan et al. 2011 sec. 4.3)"},
           "fit_status": (res.get("fit_diagnostics") or {}).get("status", "converged")}
    if "observed_upper_limit" in res or "asymptotic_observed_cls_upper_limit" in res:
        out["asymptotic_observed_cls_upper_limit"] = res.get("asymptotic_observed_cls_upper_limit")
    return out


# ---------------------------------------------------------------- toy bands with nuisances (front end)
def _profile_toy_bands(n: int, b: float, sigma_b: float, cl: float, toys: int, seed: int, rec) -> dict:
    if not 10 <= toys <= 2000:
        raise BandsError("with --sigma-b the toy bands come from profile-cls --expected-toys: toys must be in [10, 2000]")
    try:
        res = limits_mod.profile_cls(_count(n), b, sigma_b, cl, max(toys, 1000), toys, seed, rec)
    except limits_mod.LikelihoodError as exc:
        raise BandsError(str(exc)) from None
    exp = dict(res["expected_under_background_only"])
    meta = {k: exp.pop(k) for k in ("pseudo_experiments", "inner_toys")}
    return {"bands": exp, "observed_upper_limit": res["observed_upper_limit"], "toys": toys, "seed": seed,
            "backend": "likelihood_limits.py profile-cls --expected-toys", **meta,
            "band_definition": {"construction": "toys", "statistic": "CLs with the one-sided profile q-tilde",
                                "nuisances": "profiled (Gaussian constraint)",
                                "nuisance_values": "pre-fit: pseudo-experiments drawn at the stated b with the auxiliary "
                                                   "measurement redrawn; inner CLs toys at the profiled background",
                                "quantile_convention": "profile-cls: element round(Phi(k) N) of the sorted limits",
                                "inner_toys": meta["inner_toys"]}}


def _shape_toy_bands(doc: dict, cl: float, toys: int, seed: int, rec) -> dict:
    try:
        res = limits_mod.shape_limit(doc, cl, 0, seed, toys, 16, limits_mod.CLS_MAX_RUNTIME_S, rec)
    except limits_mod.LikelihoodError as exc:
        raise BandsError(str(exc)) from None
    t = res["toy_cls"]
    nuis = doc_nuisances(doc)   # the same label as the asymptotic --input path for the same document
    if nuis != "none":
        values = ("background-only post-fit: background-only toys at the nuisances profiled at mu = 0 on the observed "
                  "data, auxiliaries redrawn")
    else:
        values = "not applicable: background-only toys at the stated backgrounds"
    return {"bands": t["expected"], "observed_upper_limit": t["observed_upper_limit"], "toys": toys, "seed": seed,
            "backend": "likelihood_limits.py shape-limit --cls-toys", "grid_step": t["grid_step"],
            "toys_with_a_failed_fit": t["toys_with_a_failed_fit"], "fit_status": res["fit_diagnostics"]["status"],
            "band_definition": {"construction": "toys", "statistic": "CLs with the one-sided profile q-tilde",
                                "nuisances": nuis, "nuisance_values": values,
                                "quantile_convention": "shape-limit --cls-toys: the background-only q quantile at index "
                                                       "floor((1 - Phi(k)) N) of the sorted toys, limit by log-linear "
                                                       "interpolation of CLs on a 16-point grid"}}


# ---------------------------------------------------------------- comparison
def compare_bands(b: float, cl: float, toys: int, seed: int) -> dict:
    """Asymptotic (Asimov) against toy and exact bands of a known-background counting experiment."""
    asym = asymptotic_bands(b=b, cl=cl)
    toy = counting_toy_bands(b, cl, toys, seed)
    ex = exact_band(b, cl)
    rows = {}
    for name, _ in BANDS:
        t, a, s = toy["bands"][name], asym["bands"][name], toy["mc_sigma"][name]
        rows[name] = {"asymptotic": a, "toys": t, "toys_mc_sigma": s, "exact": ex["bands"][name],
                      "relative_difference_asymptotic_vs_toys": a / t - 1.0 if t > 0 else None,
                      "relative_mc_sigma": s / t if t > 0 else None}
    return {"comparison": rows, "bands_at_n0_limit": {"toys": toy["bands_at_n0_limit"],
                                                       "exact": ex["bands_at_n0_limit"],
                                                       "asymptotic": _at_n0(asym["bands"], cl)},
            "n0_limit": n0_limit(cl), "toys": toys, "seed": seed,
            "band_definitions": {"asymptotic": asym["band_definition"], "toys": toy["band_definition"],
                                 "exact": ex["band_definition"]},
            "note": ("relative differences are relative to the toy value; at low b the lower toy bands sit on the n = 0 "
                     "limit (an atom of the discrete limit distribution), which the asymptotic bands do not have; "
                     "the asymptotic -2 sigma band at b = 0.5 is about 62% below the toy value 2.996")}


# ---------------------------------------------------------------- expected significance
def _z_known(m: int, b: float) -> float:
    """Discovery significance of m events over a known background b, from the exact tail P(N >= m | b), clipped at 0."""
    z = poisson_mod.z_from_log_p(_poisson.log_sf(m, b))
    return 0.0 if z is None else max(z, 0.0)


def _z_profile(m: int, b_aux: float, sigma_b: float) -> float:
    return math.sqrt(limits_mod._q0(float(m), b_aux, sigma_b))


def significance_bands(s: float, b: float, sigma_b: float, toys: int, seed: int) -> dict:
    """Expected discovery significance under s + b: median Asimov Z and toy quantiles of Z (exact enumeration with a
    known background)."""
    s, b = _num(s, "s", 0.0, MAX_B, strict_low=True), _num(b, "b", 0.0, MAX_B, strict_low=True)
    sigma_b = limits_mod._background_error(_num(sigma_b, "sigma_b", 0.0, 100.0), b)
    toys, seed = _toys_seed(toys, seed)
    rng = random.Random(seed)
    values = []
    if sigma_b == 0.0:
        cache: dict[int, float] = {}
        for _ in range(toys):
            m = _poisson.ppf(rng.random(), s + b)
            if m not in cache:
                cache[m] = _z_known(m, b)
            values.append(cache[m])
    else:
        for _ in range(toys):
            m = _poisson.ppf(rng.random(), s + b)
            values.append(_z_profile(m, b + sigma_b * rng.gauss(0.0, 1.0), sigma_b))
    values.sort()
    qb = quantile_band(values)
    out = {"s": s, "b": b, "sigma_b": sigma_b, "toys": toys, "seed": seed, "bands": qb["bands"],
           "mc_sigma": qb["mc_sigma"]}
    if sigma_b == 0.0:
        out["z_asimov"] = math.sqrt(_poisson.asimov_q0_counting(s, b))
        out["z_asimov_formula"] = "Cowan et al. 2011 eq. 97 (sensitivity_and_gof.py asimov-z)"
        out["exact_bands"] = _enumerated_quantiles(lambda m: _z_known(m, b), lambda m: math.exp(_poisson.log_pmf(m, s + b)))
        out["band_definition"] = {"construction": "toys (exact enumeration in exact_bands)",
                                  "statistic": "Z = Phi^-1(1 - P(N >= n | b)), exact Poisson tail, clipped at 0",
                                  "nuisances": "none (known background)", "nuisance_values": "not applicable",
                                  "generation": f"n ~ Poisson(s + b = {s + b:g})", "quantile_convention": QUANTILE_CONVENTION}
    else:
        out["z_asimov"] = _z_profile_asimov(s, b, sigma_b)
        out["z_asimov_formula"] = ("sqrt(q0) on the Asimov data n = s + b, auxiliary at b, Gaussian constraint (the "
                                   "model of these toys)")
        out["z_asimov_poisson_auxiliary"] = _z_asimov_poisson_aux(s, b, sigma_b)
        out["band_definition"] = {"construction": "toys",
                                  "statistic": "Z = sqrt(q0), background profiled under a Gaussian constraint; the "
                                               "per-toy Z is the asymptotic sqrt(q0) significance (Wilks/Chernoff), not a "
                                               "toy-calibrated p-value",
                                  "nuisances": "profiled (Gaussian constraint)",
                                  "nuisance_values": "pre-fit: n ~ Poisson(s + b), auxiliary ~ Normal(b, sigma_b) at the "
                                                     "stated b",
                                  "quantile_convention": QUANTILE_CONVENTION}
    return out


def _z_profile_asimov(s: float, b: float, sigma_b: float) -> float:
    return math.sqrt(limits_mod._q0(s + b, b, sigma_b))


def _z_asimov_poisson_aux(s: float, b: float, sigma_b: float) -> float:
    return math.sqrt(max(_poisson.asimov_q0_counting(s, b, sigma_b ** 2), 0.0))   # shared implementation (R5b)


def _wilson(k: int, n: int, z: float = 1.0) -> tuple[float, float]:
    """Wilson score interval of a binomial fraction k/n (boundary-safe: nonzero width at k = 0 and k = n)."""
    p = k / n
    den = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def _n_critical(b: float, z: float) -> int:
    """Smallest n with P(N >= n | b) <= 1 - Phi(z) (the exact discovery threshold of a known-background count)."""
    log_alpha = math.log(0.5 * math.erfc(z / math.sqrt(2.0))) if z < 37 else -0.5 * z * z - math.log(z * math.sqrt(2 * math.pi))
    m = max(0, int(b))
    while _poisson.log_sf(m, b) > log_alpha:
        m += 1
    while m > 0 and _poisson.log_sf(m - 1, b) <= log_alpha:
        m -= 1
    return m


def power_curve(s_values, b: float, z: float = 3.0, sigma_b: float = 0.0, toys: int = 0, seed: int | None = None) -> dict:
    """Discovery probability P(Z >= z | s + b) for each s: exact with a known background, toys with sigma_b."""
    b = _num(b, "b", 0.0, MAX_B, strict_low=True)
    z = _num(z, "z", 0.0, 30.0, strict_low=True)
    sigma_b = limits_mod._background_error(_num(sigma_b, "sigma_b", 0.0, 100.0), b)
    if not isinstance(s_values, (list, tuple)) or not s_values or len(s_values) > 200:
        raise BandsError("s_values must be a list of 1..200 signal values")
    s_values = [_num(v, "s", 0.0, MAX_B) for v in s_values]
    rows = []
    if sigma_b == 0.0:
        nc = _n_critical(b, z)
        for s in s_values:
            rows.append({"s": s, "discovery_probability": math.exp(_poisson.log_sf(nc, s + b))})
        meta = {"method": "exact Poisson tail", "n_critical": nc}
    else:
        toys, seed = _toys_seed(toys, seed)
        for i, s in enumerate(s_values):
            rng = random.Random(seed + i)
            k = sum(_z_profile(_poisson.ppf(rng.random(), s + b), b + sigma_b * rng.gauss(0.0, 1.0), sigma_b) >= z
                    for _ in range(toys))
            lo, hi = _wilson(k, toys)
            rows.append({"s": s, "discovery_probability": k / toys, "wilson_68": [lo, hi], "toys": toys,
                         "seed": seed + i})
        meta = {"method": "toys: Z = sqrt(q0), background profiled under a Gaussian constraint, auxiliary redrawn; "
                          "the per-toy Z is the asymptotic sqrt(q0) significance (Wilks/Chernoff), not a toy-calibrated "
                          "p-value"}
    return {"b": b, "sigma_b": sigma_b, "z": z, "curve": rows, **meta,
            "definition": "discovery probability (power) P(Z >= z | s + b) against the signal s"}


# ---------------------------------------------------------------- sensitivity summary
def _fc_average_upper_limit(b: float, cl: float, sigma_b: float) -> dict:
    total, mass, m = 0.0, 0.0, 0
    while True:
        p = math.exp(_poisson.log_pmf(m, b))
        try:
            ul = poisson_mod.fc_interval(m, b, cl, None, sigma_b, 40, False)["upper"]
        except poisson_mod.DiagnosticsError as exc:
            raise BandsError(f"fc-interval: {exc}") from None
        total += p * ul
        mass += p
        m += 1
        if 1.0 - mass < TAIL_MASS and m > b:
            break
        if m > 2000:
            raise BandsFailed("the FC average did not converge within n <= 2000")
    return {"value": total, "terms": m, "omitted_poisson_mass": max(0.0, 1.0 - mass), "cl": cl,
            "construction": ("plain unified construction (fc-interval --plain-construction): the monotone-in-b "
                             "adjustment of the published tables lengthens some upper ends and costs about 100 times "
                             "more")}


def _discovery_potential(b: float, z: float, power: float) -> dict:
    nc = _n_critical(b, z)
    log_target = math.log(power)
    f = lambda s: _poisson.log_sf(nc, s + b) - log_target  # noqa: E731  increasing in s
    top = nc + 40.0 * math.sqrt(nc + 1.0) + 60.0
    s_exact = 0.0 if f(0.0) >= 0 else bisect(f, 0.0, top, 200, increasing=True, error=BandsFailed,
                                              what="the discovery potential")
    za = lambda s: math.sqrt(_poisson.asimov_q0_counting(s, b)) - z  # noqa: E731  shared implementation (R5b)
    s_asimov = bisect(za, 0.0, 10.0 * (z * math.sqrt(b) + z * z) + 10.0, 200, increasing=True, error=BandsFailed,
                      what="the Asimov discovery signal")
    return {"z": z, "power": power, "n_critical": nc, "signal_exact": s_exact, "signal_asimov_median": s_asimov,
            "definition": ("smallest s with P(N >= n_crit | s + b) >= power, n_crit the exact Poisson threshold at z "
                           "(signal_exact); the Asimov signal_asimov_median solves Z_A(s, b) = z (power about 0.5)")}


def punzi_fom(efficiency: float, b: float, a: float) -> float:
    """Punzi figure of merit eps / (a/2 + sqrt(b)) (Punzi 2003, physics/0308063)."""
    return efficiency / (a / 2.0 + math.sqrt(b))


def sensitivity(b: float, sigma_b: float = 0.0, cl: float = 0.95, fc_cl: float = 0.90, z: float = 5.0,
                power: float = 0.5, efficiency: float | None = None) -> dict:
    b = _num(b, "b", 0.0, MAX_B, strict_low=True)
    sigma_b = _num(sigma_b, "sigma_b", 0.0, 100.0)
    cl, fc_cl = _cl(cl), _cl(fc_cl)
    z = _num(z, "z", 0.0, 30.0, strict_low=True)
    power = _num(power, "power", 0.0, 1.0, strict_low=True)
    if power >= 1.0:
        raise BandsError("power must lie strictly between 0 and 1")
    try:
        cls = poisson_mod.cls_limit(int(round(b)), b, cl, sigma_b)
    except poisson_mod.DiagnosticsError as exc:
        raise BandsError(f"cls-limit: {exc}") from None
    out = {"b": b, "sigma_b": sigma_b,
           "median_expected_cls_limit": {"value": cls["expected_under_background_only"]["median"], "cl": cl,
                                         "bands": cls["expected_under_background_only"],
                                         "backend": "poisson_diagnostics.py cls-limit",
                                         "definition": "median over background-only counts of the CLs upper limit"},
           "fc_average_upper_limit": {**_fc_average_upper_limit(b, fc_cl, sigma_b),
                                      "backend": "poisson_diagnostics.py fc-interval",
                                      "definition": ("Feldman-Cousins sensitivity: the mean over n ~ Poisson(b) of the "
                                                     "FC upper end (Feldman and Cousins 1998, sec. VI)")}}
    if sigma_b == 0.0:
        out["discovery_potential"] = _discovery_potential(b, z, power)
    else:
        out["discovery_potential"] = {"value": None, "note": "computed for a known background only; use power-curve "
                                                             "--sigma-b with toys"}
    if efficiency is not None:
        eff = _num(efficiency, "efficiency", 0.0, 1.0, strict_low=True)
        out["punzi_fom"] = {"value": punzi_fom(eff, b, z), "efficiency": eff, "a": z,
                            "definition": "eps / (a/2 + sqrt(b)), a = z (Punzi 2003, physics/0308063); a figure of merit "
                                          "for choosing a selection when the signal rate is unknown, not a significance"}
    if sigma_b > 0:
        out["note"] = ("with sigma_b the median expected limit and the FC upper ends marginalize the background over a "
                       "truncated normal prior (Cousins-Highland), a prior-predictive approximation")
    return out


# ---------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="command", required=True)

    def counting(q, need_b=False, cl=True):
        q.add_argument("--b", type=float, required=need_b, help="expected background count")
        q.add_argument("--sigma-b", type=float, default=0.0, help="background uncertainty (absolute)")
        if cl:   # significance-bands and power-curve have no confidence level
            q.add_argument("--cl", type=float, default=0.95)
    a = sub.add_parser("asymptotic-limit-bands", help="Asimov expected CLs bands (routes to toys at low counts)")
    counting(a)
    a.add_argument("--n", type=int, help="observed count (counting form; default round(b))")
    a.add_argument("--input", help="multibin-limit or shape-limit JSON")
    a.add_argument("--toys", type=int, default=0, help="toys for the route to toy-limit-bands")
    a.add_argument("--seed", type=int, help="seed for the route to toy-limit-bands")
    t = sub.add_parser("toy-limit-bands", help="toy expected CLs bands")
    counting(t)
    t.add_argument("--n", type=int, help="observed count (needed with --sigma-b)")
    t.add_argument("--input", help="shape-limit JSON")
    t.add_argument("--toys", type=int, required=True)
    t.add_argument("--seed", type=int, required=True)
    c = sub.add_parser("compare-bands", help="asymptotic versus toy bands, known background")
    counting(c, need_b=True)
    c.add_argument("--toys", type=int, required=True)
    c.add_argument("--seed", type=int, required=True)
    g = sub.add_parser("significance-bands", help="expected discovery significance bands")
    g.add_argument("--s", type=float, required=True)
    counting(g, need_b=True, cl=False)
    g.add_argument("--toys", type=int, required=True)
    g.add_argument("--seed", type=int, required=True)
    w = sub.add_parser("power-curve", help="discovery probability against the signal")
    w.add_argument("--s-values", required=True, help="comma-separated signal values")
    counting(w, need_b=True, cl=False)
    w.add_argument("--z", type=float, default=3.0, help="discovery threshold in sigma")
    w.add_argument("--toys", type=int, default=0)
    w.add_argument("--seed", type=int)
    s = sub.add_parser("sensitivity", help="sensitivity definitions side by side")
    counting(s, need_b=True)
    s.add_argument("--fc-cl", type=float, default=0.90)
    s.add_argument("--z", type=float, default=5.0, help="discovery significance (also the Punzi a)")
    s.add_argument("--power", type=float, default=0.5, help="discovery probability of the discovery potential")
    s.add_argument("--efficiency", type=float, help="signal efficiency for the Punzi figure of merit")
    for q in (a, t, c, g, w, s):
        applicability.add_argument(q)
    return p


def _context(args) -> applicability.Context:
    return applicability.Context(applicability.load(ENTRY, args.command),
                                 applicability.read_options(args.applicability, BandsError), error=BandsError)


def _flt(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _toy_limit_bands(args, ctx) -> dict:
    """toy-limit-bands: known-background toys, profile-cls (sigma_b) or shape-limit --cls-toys (--input)."""
    rec = limits_mod.ToyRecord(limits_mod.ENSEMBLE_SAMPLE_TOYS)
    if args.input:
        doc = _read_json(args.input)
        if "nuisances" not in doc and _uncertainty_kind(doc) != "none":
            raise BandsError("toy-limit-bands --input takes a shape-limit document (express the background "
                             "uncertainty as a background_norm nuisance)")
        doc = {k: v for k, v in doc.items() if k != "background_uncertainty"}
        doc.setdefault("nuisances", [])
        res = _shape_toy_bands(doc, args.cl, args.toys, args.seed, rec)
        ctx.check("fit-converged", res["fit_status"] != "failed")
        ctx.check("toys-in-lower-band", args.toys * _ND.cdf(-2))
        if rec.generation:
            ctx.ensemble("conditional-fluctuated-aux", **rec.sample(),
                         conditional=limits_mod._shape_conditional(doc, rec.point[0]))
        if res["fit_status"] == "incomplete":
            res["status"] = "incomplete"
        elif res["fit_status"] == "failed":
            res["status"] = "failed"
        return res
    if args.b is None:
        raise BandsError("give --b (counting experiment) or --input")
    b = _num(args.b, "b", 0.0, MAX_B)
    sig = limits_mod._background_error(_num(args.sigma_b, "sigma_b", 0.0, 100.0), b)
    if sig > 0:
        if args.n is None:
            raise BandsError("--sigma-b needs --n (the profiled background of the observed count sets the toys)")
        if b > 0:
            ctx.check("gaussian-constraint-width", sig / b)
        res = _profile_toy_bands(args.n, b, sig, args.cl, args.toys, args.seed, rec)
        ctx.check("toys-in-lower-band", args.toys * _ND.cdf(-2))
        ctx.ensemble("conditional-fluctuated-aux", **rec.sample(),
                     conditional=[rec.point[0], limits_mod._b_hat(args.n, rec.point[0], b, sig)] if rec.point else None)
        return res
    gen: list = []
    res = counting_toy_bands(b, args.cl, args.toys, args.seed, gen)
    res["exact"] = exact_band(b, args.cl)
    if args.n is not None:
        res["observed_upper_limit"] = cls_counting_limit(_count(args.n), b, args.cl)
    ctx.check("toys-in-lower-band", args.toys * _ND.cdf(-2))
    ctx.ensemble("conditional-fluctuated-aux", aux=None, generation=gen, conditional=[0.0])
    return res


def run(args) -> tuple[dict, applicability.Context]:
    ctx = _context(args)
    cmd = args.command
    if hasattr(args, "cl"):
        args.cl = _cl(args.cl)
    if getattr(args, "toys", None) is not None and args.toys < 0:
        raise BandsError(f"toys must be a non-negative integer, got {args.toys}")
    if cmd == "compare-bands" and (not _flt(args.sigma_b) or args.sigma_b != 0.0):
        raise BandsError("compare-bands takes a known background (sigma_b = 0)")
    if cmd == "asymptotic-limit-bands":
        if args.input:
            doc = _read_json(args.input)
            res = asymptotic_bands(cl=args.cl, doc=doc)
            bmin = _min_background(doc)
        else:
            if args.b is None:
                raise BandsError("give --b (counting experiment) or --input")
            res = asymptotic_bands(args.b, args.sigma_b, args.n, args.cl)
            bmin = args.b
        ctx.check("fit-converged", res["fit_status"] != "failed")
        item = ctx.check("asymptotic-band-counts", bmin,
                         message=f"smallest expected background {bmin:g} is below the asymptotic-band-counts threshold: "
                                 "the Asimov bands are outside their domain (at b = 0.5 the -2 sigma band is about 62% "
                                 "low); routed to toy-limit-bands")
        if ctx.fired.get("asymptotic-band-counts") == "route":
            if not args.toys or args.seed is None:
                raise BandsError("asymptotic-band-counts routes to toy-limit-bands at these counts: give --toys and "
                                 "--seed (or run toy-limit-bands)")
            targs = argparse.Namespace(**{**vars(args), "command": "toy-limit-bands"})
            tctx = applicability.Context(applicability.load(ENTRY, "toy-limit-bands"), ctx.options, error=BandsError)
            toy = _toy_limit_bands(targs, tctx)
            toy_ledger = tctx.ledger()
            res = {**toy, "routed_from": "asymptotic-limit-bands", "asymptotic_bands_not_used": res["bands"],
                   "asymptotic_band_definition": res["band_definition"], "toy_assumption_ledger": toy_ledger}
            if tctx.warnings:
                res["warnings"] = list(tctx.warnings)
            res["status"] = tctx.status(res.get("status", "ok"))
            res["route"] = {"condition": item["name"], "action": item["action"]}
        if res.get("fit_status") == "failed":
            res["status"] = "failed"
        ctx.flip_flopping()
        return res, ctx
    if cmd == "toy-limit-bands":
        res = _toy_limit_bands(args, ctx)
        ctx.flip_flopping()
        return res, ctx
    if cmd == "compare-bands":
        res = compare_bands(args.b, args.cl, args.toys, args.seed)
        ctx.check("asymptotic-band-counts", args.b,
                  message=f"b = {args.b:g} is below the asymptotic-band-counts threshold: the asymptotic bands differ "
                          "from the toy bands by more than the approximation is meant to (see comparison)")
        ctx.check("toys-in-lower-band", args.toys * _ND.cdf(-2))
        return res, ctx
    if cmd == "significance-bands":
        res = significance_bands(args.s, args.b, args.sigma_b, args.toys, args.seed)
        if args.sigma_b > 0:
            ctx.check("gaussian-constraint-width", args.sigma_b / args.b)
        ctx.check("toys-in-lower-band", args.toys * _ND.cdf(-2))
        return res, ctx
    if cmd == "power-curve":
        try:
            svals = [float(x) for x in args.s_values.split(",") if x.strip()]
        except ValueError:
            raise BandsError(f"--s-values must be comma-separated numbers, got {args.s_values!r}") from None
        res = power_curve(svals, args.b, args.z, args.sigma_b, args.toys, args.seed)
        if args.sigma_b > 0:
            ctx.check("gaussian-constraint-width", args.sigma_b / args.b)
        return res, ctx
    res = sensitivity(args.b, args.sigma_b, args.cl, args.fc_cl, args.z, args.power, args.efficiency)
    ctx.check("background-known", args.sigma_b > 0,
              message=f"sigma_b = {args.sigma_b:g}: the background is marginalized over a truncated normal prior "
                      "(Cousins-Highland), a prior-predictive approximation; the discovery potential is not computed")
    if args.efficiency is not None:
        ctx.check("punzi-background", args.b)
    return res, ctx


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        try:
            out, ctx = run(args)
        except applicability.DeclarationMissing as exc:
            print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=1))
            return 3
    except (BandsError, poisson_mod.DiagnosticsError, limits_mod.LikelihoodError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=1))
        return 2
    except BandsFailed as exc:
        print(json.dumps({"label": LABEL, "status": "failed", "error": str(exc)}, indent=1))
        return 1
    out = {"label": LABEL, "operation": args.command, **out}
    out.setdefault("status", "ok")
    out = ctx.finish(out)
    print(json.dumps({**out, "trace": trace.provenance()}, indent=1))
    return {"ok": 0, "failed": 1, "refused": 1, "incomplete": 3}.get(out["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
