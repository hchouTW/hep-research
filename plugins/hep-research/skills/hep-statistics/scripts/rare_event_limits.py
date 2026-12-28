"""Low-background and rare-event searches (hep-statistics DOM-5): Yellin's maximum gap and optimum interval upper
limits with an unknown background, the Rolke profile-likelihood interval for a count with an uncertain background and
efficiency, the counting discovery limit and the neutrino fog of a direct-detection search.

A thin domain package (Part B section 2.1 G4): it maps events through the declared signal spectrum, assembles the
counting model and sets the domain defaults. The Rolke interval uses the fits of core/stats/intervals.py (INF-1) and,
with toys, its Feldman-Cousins neyman construction on the same model (toys follow core/stats/toy_ensemble.py: the
ensemble kind is declared, every toy has the seed toy_seed(seed, i)). Discovery limits and the fog use the sensitivity
definitions of expected_bands.py and sensitivity_and_gof.py (UNC-4, their single owner). Yellin's statistics have no
general engine; they are computed here (a recorded design deviation). Output is labeled [General method]; nothing here
is the performance of any experiment, and there are no built-in detector values.

Subcommands:
  max-gap           --input FILE [--cl CL]
                    Yellin's maximum gap (Phys. Rev. D 66, 032005 (2002), Eq. 2): the events are mapped to the signal
                    cumulative fraction u = F(E) of the declared spectrum over the window; the largest gap g between
                    neighbouring events (window edges included) has x = mu g expected signal events, and the upper
                    limit on mu (expected signal events in the window) solves C0(x, mu) = CL with
                    C0 = sum_{k=0}^{m} e^{-kx} [(kx - mu)^k - k (kx - mu)^(k-1)] / k!, m = floor(mu / x).
  optimum-interval  --input FILE [--cl CL]
                    Yellin's optimum interval: for every n up to the event count the largest interval with at most n
                    events (length l_n in u), C_n(l_n, mu) the probability under signal only that the largest such
                    interval is shorter, C_max = max_n C_n; mu is excluded when C_max exceeds C_max-bar(CL, mu), the CL
                    quantile of C_max under signal only. C_n and C_max-bar are calibrated by Monte Carlo on the
                    registered grid of mu (assets/rare_event_limits_cmax.json: seed, toy count and the C_max-bar table
                    with its order-statistic error); the limit is the first excluded grid value (conservative by at most one
                    grid step: 0.05 below mu = 5, 3 % above) and the linear interpolation is shown beside it. Needs
                    NumPy (without it: incomplete, exit 3).
  calibrate         [--cl CL ...] [--toys K] [--seed S] [--mu-max M]
                    The C_max-bar table on the grid (two independent toy sets per grid value: set A defines C_n, set B
                    gives the C_max quantile); the registered table is this output at the registered seed and toy
                    count. Needs NumPy.
  rolke             --n N (--b B --sigma-b SB | --off M --tau T | --b B) [--efficiency E [--sigma-eff SE] |
                    --eff-trials M --eff-passed K] [--cl CL] [--toys T --seed S --ensemble KIND --poi-range LO HI
                    --points N]
                    Rolke, Lopez and Conrad (Nucl. Instrum. Meth. A551 (2005) 493): n ~ Pois(e s + b) with b from an
                    OFF count M ~ Pois(tau b) or a Gaussian measurement, e from a binomial count K of M trials or a
                    Gaussian measurement (or known); the interval {s >= 0 : 2 (NLL_p(s) - NLL_p(s-hat)) <= z^2}, s-hat
                    the MLE bounded at s >= 0, z = Phi^-1((1 + CL)/2) (two-sided, so the interval goes over from an
                    upper limit to two-sided without a choice; profile fits take the exact minimum of the
                    convex problem; replaced_fits counts the engine's fits that failed or stopped above it, for the
                    asymptotic interval, the toys' generation points and the toy construction). Below the
                    asymptotic-counts threshold the asymptotic interval needs calibration: with --toys the engine's
                    Feldman-Cousins construction on this model replaces it (method switched), without toys the run is
                    incomplete (exit 3) and the asymptotic interval is reported under not_used.
  discovery         --b B [--sigma-b SB] [--z Z] [--power P] [--signal-per-unit S]
                    The counting discovery limit: the smallest signal with P(Z >= z) >= power (UNC-4's discovery
                    potential, exact Poisson tail for a known background); with --sigma-b the median (power 0.5)
                    Asimov signal with Z_A(s, b, sigma_b) = z (G. Cowan, 2012 note, eq. 20; sensitivity_and_gof.py
                    asimov-z). A known-background discovery reached with at most 2 events warns
                    (discovery-few-events).
  neutrino-fog      --input FILE
                    The median discovery limit against exposure for a signal and an irreducible background of known
                    rate per exposure with a fractional normalization uncertainty, and the index
                    n = -(d ln sigma_DL / d ln exposure)^-1 (O'Hare, Phys. Rev. Lett. 127, 251802 (2021)): about 1
                    background free, about 2 Poisson limited, above 2 the neutrino fog (the background uncertainty
                    limits the gain from exposure). Counting only: spectral discrimination is not used.

Input of max-gap and optimum-interval (JSON): window [lo, hi]; events [E, ...] (every event in the window);
signal_spectrum {energies [...], rates [...]} (dR/dE at increasing energies covering the window, linear between nodes,
any units) or {from "dm_direct_rate", output <the JSON of hep-theory's dm_direct_rate.py rate>, exposure (target mass
times live time in its rate unit, kg day)}; optional signal_per_unit (expected signal events in the window per unit of
the signal parameter, for example per cm^2 of cross section; from dm_direct_rate it is computed). The upper limit is on
mu, the expected number of signal events in the window; with signal_per_unit also on the parameter.
Input of neutrino-fog (JSON): signal_per_unit_exposure (signal events per unit cross section per unit exposure),
background_per_exposure (> 0), background_uncertainty (fractional, >= 0), exposures [...] (increasing, at least 3),
optional z (default 3).

Yellin's methods are conservative: no background is subtracted (the ledger records "no background subtraction"), they
need a known signal spectral shape, they give upper limits only and never a discovery claim, and their coverage is a
property of the ensemble, not of each data set. Results that mix them with known-background methods must say so.
These two rules are stated in the output ("statement"); the tool does not enforce them (it cannot see how its
results are used).
Applicability (hep-statistics R6b): every subcommand checks the conditions declared in
contracts/tool_contracts/rare_event_limits.json (through core/stats/applicability_table.json) and prints them as
"assumption_ledger"; rolke with toys adds the conditions of the engine's neyman operation. --applicability FILE gives
overrides and declarations (references/applicability.md).
Exit codes: 0 ok; 1 failed (a fit on the data failed, a limit not bracketed or outside the evaluated range or the
calibrated grid, no registered table, or the calibration differs from it; a failed run prints no upper limit, its
value is under not_used); 2 rejected input; 3 incomplete (a calibration that needs toys was not run, toy fits failed, NumPy
missing, or the applicability declaration is missing). Standard library only except optimum-interval and calibrate.
Importable: Spectrum, parse_events_input, unit_positions, max_gap, c0, max_gap_limit, interval_lengths,
OptimumCalibration, optimum_interval_limit, rolke, discovery, neutrino_fog.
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
import decimal
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

try:  # importing this module changes sys.path only when the plugin root is not importable yet
    import core.stats  # noqa: F401
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from core import trace  # noqa: E402
from core.stats import applicability  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats import toy_ensemble as te  # noqa: E402
from core.stats.fit_diagnostics import EDM_TOL  # noqa: E402

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/rare_event_limits.py"   # key of the declarations in the applicability table
SCRIPTS = Path(__file__).resolve().parent
TABLE_PATH = SCRIPTS.parent / "assets" / "rare_event_limits_cmax.json"
CAL_SEED = 202669599            # registered seed of the C_max calibration (toy_seed(CAL_SEED, 2 j + set))
CAL_TOYS = 20000                # registered toys per set and grid value
CAL_LEVELS = (0.9, 0.95)        # confidence levels of the registered table
MU_GRID = tuple([round(0.5 + 0.05 * k, 6) for k in range(90)] + [round(5.0 * 1.03 ** k, 6) for k in range(0, 80)])
MAX_EVENTS = 10000              # events of one data set (input check)
MAX_NODES = 10000               # spectrum nodes
MAX_MU = 2.0e5                  # the maximum-gap sum is evaluated up to this mean (covers MAX_EVENTS evenly spaced)
C0_ABS_TOL = 1e-10              # absolute rounding allowed in the double-precision C0 sum (else decimal arithmetic)
MIN_EXPECTED_COUNT = 10.0       # [Proposal] the asymptotic-counts screen of rolke (the contract's default)
ASIMOV_MIN_BACKGROUND = 10.0    # [Proposal] background below which the Asimov discovery signal is replaced (fog)
TABLE_TOL = 1e-12               # run-time calibration against the registered table
REFIT_AGREE = 1e-10             # two refits of a failed Rolke conditional fit must agree this well in NLL
EXACT_EVENT = "rolke_exact_minimum"   # fit_diagnostics event: fits replaced by the exact minimum of the Rolke model
REPLACED_USES = ("asymptotic_interval", "toy_generation", "toy_construction")   # the keys of replaced_fits
IMPOSSIBLE_NLL = 1e300          # stands for +inf at probability 0 (n > 0, s = b = 0): the engine takes finite values only
CONSTANT_AUX = 1e-3             # toys with equal auxiliary counts at least this probable do not decide the ensemble check
ON_BOUND = 1.0                  # e sits on its lower bound 1e-9 when within ON_BOUND x 1e-9 of it
_ND = NormalDist()
_LOADED: dict = {}


class RareError(ValueError):
    """Rejected input (exit 2)."""


class RareFailed(RuntimeError):
    """A fit on the data failed, a limit was not bracketed or the calibration is wrong (exit 1); `fields` (optional)
    go into the failed JSON next to the error."""

    def __init__(self, message: str, fields: dict | None = None) -> None:   # noqa: D107
        super().__init__(message)
        self.fields = fields or {}


class RareIncomplete(RuntimeError):
    """A needed dependency is missing (incomplete, exit 3)."""


def _sibling(name: str):
    """A script of this skill, loaded from its file (it is not a package)."""
    if name not in _LOADED:
        spec = importlib.util.spec_from_file_location(f"_rare_event_{name}", SCRIPTS / f"{name}.py")
        if spec is None or spec.loader is None:   # pragma: no cover
            raise RareFailed(f"cannot load {name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _LOADED[name] = mod
    return _LOADED[name]


def _numpy():
    try:
        import numpy
    except ImportError:
        raise RareIncomplete("NumPy is needed for the optimum interval and its calibration (install it, or use "
                             "max-gap, which needs only the standard library)") from None
    return numpy


def _num(x, what: str, low=None, high=None, strict_low=False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise RareError(f"{what} must be a finite number")
    x = float(x)
    if low is not None and (x < low or (strict_low and x == low)):
        raise RareError(f"{what} must be {'>' if strict_low else '>='} {low:g}")
    if high is not None and x > high:
        raise RareError(f"{what} must be <= {high:g}")
    return x


def _check_cl(cl) -> float:
    cl = _num(cl, "--cl", 0.0, 1.0, strict_low=True)
    if cl >= 1.0:
        raise RareError("--cl must lie in (0, 1)")
    return cl


# ------------------------------------------------------------------------------------------- spectrum
class Spectrum:
    """A signal spectrum dR/dE, linear between nodes; cdf(E) is the signal fraction below E within the window."""

    def __init__(self, energies, rates, window) -> None:
        if not isinstance(energies, list) or not isinstance(rates, list) or len(energies) != len(rates):
            raise RareError("signal_spectrum needs energies and rates lists of equal length")
        if not 2 <= len(energies) <= MAX_NODES:
            raise RareError(f"signal_spectrum needs 2 to {MAX_NODES} nodes")
        e = [_num(v, "a spectrum energy") for v in energies]
        r = [_num(v, "a spectrum rate", 0.0) for v in rates]
        if any(b <= a for a, b in zip(e, e[1:])):
            raise RareError("signal_spectrum energies must increase strictly")
        lo, hi = window
        if e[0] > lo or e[-1] < hi:
            raise RareError(f"signal_spectrum must cover the window [{lo:g}, {hi:g}] (nodes {e[0]:g} to {e[-1]:g})")
        self.e, self.r, self.lo, self.hi = e, r, lo, hi
        self.total = self._integral(lo, hi)
        if not self.total > 0:
            raise RareError("the signal spectrum integrates to zero over the window")

    def rate(self, x: float) -> float:
        e, r = self.e, self.r
        lo, hi = 0, len(e) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if e[mid] <= x:
                lo = mid
            else:
                hi = mid
        t = (x - e[lo]) / (e[hi] - e[lo])
        return r[lo] + t * (r[hi] - r[lo])

    def _integral(self, a: float, b: float) -> float:
        """Exact integral of the piecewise-linear rate from a to b (a <= b, both inside the nodes)."""
        if b <= a:
            return 0.0
        pts = [a] + [x for x in self.e if a < x < b] + [b]
        return math.fsum(0.5 * (y - x) * (self.rate(x) + self.rate(y)) for x, y in zip(pts, pts[1:]))

    def cdf(self, x: float) -> float:
        return min(1.0, max(0.0, self._integral(self.lo, x) / self.total))


def _spectrum_from(doc: dict, window) -> tuple[Spectrum, float | None, dict]:
    spec = doc.get("signal_spectrum")
    if not isinstance(spec, dict):
        raise RareError("signal-shape-declared: the input needs signal_spectrum (Yellin's methods need a known signal "
                        "spectral shape)")
    if spec.get("from") == "dm_direct_rate":
        out = spec.get("output")
        if not isinstance(out, dict) or not isinstance(out.get("rows"), list):
            raise RareError("signal_spectrum.output must be the JSON output of dm_direct_rate.py rate (with rows)")
        try:
            energies = [row["er_kev"] for row in out["rows"]]
            rates = [row["dR_dE_per_kg_day_kev"] for row in out["rows"]]
            sigma = out["inputs"]["sigma_n_cm2"]
        except (KeyError, TypeError):
            raise RareError("signal_spectrum.output lacks rows[].er_kev, rows[].dR_dE_per_kg_day_kev or "
                            "inputs.sigma_n_cm2") from None
        s = Spectrum(energies, rates, window)
        exposure = _num(spec.get("exposure"), "signal_spectrum.exposure (kg day)", 0.0, strict_low=True)
        sigma = _num(sigma, "inputs.sigma_n_cm2", 0.0, strict_low=True)
        per_unit = s.total * exposure / sigma
        return s, per_unit, {"from": "dm_direct_rate", "exposure_kg_day": exposure, "sigma_n_cm2": sigma,
                             "parameter": "sigma_n_cm2", "energy_unit": "keV"}
    s = Spectrum(spec.get("energies"), spec.get("rates"), window)
    per_unit = doc.get("signal_per_unit")
    if per_unit is not None:
        per_unit = _num(per_unit, "signal_per_unit", 0.0, strict_low=True)
    return s, per_unit, {"from": "table"}


def parse_events_input(doc) -> tuple[list, Spectrum, float | None, dict]:
    """The events (sorted), the spectrum, signal_per_unit and a provenance note of a max-gap or optimum-interval
    input."""
    if not isinstance(doc, dict):
        raise RareError("the input must be a JSON object")
    w = doc.get("window")
    if not isinstance(w, list) or len(w) != 2:
        raise RareError("window must be [lo, hi]")
    lo, hi = _num(w[0], "window lo"), _num(w[1], "window hi")
    if not hi > lo:
        raise RareError("window hi must exceed lo")
    ev = doc.get("events")
    if not isinstance(ev, list) or len(ev) > MAX_EVENTS:
        raise RareError(f"events must be a list of at most {MAX_EVENTS} energies")
    events = sorted(_num(v, "an event energy") for v in ev)
    spec, per_unit, note = _spectrum_from(doc, (lo, hi))
    return events, spec, per_unit, dict(note, window=[lo, hi])


def unit_positions(events: list, spec: Spectrum) -> list:
    return [spec.cdf(x) for x in events]


def _inside(ctx, events: list, spec: Spectrum) -> None:
    out = [x for x in events if not spec.lo <= x <= spec.hi]
    ctx.check("events-inside-window", not out, evidence={"outside": out[:10], "count": len(out)})


# ------------------------------------------------------------------------------------------- maximum gap
def max_gap(u: list) -> tuple[float, int]:
    """The largest gap between neighbouring points of [0] + sorted(u) + [1], and the index of its left end."""
    p = [0.0] + sorted(u) + [1.0]
    gaps = [b - a for a, b in zip(p, p[1:])]
    i = max(range(len(gaps)), key=lambda k: gaps[k])
    return gaps[i], i


def _c0_terms(x: float, mu: float, m: int) -> list:
    """(sign, log magnitude) of each term of the C0 series: term k = e^{-kx} / k! * d^(k-1) (d - k), d = kx - mu."""
    out = []
    for k in range(m + 1):
        d = k * x - mu
        if k == 0:
            out.append((1.0, 0.0))
        elif d == 0.0:
            if k == 1:
                out.append((-1.0, -x))         # d^0 (0 - 1) = -1
        else:                                  # d < 0 and d - k < 0: the sign is (-1)^k
            out.append((1.0 if k % 2 == 0 else -1.0,
                        (k - 1) * math.log(-d) + math.log(k - d) - k * x - math.lgamma(k + 1)))
    return out


def _c0_exact(x: float, mu: float, m: int, digits: int) -> float:
    """The C0 series summed in decimal arithmetic with enough digits for its cancellation (the float inputs are exact)."""
    with decimal.localcontext() as ctx:
        ctx.prec = digits
        X, MU = decimal.Decimal(x), decimal.Decimal(mu)
        total, fact = decimal.Decimal(0), decimal.Decimal(1)
        for k in range(m + 1):
            if k:
                fact *= k
            d = k * X - MU
            lead = d ** k - (k * d ** (k - 1) if k else 0)
            total += (-k * X).exp() * lead / fact
        return float(total)


def c0(x: float, mu: float) -> float:
    """Yellin's C0(x, mu): probability that the maximum gap is smaller than x (expected signal events) for a signal
    mean mu (Eq. 2, with (kx - mu)^k (1 + k / (mu - kx)) written as (kx - mu)^k - k (kx - mu)^(k-1)).

    The terms are formed in log space with their sign kept, so no power overflows. The series alternates; when its
    largest term would leave less than C0_ABS_TOL absolute precision in double precision, it is summed again in
    decimal arithmetic with enough digits."""
    if not x > 0 or not mu > 0:
        return 0.0
    if x >= mu:
        return 1.0 - math.exp(-mu) if x == mu else 1.0
    m = int(mu // x)
    terms = _c0_terms(x, mu, m)
    top = max(lg for _, lg in terms)
    if top + math.log((m + 1) * sys.float_info.epsilon) > math.log(C0_ABS_TOL):
        value = _c0_exact(x, mu, m, int(top / math.log(10)) + 30)
    else:
        value = math.fsum(sg * math.exp(lg) for sg, lg in terms)
    return min(1.0, max(0.0, value))


def max_gap_limit(u: list, cl: float) -> dict:
    """The maximum-gap upper limit on mu: the smallest mu with C0(mu g, mu) >= cl."""
    g, i = max_gap(u)
    f = lambda mu: c0(mu * g, mu) - cl  # noqa: E731
    lo, hi = 1e-9, max(1.0, -math.log(1.0 - cl) / g)
    while f(hi) < 0:
        lo, hi = hi, 2.0 * hi
        if hi > MAX_MU:
            raise RareFailed(f"the maximum-gap limit lies above mu = {MAX_MU:g} (outside the evaluated range)")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if f(mid) >= 0:
            hi = mid
        else:
            lo = mid
        if hi - lo <= 1e-12 * hi:
            break
    return {"upper_limit": hi, "gap_fraction": g, "gap_index": i, "x_at_limit": hi * g, "c0_at_limit": c0(hi * g, hi)}


# ------------------------------------------------------------------------------------------- optimum interval
def interval_lengths(u) -> list:
    """l_n for n = 0..N: the largest interval of [0, 1] with at most n of the points u (window edges as ends)."""
    p = [0.0] + sorted(u) + [1.0]
    n = len(p) - 2
    return [max(p[i + m + 1] - p[i] for i in range(n - m + 1)) for m in range(n + 1)]


def _toy_lengths(np, rng, mu: float, k: int):
    counts = rng.poisson(mu, size=k)
    top = int(counts.max()) if k else 0
    u = rng.random((k, top))
    u[np.arange(top)[None, :] >= counts[:, None]] = 1.0
    u.sort(axis=1)
    p = np.concatenate([np.zeros((k, 1)), u, np.ones((k, 1))], axis=1)
    lengths = np.empty((k, top + 1))
    for m in range(top + 1):
        lengths[:, m] = (p[:, m + 1:] - p[:, :top + 1 - m]).max(axis=1)
    return counts, lengths


class _GridPoint:
    """The calibration at one grid value of mu: sorted set-A lengths per n (C_n) and the sorted set-B C_max."""

    def __init__(self, np, mu: float, j: int, seed: int, toys: int) -> None:
        self.mu, self.toys = mu, toys
        _counts, la = _toy_lengths(np, np.random.default_rng(te.toy_seed(seed, 2 * j)), mu, toys)
        self.sorted = [np.sort(la[:, m]) for m in range(la.shape[1])]
        counts_b, lb = _toy_lengths(np, np.random.default_rng(te.toy_seed(seed, 2 * j + 1)), mu, toys)
        cmax = np.zeros(toys)
        for m in range(lb.shape[1]):
            if m >= len(self.sorted):
                break
            c = np.searchsorted(self.sorted[m], lb[:, m], side="left") / toys
            c[counts_b < m] = 0.0
            np.maximum(cmax, c, out=cmax)
        self.cmax = np.sort(cmax)
        self._np = np

    def c_max(self, lengths: list) -> float:
        best = 0.0
        for m, l_m in enumerate(lengths):
            if m >= len(self.sorted):
                break
            best = max(best, float(self._np.searchsorted(self.sorted[m], l_m, side="left")) / self.toys)
        return best

    def quantile(self, cl: float) -> dict:
        """C_max-bar(cl): the smallest toy C_max with empirical CDF >= cl (lower empirical quantile), with the
        distribution-free order-statistic interval at ranks k cl -+ sqrt(k cl (1 - cl))."""
        k = self.toys
        r = max(1, math.ceil(cl * k))
        half = math.sqrt(k * cl * (1.0 - cl))
        lo_r, hi_r = max(1, math.floor(cl * k - half)), min(k, math.ceil(cl * k + half))
        return {"value": float(self.cmax[r - 1]), "order_statistic_interval": [float(self.cmax[lo_r - 1]),
                                                                               float(self.cmax[hi_r - 1])]}


class OptimumCalibration:
    """Monte Carlo calibration of the optimum interval on MU_GRID (computed when first needed, cached)."""

    def __init__(self, seed: int = CAL_SEED, toys: int = CAL_TOYS, np=None) -> None:
        self.seed, self.toys = seed, toys
        self.np = np if np is not None else _numpy()
        self.points: dict = {}

    def at(self, j: int) -> _GridPoint:
        if j not in self.points:
            self.points[j] = _GridPoint(self.np, MU_GRID[j], j, self.seed, self.toys)
        return self.points[j]

    def coverage_error(self, cl: float) -> float:
        """Standard error of the coverage from a finite set B: sqrt(cl (1 - cl) / toys)."""
        return math.sqrt(cl * (1.0 - cl) / self.toys)


def optimum_interval_limit(u: list, cl: float, cal: OptimumCalibration, table: dict | None = None) -> dict:
    """The optimum-interval upper limit on mu: the first crossing of C_max(mu) - C_max-bar(cl, mu) from <= 0 to > 0
    on the grid; the limit is the first excluded grid value. table: the registered values {mu: value} to compare (None: no check)."""
    lengths = interval_lengths(u)
    rows, prev, mismatch = [], None, []
    for j, mu in enumerate(MU_GRID):
        pt = cal.at(j)
        q = pt.quantile(cl)
        cm = pt.c_max(lengths)
        if table is not None and f"{mu:.6g}" in table and abs(table[f"{mu:.6g}"] - q["value"]) > TABLE_TOL:
            mismatch.append({"mu": mu, "registered": table[f"{mu:.6g}"], "computed": q["value"]})
        d = cm - q["value"]
        rows.append({"mu": mu, "c_max": cm, "c_max_bar": q["value"], "excluded": d > 0})
        if d > 0:
            if prev is None:
                return {"upper_limit": None, "below_grid": True, "rows": rows, "table_mismatch": mismatch}
            mu0, d0 = prev
            # the limit is the first excluded grid value (conservative by at most one grid step: 0.05 below
            # mu = 5, 3 % above); the linear interpolation of the crossing is reported beside it
            return {"upper_limit": mu, "upper_limit_interpolated": mu0 + (mu - mu0) * (-d0) / (d - d0),
                    "rows": rows, "table_mismatch": mismatch, "n_intervals": len(lengths),
                    "bracket": [mu0, mu]}
        prev = (mu, d)
    return {"upper_limit": None, "above_grid": True, "rows": rows, "table_mismatch": mismatch}


def registered_table(cl: float) -> dict | None:
    """The registered C_max-bar values {"mu": value} at cl, or None when the table has no such level."""
    try:
        doc = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if doc.get("seed") != CAL_SEED or doc.get("toys") != CAL_TOYS:
        return None
    level = next((x for x in doc.get("levels", []) if abs(x.get("cl", -1) - cl) < 1e-12), None)
    return None if level is None else {f"{r['mu']:.6g}": r["value"] for r in level["rows"]}


def table_sha256() -> str | None:
    try:
        return hashlib.sha256(TABLE_PATH.read_bytes()).hexdigest()
    except OSError:
        return None


# ------------------------------------------------------------------------------------------- Rolke
def _pois_nll(n: float, nu: float) -> float:
    if nu <= 0:
        return 0.0 if n == 0 else math.inf
    return nu - n * math.log(nu) + math.lgamma(n + 1)


class RolkeSetup:
    """n ~ Pois(e s + b) with the background and efficiency treatments of Rolke et al.; parameters s (poi), then b and
    e (nuisances when uncertain, fixed when known)."""

    def __init__(self, n: int, *, b=None, sigma_b=None, off=None, tau=None, eff=None, sigma_eff=None,
                 eff_trials=None, eff_passed=None) -> None:
        if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 100000:
            raise RareError("--n must be an integer from 0 through 100000")
        self.n = n
        if off is not None:
            if tau is None or b is not None or sigma_b is not None:
                raise RareError("give --off with --tau (and neither --b nor --sigma-b)")
            if isinstance(off, bool) or not isinstance(off, int) or off < 0:
                raise RareError("--off must be a non-negative integer")
            self.bkg = ("poisson", off, _num(tau, "--tau", 0.0, strict_low=True))
            b0 = max(off / self.bkg[2], 1e-3)
        elif b is not None:
            b = _num(b, "--b", 0.0)
            if sigma_b is not None and _num(sigma_b, "--sigma-b", 0.0) > 0:
                self.bkg = ("gaussian", b, float(sigma_b))
            else:
                self.bkg = ("known", b, None)
            # a known background is the value itself; 1e-3 is only the start of a fitted one (not on its bound 0)
            b0 = b if self.bkg[0] == "known" else max(b, 1e-3)
        else:
            raise RareError("give the background: --b (known), --b with --sigma-b, or --off with --tau")
        if eff_trials is not None or eff_passed is not None:
            if eff is not None or sigma_eff is not None or eff_trials is None or eff_passed is None:
                raise RareError("give --eff-trials with --eff-passed (and neither --efficiency nor --sigma-eff)")
            if not (isinstance(eff_trials, int) and isinstance(eff_passed, int) and 0 < eff_passed <= eff_trials):
                raise RareError("--eff-passed must lie in [1, --eff-trials]")
            self.eff = ("binomial", eff_passed, eff_trials)
            e0 = eff_passed / eff_trials
        else:
            e = 1.0 if eff is None else _num(eff, "--efficiency", 0.0, 1.0, strict_low=True)
            if sigma_eff is not None and _num(sigma_eff, "--sigma-eff", 0.0) > 0:
                self.eff = ("gaussian", e, float(sigma_eff))
            else:
                self.eff = ("known", e, None)
            e0 = e
        rows = [{"name": "s", "role": "poi", "init": max(0.5, n - b0), "lower": 0.0}]
        rows.append({"name": "b", "role": "fixed" if self.bkg[0] == "known" else "nuisance", "init": b0, "lower": 0.0})
        # with failed trials (m > k) the binomial NLL is +inf at e = 1, so the bound stays 1e-9 inside, as the lower one
        e_top = 1.0 - 1e-9 if self.eff[0] == "binomial" and self.eff[2] > self.eff[1] else 1.0
        # k / m above 1 - 1e-9 (more than 1e9 trials): the fit starts on the bound, not outside it (review r2 S3)
        rows.append({"name": "e", "role": "fixed" if self.eff[0] == "known" else "nuisance", "init": min(e0, e_top),
                     "lower": 1e-9, "upper": e_top})
        self.rows = rows
        self.generated: dict = {}   # signal -> (aux, generation point) of its first toys, for the ensemble check
        self.replaced = dict.fromkeys(REPLACED_USES, 0)   # fits replaced by the exact minimum, by use
        self.aux0 = [self.bkg[1] if self.bkg[0] != "known" else 0.0,
                     self.eff[1] if self.eff[0] != "known" else 0.0]

    def internal_bound(self, th) -> tuple | None:
        """(name, value, bound) when the nuisance e of th = (s, b, e) sits on its lower bound 1e-9, a bound of the fit,
        not of the likelihood (whose limit is e -> 0): within ON_BOUND x 1e-9, relative to the bound. Else None. The
        upper bound 1 - 1e-9 (m > k) is left out: there the binomial NLL tends to +inf, so it moves e by at most 1e-9
        and never sets an end; e = 1 (k = m, Gaussian) and b = 0 are the likelihood's own bounds."""
        if self.eff[0] == "known":
            return None
        e, lo = th[2], self.rows[2]["lower"]
        return ("e", e, lo) if e - lo <= ON_BOUND * lo else None

    def impossible(self, n, s) -> bool:
        """True when n events have probability 0 at the signal s: no signal and a known background of 0."""
        return n > 0 and s == 0 and self.bkg[0] == "known" and self.bkg[1] == 0

    def ensemble_undecidable(self, declared: str, aux, generation) -> float | None:
        """A bound on the probability that toys of the declared kind are as constant as these, when it is too high to decide the
        shared ensemble-consistency condition; None when the check decides. Where the generation points or the auxiliary counts vary
        between the toys, it always decides. Constant ones are what conditional-fluctuated-aux gives when every toy draws the
        same counts. If one toy gives them with probability p, all T toys show some set of counts at most as probable with
        probability sum p_k^T <= p^(T - 1): undecided from CONSTANT_AUX on, so a correct run fails at most that often at
        a signal value. With a known
        background and efficiency unconditional-prior draws nothing and equals the other ensembles (probability 1), and one
        toy cannot vary (probability 1)."""
        if not aux or not generation or any(r != aux[0] for r in aux) or any(r != generation[0] for r in generation):
            return None
        if declared == "unconditional-prior" and (len(aux) < 2 or self.bkg[0] == self.eff[0] == "known"):
            return 1.0
        if declared != "conditional-fluctuated-aux":
            return None
        p = 1.0 if len(aux) < 2 else math.exp((len(aux) - 1) * self._ln_aux(aux[0], generation[0]))
        return p if p >= CONSTANT_AUX else None

    def _ln_aux(self, aux, th) -> float:
        """ln of the probability of the auxiliary counts of one toy at th = (s, b, e); -inf for a Gaussian one, which never
        repeats. A toy without a passed trial is not generated."""
        total = 0.0
        if self.bkg[0] == "poisson":
            total -= _pois_nll(aux[0], self.bkg[2] * th[1])
        elif self.bkg[0] == "gaussian":
            return -math.inf
        if self.eff[0] == "gaussian":
            return -math.inf
        if self.eff[0] == "binomial":
            k, m, e = aux[1], self.eff[2], th[2]
            if e >= 1:
                return total if k == m else -math.inf
            total += (math.lgamma(m + 1) - math.lgamma(k + 1) - math.lgamma(m - k + 1) + k * math.log(e)
                      + (m - k) * math.log1p(-e) - math.log(-math.expm1(m * math.log1p(-e))))
        return total

    def limit_at_infinite_s(self):
        """With a Gaussian efficiency, the limit of the profile NLL as s -> infinity (then e -> 0 with e s finite): the
        fit with e fixed at its mean (s and b free) plus (mean / width)^2 / 2, the efficiency term at e = 0; None when
        efficiency is not Gaussian (binomial or known: the limit is +inf) and NaN when that fit does not converge."""
        if self.eff[0] != "gaussian":
            return None
        kind, value, width = self.bkg
        bkg = {"known": {"b": value}, "gaussian": {"b": value, "sigma_b": width}, "poisson": {"off": value, "tau": width}}
        fixed = RolkeSetup(self.n, **bkg[kind], eff=self.eff[1])
        fixed.replaced = self.replaced   # its fit belongs to the asymptotic interval
        try:
            fit = _RolkeProblem(fixed.model(), fixed).fit(None, None)
        except ms.ModelEvaluationError:   # the limit cannot be evaluated: rolke reports limit_not_evaluated
            return math.nan
        return fit.nll + 0.5 * (self.eff[1] / self.eff[2]) ** 2 if fit.ok and math.isfinite(fit.nll) else math.nan

    def nll_parts(self, th, n, aux) -> float:
        s, b, e = th
        t = [_pois_nll(n, e * s + b)]
        kind, _v, w = self.bkg
        if kind == "poisson":
            t.append(_pois_nll(aux[0], w * b))
        elif kind == "gaussian":
            t.append(0.5 * ((aux[0] - b) / w) ** 2)
        kind, _v, w = self.eff
        if kind == "binomial":
            k, m = aux[1], w
            if not 0 < e <= 1 or (e >= 1 and m > k):   # -(m - k) ln(1 - e) -> +inf as e -> 1 when m > k
                return math.inf
            t.append(-(k * math.log(e) + ((m - k) * math.log1p(-e) if m > k else 0.0)))
        elif kind == "gaussian":
            t.append(0.5 * ((aux[1] - e) / w) ** 2)
        return math.fsum(t)

    def model(self) -> ms.ModelSpec:
        params = ms.parameters_from(self.rows)
        blocks = {"observed": [float(self.n)], "aux": list(self.aux0)}
        shapes = {"observed": [1], "aux": [2]}
        setup = self
        box: list = []

        def nll(th, blk):
            if setup.impossible(blk["observed"][0], th[0]):
                return IMPOSSIBLE_NLL
            return setup.nll_parts(th, blk["observed"][0], blk["aux"])

        def draw_aux(rng, th):
            out = list(setup.aux0)
            kind, _v, w = setup.bkg
            if kind == "poisson":
                out[0] = ms.poisson_draw(rng, w * th[1])
            elif kind == "gaussian":
                out[0] = th[1] + w * rng.gauss(0.0, 1.0)
            kind, _v, w = setup.eff
            if kind == "binomial":
                out[1] = sum(1 for _ in range(w) if rng.random() < th[2])
                if out[1] == 0:
                    raise te.ToyFailure("generation_failed")
            elif kind == "gaussian":
                out[1] = th[2] + w * rng.gauss(0.0, 1.0)
            return out

        def generator(kind, th, aux_obs):
            aux0 = list(setup.aux0) if aux_obs is None else list(aux_obs)
            th_gen = list(th)
            if kind.startswith("conditional"):
                prob = _RolkeProblem(box[0], setup, "toy_generation")
                fit = prob.fit({"observed": [float(setup.n)], "aux": aux0}, th[0])
                if not fit.ok:
                    raise iv.FitFailed(f"fit-converged: the fit for the generation point of the toys failed at s = "
                                       f"{th[0]:g}: {fit.reasons}")
                th_gen = list(fit.x)

            def generate(rng, index):
                t = list(th_gen)
                if kind == "unconditional-prior":
                    kb, vb, wb = setup.bkg
                    if kb == "gaussian":
                        t[1] = aux0[0] + wb * rng.gauss(0.0, 1.0)
                    elif kb == "poisson":
                        t[1] = rng.gammavariate(aux0[0] + 1.0, 1.0 / wb)
                    ke, _ve, we = setup.eff
                    if ke == "gaussian":
                        t[2] = aux0[1] + we * rng.gauss(0.0, 1.0)
                    elif ke == "binomial":
                        t[2] = rng.betavariate(aux0[1] + 1.0, we - aux0[1] + 1.0)
                    if t[1] < 0 or not 0 < t[2] <= 1:
                        raise te.ToyFailure("generation_failed")
                main = [float(ms.poisson_draw(rng, max(t[2] * t[0] + t[1], 0.0)))]
                aux = draw_aux(rng, t) if kind in ("conditional-fluctuated-aux", "unconditional-prior") else aux0
                toy = ms.Toy(main, tuple(aux), tuple(t))
                seen = setup.generated.setdefault(th[0], [])
                if len(seen) < iv.ENSEMBLE_SAMPLE_TOYS:
                    seen.append((list(toy.aux), list(toy.theta_gen)))
                return toy
            return generate

        doc = {"schema": ms.SCHEMA, "mode": "opaque", "parameters": [dict(r) for r in self.rows],
               "nll": {"family": "counting-with-auxiliary", "constants": "kept",
                       "implementation": {"kind": "opaque", "ref": "rare_event_limits.rolke"}},
               "generator": {"provides": True, "kinds": list(ms.ENSEMBLE_KINDS)}}
        binding = ms.Binding(nll, blocks, shapes, None, generator, None, ms.ENSEMBLE_KINDS, "python-random", "aux",
                             {"family": "counting-with-auxiliary"})
        model = ms.ModelSpec(doc, params, binding, opaque=True)
        box.append(model)
        return model

    def min_expected(self, th) -> float:
        s, b, e = th
        vals = [e * s + b]
        if self.bkg[0] == "poisson":
            vals.append(self.bkg[2] * b)
        if self.eff[0] == "binomial":
            vals.append(min(self.eff[1], self.eff[2] - self.eff[1]) if self.eff[2] > self.eff[1] else self.eff[1])
        return min(vals)


class _RolkeProblem(iv.Problem):
    """intervals.Problem of a Rolke model whose binomial efficiency is fitted in u = ln(e / (1 - e)) when the data set
    has failed trials (k < m). The minimum in e is then interior, but for k / m close to 1 it is nearer to e = 1 than
    the fitter's finite-difference step and its bound tolerance in e, so a fit in e stops on the bound
    (boundary_not_a_minimum) or beside the minimum. In u the efficiency term has the curvature m e (1 - e) and no
    nearby edge. The bounds are the images of those of e; the returned point is in e. With k = m the minimum is the
    bound itself and the fit in e is kept.

    The result is the exact minimum (exact_minimum) whenever that is finite and not above the fitted one: an end close to
    the unbounded width moves by per cents with the 1e-5 in the NLL that the fit's verdict allows. The fit counts as
    replaced only when it did not converge or converged more than EDM_TOL above the exact minimum. Each fit is counted once in the log, by its
    final verdict, and a replaced one also as the event EXACT_EVENT. A fit whose exact minimum has an infinite NLL stays
    failed, and so does one whose exact minimum is not finite or cannot be computed in double precision. setup.replaced counts the replaced fits by their use (REPLACED_USES)."""

    def __init__(self, model, setup: RolkeSetup, use: str = "asymptotic_interval") -> None:
        super().__init__(model, "s")
        self.setup, self.use = setup, use

    def fit(self, dataset=None, mu: float | None = None, starts=()) -> iv.Fit:
        log, self.log = self.log, iv.FitLog()   # one record per fit: the final verdict
        try:
            found = self._numerical_fit(dataset, mu, starts)
        finally:
            self.log = log
        try:
            exact = self.exact_minimum(dataset, mu)
        except (ArithmeticError, ValueError, ms.ModelEvaluationError):   # beyond the range of a double: no exact point
            exact = None
        if exact is not None and all(map(math.isfinite, (exact.nll, *exact.x))):
            if not found.ok or found.nll - exact.nll > EDM_TOL:
                log.events[EXACT_EVENT] += 1
                self.setup.replaced[self.use] += 1
            if not found.ok or exact.nll <= found.nll:
                found = exact
        log.record(iv._Verdict(found))   # type: ignore[arg-type]  (duck-typed as intervals.Problem.fit does)
        return found

    def exact_minimum(self, dataset=None, mu: float | None = None) -> iv.Fit:
        """The minimum over (b, e) at s = mu, or over (s, b, e) when mu is None, without a step size or a tolerance in
        the NLL. At fixed s the NLL is convex in (b, e): the Poisson mean e s + b is linear in both and each auxiliary
        term is convex. So b has a closed form (_background), and the score in e with b profiled,
        s (1 - n / (e s + b(e))) + d(efficiency term)/de, never falls with e: bisection in ln(e / (1 - e)) finds its
        only zero, or the bound it points to. With s free, e s is a free mean >= 0, so e and b sit at their auxiliary
        estimates and s = (n - b) / e, or s = 0 when n <= b."""
        blocks = dataset or self.model.blocks
        n, (aux_b, aux_e) = blocks["observed"][0], blocks["aux"]
        low, top = self.lower[2], self.upper[2]
        kind, value, width = self.setup.eff

        def efficiency_slope(e, fail):
            if kind == "gaussian":
                return (e - aux_e) / (width * width)
            return -aux_e / e + ((width - aux_e) / fail if width > aux_e else 0.0)

        def slope(e, fail, s):
            nu = e * s + self._background(e * s, n, aux_b)
            return (s * (1.0 - n / nu) if s > 0 and n > 0 else s) + efficiency_slope(e, fail)

        def best_e(s):
            if kind == "known":
                return value
            if slope(low, 1.0 - low, s) >= 0:
                return low
            if (top < 1.0 or kind == "gaussian" or width <= aux_e) and slope(top, 1.0 - top, s) <= 0:
                return top
            a, c = math.log(low / (1.0 - low)), 40.0   # 1 - e at u = 40 is 4e-18: e = 1 in double precision
            while c - a > 1e-14 * max(1.0, abs(a), abs(c)):
                u = 0.5 * (a + c)
                if u in (a, c):
                    break
                if slope(1.0 / (1.0 + math.exp(-u)), 1.0 / (1.0 + math.exp(u)), s) < 0:
                    a = u
                else:
                    c = u
            return min(max(1.0 / (1.0 + math.exp(-0.5 * (a + c))), low), top)
        if mu is None:
            e, b = best_e(0.0), self._background(None, None, aux_b)
            s = max(n - b, 0.0) / e
        else:
            s = float(mu)
            e = best_e(s)
        if mu is not None or s == 0:
            b = self._background(e * s, n, aux_b)
        x = [s, b, e]
        at = {i: side for i in self.free if i != self.p or mu is None
              for bound, side in ((self.lower[i], "lower"), (self.upper[i], "upper")) if x[i] == bound}
        return iv.Fit(x, self.model.nll(x, dataset), True, [], at, {"ok": True, "method": EXACT_EVENT} if at else None)

    def _background(self, signal, n, aux_b) -> float:
        """argmin over b >= 0 of the count term at the mean signal + b plus the background term; without the count
        term (signal None) the background term's own minimum."""
        kind, value, width = self.setup.bkg
        if kind == "known":
            return self.setup.rows[1]["init"]   # the value the model holds b at
        if signal is None:
            return aux_b / width if kind == "poisson" else max(aux_b, 0.0)
        if kind == "poisson":   # (1 + tau) b^2 + (signal (1 + tau) - n - off) b - off signal = 0
            a, h = 1.0 + width, signal * (1.0 + width) - n - aux_b
        else:                   # with y = signal + b: y^2 + (sigma_b^2 - aux_b - signal) y - n sigma_b^2 = 0
            a, h = 1.0, width * width - aux_b - signal   # not width ** 2, which raises OverflowError
        c = aux_b * signal if kind == "poisson" else n * (width * width)
        root = math.sqrt(h * h + 4.0 * a * c)
        v = 2.0 * c / (h + root) if h > 0 else (root - h) / (2.0 * a)
        return v if kind == "poisson" else max(v - signal, 0.0)

    def _numerical_fit(self, dataset, mu: float | None, starts) -> iv.Fit:
        """intervals.Problem.fit, in ln(e / (1 - e)) when k < m."""
        aux = (dataset or self.model.blocks)["aux"]
        if self.setup.eff[0] != "binomial" or not 0 < aux[1] < self.setup.eff[2]:
            return super().fit(dataset, mu, starts)
        low, top = 1e-9, 1.0 - 1e-9
        u_low, u_top = math.log(low / (1.0 - low)), math.log(top / (1.0 - top))

        def to_u(th):
            e = min(max(th[2], low), top)
            return [th[0], th[1], min(max(math.log(e / (1.0 - e)), u_low), u_top)]

        def to_e(z):
            e = low if z[2] <= u_low else top if z[2] >= u_top else 1.0 / (1.0 + math.exp(-z[2]))
            return [z[0], z[1], e]
        inner = iv.Problem(self.model, "s", log=self.log)
        inner.lower, inner.upper = [*self.lower[:2], u_low], [*self.upper[:2], u_top]
        inner.nll_fn = lambda data=None: (lambda z: self.model.nll(to_e(z), data))   # type: ignore[method-assign]
        points = [*starts, self.model.init()]
        found = inner.fit(dataset, mu, [to_u(p) for p in points])
        return iv.Fit(to_e(found.x), found.nll, found.ok, found.reasons, found.at_bound, found.boundary)


class _DomainRun(iv.Run):
    """intervals.Run on a model built here (intervals.Run.__init__ reads a file)."""

    def __init__(self, args, options, model, prob) -> None:   # noqa: D107
        self.args, self.options = args, options
        self.contexts = []
        self.selections = []
        self.reg = iv.xp.registry()
        self.model, self.prob = model, prob
        self.ensemble_sample = []

    def context(self, op: str) -> applicability.Context:
        """intervals.Run.context whose ensemble check knows how probable equal auxiliary counts are."""
        ctx = super().context(op)
        shared = ctx.ensemble

        setup = self.prob.setup

        def ensemble(declared, aux=None, generation=None, conditional=None):
            if setup.ensemble_undecidable(declared, aux, generation) is None:
                return shared(declared, aux, generation, conditional)
            # the engine inspects the first toys of the first grid value only: take the grid value whose toys tell most
            least = None
            for s, toys in setup.generated.items():
                counts, points = [t[0] for t in toys], [t[1] for t in toys]
                p = setup.ensemble_undecidable(declared, counts, points)
                if p is None:
                    return shared(declared, counts, points, conditional)
                if least is None or p < least[0]:
                    least = (p, s, len(toys))
            p, s, count = least
            item = shared(declared, aux, generation, conditional, undecidable=(
                f"all {count} inspected toys at the signal {s:g}, and those at every other grid value, have the same auxiliary "
                f"counts and generation point, which {declared} gives there with probability {p:.3g} or less: this ensemble cannot be "
                "told from one with fixed counts"))
            if item is not None:
                item["evidence"].update(probability_equal_toys=p, inspected_toys=count, signal=s)
            return item
        ctx.ensemble = ensemble   # type: ignore[method-assign]
        return ctx


class _Profile:
    """Conditional fits of the Rolke model (intervals.Problem.profile): a fit that does not converge from the global
    fit is refitted from the two converged conditional fits nearest in s (Problem.profile's start) and used only when
    both refits converge and their NLLs agree to REFIT_AGREE relative to their own NLL, so the minimum does not
    depend on the start; otherwise the run stops (RareFailed with the POI value), as it does for an NLL that cannot be
    evaluated. A fit that converges at once is never refitted. A run that used a refit keeps its ends only when no
    nuisance sits on an internal bound there (rolke; sci-fix ROLKE-PROFILE-REFIT)."""

    def __init__(self, prob: iv.Problem) -> None:   # noqa: D107
        self.prob = prob
        self.done: list = []   # (s, x) of converged conditional fits, in order
        self.at: dict = {}   # s -> x of the last converged conditional fit there
        self.first_failure: str | None = None   # the message the run stopped with before the refit

    def _fit(self, dataset, mu, glob, start):
        try:
            return self.prob.profile(dataset, mu, glob, start)
        except ms.ModelEvaluationError as exc:
            raise RareFailed(f"the NLL could not be evaluated in the profile fit at s = {mu:g}: {exc}") from exc

    def profile(self, dataset, mu: float, glob: iv.Fit, start=None) -> iv.Fit:
        c = self._fit(dataset, mu, glob, start)
        if not c.ok:
            failure = f"a profile fit failed at s = {mu:g}: {c.reasons}"
            if len(self.done) >= 2:
                near = sorted(self.done, key=lambda d: abs(d[0] - mu))[:2]
                again = [self._fit(dataset, mu, glob, x) for _, x in near]
                if all(r.ok and math.isfinite(r.nll) for r in again) and abs(again[0].nll - again[1].nll) <= (
                        REFIT_AGREE * max(1.0, min(abs(r.nll) for r in again))):
                    c = min(again, key=lambda r: r.nll)
            if not c.ok:
                raise RareFailed(failure)
            if self.first_failure is None:
                self.first_failure = failure
        self.done.append((mu, list(c.x)))
        self.at[mu] = list(c.x)
        return c


def _profile_crossing(prof: _Profile, glob: iv.Fit, level: float, start: float, step: float, direction: int):
    """The POI value beyond start (direction +1 up, -1 down) where 2 (NLL_p - NLL_min) reaches level, or None when the
    lower bound 0 is reached first."""
    def t(mu):
        c = prof.profile(None, mu, glob)
        return 2.0 * (c.nll - glob.nll) - level
    a, b = start, start + direction * step
    for _ in range(200):
        if direction < 0 and b <= 0:
            if t(0.0) <= 0:
                return None
            b = 0.0
            break
        if t(b) > 0:
            break
        a, b = b, b + direction * step
        step *= 1.6
    else:
        raise RareFailed("the Rolke interval end was not bracketed")
    lo, hi = (a, b) if direction > 0 else (b, a)
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        inside = t(mid) <= 0
        if direction > 0:
            lo, hi = (mid, hi) if inside else (lo, mid)
        else:
            lo, hi = (lo, mid) if inside else (mid, hi)
        if hi - lo <= 1e-7 * hi:   # relative: an end near 0 keeps its digits
            break
    return hi if direction > 0 else lo


def rolke(setup: RolkeSetup, cl: float, options, toys=None) -> tuple[dict, list]:
    """The Rolke interval (asymptotic) and, with toys (n_toys, seed, ensemble, lo, hi, points), the engine's
    Feldman-Cousins construction on the same model."""
    model = setup.model()
    prob = _RolkeProblem(model, setup)
    own = applicability.Context(applicability.load(ENTRY, "rolke"), options, error=RareError)
    try:
        glob = prob.fit(None, None)
    except ms.ModelEvaluationError as exc:
        raise RareFailed(f"the NLL could not be evaluated in the fit on the data: {exc}") from exc
    own.check("fit-converged", glob.ok, evidence={"reasons": glob.reasons} if not glob.ok else None)
    out: dict = {"label": LABEL, "operation": "rolke", "cl": cl, "n": setup.n,
                 "background": {"kind": setup.bkg[0], "value": setup.bkg[1], "width_or_tau": setup.bkg[2]},
                 "efficiency": {"kind": setup.eff[0], "value": setup.eff[1], "width_or_trials": setup.eff[2]}}
    if not glob.ok:
        # fit-converged fired (fail): the run fails with its ledger and carries no interval
        out.update(interval=None, error=f"the fit on the data failed: {glob.reasons}")
        return out, [own]
    z = _ND.inv_cdf(0.5 * (1.0 + cl))
    level = z * z
    s_hat = glob.x[0]
    scale = max(0.5, math.sqrt(max(setup.n, 1)))
    # sci-fix ROLKE-UNBOUNDED-END (user 2026-12-20): an asymptotic upper end the likelihood does not have is never
    # printed. Without toys the run fails; with toys the calibrated construction is kept and only that end of the rolke
    # block is replaced by null and a marker (review r3, orchestrator ruling 2026-12-20)
    inf_nll = setup.limit_at_infinite_s()
    marker: dict = {}
    if inf_nll is not None and math.isnan(inf_nll):
        marker = {"limit_not_evaluated": {"side": "upper", "parameter": "e", "reason": "the fit with e fixed at its "
                                          "mean (the s -> infinity limit of the profile) could not be evaluated (it "
                                          "did not converge or its NLL could not be computed)"}}
        text = ("the Rolke interval end was not bracketed: the fit with e fixed at its mean, which gives the profile's "
                "limit as s -> infinity, could not be evaluated, so an unbounded upper side cannot be excluded")
    elif inf_nll is not None and 2.0 * (inf_nll - glob.nll) < level:
        limit = 2.0 * (inf_nll - glob.nll)
        marker = {"unbounded": {"side": "upper", "parameter": "e", "limit_2_delta_nll": limit, "threshold": level}}
        text = (f"the Rolke interval end was not bracketed: the interval is unbounded on the upper side (as s -> "
                f"infinity e -> 0, which costs only (efficiency / sigma_eff)^2 / 2, and 2 Delta NLL tends to "
                f"{limit:.6g} < z^2 = {level:.6g})")
    if marker and toys is None:
        raise RareFailed(text, marker)
    prof = _Profile(prob)
    # toys with the upper end withheld: no scan for it (its fits run in the region e -> 0 the end is not in)
    upper = None if marker else _profile_crossing(prof, glob, level, s_hat, scale, +1)
    lower = _profile_crossing(prof, glob, level, s_hat, scale, -1) if s_hat > 0 else None
    for side, end in (("upper", upper), ("lower", lower)):
        # second guard: an end where e sits on its lower bound 1e-9 lies beyond the fit's range (the likelihood's end is
        # further out; with a binomial efficiency it is finite), so it is not printed either
        pinned = None if end is None or marker else setup.internal_bound(prof.at.get(end) or prof.profile(None, end, glob).x)
        if pinned:
            name, value, bound = pinned
            beyond = {"end_beyond_bound": {"side": side, "parameter": name, "value": value, "bound": bound,
                                           "end_at_bound": end}}
            if toys is None:
                after = "" if prof.first_failure is None else f" (after a refit; before it: {prof.first_failure})"
                raise RareFailed(f"the Rolke interval end was not bracketed: at the {side} end s = {end:g} the nuisance "
                                 f"{name} = {value:g} sits on its internal bound {bound:g}, so the likelihood's end lies "
                                 f"beyond the fit's range{after}", beyond)
            marker = beyond
            break
    asym = {"lower": 0.0 if lower is None else lower, "upper": upper, "s_hat_bounded": s_hat,
            "threshold": level, "theta_hat": dict(zip(model.names, glob.x)), **marker,
            "method": ("Rolke-Lopez-Conrad profile likelihood: {s >= 0 : 2 (NLL_p(s) - NLL_p(s-hat)) <= z^2}, "
                       "s-hat bounded at 0, z = Phi^-1((1 + CL)/2)")}
    if marker:   # toys path only (the asymptotic path raised): the end is not printed
        asym["lower" if marker.get("end_beyond_bound", {}).get("side") == "lower" else "upper"] = None
    mexp = setup.min_expected(glob.x)
    parts: list = [own]
    if toys is None:
        out["replaced_fits"] = dict(setup.replaced)
        item = own.check("asymptotic-counts", mexp)
        if item["result"] == "pass":
            out.update(interval={"lower": asym["lower"], "upper": asym["upper"]}, rolke=asym,
                       method="Rolke profile likelihood (asymptotic; the expected counts pass the screen)")
        else:
            out.update(interval=None, not_used={"rolke_asymptotic": asym,
                                                "reason": "the expected counts are below the asymptotic-counts "
                                                          "screen: run with --toys for the calibrated construction"})
        return out, parts
    n_toys, seed, ensemble, lo, hi, points = toys
    args = argparse.Namespace(command="neyman", cl=cl, ordering="feldman-cousins", statistic="q-mu", step=None,
                              plain_construction=False, toys=n_toys, seed=seed, ensemble=ensemble, theta_gen=None,
                              poi_range=[lo, hi], points=points, allow_plugin=False, extension_registry=None)
    run = _DomainRun(args, options, model, _RolkeProblem(model, setup, "toy_construction"))
    res = iv.run_neyman(run, args)
    for row in (res.get("construction") or {}).get("rows", []):
        if setup.impossible(setup.n, row["mu"]):
            row["tests"]["two-sided"]["t_obs"] = None   # IMPOSSIBLE_NLL is never printed
            row["note"] = "the observed count has probability 0 at this signal (no background): t is infinite"
    calibrated = res.get("interval")
    own.check("asymptotic-counts", mexp, calibration={
        "method": "Feldman-Cousins neyman construction with toys on the same model (core/stats/intervals.py)",
        "outcome": "fails", "method_switched_to": "neyman-feldman-cousins", "n_toys": n_toys,
        "verdict": "the calibrated construction replaces the asymptotic interval"} if mexp < own.threshold(
            "asymptotic-counts") else None)
    out.update(interval=calibrated, rolke=asym, engine={k: v for k, v in res.items() if k not in ("interval",)},
               method="Feldman-Cousins construction with toys (intervals.py neyman) on the Rolke model")
    for k in ("status", "incomplete_reasons", "warnings", "empty"):
        if k in res:
            out[k] = res[k]
    out["replaced_fits"] = dict(setup.replaced)
    parts.insert(0, run)
    return out, parts


# ------------------------------------------------------------------------------------------- discovery
def _discovery_signal(b: float, sigma_b: float, z: float, power: float) -> dict:
    eb = _sibling("expected_bands")
    if sigma_b == 0:
        dp = eb._discovery_potential(b, z, power)
        return {"signal": dp["signal_exact"], "method": "exact Poisson tail (expected_bands.py sensitivity)",
                "detail": dp}
    sg = _sibling("sensitivity_and_gof")
    f = lambda s: sg.z_asimov(s, b, sigma_b) - z  # noqa: E731
    lo, hi = 0.0, max(1.0, z * math.sqrt(b + sigma_b ** 2) + z * z)
    while f(hi) < 0:
        lo, hi = hi, 2.0 * hi
        if hi > 1e12:
            raise RareFailed("the Asimov discovery signal was not bracketed")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if f(mid) >= 0:
            hi = mid
        else:
            lo = mid
        if hi - lo <= 1e-10 * hi:
            break
    return {"signal": hi, "method": ("median Asimov signal with Z_A(s, b, sigma_b) = z (sensitivity_and_gof.py "
                                     "asimov-z, Cowan 2012 note eq. 20)")}


def discovery(b: float, sigma_b: float, z: float, power: float, per_unit, options) -> tuple[dict, list]:
    ctx = applicability.Context(applicability.load(ENTRY, "discovery"), options, error=RareError)
    b = _num(b, "--b", 0.0, 1e6, strict_low=True)
    sigma_b = _num(sigma_b, "--sigma-b", 0.0)
    z = _num(z, "--z", 0.0, 30.0, strict_low=True)
    power = _num(power, "--power", 0.0, 1.0, strict_low=True)
    if power >= 1:
        raise RareError("--power must lie strictly between 0 and 1")
    if sigma_b > 0:
        ctx.check("median-only-with-uncertainty", abs(power - 0.5) < 1e-12, evidence={"power": power})
        ctx.check("asimov-discovery-counts", b)
    r = _discovery_signal(b, sigma_b, z, power)
    if "detail" in r:
        # a discovery with one or two events rests on the tail of the background model alone
        ctx.check("discovery-few-events", r["detail"].get("n_critical"),
                  evidence={"n_critical": r["detail"].get("n_critical"), "b": b, "z": z})
    out = {"label": LABEL, "operation": "discovery", "b": b, "sigma_b": sigma_b, "z": z, "power": power,
           "discovery_limit": r["signal"], "method": r["method"],
           "definition": (f"the smallest expected signal with P(Z >= {z:g}) >= {power:g} (median {z:g} sigma discovery "
                          "when the power is 0.5)")}
    if "detail" in r:
        out["detail"] = r["detail"]
    if per_unit is not None:
        per_unit = _num(per_unit, "--signal-per-unit", 0.0, strict_low=True)
        out["discovery_limit_parameter"] = r["signal"] / per_unit
    return out, [ctx]


def neutrino_fog(doc, options) -> tuple[dict, list]:
    ctx = applicability.Context(applicability.load(ENTRY, "neutrino-fog"), options, error=RareError)
    if not isinstance(doc, dict):
        raise RareError("the input must be a JSON object")
    sig = _num(doc.get("signal_per_unit_exposure"), "signal_per_unit_exposure", 0.0, strict_low=True)
    bkg = _num(doc.get("background_per_exposure"), "background_per_exposure", 0.0, strict_low=True)
    unc = _num(doc.get("background_uncertainty", 0.0), "background_uncertainty", 0.0, 10.0)
    z = _num(doc.get("z", 3.0), "z", 0.0, 30.0, strict_low=True)
    ex = doc.get("exposures")
    if not isinstance(ex, list) or len(ex) > 1000:
        raise RareError("exposures must be a list of at most 1000 values")
    ex = [_num(v, "an exposure", 0.0, strict_low=True) for v in ex]
    ctx.check("exposure-grid", len(ex) >= 3 and all(b > a for a, b in zip(ex, ex[1:])),
              evidence={"exposures": len(ex)})
    thr = ctx.threshold("asimov-discovery-counts")
    if not isinstance(thr, (int, float)) or not thr > 0:
        raise RareError("asimov-discovery-counts: the threshold must be a positive background count")
    rows = []
    for e in ex:
        b = bkg * e
        if unc > 0 and b >= thr:
            r = _discovery_signal(b, unc * b, z, 0.5)
            method = "asimov-sigma-b"
        else:
            r = _discovery_signal(b, 0.0, z, 0.5)
            method = "exact-known-background"
        rows.append({"exposure": e, "background": b, "sigma_b": unc * b if method == "asimov-sigma-b" else 0.0,
                     "method": method, "discovery_signal": r["signal"], "discovery_limit": r["signal"] / (sig * e)})
    neglected = [r["background"] for r in rows if r["method"] == "exact-known-background" and unc > 0]
    worst = max((unc * math.sqrt(b) for b in neglected), default=0.0)
    asimov_b = [r["background"] for r in rows if r["method"] == "asimov-sigma-b"]
    if asimov_b:
        ctx.check("asimov-discovery-counts", min(asimov_b))
    ctx.check("background-uncertainty-negligible", worst, evidence={"max_relative_sigma_b_over_sqrt_b": worst,
                                                                    "rows": len(neglected)})
    lx = [math.log(r["exposure"]) for r in rows]
    ly = [math.log(r["discovery_limit"]) for r in rows]
    for i, r in enumerate(rows):
        a, b = (i - 1 if i > 0 else i), (i + 1 if i + 1 < len(rows) else i)
        slope = (ly[b] - ly[a]) / (lx[b] - lx[a])
        r["index_n"] = -1.0 / slope if slope < 0 else None
        r["fog"] = None if r["index_n"] is None else r["index_n"] > 2.0
    switch = [i for i in range(1, len(rows)) if rows[i]["method"] != rows[i - 1]["method"]]
    out = {"label": LABEL, "operation": "neutrino-fog", "z": z, "background_uncertainty": unc, "rows": rows,
           "definition": ("median discovery limit (power 0.5) at z sigma per exposure; index n = -(d ln sigma_DL / d ln "
                          "exposure)^-1 by central differences in log exposure (one-sided at the ends); n about 1 "
                          "background free, about 2 Poisson limited, n > 2 the neutrino fog (O'Hare 2021)"),
           "counting_only": True}
    if switch:
        out["method_changes_at"] = [rows[i]["exposure"] for i in switch]
        out.setdefault("warnings", []).append(
            "method-change: the discovery signal switches between the exact known-background tail and the Asimov "
            "sigma_b form at the exposures listed in method_changes_at; the index n next to them mixes the two")
    return out, [ctx]


# ------------------------------------------------------------------------------------------- CLI
class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"label": LABEL, "status": "rejected", "error": message}, indent=1))
        self.exit(2)


def build_parser() -> argparse.ArgumentParser:
    p = JsonArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                           epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="command", required=True, parser_class=JsonArgumentParser)
    for name, text in (("max-gap", "Yellin maximum-gap upper limit"), ("optimum-interval",
                                                                       "Yellin optimum-interval upper limit")):
        q = sub.add_parser(name, help=text)
        q.add_argument("--input", required=True, help="events, window and signal spectrum (JSON; module --help)")
        q.add_argument("--cl", type=float, default=0.9, help="confidence level (default 0.9)")
        applicability.add_argument(q)
    c = sub.add_parser("calibrate", help="the C_max-bar table of the optimum interval (Monte Carlo)")
    c.add_argument("--cl", type=float, nargs="+", default=list(CAL_LEVELS), help="confidence levels (default 0.9 0.95)")
    c.add_argument("--toys", type=int, default=CAL_TOYS, help=f"toys per set and grid value (default {CAL_TOYS})")
    c.add_argument("--seed", type=int, default=CAL_SEED, help=f"seed (default {CAL_SEED}, the registered one)")
    c.add_argument("--mu-max", type=float, default=MU_GRID[-1], help="largest grid value to calibrate")
    applicability.add_argument(c)
    r = sub.add_parser("rolke", help="Rolke profile-likelihood interval with uncertain background and efficiency")
    r.add_argument("--n", type=int, required=True, help="observed count in the signal region")
    r.add_argument("--b", type=float, help="background: known value, or the Gaussian measurement with --sigma-b")
    r.add_argument("--sigma-b", type=float, help="absolute Gaussian background uncertainty")
    r.add_argument("--off", type=int, help="background: OFF count M ~ Pois(tau b)")
    r.add_argument("--tau", type=float, help="OFF to ON exposure ratio")
    r.add_argument("--efficiency", type=float, help="signal efficiency (known, or the Gaussian measurement)")
    r.add_argument("--sigma-eff", type=float, help="absolute Gaussian efficiency uncertainty")
    r.add_argument("--eff-trials", type=int, help="efficiency: binomial trials M")
    r.add_argument("--eff-passed", type=int, help="efficiency: passed K of the M trials")
    r.add_argument("--cl", type=float, default=0.9, help="confidence level (default 0.9)")
    r.add_argument("--toys", type=int, default=0, help=f"toys per grid value (1 to {iv.MAX_TOYS})")
    r.add_argument("--seed", type=int, help="required with --toys")
    r.add_argument("--ensemble", choices=te.ENSEMBLES, help="required with --toys: the toy ensemble kind")
    r.add_argument("--poi-range", type=float, nargs=2, metavar=("LO", "HI"), help="signal grid range for the toys")
    r.add_argument("--points", type=int, default=41, help="signal grid values (default 41)")
    applicability.add_argument(r)
    d = sub.add_parser("discovery", help="counting discovery limit")
    d.add_argument("--b", type=float, required=True, help="expected background")
    d.add_argument("--sigma-b", type=float, default=0.0, help="absolute background uncertainty (default 0: known)")
    d.add_argument("--z", type=float, default=3.0, help="discovery significance (default 3)")
    d.add_argument("--power", type=float, default=0.5, help="discovery probability (default 0.5, the median)")
    d.add_argument("--signal-per-unit", type=float, help="expected signal per unit of the signal parameter")
    applicability.add_argument(d)
    f = sub.add_parser("neutrino-fog", help="discovery limit against exposure and the neutrino-fog index")
    f.add_argument("--input", required=True, help="signal and background per exposure, exposures (JSON)")
    applicability.add_argument(f)
    return p


def _read_input(path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise RareError(f"cannot read the input file: {exc}") from None
    except ValueError as exc:
        raise RareError(f"the input file is not JSON: {exc}") from None


def _yellin_common(ctx, events, spec, per_unit, note, cl, op) -> dict:
    _inside(ctx, events, spec)
    ctx.check("no-background-subtraction", True, evidence={
        "note": "no background subtraction: every event is treated as possible signal (conservative)"})
    return {"label": LABEL, "operation": op, "cl": cl, "n_events": len(events), "input": note,
            "signal_total_rate": spec.total, "signal_per_unit": per_unit,
            "statement": ("conservative upper limit with an unknown background: no background subtracted, a known "
                          "signal spectral shape assumed, an upper limit only (never a discovery claim); the coverage "
                          "is a property of the ensemble, not of each data set")}


def _with_parameter(out: dict, per_unit) -> None:
    if per_unit is not None and out.get("upper_limit") is not None:
        out["upper_limit_parameter"] = out["upper_limit"] / per_unit


def run(args) -> tuple[dict, list]:
    options = applicability.read_options(args.applicability, RareError)
    if args.command in ("max-gap", "optimum-interval"):
        cl = _check_cl(args.cl)
        ctx = applicability.Context(applicability.load(ENTRY, args.command), options, error=RareError)
        events, spec, per_unit, note = parse_events_input(_read_input(args.input))
        out = _yellin_common(ctx, events, spec, per_unit, note, cl, args.command)
        u = unit_positions(events, spec)
        if args.command == "max-gap":
            r = max_gap_limit(u, cl)
            p = [spec.lo] + events + [spec.hi]
            out.update(upper_limit=r["upper_limit"], gap={"fraction": r["gap_fraction"], "energies":
                                                          [p[r["gap_index"]], p[r["gap_index"] + 1]]},
                       x_at_limit=r["x_at_limit"], method="Yellin maximum gap (C0, analytic)")
            _with_parameter(out, per_unit)
            return out, [ctx]
        cal = OptimumCalibration()
        table = registered_table(cl)
        ctx.check("registered-calibration", table is not None, evidence={"table": "assets/rare_event_limits_cmax.json",
                                                                         "sha256": table_sha256(), "cl": cl})
        r = optimum_interval_limit(u, cl, cal, table)
        ctx.check("calibration-table-match", not r["table_mismatch"], evidence={"mismatch": r["table_mismatch"][:5]})
        ctx.check("limit-inside-grid", r["upper_limit"] is not None,
                  evidence={"grid": [MU_GRID[0], MU_GRID[-1]], "below": r.get("below_grid", False),
                            "above": r.get("above_grid", False)})
        limit = {"upper_limit": r["upper_limit"], "upper_limit_interpolated": r.get("upper_limit_interpolated"),
                 "bracket": r.get("bracket")}
        if ctx.status("ok") in ("failed", "refused"):
            # a failed run carries no limit: the value is kept for diagnosis only
            out["upper_limit"] = None
            out["not_used"] = {**limit, "reason": "the run failed an applicability condition (see assumption_ledger); "
                                                  "this value is not an upper limit"}
        else:
            out.update(limit)
        out.update(calibration={"seed": cal.seed, "toys_per_set": cal.toys, "grid": "MU_GRID",
                                "coverage_standard_error": cal.coverage_error(cl), "table_sha256": table_sha256()},
                   scan=r["rows"], method="Yellin optimum interval (C_n and C_max-bar by Monte Carlo on the grid)")
        _with_parameter(out, per_unit)
        return out, [ctx]
    if args.command == "calibrate":
        ctx = applicability.Context(applicability.load(ENTRY, "calibrate"), options, error=RareError)
        levels = [_check_cl(c) for c in args.cl]
        ctx.check("calibration-toys", args.toys)
        if args.toys > 200000:
            raise RareError("--toys must lie in [1000, 200000] (partition larger calibrations)")
        cal = OptimumCalibration(seed=args.seed, toys=args.toys)
        js = [j for j, mu in enumerate(MU_GRID) if mu <= args.mu_max]
        out = {"label": LABEL, "operation": "calibrate", "seed": args.seed, "toys": args.toys,
               "seed_stream": "toy_seed(seed, 2 j) for set A (C_n), toy_seed(seed, 2 j + 1) for set B (C_max), j the "
                              "grid index; numpy.random.default_rng",
               "quantile_convention": "lower empirical quantile of set B; order-statistic interval at ranks "
                                      "k cl -+ sqrt(k cl (1 - cl))",
               "levels": [{"cl": cl, "coverage_standard_error": cal.coverage_error(cl),
                           "rows": [dict(mu=MU_GRID[j], **cal.at(j).quantile(cl)) for j in js]} for cl in levels]}
        return out, [ctx]
    if args.command == "rolke":
        cl = _check_cl(args.cl)
        setup = RolkeSetup(args.n, b=args.b, sigma_b=args.sigma_b, off=args.off, tau=args.tau, eff=args.efficiency,
                           sigma_eff=args.sigma_eff, eff_trials=args.eff_trials, eff_passed=args.eff_passed)
        toys = None
        if args.toys:
            if not 1 <= args.toys <= iv.MAX_TOYS or args.seed is None or args.ensemble is None or args.poi_range is None:
                raise RareError("toys need --toys in [1, 100000], --seed, --ensemble and --poi-range")
            toys = (args.toys, args.seed, args.ensemble, args.poi_range[0], args.poi_range[1], args.points)
        return rolke(setup, cl, options, toys)
    if args.command == "discovery":
        return discovery(args.b, args.sigma_b, args.z, args.power, args.signal_per_unit, options)
    return neutrino_fog(_read_input(args.input), options)


def _finish(result: dict, parts: list) -> dict:
    status, reasons = result.get("status", "ok"), list(result.get("incomplete_reasons") or [])
    ledger, warnings = [], list(result.get("warnings") or [])
    rank = {"ok": 0, "incomplete": 1, "failed": 2, "refused": 3}
    for part in parts:
        if isinstance(part, iv.Run):
            done = iv.finish(part, {"status": "ok"})
            st = done["status"]
        else:
            done = part.finish({"status": "ok"})
            st = part.status("ok")
        ledger += [i for i in done["assumption_ledger"] if i not in ledger]
        warnings += [w for w in done.get("warnings", []) if w not in warnings]
        reasons += [r for r in done.get("incomplete_reasons", []) if r not in reasons]
        if rank.get(st, 0) > rank.get(status, 0):
            status = st
    result["assumption_ledger"] = ledger
    result["status"] = status
    if warnings:
        result["warnings"] = warnings
    if status == "incomplete" and reasons:
        result["incomplete_reasons"] = reasons
    else:
        result.pop("incomplete_reasons", None)
    return result


def _clean(x):
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result, parts = run(args)
        result = _finish(result, parts)
    except (applicability.DeclarationMissing, RareIncomplete) as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=1))
        return 3
    except (RareError, iv.IntervalsError, applicability.ApplicabilityError, ms.ModelSpecError) as exc:
        if isinstance(exc, iv.FitFailed):
            print(json.dumps({"label": LABEL, "status": "failed", "error": str(exc)}, indent=1))
            return 1
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=1))
        return 2
    except RareFailed as exc:
        print(json.dumps({"label": LABEL, "status": "failed", "error": str(exc), **_clean(exc.fields)}, indent=1))
        return 1
    print(json.dumps({**_clean(result), "trace": trace.provenance()}, indent=1, default=str))
    return {"ok": 0, "failed": 1, "refused": 1, "incomplete": 3}.get(result["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
