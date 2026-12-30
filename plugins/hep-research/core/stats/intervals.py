#!/usr/bin/env python3
"""General intervals and tests on any model-spec/1 model (hep-statistics INF-1).

Every construction takes a bound model (core/stats/model_spec.py: a model-spec document through from_document, or a
ModelSpec in Python) and one parameter of interest (POI). The likelihood is the model's NLL = -ln L; parameters keep
the bounds of the model's parameter table, and every fit that stops on a bound is judged by the constrained
first- and second-order conditions (fit_diagnostics.boundary_minimum, Part B section 3.7). Output is labeled
[General method]; nothing here is the performance of any experiment. Toys follow toy_ensemble.EnsembleSpec: the
ensemble kind is declared (--ensemble, no default), every toy has a seed toy_seed(seed, i), failed toys are counted.

Subcommands:
  wald     mu-hat +- z sigma from the finite-difference Hessian of the free parameters at the MLE (inverse Hessian);
           refused when its estimated error from the step is above 1% (a choice, SIGMA_STEP_TOL).
  profile  the profile-likelihood interval: the POI values where -ln L_profile rises by z^2/2 above its minimum
           (two-sided: z = Phi^-1((1 + cl)/2); one-sided upper or lower: z = Phi^-1(cl), the q-mu form).
  neyman   Neyman construction on a POI grid: at each grid value the critical value of the ordering's statistic from
           toys generated at that value (nuisances as the declared ensemble says), accepted when the toy p-value
           (k + 1) / (n + 1) exceeds 1 - cl, k of n usable toys at or above the observed statistic: the data count as
           one more toy, so the finite number of toys causes no under-coverage. Orderings (R8 ordering point): feldman-cousins (the two-sided profile likelihood ratio
           with the bounded MLE: Feldman-Cousins, the profile construction with nuisances), upper (the one-sided
           statistic of --statistic: an upper limit), central (two one-sided tests at (1 - cl)/2 each). A single-bin
           Poisson count with a known background (a binned-poisson card with one bin, no nuisance) is constructed
           exactly, without toys, from the R8 acceptance regions on a grid of step --step (default: the POI value of
           EXACT_STEP = 0.001 signal events; refused outside 0.0001 to 0.1 signal events); the
           Feldman-Cousins upper ends are made non-increasing in the background as in Feldman and Cousins (1998)
           Sec. IV.A (the published tables), unless --plain-construction.
  cls      CLs = CLs+b / CLb upper limit with the statistic of --statistic (q-tilde-mu by default, R8 test-statistic
           point): asymptotic (Cowan, Cranmer, Gross, Vitells 2011 with the background-only Asimov data set) or, with
           --toys, toy-based on a POI grid (s+b toys at mu and b-only toys at mu = 0, the same toy seeds at every
           grid value; the b-only ensemble uses seed + 1), with expected 1/2-sigma limits and the Monte Carlo error of
           CLs propagated as sigma^2(CLs)/CLs^2 = sigma^2(p_sb)/p_sb^2 + sigma^2(1 - p_b)/(1 - p_b)^2.
  pcl      power-constrained limit: the CLs+b limit, never below the expected CLs+b limit at the power threshold
           (default Phi(-1) = 0.158655, the -1 sigma band; CCGV 2011); asymptotic or toys as cls. With toys the threshold
           is a reported band Phi(k), k = -2..2, matched within 5e-6 (0.02275, 0.15866, 0.5, 0.84134, 0.97725).
  lrt      likelihood-ratio test of POI = --mu0: t = 2 (NLL(mu0, nuisances profiled) - NLL_min); reference chi2(1)
           for the two-sided t at an interior mu0; half chi2(0) + half chi2(1) for a one-sided q (--sides upper or
           lower: p = 1 - Phi(sqrt q), CCGV 2011) and when mu0 is on the POI's bound and every other parameter is
           interior (Chernoff); or toys (--toys). A nuisance on its bound under H0 routes to toys. Parameters undefined under H0 (--undefined-under-h0)
           make it a Davies case: the asymptotic reference is never used, only toys.

Sidedness (flip-flopping, Part B section 3.5): --sides unified (default: two-sided, the unified construction) needs
no declaration; a one-sided choice is recorded in the ledger and bound to a decision record when --applicability
names one, else it stays not-checked (the publication gate holds it).
Several minima: systematics whose up and down templates lie on the same side, and nuisances that can take up the same
excess, give -ln L of the data several minima. The fits of the data, and those of the Asimov data set of asymptotic cls
and pcl, look for them (core/stats/minima.py) and use the lowest; several_minima and a warning say when more than one
was seen. A minimum that no start reaches cannot be excluded. Toys get the same search (Problem._toy).
Boundary route: a POI or nuisance at a valid boundary minimum routes wald and profile to the Feldman-Cousins
neyman construction (for --sides unified and upper; with --sides upper the FC interval's upper end at the
requested CL is the one-sided result, conservative at the boundary: it over-covers a one-sided statement), run
in-process; without the toy settings it needs (or the
exact single-count path) the run is incomplete and the asymptotic numbers are reported only under not_used.
Input: --model FILE (a model-spec document; the adapters of core/stats/model_adapters.py are registered),
optional --dataset FILE (data blocks overriding the model's), --poi NAME (default: the single poi row).
Applicability (hep-statistics R6b pattern): the conditions of contracts/tool_contracts/intervals.json (through
core/stats/applicability_table.json) are printed as "assumption_ledger"; --applicability FILE takes overrides,
declarations and decision records (hep-statistics reference applicability.md); the ordering and test-statistic
components come from the R8 registry (--extension-registry FILE --allow-plugin for user components).
An empty Neyman acceptance set (for example n = 0 with b = 3 and ordering upper or central) is a result: the interval
is reported empty ("empty": true, a warning), status incomplete (reason empty-interval), as on the toy path when no
grid value accepts the data. On the toy path a construction that accepts only the POI's bound, by the q-mu test
identically 0 there, cannot tell an upper end below the next grid value from an empty set: status incomplete (reason
refine-grid, interval null, construction flag degenerate_bound_only and upper_end_below); refine the grid between the
bound and that value.
Exit codes: 0 ok; 1 refused or failed (a fit on the data failed, a boundary stop that is not a valid minimum, a
non-positive-definite Hessian for wald); 2 rejected input; 3 incomplete (a route or calibration that needs toys was
not run, toy fits failed, a toy construction needs a finer grid, the interval is empty, no limit in the scanned
range, or the applicability declaration is missing).
Standard library only.
Importable: Problem, load_model, toy_dataset, asimov_dataset, wald_interval, profile_interval, neyman_grid,
exact_count_interval, cls_scan, likelihood_ratio_test, norm_cdf, norm_upper_limit.
Norm of a vector parameter (no subcommand; Python only): norm_upper_limit(estimate, covariance, cl) is the Neyman upper
limit on s = |a| from a Gaussian estimate of 1 to 3 components with a known covariance, the direction a nuisance
handled by the supremum over directions (exact for an isotropic covariance; otherwise a grid of NORM_GRID_DEG over one
quadrant or octant of the eigenbasis refined by a pattern search), power-constrained at the expected limit, as the
right-ascension limit of hep-measurement's anisotropy.py; norm_cdf(radius, mean, covariance) is P(|x| <= radius).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[2])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import sys as _sys
from pathlib import Path as _Path

if __package__ in (None, ""):  # run as a script: put the plugin root on sys.path
    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

import argparse
import contextlib
import copy
import itertools
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist
from typing import cast

from core import trace
from core.stats import applicability
from core.stats import extension_points as xp
from core.stats import minima
from core.stats import model_spec as ms
from core.stats import scaled_fit
from core.stats import toy_ensemble as te
from core.stats._linalg import LinAlgError, cholesky, jacobi_eigh, solve
from core.stats.fit_diagnostics import (DNLL_TOL, BoundaryResult, FitLog, FitResult, boundary_minimum, conditional_units,
                                        newton_fit)

LABEL = "[General method]"
ENTRY = "core/stats/intervals.py"   # the key of this module's declarations in the applicability table
SIDES = ("unified", "upper", "lower")
ORDERING_STATISTIC = {"feldman-cousins": "two-sided", "upper": "upper", "central": "central"}
MIN_EXPECTED_COUNT = 10.0           # [Proposal] asymptotic-counts threshold (the contract's default)
BOUND_TOL = 1e-4                    # a fitted value within BOUND_TOL max(1, |bound|) of a bound is tested as on it
SIGMA_STEP_TOL = 0.01               # [Proposal] largest estimated step error of a Hessian sigma
STEP_REFUSAL = f"the estimated error of a sigma from the finite-difference step is above {SIGMA_STEP_TOL:.0%} of its value"
END_TOL = 1e-3                      # [Proposal] largest deviation of the rise at an interval end, relative to the level
FAR_RISE = 8.0                      # rise of -ln L (4 sigma) above which a test tries one more start per nuisance (no expansion)
LOWER_TOL = 1e-4                    # a refused start that ended lower than the accepted fit by more than this refuses the fit
MAX_ATTEMPTS = 2                    # certified fits tried from each kind of start (_descents)
FAR_FIT = 32.0                      # [Proposal] rise (8 sigma) of a fit of the data above which the result warns (FAR_NOTE)
FAR_END = 8.0                       # rise (4 sigma) up to which another minimum of the data is reported
MAX_BRANCHES = 12                   # changes of branch in the scan for one interval end
KINK_NEAR = 0.02                    # a parameter this close to the kink of its interpolation is tried on it (at_kinks)
MAX_KINKS = 5                       # parameters at a kink without a slope, at most (2^5 combinations of sides)
KINK_SIDE = 0.1                     # start on the other side of a kink, in widths, for a fit on it; a fit within 5 of these starts there too
KINK_STEP = 1e-3                    # step, relative to the one that raises -ln L by 1/2, that tells a slope from a curvature
LEVEL_PART = 1e-9                   # a step whose effect on -ln L the other parameters take back up to this part is level
SAME_MINIMUM = 1e-9                 # a second start replaces the first only when it ends lower than this
SIDE_MARGIN = 0.02                  # [Proposal] relative distance that a limit must keep from a refused fit of its root search
MAX_FOLLOWED = 3                    # root searches along the known minima before every fit gets the full search (_searched_limits)
AMID_STEP = 0.05                    # step from a bound, relative to the parameter (at least 1; the POI: its width), at which a level -ln L is
                                    # told from a minimum (_amid)
LEVEL_Q = 1e-7                      # q up to which it is the rounding of the fits where -ln L is level
LEVEL_NEAR = 1e-3                   # except this near to the lowest POI value, in units of the first step of the search
SOLVED = 1e-4                       # what is left of the equation of a limit there: in CLs and CLs+b relative to 1 - cl, in sqrt(q) (solves)
MAX_RESTARTS = 5                    # repeats of a run whose conditional fits found a lower minimum than its best fit
STALL_TOL = 0.05                    # a failed fit within this relative distance of a bound is retried on it
MAX_TOYS = 100000                   # toys per hypothesis and grid value (partitioning cap, not overridable)
MAX_GRID = 2001                     # grid values of a toy construction
MAX_TOY_FITS = 4_000_000            # grid values x toys x hypotheses of one run (partition the study instead)
EXACT_STEP = 0.001                  # default grid step of the exact single-count construction, in signal events
EXACT_STEP_RANGE = (1e-4, 0.1)      # accepted grid steps, in signal events (below, a scan takes hours)
EXACT_MAX_MEAN = 500.0              # the exact single-count construction sums Poisson terms up to this total mean
FC_MONOTONE_WINDOW = 6.0            # as poisson_diagnostics (FC-MONOTONE): b' searched in [b, b + 6]
FC_MONOTONE_COARSE = 0.05
FC_MONOTONE_FINE = 0.005             # b' step of the fine rescans (poisson_diagnostics: its signal grid step)
ENSEMBLE_SAMPLE_TOYS = 50           # toys whose aux and generation points the ensemble check inspects
CLS_MC_REL = 0.1                    # [Proposal] relative MC error of CLs at the limit above which toy-cls-mc-error warns
BAND_MATCH_TOL = 5e-6               # a power threshold within this of Phi(k) is the band k (5-digit values match)
BANDS = (("-2sigma", -2), ("-1sigma", -1), ("median", 0), ("+1sigma", 1), ("+2sigma", 2))
_ND = NormalDist()


class IntervalsError(ValueError):
    """Unusable input (rejected, exit 2)."""


class FitFailed(IntervalsError):
    """A fit on the data failed inside a construction (fit-converged fails: status failed, exit 1 from the CLI).
    A subclass of IntervalsError, so library callers that catch IntervalsError (the INF-1 studies) are unchanged."""


VALUE_ONLY = ("cls", "pcl", "neyman", "lrt", "lrt-toys", "profile")     # commands that need only the minimum value of -ln L
LEVEL_NOTE = ("best-fit-not-unique: -ln L of {} has the same minimum for every {} from {} to {}, with other parameters following it (two "
              "contributions of the same shape, for example). The value of the minimum is certified and enough for this result; "
              "a mu-hat in the output is only the lower end. Asymptotic formulas assume a unique best fit: check an important result with toys")
UNLIMITED = "the data do not limit the POI: -ln L stays level however large it is"
WIDTH_NOTE = ("clsb-limit-without-width: up to the CLs+b limit {} the other parameters take up the whole signal in the background-only Asimov "
              "data, so that the asymptotic formula has no width there. The limit follows from q of the data alone, or lies only where that region ends. "
              "Do not use it, nor a power-constrained limit from it; use the CLs limit, or toys")
SEVERAL_NOTE = ("-ln L has several minima; the lowest one found is used. The search starts from each constrained nuisance displaced by 1.5 "
                "and 3 widths of its constraint, and by more where the fit is poor: a minimum that no start reaches cannot be excluded. Toys of "
                "shape-limit and shape-significance look for no others")
POSSIBLE_NOTE = ("the up and down variations of {} do not lie on different sides, which easily gives -ln L several minima. One was found, but "
                 "a lower one cannot be excluded{}")
# Upper limits at 95 % CL on the share of wrong results in the judging samples (VALIDATION HEPSTATS-STEEP-VALLEYS); never "none".
RATE = (": in the random {} of the tests the search missed the lowest one in fewer than {} % of the accepted results (95 % CL); other inputs "
        "can be worse")
FIT_RATE, CLS_RATE, TEMPLATE_RATE = RATE.format("cards", 0.3), RATE.format("cards", 0.6), RATE.format("template sets", "{}")
FREE_NOTE = "nothing constrains {}, in which -ln L can have several minima. One was found, but a lower one cannot be excluded"
FAR_NOTE = ("fits lie {:.0f} standard deviations or more from the best fit. Nuisances are pulled far there, and a lower minimum cannot be "
            "excluded")


UNSEARCHED_NOTE = ("the search for other minima of -ln L could not start at a fit, whose point lies at the edge of the region where the "
                   "model is defined; a lower minimum may exist")


def minima_messages(several, one_sided_shifts=(), unconstrained=(), far: bool = False, rate: str = "", unsearched: bool = False) -> list:
    """The warnings of a result about other minima, the same for every tool: several were seen, the model easily has them, or the search
    for them could not start (unsearched)."""
    if unsearched:
        return ["several-minima-not-searched: " + UNSEARCHED_NOTE, *minima_messages(several, one_sided_shifts, unconstrained, far, rate)]
    if several:
        return ["several-minima: " + SEVERAL_NOTE]
    out = []
    if one_sided_shifts:
        out.append(POSSIBLE_NOTE.format(", ".join(one_sided_shifts), rate))
    if unconstrained:
        out.append(FREE_NOTE.format(", ".join(unconstrained)))
    if far:
        out.append(FAR_NOTE.format(math.sqrt(2.0 * FAR_FIT)))
    return ["several-minima-possible: " + text for text in out]


REFUSED = (                         # why a fit was refused, in plain words: the first of these that its reasons hold
    ("undetermined: ", ""),
    ("refused_start_is_lower", "a search ended at a lower -ln L than the accepted fit, at a point that is no confirmed minimum"),
    ("singular", "some combination of the parameters is not determined by the data"),
    ("invalid_domain", "the lowest point lies at the edge of the region where the model is defined"),
    ("boundary", "-ln L still falls away from a parameter's bound at which the fit stopped"),
    ("no_certificate", "the curvature of -ln L at the lowest point found is not that of a minimum"),
    ("max_iterations", "the fit did not converge"))


def why_refused(fit) -> str:
    """The reasons of a refused fit as the end of a sentence (": ..."); for a best fit that is not unique, from where to where."""
    if fit.level is not None and fit.level["flat"]:
        at = fit.level
        return (f": the best fit is not unique. -ln L is the same for every {at['parameter']} from {_shown(at['from'])} to {_shown(at['to'])}, "
                "with other parameters following it, so the data do not determine every best-fit value, and no error is given. A limit, a test of "
                "one value or a profile interval (cls, pcl, lrt, neyman, profile) can still be computed")
    for key, text in REFUSED:
        for reason in fit.reasons:
            if key in reason:
                return ": " + (text or reason.split(key, 1)[1])
    return ": " + (", ".join(fit.reasons) or "no reason given")


def _shown(v) -> str:
    return "no limit" if v is None else f"{v:.4g}"


class LowerMinimum(FitFailed):
    """A conditional fit lies below the best fit, which was therefore not the minimum: x is the point found, problem the Problem."""

    def __init__(self, x, problem=None) -> None:
        super().__init__("fit-converged: a fit with the POI held lies below the best fit")
        self.x, self.problem = list(x), problem


class RouteNeeded(Exception):
    """A route fired whose target could not run with the given settings (incomplete, exit 3)."""


# ------------------------------------------------------------------------------------------------ the model
def load_model(path, *, allow_plugin: bool = False, dataset_path=None) -> ms.ModelSpec:
    """Bind a model-spec document (adapters of core/stats/model_adapters.py registered)."""
    from core.stats import model_adapters  # noqa: F401  (registers the core adapters)
    doc = _read_json(path, "model")
    blocks = _read_json(dataset_path, "dataset") if dataset_path else None
    if blocks is not None and not isinstance(blocks, dict):
        raise IntervalsError("--dataset must be a JSON object of data blocks")
    try:
        return ms.from_document(doc, allow_plugin=allow_plugin, base_dir=Path(path).resolve().parent, dataset=blocks)
    except ms.ModelSpecError as exc:
        raise IntervalsError(f"model-binds: {exc}") from exc


def _read_json(path, what: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise IntervalsError(f"cannot read the {what} file: {exc}") from exc
    except ValueError as exc:
        raise IntervalsError(f"the {what} file is not JSON: {exc}") from exc


def _main_block(model) -> str:
    for name in ("observed", "y", "pyhf_data"):
        if name in model.blocks:
            return name
    raise IntervalsError("the model exposes no main data block (observed, y or pyhf_data): toys cannot be evaluated")


def toy_dataset(model, toy) -> dict:
    """The data blocks of one generated Toy: main (a dict of blocks, or a list for the model's main block) and the
    auxiliary observables in the model's aux block."""
    blocks = dict(toy.main) if isinstance(toy.main, dict) else {_main_block(model): list(toy.main)}
    aux_name = getattr(model._binding, "aux_block", None)
    if aux_name and toy.aux:
        blocks[aux_name] = list(toy.aux)
    return blocks


def _card(model):
    """The card of a builtin binned-poisson model (None for other implementations)."""
    impl = (model.doc.get("nll") or {}).get("implementation") if isinstance(model.doc.get("nll"), dict) else None
    builtin = impl is None or (impl.get("kind") == "builtin" and impl.get("ref") == "binned-poisson")
    if not builtin or "channels" not in model.doc:
        return None
    return ms._Card(model.doc, model.parameters)


def expected_counts(model, theta) -> list | None:
    card = _card(model)
    return None if card is None else card.expected(list(theta))


def asimov_dataset(model, theta) -> dict | None:
    """The Asimov data set of a builtin binned-poisson model at theta: expected counts as the main data and the
    constraint parameters as their auxiliary observables. None for other implementations (adapters such as
    likelihood-limits-shape take integer counts only, so asymptotic CLs on them needs the tool itself or toys)."""
    card = _card(model)
    if card is None:
        return None
    aux = [theta[i] for i, _form, _w in card.constraints]
    return {"observed": card.expected(list(theta)), "aux": aux}


# --------------------------------------------------------------------------------------------- fitting
class Fit:
    """One bounded fit: x (all parameters), nll, ok, reasons, the parameters stopped on a bound (name -> side) and
    whether that stop is a valid boundary minimum."""

    def __init__(self, x, nll, ok, reasons=(), at_bound=None, boundary=None, matrix=None):
        self.x, self.nll, self.ok, self.reasons = list(x), nll, ok, list(reasons)
        self.constant = 0.0      # nll + constant is the model's -ln L (ModelSpec.objective_constant)
        self.matrix = matrix     # the search's Hessian of the parameters not on a bound
        self.at_bound = dict(at_bound or {})
        self.boundary = boundary
        self.level: dict | None = None      # not ok, but the minimum value of -ln L is certified: where it is level (Problem._level)

    @property
    def usable(self) -> bool:
        """The minimum value of -ln L is certified: enough for a test statistic or a limit, not for a best-fit value or an error."""
        return self.ok or self.level is not None

    def as_dict(self, names) -> dict:
        out = {"ok": self.ok, "nll": self.nll + self.constant if math.isfinite(self.nll) else None,
               "theta": {n: v for n, v in zip(names, self.x)}}
        if self.reasons:
            out["reasons"] = self.reasons
        if self.level is not None:
            out["level"] = self.level
        if self.at_bound:
            out["at_bound"] = self.at_bound
            out["boundary_minimum"] = self.boundary
        return out


class _Lowest:
    """The lowest of the bounded fits of f from several starts; refused when a refused one ended lower."""

    def __init__(self, f, free, lower, upper, kinks=()) -> None:
        self.f, self.free, self.lower, self.upper = f, free, lower, upper
        self.kinks = kinks              # parameters whose interpolation changes its slope at 0 (at_kinks)
        self.plain = None               # f without what a caller records at each point of a fit, for searches that only confirm one
        self.best: Fit | None = None
        self.tried: list = []
        self.ends: list = []            # -ln L of each fit, inf for a refused one
        self.low = math.inf             # the lowest -ln L at which a refused fit ended
        self.unsearched = False         # other_minima could not start
        self.undecided = False          # a fit found no lower point, but could not decide whether its end is a minimum

    @property
    def ok(self) -> bool:
        return self.best is not None and self.best.ok

    def attempt(self, x0, rows=None, first: bool = False) -> bool:
        """One certified fit from x0. rows: the linearized residuals of a descent that ended at x0 (minima.descend), whose axes start the
        fit when the search of _bounded_fit fails, or, with first, before it."""
        if x0 in self.tried:
            return False
        self.tried.append(x0)
        def settle(r):
            return at_kinks(self.plain or self.f, r.x, self.kinks, self.free, self.lower, self.upper)
        r = _along_axes(self.f, x0, rows, self.free, self.lower, self.upper) if first and rows else None
        if r is None or not r.ok:
            tried, r = r, _bounded_fit(self.f, x0, self.free, self.lower, self.upper, *((settle, self.plain) if self.kinks else ()))
            if not r.ok and rows:
                tried = tried or _along_axes(self.f, x0, rows, self.free, self.lower, self.upper)
                r = tried if tried is not None and tried.ok else r
            if not r.ok and self.kinks and math.isfinite(r.nll):
                on = settle(r)
                r = on if on is not None and on.nll <= r.nll + DNLL_TOL else r
            self.undecided |= not r.ok and math.isfinite(r.nll)
        if self.best is None or r.ok and (not self.best.ok or r.nll < self.best.nll - SAME_MINIMUM):
            self.best = r
        self.ends.append(r.nll if r.ok else math.inf)
        if not r.ok and math.isfinite(r.nll) and r.nll < self.low:
            self.low, self.where = r.nll, r
        return r.ok

    def result(self) -> Fit:
        best = self.best
        assert best is not None
        if best.ok and self.low < best.nll - LOWER_TOL:
            low = self.where
            return Fit(low.x, low.nll, False, ["refused_start_is_lower", *low.reasons], low.at_bound, low.boundary)
        return best


def other_minima(found: _Lowest, spread: dict, pull=None) -> list:
    """The search of minima.py around the accepted fit of found, with derivatives from differences: a certified fit follows from the
    lowest end below it. spread is {index: (centre, width)} of the nuisances to displace, pull as for minima.explore. The ends, the
    fit's own first."""
    fit, free = cast(Fit, found.best), found.free
    inside = [i for i in free if i not in fit.at_bound]
    if not spread:
        return []

    def size(i):                        # of a parameter without a curvature: the change that raises -ln L by about 1/2
        x, d = list(fit.x), abs(fit.x[i]) or 1.0

        def rises(t) -> bool:
            low = math.inf
            for v in (fit.x[i] - t, fit.x[i] + t):
                x[i] = v
                low = min(low, found.f(x))
            return not low - fit.nll < 0.5
        for _ in range(200):
            if rises(d):
                break
            d *= 4.0
        for _ in range(200):
            if not rises(0.25 * d):
                break
            d *= 0.25
        return d if 1e-200 < d < 1e200 else spread[i][1] if i in spread else abs(fit.x[i]) or 1.0
    hess = [[fit.matrix[inside.index(i)][inside.index(j)] if fit.matrix is not None and i in inside and j in inside else
             size(i) ** -2 if i == j else 0.0 for j in free] for i in free]
    expand = minima.Differences(found.f, hess, free, fit.x, [i for i, (centre, _) in spread.items() if centre == 0.0])
    here = expand(fit.x)
    if here[1] is None:
        found.unsearched = True
        return []
    known = (fit.nll, fit.x, here[1], True)
    # beside a kink -ln L can have a minimum on each side, closer to each other than the displaced starts tell apart
    across = [[side * max(abs(v), KINK_SIDE * spread[i][1]) if j == i else v for j, v in enumerate(fit.x)] for i in found.kinks
              if i in free and i in spread and abs(fit.x[i]) < 5.0 * KINK_SIDE * spread[i][1]
              for side in ((-math.copysign(1.0, fit.x[i]),) if fit.x[i] else (1.0, -1.0))]
    ends = [e for x in across for e in minima.search(expand, [x], free, found.lower, found.upper) if e[0] < fit.nll - DNLL_TOL]
    ends = sorted([known, *ends], key=lambda e: e[0])
    ends = minima.explore(expand, ends, spread, free, found.lower, found.upper, pull)
    for e in ends[:MAX_ATTEMPTS]:
        if e[0] < fit.nll - DNLL_TOL and found.attempt(e[1]):
            break
    return [known, *(e for e in ends if e is not known)]


class Problem:
    """A model and its POI, with bounded fits counted in a FitLog."""

    def __init__(self, model, poi: str | None = None, log: FitLog | None = None) -> None:
        self.model = model
        pois = [p.name for p in model.parameters if p.role == "poi"]
        if poi is None:
            if len(pois) != 1:
                raise IntervalsError(f"poi-declared: name the POI with --poi (the model's poi rows: {pois})")
            poi = pois[0]
        if poi not in model.names:
            raise IntervalsError(f"poi-declared: {poi!r} is not a parameter of the model ({list(model.names)})")
        self.poi = poi
        self.p = model.index(poi)
        if model.parameters[self.p].role == "fixed":
            raise IntervalsError(f"poi-declared: {poi!r} is a fixed parameter")
        self.free = [i for i, q in enumerate(model.parameters) if q.role != "fixed"]
        self.lower = [q.lower for q in model.parameters]
        self.upper = [q.upper for q in model.parameters]
        self.log = log or FitLog()
        self.observed_starts: list = []      # further starts of the global fit on the data (LowerMinimum)
        card = _card(model)
        self.one_minimum = card is not None and card.convex      # one start is enough for a toy
        self._convex = self.one_minimum
        self._centres = self._constrained(card)
        self.unsearched = False              # the search for other minima could not start at some fit (other_minima)
        self.scan = False                    # True inside a scan: the conditional fits of the data follow the known minima only
        self.pool: list = []                 # points of the minima of the data seen by the last fit
        self.several: dict = {}              # {POI value, None for the global fit: [(rise, point)]} where the data have several
        self.heights: dict = {}              # {POI value, None for the global fit: lowest -ln L} of the fits with the full search
        self.unconstrained: tuple = ()       # free parameters without a constraint in which -ln L can have several minima
        self.side_only: list | None = None   # in a root search of _searched_limits: the POI values whose fit was refused
        self._last_toy: tuple | None = None  # (data set, its Problem) of the last toy (_toy)
        self.generated = False               # the data are a toy
        self.level: dict | None = None       # where the best fit of the data is not unique (Fit.level)
        self.no_width: float | None = None   # an asymptotic CLs+b limit where the Asimov data do not constrain the POI (cls_asymptotic)
        self.asimov: Problem | None = None   # the Problem of the Asimov data set of an expected limit (on)

    def on(self, dataset) -> Problem:
        """The same Problem with dataset as its data, so that its fits get the full search, with the nuisances around the auxiliary values
        of dataset. For an Asimov data set whose fits enter a printed number; the log is shared."""
        other = copy.copy(self)
        other.model = self.model.on(dataset)
        other.observed_starts, other.pool, other.several, other.heights = [], [], {}, {}
        other.scan, other.asimov, other.one_minimum, other.level = False, None, self._convex, None
        other._last_toy = None
        other._centres = other._constrained(_card(other.model))
        if "nll_fn" in self.__dict__:
            other.nll_fn = lambda d=None: self.nll_fn(dataset if d is None else d)   # type: ignore[method-assign]
        return other

    def _constrained(self, card) -> dict:
        """{index: (centre, width)} of the constrained nuisances; width None where the model does not give it."""
        if card is not None:
            aux = self.model.blocks.get("aux") or [None] * len(card.constraints)
            return {i: ((a if a is not None else 1.0, w) if form == "poisson" else (a or 0.0, 1.0))
                    for (i, form, w), a in zip(card.constraints, aux) if i in self.free}
        rows = self.model.parameters
        return {i: (rows[i].init, 1.0 if rows[i].init == 0.0 else None) for i in self.free if rows[i].constraint and i != self.p}

    @property
    def poi_bounds(self) -> tuple:
        return self.lower[self.p], self.upper[self.p]

    def nll_fn(self, dataset=None):
        """What the fits minimize: -ln L up to a constant of the data set (ModelSpec.objective)."""
        return lambda x: self.model.objective(x, dataset)

    def fit(self, dataset=None, mu: float | None = None, starts=()) -> Fit:
        """Global fit (mu None) or conditional fit at POI = mu. Without given starts the global fit starts at the model's init and
        at the init with the POI alone fitted, so that a nuisance does not take up what the POI should; a conditional fit
        starts at the given points and at the init. The lowest end is kept.

        The data (dataset None) can have several minima. Their fit also looks for others (_descents, look_further), except where
        one can be shown to be the only one (_Card.convex). A toy or an Asimov data set of a model with an expansion is fitted as data
        (_toy, on). A toy of any other model takes the second start only when the first fails, or when the starts on the data did not
        agree (one_minimum), and looks for no other minima."""
        best = self.fit_held({} if mu is None else {self.p: float(mu)}, starts, dataset)
        self.log.record(cast(FitResult, _Verdict(best)))   # duck-typed: ok, reasons, warnings
        return best

    def fit_held(self, held: dict, starts=(), dataset=None) -> Fit:
        """fit() with any parameters held (index -> value); it is not recorded in the log."""
        if dataset is not None and self._own_expansion() is not None:
            return self._toy(dataset).fit_held(held, starts)
        if dataset is None and not held:
            self.level = None                               # that of an earlier, higher best fit
        f = self.nll_fn(dataset)
        free = [i for i in self.free if i not in held]
        base = self.model.init()
        again = self.observed_starts if dataset is None and not held else []
        given = [*starts, *again]
        once = self._convex or dataset is not None and self.one_minimum
        found = _Lowest(f, free, self.lower, self.upper)

        def inside(point) -> list:
            x = [float(v) for v in point]
            for i, v in held.items():
                x[i] = float(v)
            return [self._inside(i, v) if i in free else v for i, v in enumerate(x)]

        def alone() -> list:
            """The init with the POI alone fitted."""
            m = scaled_fit.minimum(lambda z: f([z[0] if i == self.p else v for i, v in enumerate(base)]), [base[self.p]],
                                   [self.lower[self.p]], [self.upper[self.p]])
            return [[m.x[0] if i == self.p else v for i, v in enumerate(base)]] if math.isfinite(m.fval) else []
        second = self.p in free and not given and len(free) > 1
        look = dataset is None and self._searchable()
        expansion = self._own_expansion() if dataset is None else None
        if expansion is not None and free:
            expand = minima.Analytic(expansion, free)
            moved = [minima.carried(expand, x, held, self.lower, self.upper) for x in (*given, *self.pool)] if held else []
            starts = moved if moved and self.scan else [*moved, *given, base, *(alone() if second else ())]
            points = [inside(x) for x in starts]
            self._descents(found, expand, points, held)
        else:
            for s in given:
                if found.attempt(inside(s)) and not again:
                    break
            if not found.ok or held and not once or again:
                found.attempt(inside(base))
            if second and not (once and found.ok):
                for x in alone():
                    found.attempt(inside(x))
            if dataset is None and not held and not given and not self._convex:
                self.one_minimum = found.ok and max(found.ends) - min(found.ends) <= DNLL_TOL
            if look and not self.scan and free:
                self.look_further(found, held)
        best = found.result()
        if not best.ok and found.undecided:
            best = self._level(f, best, free, dataset is None and not self.generated)
        elif best.ok and best.at_bound and self.p in free and dataset is None and not self.generated:
            if self._undetermined(best.x, free):                       # a certified end on a bound can be the end of a level part
                other = self._level(f, copy.copy(best), free, True)
                best = other if other.level is not None and (other.level["flat"] or "poi" in other.level) else best
        best.constant = self.model.objective_constant(dataset)
        return best

    def _undetermined(self, x, free) -> int | None:
        """minima.undetermined at x; None when the model does not give its residuals."""
        expansion = self.model.expansion() if "nll_fn" not in self.__dict__ and type(self).nll_fn is Problem.nll_fn else None
        rows = minima.Analytic(expansion, free)(x)[1] if expansion is not None else None
        return minima.undetermined(rows) if rows else None

    def _level(self, f, fit: Fit, free, ends: bool, deeper: bool = True) -> Fit:
        """fit, refused because some combination of the free parameters is not determined, with fit.level when the minimum value of -ln L is
        certified all the same (minima.level). Two templates of the same shape do that: the sum of their yields is measured, the parts
        are not, and the profile of -ln L is flat until one of them stops at its bound. deeper: with one parameter held, one more
        combination of the others may be undetermined (three templates of one shape, or one bin)."""
        why, expansion = "", self._own_expansion()
        count, narrow = self._undetermined(fit.x, free), None
        for at in sorted((i for i in free if i not in self._centres), key=lambda i: i != self.p):
            others = [i for i in free if i != at]

            def conditional(v, start, _at=at, _others=others):
                x = list(start)
                x[_at] = v
                if not _others:
                    return True, f(x), x
                end = None if expansion is None else minima.descend(minima.Analytic(expansion, _others), x, _others, self.lower, self.upper)
                r = _along_axes(f, end[1], end[2], _others, self.lower, self.upper) if end is not None and end[3] else None
                if r is None or not r.ok:
                    r = _bounded_fit(f, x if end is None else end[1], _others, self.lower, self.upper)
                    if not r.ok and deeper and math.isfinite(r.nll):
                        r = self._level(f, r, _others, False, False)
                return r.usable, r.nll, r.x
            got = minima.level(conditional, f, at, fit.x, fit.nll, self.lower, self.upper, ends and at == self.p)
            if isinstance(got, str):
                why = why or got
                continue
            low, high, x, flat = got
            if at == self.p and high is None:
                why = UNLIMITED
                continue
            out = Fit(x if at == self.p else fit.x, fit.nll, False, fit.reasons, None if at == self.p else fit.at_bound,
                      None if at == self.p else fit.boundary)
            if at == self.p:
                out.at_bound = {i: side for i in free for side, b in (("lower", self.lower[i]), ("upper", self.upper[i])) if b == x[i]}
            out.level = {"parameter": self.model.names[at], "from": low, "to": high, "flat": flat, **({"poi": UNLIMITED} if why == UNLIMITED else {})}
            if flat and ends and self.p in free:
                self.level = out.level
            if flat or not ends:
                return out
            narrow = narrow or out
            if count == 0:
                break
            # the value stands, but this parameter is determined and some other one is not: which one, for the message
        if narrow is not None:
            return narrow
        if not why and count:
            why = (f"the data do not determine {count} combinations of the parameters" if count > 1 else
                   "the data do not determine one combination of the parameters, and with one of them held the fit of the others is not "
                   "confirmed as a minimum either")
        if why:
            fit.reasons = [*fit.reasons, "undetermined: " + why]
        return fit

    def _toy(self, dataset) -> Problem:
        """The Problem of a toy, kept for its next fit. It gets the full search, as the data: a toy can have a lower minimum where the data
        have none, and one missed in the best fit or at the tested POI value makes its statistic, and the p-value, wrong."""
        if self._last_toy is None or self._last_toy[0] is not dataset:
            toy = self.on(dataset)
            toy.pool = [x for points in self.several.values() for _, x in points][:MAX_BRANCHES]
            toy.generated = True
            self._last_toy = (dataset, toy)
        return self._last_toy[1]

    def _searchable(self) -> bool:
        """Other minima are possible, there are nuisances to displace, and nll_fn is the model's -ln L in the model's parameters."""
        return (not self._convex and bool(self._centres) and "nll_fn" not in self.__dict__
                and type(self).nll_fn is Problem.nll_fn)

    def _own_expansion(self):
        return self.model.expansion() if self._searchable() else None

    def _spread(self, free, fit=None) -> dict:
        """{index: (centre, width)} for minima.displaced; an unknown width is taken from the fit's Hessian."""
        out = {}
        for i, (centre, width) in self._centres.items():
            if i in free:
                if width is None and fit is not None and fit.matrix and i not in fit.at_bound:
                    k = [j for j in free if j not in fit.at_bound].index(i)
                    inv = _inverse_hessian(fit.matrix)
                    width = math.sqrt(inv[k][k]) if inv and inv[k][k] > 0 else None
                if width is not None:
                    out[i] = (centre, width)
        return out

    def _descents(self, found, expand, points, held) -> None:
        """The fit of the data of a model with an expansion: descents (minima.py) from the points and, outside a scan, from the
        displaced nuisances; then certified fits from the lowest end, and from those that did not converge."""
        free = found.free
        ends = minima.search(expand, points, free, self.lower, self.upper)
        if not self.scan:                    # -ln L is at least 0 and at least pull^2 / 2 here
            ends = minima.explore(expand, ends, self._spread(free), free, self.lower, self.upper, lambda v: math.sqrt(2.0 * max(v, 0.0)))
        for e in ends[:MAX_ATTEMPTS]:
            if found.attempt(e[1], e[2] if e[3] else None, bool(held)):
                break
        if found.ok and not self.scan:
            for e in [e for e in ends if not e[3] and e[0] <= found.best.nll + FAR_END][:MAX_ATTEMPTS]:
                found.attempt(e[1])
        if not found.ok:
            for x in points[:MAX_ATTEMPTS]:
                if found.attempt(x):
                    break
        self._note(ends, free, held)

    def look_further(self, found, held: dict) -> None:
        """_descents for a model without an expansion: other_minima around its accepted fit of the data."""
        if found.ok:
            low = self.heights.get(None, math.inf)
            ends = other_minima(found, self._spread(found.free, found.best), lambda v: math.sqrt(2.0 * max(v - low, 0.0)))
            self.unsearched = self.unsearched or found.unsearched
            if ends:
                self._note(ends, found.free, held)

    def below(self, glob: Fit, x) -> list | None:
        """A point below the best fit of the data that a descent of all parameters from the conditional point x reaches, or None."""
        expansion = self._own_expansion()
        if expansion is None:
            return None
        end = minima.descend(minima.Analytic(expansion, self.free), x, self.free, self.lower, self.upper)
        return end[1] if end is not None and end[0] < glob.nll - DNLL_TOL else None

    def _note(self, ends, free, held) -> None:
        self.pool = [e[1] for e in ends][:MAX_BRANCHES]
        if not ends or self.scan or set(held) - {self.p}:
            return
        own = [e for e in minima.distinct(ends, free) if e[0] - ends[0][0] <= FAR_END]
        key = held.get(self.p)
        self.heights[key] = ends[0][0]
        self.several.pop(key, None)
        if len(own) > 1:
            self.several[key] = [(e[0] - own[0][0], e[1]) for e in own]
        if key is None:
            self.one_minimum = len(own) == 1 and all(e[3] for e in ends)

    def several_minima(self) -> dict | None:
        """What a result says when the data, or the Asimov data set, were seen to have several minima; None otherwise."""
        seen = self._seen()
        expected = self.asimov._seen() if self.asimov is not None else None
        if expected:
            seen["asimov_data_set"] = expected
        return {"note": SEVERAL_NOTE, **seen} if seen else None

    def _seen(self) -> dict:
        out: dict = {}
        if None in self.several:
            out["global_fit"] = [{"poi": x[self.p], "delta_nll": rise} for rise, x in self.several[None]]
        at = sorted(k for k in self.several if k is not None)
        if at:
            out["conditional_fits"] = {"number": len(at), "from": at[0], "to": at[-1]}
        return out

    def minima_warnings(self) -> list:
        """The warnings of a result: several minima were seen, or the model easily has them (minima_messages)."""
        parts = [self] if self.asimov is None else [self, self.asimov]
        far = any(v - p.heights.get(None, math.inf) > FAR_FIT for p in parts for v in p.heights.values())
        notes = [LEVEL_NOTE.format(what, p.level["parameter"], _shown(p.level["from"]), _shown(p.level["to"]))
                 for what, p in zip(("the data", "the Asimov data"), parts) if p.level]
        notes += [WIDTH_NOTE.format(_shown(self.no_width))] if self.no_width is not None else []
        return notes + minima_messages(any(p.several for p in parts), self.model.same_side, self.unconstrained, far,
                               FIT_RATE if self.asimov is None and self.model.expansion() is not None else CLS_RATE if self.asimov else "",
                               any(p.unsearched for p in parts))

    def _inside(self, i: int, v: float) -> float:
        lo, hi = self.lower[i], self.upper[i]
        if lo is not None and v < lo:
            return lo
        if hi is not None and v > hi:
            return hi
        return v

    def profile(self, dataset, mu: float, glob: Fit, start=None) -> Fit:
        """The conditional fit at mu, from start (the nearest accepted point of a scan), the best fit and the init."""
        starts = [s for s in (start, glob.x) if s is not None]
        return self.fit(dataset, mu, starts)

    def t_stat(self, dataset, mu: float, glob: Fit, cond: Fit | None = None) -> tuple[float, Fit, Fit]:
        """Two-sided t = 2 (NLL(mu, profiled) - NLL_min) >= 0; a conditional NLL below the global one by more than
        DNLL_TOL triggers a global refit from the conditional point (and failure if it stays below)."""
        cond = cond or self.profile(dataset, mu, glob)
        if dataset is None and cond.usable and glob.usable and cond.nll - glob.nll > FAR_RISE and self._own_expansion() is None:
            cond = self._other_branches(mu, glob, cond)
        lower = cond.x if cond.nll < glob.nll - DNLL_TOL else None
        if cond.usable and glob.usable and lower is None and dataset is None:
            lower = self.below(glob, cond.x)
        if cond.usable and glob.usable and lower is not None:
            refit = self.fit(dataset, None, [lower])
            if refit.usable and refit.nll < glob.nll:
                glob = refit
            if cond.nll < glob.nll - DNLL_TOL:
                self.log.fail("global_above_conditional")
                return math.nan, glob, cond
        return max(0.0, 2.0 * (cond.nll - glob.nll)), glob, cond

    def _other_branches(self, mu: float, glob: Fit, cond: Fit) -> Fit:
        """The lowest of cond and one more fit of the data per nuisance, started where this nuisance alone has taken up the
        change of the POI. Far from the best fit several nuisances can do that, and each may have its own minimum."""
        f = self.nll_fn(None)
        free = [i for i in self.free if i != self.p]
        for i in free if len(free) > 1 else ():
            start = [float(mu) if k == self.p else v for k, v in enumerate(glob.x)]
            alone = scaled_fit.minimum(lambda z, _i=i, _s=start: f([z[0] if k == _i else v for k, v in enumerate(_s)]), [start[i]],
                                       [self.lower[i]], [self.upper[i]])
            if math.isfinite(alone.fval):
                start[i] = alone.x[0]
                other = _bounded_fit(f, start, free, self.lower, self.upper)
                if other.ok and other.nll < cond.nll:
                    other.constant, cond = cond.constant, other
        return cond

    def fit_record(self, dataset, glob: Fit) -> dict:
        """The fit object of an R8 test statistic: mu_hat, nll_hat and profile(mu) -> conditional NLL. A conditional fit below
        the global one raises LowerMinimum."""
        cache: dict = {}

        def prof(mu):
            key = float(mu)
            if key == glob.x[self.p] and dataset is None and self.scan:
                cache[key] = glob.nll                # the best fit itself
            if key not in cache:
                c = self.profile(dataset, key, glob)
                if not c.usable:
                    if self.scan and self.side_only is not None and math.isfinite(c.nll):
                        self.side_only.append(key)   # used only to choose a side in a root search (_searched_limits)
                        cache[key] = c.nll
                        return c.nll
                    raise te.ToyFailure("fit_failed", "" if dataset is not None else
                                        f"the fit with {self.poi} held at {key:.6g} was refused{why_refused(c)}")
                lower = c.x if c.nll < glob.nll - DNLL_TOL else self.below(glob, c.x) if dataset is None and not self.scan else None
                if lower is not None:
                    raise LowerMinimum(lower, self)
                cache[key] = c.nll
            return cache[key]
        return {"mu_hat": glob.x[self.p], "nll_hat": glob.nll, "profile": prof}


def _selected(prob: Problem, sel, dataset, mu: float, glob: Fit) -> tuple[float, Fit]:
    """(the selected statistic of a toy at mu, its global fit): the global fit is repeated from a lower conditional one."""
    for _ in range(MAX_RESTARTS):
        try:
            return sel.statistic(mu, prob.fit_record(dataset, glob)), glob
        except LowerMinimum as exc:
            again = prob.fit(dataset, None, [exc.x])
            if not again.usable or not again.nll < glob.nll:
                break
            glob = again
    prob.log.fail("global_above_conditional")
    raise te.ToyFailure("fit_failed")


class _Verdict:
    """Adapter of a Fit to FitLog.record (status, reasons, warnings)."""

    def __init__(self, fit: Fit) -> None:
        self.ok = fit.usable
        self.reasons = fit.reasons
        self.warnings: list[str] = [] if fit.ok or not fit.usable else ["best_fit_not_unique"]


def _bounded_fit(f, x0, free, lower, upper, settle=None, plain=None) -> Fit:
    """The fit within bounds. The search of _active_set_fit is kept when scaled_fit's certificate confirms its end, in steps of
    one standard deviation and, on a bound, by a probe of f from the bound inwards. Any other fit is repeated by scaled_fit.minimum,
    whose steps and tolerances do not depend on the units, from the end of the first search and then from x0; without a
    certificate the fit fails. An accepted end is never above the start, or above the end of an earlier search. Every caller
    (wald, profile, lrt, cls, neyman, toys) therefore refuses the same fits. settle(r) can confirm the end of the first search in another
    way (at_kinks): then the repeated search only looks for an end with errors, and evaluates plain, the f without a caller's record of
    the points of the fit."""
    first = f(x0)
    r = _active_set_fit(f, x0, free, lower, upper)
    if not (math.isfinite(r.nll) and r.nll <= first + DNLL_TOL):
        r = Fit(x0, first, False, r.reasons or ["search_ended_higher"])      # an end above the start is no minimum of this search
    if r.ok and _certified(f, r, free, lower, upper):
        return r
    on = settle(r) if settle is not None and math.isfinite(r.nll) else None
    if on is not None and on.nll > r.nll + DNLL_TOL:
        on = None
    if on is not None and plain is not None:
        f = plain
    if "invalid_domain_nearby" in r.reasons and all(w >= max(1.0, abs(r.x[i])) for w, i in zip(conditional_units(f, r.x, free), free)):
        return r        # the edge of the domain is within a step that suits every parameter: f falls up to the edge
    failed, low, where = None, r.nll if math.isfinite(r.nll) else math.inf, r
    for start in ([r.x] if math.isfinite(r.nll) else []) + [x0] * (list(r.x) != list(x0) or not math.isfinite(r.nll)):
        def inner(z, _x=start):
            w = list(_x)
            for i, v in zip(free, z):
                w[i] = v
            return f(w)
        m = scaled_fit.minimum(inner, [start[i] for i in free], [lower[i] for i in free], [upper[i] for i in free])
        x = list(start)
        for i, v in zip(free, m.x):
            x[i] = v
        out = _bound_verdict(f, x, m, free, lower, upper) if m.ok else Fit(x, m.fval, False, m.reasons)
        if out.ok and out.nll <= low + DNLL_TOL:
            return out
        if out.ok:
            out = Fit(where.x, low, False, ["lower_point_not_certified", *where.reasons], where.at_bound)
        elif math.isfinite(out.nll) and out.nll < low:
            low, where = out.nll, out
        failed = failed or out
    if on is not None and on.nll <= low + DNLL_TOL:
        return on
    assert failed is not None
    if not r.ok and r.reasons:
        failed = Fit(r.x, r.nll, False, r.reasons, r.at_bound, r.boundary)
    if low < failed.nll:                    # the point reported is the lowest one seen
        failed = Fit(where.x, low, False, failed.reasons, where.at_bound, where.boundary)
    return failed


def _along_axes(f, x, rows, free, lower, upper) -> Fit | None:
    """The fit from the end x of a descent, along the principal axes of its linearized residuals rows; None when it has no end. At
    large counts parameters that compensate each other to 1e-6 are common, and differences along the parameters do not see them."""
    on = {a: side for a, i in enumerate(free) for side, b in (("lower", lower[i]), ("upper", upper[i])) if b is not None and x[i] == b}
    sub = [a for a in range(len(free)) if a not in on]
    short = scaled_fit.principal_axes([[math.fsum(r[a] * r[b] for r in rows) for b in sub] for a in sub])
    if short is None:
        return None
    axes = [[axis[sub.index(a)] if a in sub else 0.0 for a in range(len(free))] for axis in short]

    def inner(z):
        w = list(x)
        for i, v in zip(free, z):
            w[i] = v
        return f(w)
    m = scaled_fit.minimum(inner, [x[i] for i in free], [lower[i] for i in free], [upper[i] for i in free], (axes, on))
    if not m.ok or m.fval > f(x) + DNLL_TOL:
        return None
    z = list(x)
    for i, v in zip(free, m.x):
        z[i] = v
    if m.pinned:
        # bounds that hold nothing back (an Asimov data set made at them): the minimum of all parameters together
        hess = [[math.fsum(r[a] * r[b] for r in rows) for b in range(len(free))] for a in range(len(free))]
        if scaled_fit.certificate(inner, m.x, hess, m.fval, [lower[i] for i in free], [upper[i] for i in free]).ok:
            sides = {free[a]: side for a, side in m.pinned.items()}
            return Fit(z, m.fval, True, [], sides, BoundaryResult(True, 0.0 if len(sides) == 1 else [0.0] * len(sides), "weakly-active").as_dict())
    follow = {}
    held = [i for a, i in enumerate(free) if a in m.pinned]
    inside = [a for a in range(len(free)) if a not in m.pinned]
    for a, i in enumerate(free):
        if i in held:                    # one step inwards with the free parameters at their best values for it, and how long it is
            column = [r[a] for r in rows]
            move = minima.least_squares(rows, column, inside)
            left = [q + math.fsum(r[b] * v for b, v in zip(inside, move)) for r, q in zip(rows, column)]
            size = math.sqrt(math.fsum(v * v for v in left))
            if size > LEVEL_PART * math.sqrt(math.fsum(v * v for v in column)):
                follow[i], m.widths[a] = {free[b]: v for b, v in zip(inside, move)}, 1.0 / size
    out = _bound_verdict(f, z, m, free, lower, upper, follow)
    if (out.boundary or {}).get("needs_profile_scan"):          # almost level from the bound inwards: _level decides
        return Fit(z, out.nll, False, ["boundary_hessian_singular"], out.at_bound, out.boundary)
    return out


def at_kinks(f, x, kinks, free, lower, upper) -> Fit | None:
    """The certified fit with parameters at a kink of -ln L, or None. kinks: the parameters whose effect changes its slope at 0 (code0
    and code1 interpolation). A kink holds a parameter as a bound does, but from both sides: with those near 0 put on it and the
    others fitted, -ln L must rise to both sides of each. A parameter with a lower point on one side is released to that side only: its
    minimum can lie so near the kink that the steps of a certificate would cross it. at_bound names
    them "kink"."""
    on = [i for i in kinks if i in free and abs(x[i]) < KINK_NEAR]
    lower, upper = list(lower), list(upper)
    while on:
        start = [0.0 if i in on else v for i, v in enumerate(x)]
        rest = [i for i in free if i not in on]
        r = _bounded_fit(f, start, rest, lower, upper) if rest else Fit(start, f(start), True)
        if not r.ok:
            return None
        smooth: dict = {}
        released = None
        for i in on:
            for sign in (1.0, -1.0):
                low, width = scaled_fit.descent_from_bound(f, r.x, r.nll, i, sign)
                if low is not None:
                    released = i
                    lower[i], upper[i] = (0.0, upper[i]) if sign > 0 else (lower[i], 0.0)
                    break
                near = f([v + sign * KINK_STEP * width if j == i else v for j, v in enumerate(r.x)]) - r.nll
                far = f([v + sign * width if j == i else v for j, v in enumerate(r.x)]) - r.nll
                if not near > 0.05 * KINK_STEP * far:       # a parabola gives KINK_STEP^2 of it
                    smooth[i] = min(width, smooth.get(i, width))
        if released is not None:
            on.remove(released)
            continue
        # the others in on have a slope to both sides, which holds them while the smooth ones move a little
        if smooth and not _lowest_around(f, r, smooth, [i for i in free if i in smooth or i not in on], lower, upper):
            return None
        return Fit(r.x, r.nll, True, [], {**r.at_bound, **dict.fromkeys(on, "kink")}, r.boundary, r.matrix)
    return None


def _lowest_around(f, r: Fit, at: dict, free, lower, upper) -> bool:
    """No lower point around r, at which -ln L has no slope but different curvatures on the two sides of the parameters at, given with a
    step that raises it by about 1/2: on each
    combination of sides -ln L is smooth, and the search within it must end where it starts."""
    if len(at) > MAX_KINKS:
        return False

    def inner(z):
        w = list(r.x)
        for i, v in zip(free, z):
            w[i] = v
        return f(w)
    m = scaled_fit.Minimum([], math.inf, False)
    for sides in itertools.product((1.0, -1.0), repeat=len(at)):
        side = dict(zip(at, sides))
        low = [0.0 if side.get(i, 0.0) > 0 else lower[i] for i in free]
        up = [0.0 if side.get(i, 0.0) < 0 else upper[i] for i in free]
        for part in (0.0, 0.3, 1.0):            # from r, or from inside the sides when the search cannot start on their edges
            start = [r.x[i] + part * side.get(i, 0.0) * at.get(i, 0.0) for i in free]
            m = scaled_fit.minimum(inner, start, low, up)
            if m.ok or m.fval < r.nll - DNLL_TOL:
                break
        if not m.ok or m.fval < r.nll - DNLL_TOL:
            return False
    return True


def _certified(f, r: Fit, free, lower, upper) -> bool:
    if r.at_bound and scaled_fit.rounding_of(r.nll) > scaled_fit.BOUND_NOISE:
        return False
    for i, side in r.at_bound.items():
        if scaled_fit.descent_from_bound(f, r.x, r.nll, i, -1.0 if side == "upper" else 1.0)[0] is not None:
            return False
    sub = [i for i in free if i not in r.at_bound]

    def inner(z):
        w = list(r.x)
        for i, v in zip(sub, z):
            w[i] = v
        return f(w)
    return not sub or scaled_fit.certificate(inner, [r.x[i] for i in sub], r.matrix, r.nll, [lower[i] for i in sub],
                                             [upper[i] for i in sub]).ok


def _bound_verdict(f, x, m, free, lower, upper, follow=None) -> Fit:
    """The accepted scaled_fit.minimum m at x as a Fit; a stop on a bound is judged by boundary_minimum in units in which its fixed
    steps are 0.02 standard deviations. follow: {index on a bound: {free index: its move for each unit of the first}}. A free parameter that
    can compensate the one on the bound hides the curvature between them from a step of one parameter alone."""
    if not m.pinned:
        cov = [[math.fsum(axis[a] * axis[b] for axis in m.axes) for b in range(len(free))] for a in range(len(free))]
        return Fit(x, m.fval, True, matrix=_inverse_hessian(cov))      # the axes are one standard deviation long
    sub = [i for a, i in enumerate(free) if a not in m.pinned]
    sides = {free[a]: side for a, side in m.pinned.items()}
    unit = {free[a]: 200.0 * w for a, w in m.widths.items()}

    def scaled(u):
        z = list(x)
        for t, axis in zip(u[len(sides):], m.axes):
            for i, v in zip(free, axis):
                z[i] += 200.0 * t * v
        for t, i in zip(u, sides):
            z[i] = x[i] + unit[i] * t
            for j, v in (follow or {}).get(i, {}).items():
                z[j] += v * unit[i] * t
        return f(z)
    k = len(sides)
    br = boundary_minimum(scaled, [0.0] * (k + len(sub)), list(range(k)), [0.0] * k, free=list(range(k, k + len(sub))),
                          upper=[side == "upper" for side in sides.values()], free_verified=True)
    widths = [unit[i] for i in sides]
    if isinstance(br.derivative, list):
        br.derivative = [d / w for d, w in zip(br.derivative, widths)]
    elif br.derivative is not None:
        br.derivative = br.derivative / widths[0]
    return Fit(x, m.fval, br.ok, [] if br.ok else ["boundary_not_a_minimum", *br.reasons], sides, br.as_dict())


def _active_set_fit(f, x0, free, lower, upper, _release: bool = True) -> Fit:
    """newton_fit on the free parameters; parameters that stop on (or fail next to) a bound are fixed there and the
    rest refitted (an active set), and the stop is then judged by boundary_minimum (first- and second-order KKT)."""
    x = list(x0)
    active: dict[int, tuple[float, bool]] = {}
    sub = list(free)
    r = None
    for _ in range(len(free) + 1):
        sub = [i for i in free if i not in active]

        def g(z, _sub=sub, _x=x):
            w = list(_x)
            for a, i in enumerate(_sub):
                w[i] = z[a]
            return f(w)
        if sub:
            r = newton_fit(g, [x[i] for i in sub])
            for a, i in enumerate(sub):
                x[i] = r.x[a]
        else:
            r = None                     # every free parameter sits on a bound: nothing left to fit
        fx = f(x)
        near = []
        for i in sub:
            for bound, up in ((lower[i], False), (upper[i], True)):
                if bound is None:
                    continue
                gap = (bound - x[i]) if up else (x[i] - bound)
                tol = (BOUND_TOL if (r is None or r.ok) else STALL_TOL) * max(1.0, abs(bound))
                if gap <= tol:
                    near.append((i, bound, up))
        if not near:
            if r is None or r.ok:
                break
            return Fit(x, fx, False, r.reasons)
        for i, bound, up in near:
            active[i] = (bound, up)
            x[i] = bound
    else:
        return Fit(x, f(x), False, ["active_set_not_settled"])
    fx = f(x)
    if not math.isfinite(fx):
        return Fit(x, fx, False, ["invalid_domain"])
    if not active:
        return Fit(x, fx, True, matrix=r.matrix if r is not None else None)
    idx = list(active)
    br = boundary_minimum(f, x, idx, [active[i][0] for i in idx], free=sub, upper=[active[i][1] for i in idx])
    names = {i: ("upper" if active[i][1] else "lower") for i in idx}
    if not br.ok and _release:
        # a parameter pinned after a stalled step may belong inside: refit once with the active set released, from a
        # point moved inward by STALL_TOL of the bound scale, and keep that fit when it ends inside the bounds
        x1 = list(x)
        for i in idx:
            bound, up = active[i]
            x1[i] = bound - STALL_TOL * max(1.0, abs(bound)) if up else bound + STALL_TOL * max(1.0, abs(bound))
        again = _active_set_fit(f, x1, free, lower, upper, _release=False)
        if again.ok:
            return again
    if not br.ok:
        return Fit(x, fx, False, ["boundary_not_a_minimum"] + list(br.reasons), names, br.as_dict())
    return Fit(x, fx, True, [], names, br.as_dict(), r.matrix if r is not None else None)


# ---------------------------------------------------------------------------------- statistics and p-values
def one_sided(t: float, mu_hat: float, mu: float, side: str) -> float:
    """q for an upper limit (0 when mu_hat > mu) or a lower limit (0 when mu_hat < mu); t itself when two-sided."""
    if side == "upper":
        return 0.0 if mu_hat > mu else t
    if side == "lower":
        return 0.0 if mu_hat < mu else t
    return t


def z_level(cl: float, sides: str) -> float:
    return _ND.inv_cdf((1.0 + cl) / 2.0) if sides == "unified" else _ND.inv_cdf(cl)


def _check_cl(cl) -> float:
    if isinstance(cl, bool) or not isinstance(cl, (int, float)) or not 0.0 < cl < 1.0:
        raise IntervalsError("--cl must lie in (0, 1)")
    return float(cl)


# --------------------------------------------------------------------------------------------------- wald
def _hessian(f, x, idx, steps=None) -> list:
    n = len(idx)
    h = steps or [1e-4 * max(1.0, abs(x[i])) for i in idx]
    f0 = f(x)
    m = [[0.0] * n for _ in range(n)]

    def at(**shift):
        z = list(x)
        for k, d in shift.items():
            z[idx[int(k)]] += d
        return f(z)
    for a in range(n):
        m[a][a] = (at(**{str(a): h[a]}) - 2.0 * f0 + at(**{str(a): -h[a]})) / (h[a] * h[a])
        for c in range(a):
            v = (at(**{str(a): h[a], str(c): h[c]}) - at(**{str(a): h[a], str(c): -h[c]})
                 - at(**{str(a): -h[a], str(c): h[c]}) + at(**{str(a): -h[a], str(c): -h[c]})) / (4.0 * h[a] * h[c])
            m[a][c] = m[c][a] = v
    return m


def _inverse_hessian(hess) -> list | None:
    n = len(hess)
    try:
        cholesky(hess, "Hessian", error=IntervalsError)
        return solve(hess, [[1.0 if r == c else 0.0 for c in range(n)] for r in range(n)], error=IntervalsError, what="Hessian")
    except (IntervalsError, LinAlgError):
        return None


def _step_error(at_scale, watch) -> tuple[list, float]:
    """(the Hessian at_scale(1), estimated relative step error of its sigmas at the positions watch): twice their largest
    change at two and at three times the step. Rounding falls no faster than 1/h^2, so the change alone understates it, and
    one comparison can agree by chance; inf when a Hessian gives no sigma."""
    hess = [at_scale(scale) for scale in (1.0, 2.0, 3.0)]
    cov: list = [_inverse_hessian(h) for h in hess]
    if any(c is None or not all(c[k][k] > 0 for k in watch) for c in cov):
        return hess[0], math.inf
    return hess[0], 2.0 * max(abs(math.sqrt(c[k][k] / cov[0][k][k]) - 1.0) for c in cov[1:] for k in watch)


def checked_hessian(f, x, idx, watch=None) -> tuple[list | None, float | None]:
    """(Hessian of the parameters idx at x, step error of its sigmas), for the sigmas of the parameters watch (default:
    all of idx). The fixed step 1e-4 max(1, |x|) is too coarse for a parameter known better than a few of them, and too
    fine for a wide one, where -ln L is large or where two parameters are almost fully correlated: rounding then enters, and can
    remove a correlation at every such step. A Hessian whose step error (_step_error) is at most SIGMA_STEP_TOL, and whose sigmas
    change by no more along its own principal axes (scaled_fit.sigma_change), is returned as it is. Otherwise the differences are taken
    along the principal axes, in standard deviations (scaled_fit.scaled_hessian), and three of their estimates must agree in the
    same way. (None, error) when none passes. A Hessian that is not positive definite with any of the steps is returned with None."""
    at = range(len(idx)) if watch is None else [list(idx).index(i) for i in watch]
    fixed = [1e-4 * max(1.0, abs(x[i])) for i in idx]
    first, error = _step_error(lambda scale: _hessian(f, x, idx, [scale * h for h in fixed]), at)

    def inner(z):
        w = list(x)
        for i, v in zip(idx, z):
            w[i] = v
        return f(w)
    if error <= SIGMA_STEP_TOL:
        error = max(error, scaled_fit.sigma_change(inner, [x[i] for i in idx], first, at))
        if error <= SIGMA_STEP_TOL:
            return first, error
    for found in scaled_fit.scaled_hessian(inner, [x[i] for i in idx]):
        _, again = _step_error(lambda scale, _found=found: _found[int(scale) - 1], at)
        if again <= SIGMA_STEP_TOL:
            return found[0], again
        error = min(error, again)
    return (first, None) if _inverse_hessian(first) is None else (None, error)


def wald_interval(prob: Problem, glob: Fit, cl: float, sides: str) -> dict:
    """sigma from the inverse Hessian of the free parameters at the MLE (checked_hessian). Without a usable sigma
    hessian_pd is False (returned, not raised): the Hessian is not positive definite, or, with the reason
    sigma_step_error, its error from the finite-difference step (step_error) is above SIGMA_STEP_TOL;
    unresolved_sigma is then only a scale for a scan."""
    f = prob.nll_fn()
    idx = list(prob.free)
    hess, error = checked_hessian(f, glob.x, idx, [prob.p])
    if hess is None:
        cols = _inverse_hessian(_hessian(f, glob.x, idx))
        var = cols[idx.index(prob.p)][idx.index(prob.p)] if cols else 0.0
        return {"hessian_pd": False, "reason": "sigma_step_error", "step_error": error,
                "unresolved_sigma": math.sqrt(var) if var > 0 else None}
    cols = _inverse_hessian(hess)
    if cols is None:
        return {"hessian_pd": False}
    a = idx.index(prob.p)
    var = cols[a][a]
    if not var > 0:
        return {"hessian_pd": False}
    sigma = math.sqrt(var)
    mu = glob.x[prob.p]
    z = z_level(cl, sides)
    lo = mu - z * sigma if sides in ("unified", "lower") else None
    hi = mu + z * sigma if sides in ("unified", "upper") else None
    diag = [hess[k][k] for k in range(len(idx))]
    cond = None
    if all(v > 0 for v in diag):
        from core.stats._linalg import jacobi_eigh
        corr = [[hess[r][c] / math.sqrt(diag[r] * diag[c]) for c in range(len(idx))] for r in range(len(idx))]
        ev = jacobi_eigh(corr)[0]
        cond = max(ev) / min(ev) if min(ev) > 0 else math.inf
    return {"hessian_pd": True, "sigma": sigma, "lower": lo, "upper": hi, "condition_number": cond, "step_error": error}


# ------------------------------------------------------------------------------------------------ profile
def _crossing(g, start: float, step: float, limit: float | None, direction: int, level: float, rise: float = 0.0):
    """The POI where g(mu) (the profile rise, >= 0; rise at start, below level) first reaches level, moving from start in direction;
    (value, at_bound, ok). The steps grow until the level is bracketed; the root is then found on sqrt(g), which is almost a
    straight line. An end is accepted only when g there equals the level within END_TOL of it: at a jump of g (a fit in another
    minimum) there is no end. g(mu) is None for a failed fit; a shorter step is then tried."""
    def height(v):
        return math.sqrt(max(v, 0.0)) - math.sqrt(level)
    a, ha, s = start, height(rise), step
    for _ in range(80):
        for _shorter in range(8):
            b = a + direction * s
            if limit is not None and (b - limit) * direction >= 0:
                b = limit
            gb = g(b)
            if gb is not None:
                break
            s *= 0.4
        else:
            return None, False, False
        hb = height(gb)
        if gb >= level:
            break
        if limit is not None and b == limit:
            return limit, True, True
        grown = (hb - ha) / abs(b - a) if b != a else 0.0
        a, ha = b, hb
        s = min(max(-1.05 * hb / grown, 0.05 * s), 8.0 * s) if grown > 0 else 2.0 * s
    else:
        return None, False, False
    kept, v, gv = 0, b, gb
    for _ in range(200):
        if abs(gv - level) <= 1e-9 * level or abs(b - a) <= 1e-9 * max(step, abs(b) * 1e-3):
            break
        v = b - hb * (b - a) / (hb - ha)
        if not min(a, b) < v < max(a, b):
            v = 0.5 * (a + b)
            if v in (a, b):
                break
        gv = g(v)
        if gv is None:
            return None, False, False
        hv = height(gv)
        if hv >= 0:
            b, hb, ha, kept = v, hv, ha * (0.5 if kept > 0 else 1.0), 1
        else:
            a, ha, hb, kept = v, hv, hb * (0.5 if kept < 0 else 1.0), -1
    return (v, False, True) if abs(gv - level) <= END_TOL * level else (None, False, False)


def profile_interval(prob: Problem, glob: Fit, cl: float, sides: str, scale: float) -> dict:
    """The POI values where the profile rises by z^2 / 2 above the best fit glob. Each conditional fit starts at the accepted
    point nearest in the POI and at the other known minima; at each end the other minima are searched again, and the scan goes on when
    one of them is below the level there. When one lies below glob, the global fit is repeated from there, glob is replaced in place
    (best_fit_replaced) and the interval starts again."""
    for _ in range(MAX_RESTARTS):
        try:
            return _profile_ends(prob, glob, cl, sides, scale)
        except LowerMinimum as exc:
            better = prob.fit(None, None, [exc.x])
            if not better.usable or not better.nll < glob.nll:
                prob.log.fail("global_above_conditional")
                break
            glob.__dict__.update(better.__dict__, replaced=True)
    z = z_level(cl, sides)
    out: dict = {"level_delta_nll": 0.5 * z * z, "z": z}
    for key in ("upper", "lower"):
        out[key] = None
        if sides in ("unified", key):
            out[f"{key}_bracketed"] = False
    return out


def _profile_ends(prob: Problem, glob: Fit, cl: float, sides: str, scale: float) -> dict:
    z = z_level(cl, sides)
    level = 0.5 * z * z
    mu_hat = glob.x[prob.p]
    lo_b, hi_b = prob.poi_bounds
    pool = list(prob.pool)
    out: dict = {"level_delta_nll": level, "z": z}
    if getattr(glob, "replaced", False):
        out["best_fit_replaced"] = True
    for key, direction, limit, wanted in (("upper", +1, hi_b, sides in ("unified", "upper")),
                                          ("lower", -1, lo_b, sides in ("unified", "lower"))):
        if not wanted:
            out[key] = None
            continue
        scanning = True
        ends: list = []
        accepted = [(mu_hat, 0.0, glob.x)]       # (POI, rise, point) of the conditional fits below the level

        def rise(mu, _accepted=accepted, ends=ends):
            c = prob.profile(None, mu, glob, min(_accepted, key=lambda q: abs(q[0] - mu))[2])
            if not c.usable:
                return None
            if c.nll < glob.nll - DNLL_TOL:
                raise LowerMinimum(c.x)
            ends.append(c.x)
            if c.nll - glob.nll < level:
                _accepted.append((mu, c.nll - glob.nll, c.x))
            return c.nll - glob.nll
        prob.pool, step = list(pool), scale
        for _ in range(MAX_BRANCHES):
            far = max(accepted, key=lambda q: direction * q[0])
            prob.scan = scanning
            try:
                v, at_bound, ok = _crossing(rise, far[0], step, limit, direction, level, far[1])
            finally:
                prob.scan = False
            step = 0.1 * scale
            if ok:                               # is the followed branch the lowest one there?
                height = rise(v)
                ok = height is not None
                lower = prob.below(glob, ends[-1]) if ok else None
                if lower is not None:
                    raise LowerMinimum(lower)
                if not ok or at_bound or height >= (1.0 - END_TOL) * level:
                    break                        # else: a lower branch, and the scan goes on from it
            elif scanning:                       # a jump: again from the last accepted point, with a full search at each step
                scanning = False
            else:
                break
        else:
            ok = False
        if not ok:
            out[key], out[f"{key}_bracketed"] = None, False
        else:
            out[key], out[f"{key}_at_bound"] = v, at_bound
            out[f"{key}_bracketed"] = True
    return out


# ------------------------------------------------------------------------------------------- toy machinery
def _grid(lo: float, hi: float, points: int) -> list:
    if points < 2 or points > MAX_GRID:
        raise IntervalsError(f"--points must lie in [2, {MAX_GRID}]")
    if not hi > lo:
        raise IntervalsError("--poi-range needs LO < HI")
    return [lo + (hi - lo) * k / (points - 1) for k in range(points)]


def _theta_gen(prob: Problem, mu: float, kind: str, plug: dict | None) -> list:
    th = prob.model.init()
    if kind == "plug-in":
        if plug is None:
            raise IntervalsError("the plug-in ensemble needs --theta-gen (the nuisance point the toys are generated at)")
        for name, v in plug.items():
            if name not in prob.model.names or name == prob.poi:
                raise IntervalsError(f"--theta-gen: {name!r} is not a nuisance of the model")
            th[prob.model.index(name)] = float(v)
    th[prob.p] = float(mu)
    return th


def _toy_values(prob: Problem, kind: str, seed: int, toys: int, mu_gen: float, evaluate, plug=None, sample=None):
    """Run toys generated at POI = mu_gen; evaluate(dataset) -> value; returns the run() result. sample (a list) gets
    the (aux, theta_gen) of the first ENSEMBLE_SAMPLE_TOYS toys for the ensemble check."""
    spec = te.EnsembleSpec(kind=kind, seed=seed, n_toys=toys)
    th = _theta_gen(prob, mu_gen, kind, plug)

    def ev(toy, index):
        if sample is not None and len(sample) < ENSEMBLE_SAMPLE_TOYS:
            sample.append((list(toy.aux), list(toy.theta_gen)))
        return evaluate(toy_dataset(prob.model, toy))
    try:
        return te.run_model(spec, prob.model, th, ev)
    except te.EnsembleError as exc:
        raise IntervalsError(f"ensemble: {exc}") from exc


def _ok_values(res) -> list:
    return [v for _, o, v in res["rows"] if o == "ok" and v is not None and math.isfinite(v)]


def _stat_on(prob: Problem, dataset, mu: float, kind: str, sel=None):
    """The statistic of one data set at mu: kind two-sided, upper or lower (t with the bounded MLE), or the R8
    selection's statistic (sel) for upper limits."""
    glob = prob.fit(dataset, None)
    if not glob.usable:
        raise te.ToyFailure("fit_failed")
    if sel is not None:
        return sel.statistic(mu, prob.fit_record(None, glob)) if dataset is None else _selected(prob, sel, dataset, mu, glob)[0]
    first = glob
    t, glob, cond = prob.t_stat(dataset, mu, glob)
    if dataset is None and glob.nll < first.nll - DNLL_TOL:
        raise LowerMinimum(glob.x)              # the run is repeated from there: the values before this one used the higher fit
    if not cond.usable or not math.isfinite(t):
        raise te.ToyFailure("fit_failed")
    return one_sided(t, glob.x[prob.p], mu, kind)


def _count_check(budget: int) -> None:
    if budget > MAX_TOY_FITS:
        raise IntervalsError(f"this run needs {budget} toy evaluations, above {MAX_TOY_FITS}: partition it "
                             "(toy_ensemble.partition) or use fewer grid values")


def neyman_grid(prob: Problem, ordering: str, cl: float, grid: list, toys: int, seed: int, kind: str,
                plug=None, stat_sel=None, sample=None) -> dict:
    """Toy Neyman construction on a POI grid (general models). Returns rows (mu, statistic on the data, toy
    p-values, accepted) and the accepted set's ends. The toy p-value is (k + 1) / (n + 1): without nuisances data and
    toys are exchangeable at the true mu, so P(p <= alpha) <= alpha for every number of toys; k / n > alpha gave a
    coverage of 0.941 at CL 0.95 with 100 toys."""
    alpha = 1.0 - cl
    rows = []
    failed = 0
    for mu in grid:
        prob.log.context = "observed"
        parts = ("two-sided",) if ordering == "feldman-cousins" else (
            ("upper",) if ordering == "upper" else ("upper", "lower"))
        pv = {}
        for part in parts:
            sel = stat_sel if part == "upper" and stat_sel is not None else None
            try:
                t_obs = _stat_on(prob, None, mu, part, sel)
            except te.ToyFailure:
                raise FitFailed(f"fit-converged: the fit on the data failed at mu = {mu:g}") from None
            prob.log.context = "toy"
            res = _toy_values(prob, kind, seed, toys, mu,
                              lambda ds, _mu=mu, _part=part, _sel=sel: _stat_on(prob, ds, _mu, _part, _sel),
                              plug, sample if mu == grid[0] else None)
            vals = _ok_values(res)
            failed += res["generated"] - len(vals)
            k = sum(1 for v in vals if v >= t_obs - 1e-9)
            pv[part] = {"t_obs": t_obs, "k": k, "n": len(vals), "p": ((k + 1) / (len(vals) + 1)) if vals else None,
                        "failed": res["generated"] - len(vals)}
        if ordering == "central":
            acc = all(pv[s]["p"] is not None and pv[s]["p"] > alpha / 2.0 for s in parts)
        else:
            acc = pv[parts[0]]["p"] is not None and pv[parts[0]]["p"] > alpha
        rows.append({"mu": mu, "accepted": acc, "tests": pv})
    prob.log.context = "observed"
    acc_mu = [r["mu"] for r in rows if r["accepted"]]
    out = {"grid_step": grid[1] - grid[0] if len(grid) > 1 else None, "rows": rows, "toys_per_grid_value": toys, "failed_toys": failed}
    if acc_mu:
        out["lower"], out["upper"] = min(acc_mu), max(acc_mu)
        out["lower_at_grid_end"], out["upper_at_grid_end"] = acc_mu[0] == grid[0], acc_mu[-1] == grid[-1]
        inside = [r["mu"] for r in rows if out["lower"] <= r["mu"] <= out["upper"] and not r["accepted"]]
        out["convex"] = not inside
    else:
        out["lower"] = out["upper"] = None
        out["empty"] = True
    return out


# ------------------------------------------------------------------------------- exact single-count construction
def single_count(prob: Problem) -> dict | None:
    """(n, s0, b) when the model is a builtin binned-poisson card with one bin, no free parameter but the POI, the POI
    scaling one sample linearly and a POI lower bound of 0: a Poisson count with a known background."""
    card = _card(prob.model)
    if card is None or card.nbins != 1 or card.constraints or prob.free != [prob.p]:
        return None
    if prob.lower[prob.p] != 0.0:
        return None
    th0 = prob.model.init()
    th0[prob.p] = 0.0
    b = card.expected(th0)[0]
    # the signal at a POI value where it is not lost in the rounding of b, whatever the POI's unit
    at, signal = 1.0, 0.0
    while at < 1e300:
        th0[prob.p] = at
        signal = card.expected(th0)[0] - b
        if signal < 0 or signal >= 1e-3 * max(b, 1e-300):
            break
        at *= 16.0
    th0[prob.p] = 2.0 * at
    if not signal > 0 or abs(card.expected(th0)[0] - (b + 2.0 * signal)) > 1e-9 * (b + 2.0 * signal):
        return None
    s0 = signal / at
    n = prob.model.blocks["observed"][0]
    if n != int(n) or n < 0:
        return None
    return {"n": int(n), "s0": s0, "b": b}


class _Membership:
    """Is n in the acceptance region of the R8 ordering at signal s and background b? For the built-in
    feldman-cousins ordering the region is computed here with the same rank (P(x | s + b) / P(x | max(0, x - b) + b),
    xp._poisson_pmf), the same tie rule (larger rank first, then smaller x) and the same x_max as
    extension_points.acceptance_region, with the background-only denominators cached per b (one pass per test, no
    sort; tests/core/test_intervals.py checks equality with Selection.acceptance). Other orderings call
    Selection.acceptance."""

    def __init__(self, sel, cl: float) -> None:
        self.sel, self.cl = sel, cl
        comp = sel.component
        self.fast = comp.origin == "builtin" and comp.implementation is xp._fc_rank
        self._den: dict = {}

    def _denominators(self, b: float, x_max: int) -> list:
        den = self._den.get(b)
        if den is None or len(den) <= x_max:
            den = [xp._poisson_pmf(x, max(0.0, x - b) + b) for x in range(max(x_max + 1, 2 * (len(den or ()) + 1)))]
            self._den[b] = den
        return den

    def stats(self, n: int, s: float, b: float) -> tuple[bool, int]:
        """(n accepted, smallest accepted count)."""
        if not self.fast:
            self.sel.params["background"] = b
            counts = self.sel.acceptance(s, self.cl)["counts"]
            return n in counts, min(counts)
        lam = s + b
        x_max = int(lam + 12 * math.sqrt(lam + 1) + 20)
        den = self._denominators(b, x_max)
        pmf = [xp._poisson_pmf(x, lam) for x in range(x_max + 1)]
        rank = [p / d if d > 0 else 0.0 for p, d in zip(pmf, den)]
        # the region: counts in decreasing (rank, then smaller x) until the probability reaches cl
        order = sorted(range(x_max + 1), key=lambda x: (-rank[x], x))
        prob, acc_min, accepted = 0.0, None, False
        for x in order:
            prob += pmf[x]
            acc_min = x if acc_min is None or x < acc_min else acc_min
            accepted = accepted or x == n
            if prob >= self.cl:
                break
        if prob < self.cl:
            raise IntervalsError("exact construction: the enumeration range does not reach the confidence level")
        return accepted, cast(int, acc_min)   # order is never empty: acc_min is set

    def accepts(self, n: int, s: float, b: float) -> bool:
        return self.stats(n, s, b)[0]

    def far(self, n: int, s: float, b: float) -> bool:
        return self.stats(n, s, b)[1] > n + 2


def _exact_upper_plain(mem, n: int, b: float, step: float, top: float, start: float | None = None):
    """Largest grid signal value accepting n (the plain construction at b), scanned down one grid step at a time,
    as poisson_diagnostics._fc_upper_plain: from the last value whose region starts at or below n + 2 (found by
    bisection, since the region's smallest count rises with the signal) or, when start is given, from start (a
    caller's upper bound). The step-by-step scan finds an accepted island of any width on the grid."""
    kmax = int(round(top / step))
    if start is not None:
        k = min(kmax, int(math.floor(start / step + 1e-9)))
    elif mem.far(n, kmax * step, b):
        lo, hi = 0, kmax
        if mem.far(n, 0.0, b):
            return None
        while hi - lo > 1:
            m = (lo + hi) // 2
            if mem.far(n, m * step, b):
                hi = m
            else:
                lo = m
        k = lo
    else:
        k = kmax
    while k >= 0:
        if mem.accepts(n, k * step, b):
            return k * step
        k -= 1
    return None


def _exact_lower(mem, n: int, b: float, step: float, top: float) -> float | None:
    """Smallest grid signal value accepting n, scanned up one grid step at a time."""
    for k in range(int(round(top / step)) + 1):
        if mem.accepts(n, k * step, b):
            return k * step
    return None


def _exact_upper_monotone(mem, n: int, b: float, step: float, top: float, plain: float) -> tuple[float, float]:
    """The upper end made non-increasing in b: the supremum of the plain upper end over b' in [b, b + 6], with
    poisson_diagnostics._fc_upper_monotone's search (Feldman and Cousins 1998, Sec. IV.A). Between its jumps the plain
    upper end falls with b' at a slope no steeper than -1, so a cell of the coarse b' scan (0.05) can hold no value
    above its right end plus the cell width. The coarse scan takes the plain values on the signal grid of
    poisson_diagnostics (0.005, at most 0.005 low against this grid); cells that could beat the running maximum are
    rescanned in b' steps of 0.005 with this grid's plain values, each scan starting at that bound; a jump found
    there is located by bisection; and when the maximum is attained above b, signal values up to one grid step above
    it are tried at step/5 on b' just before the jump."""
    best, arg, width = plain, b, FC_MONOTONE_COARSE
    coarse_step = max(step, FC_MONOTONE_FINE)
    coarse = [(b, plain)]
    for j in range(1, int(round(FC_MONOTONE_WINDOW / width)) + 1):
        coarse.append((b + j * width, _exact_upper_plain(mem, n, b + j * width, coarse_step, top)))
    fine = max(1, int(round(width / FC_MONOTONE_FINE)))
    slack = coarse_step - step + 1e-9
    for (b_left, prev_c), (b_right, v_c) in zip(coarse, coarse[1:]):
        if v_c is None or v_c + slack + width < best:
            continue
        bound = v_c + slack + width + step
        v = _exact_upper_plain(mem, n, b_right, step, top, start=bound)
        prev = _exact_upper_plain(mem, n, b_left, step, top, start=bound + width) if prev_c is not None else None
        for i in range(1, fine + 1):
            bi = b_right if i == fine else b_left + i * width / fine
            u = v if i == fine else _exact_upper_plain(mem, n, bi, step, top, start=bound)
            peak, at = u, bi
            if u is not None and prev is not None and u > prev:   # a jump inside this fine cell: bisect to its edge
                left, right = bi - width / fine, bi
                for _ in range(12):
                    m = 0.5 * (left + right)
                    um = _exact_upper_plain(mem, n, m, step, top, start=bound)
                    if um is not None and um >= peak:
                        right, peak, at = m, um, m
                    else:
                        left = m
            if peak is not None and peak > best:
                best, arg = peak, at
            prev = u
    if arg > b:
        fine_s = step / 5.0
        for i in range(40):
            bi = arg - i * 0.0005
            if bi <= b:
                break
            for j in range(5, 0, -1):
                if mem.accepts(n, best + j * fine_s, bi):
                    best = best + j * fine_s
                    break
    return best, arg


def exact_count_interval(sel, n: int, s0: float, b: float, cl: float, step: float, monotone: bool) -> dict:
    """Neyman interval on the POI mu (signal mean mu s0) of a Poisson count with known background b, from the R8
    ordering's acceptance regions on a POI grid of step step (signal step step * s0, inside EXACT_STEP_RANGE)."""
    top_signal = max(n, 1) + 10.0 * math.sqrt(max(n, 1)) + 10.0
    if b + top_signal + FC_MONOTONE_WINDOW > EXACT_MAX_MEAN:
        raise IntervalsError(f"exact-enumeration-range: the exact construction is limited to total means up to "
                             f"{EXACT_MAX_MEAN:g}; use toys (--toys, --ensemble)")
    sstep = step * s0
    finest, coarsest = EXACT_STEP_RANGE
    if not finest * (1.0 - 1e-9) <= sstep <= coarsest * (1.0 + 1e-9):
        raise IntervalsError(f"--step {step:g} is {sstep:g} signal events ({s0:g} per unit of the POI), outside the accepted "
                             f"{finest:g} to {coarsest:g}: give --step between {finest / s0:g} and {coarsest / s0:g}, or none "
                             f"(default {EXACT_STEP / s0:g})")
    mem = _Membership(sel, cl)
    lo = _exact_lower(mem, n, b, sstep, top_signal)
    plain = _exact_upper_plain(mem, n, b, sstep, top_signal)
    out = {"construction": "exact single count (R8 acceptance regions)", "n_obs": n, "signal_per_unit_poi": s0,
           "background": b, "grid_step": step}
    if lo is None or plain is None:
        # the classical empty set: no signal value accepts n (e.g. ordering upper, P(N <= n | b) < 1 - cl at s = 0);
        # a result, reported empty as on the toy path, not an input error
        out.update(lower=None, upper=None, upper_plain=None, empty=True)
    else:
        out.update(lower=lo / s0, upper_plain=plain / s0, empty=False)
    if not out["empty"] and monotone:
        hi, b_at = _exact_upper_monotone(mem, n, b, sstep, top_signal, plain)
        out.update(upper=hi / s0, monotone_in_b=True, upper_attained_at_b=b_at, upper_lengthened=hi > plain)
    elif not out["empty"]:
        out.update(upper=plain / s0, monotone_in_b=False)
    sel.params["background"] = b
    probs = [sel.acceptance(k * sstep, cl)["probability"] for k in range(0, int(top_signal / sstep) + 1,
                                                                             max(1, int(0.1 / sstep)))]
    out["min_acceptance_probability"] = min(probs)
    return out


# --------------------------------------------------------------------------------------------------- CLs
def _clsb_asymptotic(q: float, qa: float) -> float:
    """Asymptotic p_mu (CLs+b) of q-tilde given q-tilde on the Asimov data (CCGV 2011 eq. (66))."""
    if q <= qa or qa <= 0:
        return 1.0 - _ND.cdf(math.sqrt(max(q, 0.0)))
    return 1.0 - _ND.cdf((q + qa) / (2.0 * math.sqrt(qa)))


def expected_band_limit_asymptotic(q_a, cl: float, n_band: float, mu_b: float, top: float, first: float | None = None) -> float | None:
    """Expected CLs+b upper limit of the band N (the data set at mu-hat = N sigma) with the Asimov q_A(mu): for N < 0
    q-tilde = m^2 - 2 m N > q_A = m^2, so the second branch of CCGV 2011 eq. (66) gives p = 1 - Phi(m - N), the same
    m = z + N as above the median (and as q-mu); the limit is the POI's lower bound when z + N <= 0."""
    target = _ND.inv_cdf(cl) + n_band
    if target <= 0.0:
        return mu_b
    return _root_decreasing(lambda m: target - math.sqrt(max(q_a(m), 0.0)), mu_b, top, first, _seen(q_a))


def _seen(*statistics) -> list:
    """The POI values at which every one of the statistics (functions of _searched_limits, which have a cache) is known already."""
    caches = [getattr(q, "cache", {}) for q in statistics]
    return [mu for mu in caches[0] if all(mu in c for c in caches)]


def _root_decreasing(f, lo: float, hi: float, first: float | None = None, seen=()) -> float | None:
    """x in [lo, hi] where a decreasing f crosses 0 (f(lo) > 0), to 1e-7 of its distance from lo: the POI has no natural
    unit, so no fixed length enters. None when f(hi) > 0. The bracket starts at the values seen, where f costs nothing, then at
    first (2^-30 of the range without one), and grows by a factor of at most 8, so f is not evaluated far above the root, where a
    fit can fail. Inside the bracket: Brent's method."""
    a, fa = lo, f(lo)
    if fa <= 0:
        return lo
    b = fb = None
    for v in sorted(v for v in seen if lo < v <= hi):
        fv = f(v)
        if fv <= 0:
            b, fb = v, fv
            break
        a, fa = v, fv
    before, reach = (lo, f(lo)) if a > lo else None, hi - lo
    while b is None:
        if a >= hi:
            return None
        grown = min(first - lo, reach) if a == lo and first is not None else reach / 8.0 ** 10 if a == lo else 8.0 * (a - lo)
        if before is not None and before[1] > fa > 0:           # not much beyond the root of the line through the last two points
            grown = min(grown, max(1.1 * (a - lo + fa * (a - before[0]) / (before[1] - fa)), 1.5 * (a - lo)))
        v = hi if grown >= reach else lo + grown
        fv = f(v)
        if fv <= 0:
            b, fb = v, fv
        else:
            before, a, fa = (a, fa), v, fv
    return _brent(f, a, fa, b, fb, lambda x: 1e-7 * (x - lo))


def _brent(f, a, fa, b, fb, tol) -> float:
    """The root of f between a and b, where f has different signs: secant or inverse quadratic steps inside a bracket, and halves of it
    when they do not shrink it. It ends when the bracket is shorter than tol(b)."""
    c, fc = a, fa
    d = e = b - a
    for _ in range(200):
        if (fb > 0) == (fc > 0):
            c, fc = a, fa
            d = e = b - a
        if abs(fc) < abs(fb):
            a, b, c, fa, fb, fc = b, c, b, fb, fc, fb
        near, half = 0.5 * tol(b), 0.5 * (c - b)
        if abs(half) <= near or fb == 0.0:
            break
        if abs(e) >= near and abs(fa) > abs(fb):
            t = fb / fa
            if a == c:
                p, q = 2.0 * half * t, 1.0 - t
            else:
                u, v = fa / fc, fb / fc
                p, q = t * (2.0 * half * u * (u - v) - (b - a) * (v - 1.0)), (u - 1.0) * (v - 1.0) * (t - 1.0)
            q, p = -q if p > 0 else q, abs(p)
            if 2.0 * p < min(3.0 * half * q - abs(near * q), abs(e * q)):
                d, e = p / q, d
            else:
                d = e = half
        else:
            d = e = half
        a, fa = b, fb
        b += d if abs(d) > near else math.copysign(near, half)
        fb = f(b)
    return b


def _poi_reach(prob: Problem, glob: Fit, dataset, mu_b: float) -> float:
    """A POI value several standard deviations above the best fit glob and the lower bound mu_b, in the POI's own unit: ten
    times the shift (to a factor 2) that raises -ln L by 1/2 with the nuisances fixed, at most the POI's upper bound. The
    first end of a bracket."""
    f = prob.nll_fn(dataset)
    at = max(glob.x[prob.p], mu_b)

    def rises(d: float) -> bool:
        x = list(glob.x)
        x[prob.p] = at + d
        v = f(x)
        return not math.isfinite(v) or v - base >= 0.5
    base = f([at if i == prob.p else v for i, v in enumerate(glob.x)])
    d = abs(at) or 1.0
    while not rises(d):
        d *= 16.0
        if d > 1e300:
            raise IntervalsError("asymptotic CLs: the expected counts do not depend on the POI")
    while d > 1e-300 and rises(0.5 * d):
        d *= 0.5
    top = prob.poi_bounds[1]
    return at + 10.0 * d if top is None else min(at + 10.0 * d, top)


def _log_crossing(grid, values, alpha: float):
    prev_mu, prev = None, None
    for mu, v in zip(grid, values):
        if v is not None and v < alpha:
            if prev is None:
                return mu
            lp, lv = math.log(max(prev, 1e-300)), math.log(max(v, 1e-300))
            return prev_mu + (mu - prev_mu) * (lp - math.log(alpha)) / (lp - lv) if lp != lv else mu
        prev_mu, prev = mu, v
    return None


def cls_scan(prob: Problem, sel, cl: float, grid: list, toys: int, seed: int, kind: str, plug=None,
             sample=None) -> dict:
    """Toy CLs and CLs+b on a POI grid (common random numbers across the grid); expected limits from the b-only
    quantiles; exceedance counts per grid value and the MC error of CLs."""
    alpha = 1.0 - cl
    lo_b = prob.poi_bounds[0]
    mu_b = 0.0 if lo_b is None or lo_b <= 0.0 else lo_b
    prob.log.context = "toy"
    stored: list = []
    spec_b = te.EnsembleSpec(kind=kind, seed=seed + 1, n_toys=toys)

    def store(toy, i):
        stored.append(toy_dataset(prob.model, toy))
        return 0.0

    try:
        res_b = te.run_model(spec_b, prob.model, _theta_gen(prob, mu_b, kind, plug), store)
    except te.EnsembleError as exc:
        raise IntervalsError(f"ensemble: {exc}") from exc
    del res_b
    globs_b = []
    g: Fit | None
    for ds in stored:
        g = prob.fit(ds, None)
        globs_b.append(g if g.usable else None)
    prob.log.context = "observed"
    glob = prob.fit(None, None)
    if not glob.usable:
        raise FitFailed("fit-converged: the global fit on the data failed" + why_refused(glob))
    rows: list = []
    curves: dict[str, list] = {"observed": [], "clsb": [], **{nm: [] for nm, _ in BANDS},
                               **{"clsb_" + nm: [] for nm, _ in BANDS}}
    failed = 0
    for mu in grid:
        prob.log.context = "observed"
        q_obs = sel.statistic(mu, prob.fit_record(None, glob))
        prob.log.context = "toy"

        def evaluate(ds, _mu=mu):
            g = prob.fit(ds, None)
            if not g.usable:
                raise te.ToyFailure("fit_failed")
            return _selected(prob, sel, ds, _mu, g)[0]
        res = _toy_values(prob, kind, seed, toys, mu, evaluate, plug, sample if mu == grid[0] else None)
        q_sb = _ok_values(res)
        q_b = []
        for j, (ds, g) in enumerate(zip(stored, globs_b)):
            if g is None:
                continue
            try:
                value, globs_b[j] = _selected(prob, sel, ds, mu, g)
                q_b.append(value)
            except te.ToyFailure:
                continue
        failed += (res["generated"] - len(q_sb)) + (len(stored) - len(q_b))
        n_sb, n_b = len(q_sb), len(q_b)
        if not n_sb or not n_b:
            raise IntervalsError(f"every toy fit failed at mu = {mu:g}")
        k_sb = sum(1 for v in q_sb if v >= q_obs - 1e-9)
        k_b = sum(1 for v in q_b if v >= q_obs - 1e-9)
        p_sb, one_m_pb = k_sb / n_sb, k_b / n_b
        cls = p_sb / one_m_pb if k_b else None
        rel = None
        if k_sb and k_b:
            rel = math.sqrt((1 - p_sb) / (k_sb) + (1 - one_m_pb) / (k_b))
        rows.append({"mu": mu, "q_obs": q_obs, "k_sb": k_sb, "n_sb": n_sb, "k_b": k_b, "n_b": n_b, "cls": cls,
                     "clsb": p_sb, "cls_relative_mc_error": rel})
        # k_b = 0: CLs = p_sb / CLb is unresolved (CLb < 1 / n_b); no stand-in (p_sb n_b is a lower bound of CLs and
        # could cross alpha early): the point is skipped, so the crossing moves to a later grid value (conservative)
        curves["observed"].append(cls)
        curves["clsb"].append(p_sb)
        qb_sorted = sorted(q_b)
        for nm, k in BANDS:
            qn = qb_sorted[min(n_b - 1, max(0, int(math.floor((1.0 - _ND.cdf(k)) * n_b))))]
            ksb = sum(1 for v in q_sb if v >= qn - 1e-9)
            kb = sum(1 for v in q_b if v >= qn - 1e-9)
            curves[nm].append((ksb / n_sb) / (kb / n_b) if kb else None)
            curves["clsb_" + nm].append(ksb / n_sb)
    prob.log.context = "observed"
    lim = {key: _log_crossing(grid, vals, alpha) for key, vals in curves.items()}
    obs = lim["observed"]
    flags = {"observed_cls_unresolved_at": [r["mu"] for r in rows if r["cls"] is None],
             "limit_at_grid_start": sorted(k for k, v in lim.items() if v is not None and v == grid[0]),
             "limit_beyond_grid": sorted(k for k, v in lim.items() if v is None)}
    rel_at = None
    if obs is not None:
        near = min(rows, key=lambda r: abs(r["mu"] - obs))
        rel_at = near["cls_relative_mc_error"]
    return {"observed_upper_limit": obs, "observed_clsb_upper_limit": lim["clsb"],
            "expected": {nm: lim[nm] for nm, _ in BANDS},
            "expected_clsb": {nm: lim["clsb_" + nm] for nm, _ in BANDS},
            "grid": grid, "rows": rows, "toys_per_hypothesis": toys, "seed": seed, "b_only_seed": seed + 1,
            "b_only_generated_at": mu_b, "failed_toys": failed, "cls_relative_mc_error_at_limit": rel_at,
            "grid_flags": flags}


def _beyond_bound(q_obs, q_a, cl: float, highest: float) -> str | None:
    """Which CLs limits, observed or expected, lie beyond the POI's upper bound: a message, None when none does."""
    from core.stats.likelihood_limits import _cls_asymptotic
    asimov = q_a(highest)
    beyond = ["observed"] if _cls_asymptotic(q_obs(highest), asimov) > 1.0 - cl else []
    beyond += [f"expected {nm}" for nm, k in BANDS
               if math.sqrt(max(asimov, 0.0)) < _ND.inv_cdf(1.0 - (1.0 - cl) * _ND.cdf(k)) + k]
    return (f"limits beyond the POI's upper bound {highest:g}: {', '.join(beyond)}; raise the bound in the model"
            if beyond else None)


MEASURED, ASIMOV = (0,), (1,)            # the data sets that a limit of _searched_limits uses


def solves(f, mu, lo: float, reach: float, hi: float = math.inf) -> bool:
    """Is f 0 at the limit mu? True also at the lowest value lo (a millionth of reach, a few standard deviations,
    from it: the test statistics are rounding errors there), next to a point where the model ends (f infinite), and where f is so
    steep that the precision of the root search leaves more than SOLVED; False beside a step of f."""
    if mu is None or mu - lo <= 1e-6 * reach:
        return True
    here = f(mu)
    if abs(here) <= SOLVED:
        return True
    below, above = f(mu - 1e-6 * (mu - lo)), f(min(mu + 1e-6 * (mu - lo), hi))
    return not math.isfinite(below - above) or abs(here) <= 0.2 * abs(below - above) and (below > here) == (here > above)


def _searched_limits(prob: Problem, expected: Problem, globs: tuple, sel, equations: list, span: tuple) -> tuple:
    """(roots, q on the data, q on the Asimov data) of equations, a list of (f, sets, highest POI value): f of these two statistics returns a function of the
    POI that decreases through 0 at the limit, and sets says which of them it uses (MEASURED, ASIMOV). span is (lowest POI value, first
    step). The root searches follow the known minima only (Problem.scan). A limit stands when the full search at it finds nothing
    lower on the data sets that it uses, and when it solves its equation with these fits: a followed fit that ended in a higher minimum
    puts a false step into q, on which a root search can end. Else the searches are repeated with the minima found, and at last, or when
    one of them fails, with the full search in every fit; a limit that does not solve its equation then is refused. A refused fit during a
    root search only says on which side the root lies; a limit within SIDE_MARGIN of one does not stand."""
    kept: dict = {prob: {}, expected: {}}      # {POI: points of the lowest minima} at the limits
    passed: dict = {prob: {}, expected: {}}    # {POI: the lowest point} of the fits of the root searches
    lo, first = span

    def statistics():
        def on(problem, glob):
            cache: dict = {}

            def q(mu):
                if float(mu) not in cache:
                    # also with the full search: it must not forget a minimum that a root search has seen
                    near = sorted(kept[problem], key=lambda at: abs(at - mu))[:2]
                    around = [kept[problem][at] for at in near] + [
                        seen[min(side, key=lambda at: abs(at - mu))] for seen in (kept[problem], passed[problem])
                        for side in ([at for at in seen if at < mu], [at for at in seen if at > mu]) if side]
                    points = [*problem.pool[:MAX_FOLLOWED], *(x for points in around for x in points)]
                    problem.pool = [x for k, x in enumerate(points) if x not in points[:k]]
                    value = sel.statistic(mu, problem.fit_record(None, glob))
                    # every POI value of a level best fit has q = 0; the rounding of the fits, 1e-9 on the data and 1e-21 on the Asimov
                    # data, would give any p-value in the asymptotic formulas, which divide by the root of the second
                    flat = problem.level if problem.level is not None and problem.level["parameter"] == problem.poi else None
                    level = flat is not None and flat["to"] is not None and flat["from"] <= mu <= flat["to"] and value <= LEVEL_Q
                    cache[float(mu)] = 0.0 if level else value
                    (passed if problem.scan else kept)[problem][float(mu)] = problem.pool[:1 if problem.scan else 2]
                return cache[float(mu)]
            q.cache = cache
            return q
        return on(prob, globs[0]), on(expected, globs[1])

    def stands(g, mu, hi) -> bool:           # an equation can have a place (ends) where it steps over 0
        return solves(g, mu, lo, first - lo, hi) or hasattr(g, "ends") and g.ends(mu)

    def roots(q) -> list:
        return [_root_decreasing(f(*q), lo, hi, first, _seen(*(q[k] for k in sets))) for f, sets, hi in equations]

    for _ in range(MAX_FOLLOWED):
        q = statistics()
        prob.scan = expected.scan = True
        prob.side_only, expected.side_only = [], []
        try:
            values = roots(q)
            followed = {(k, mu): q[k](mu) for mu, (_, sets, _) in zip(values, equations) if mu is not None for k in sets}
        except Exception:  # noqa: BLE001 - repeated below with the full search, which reports it
            break
        finally:
            prob.scan = expected.scan = False
            refused = ([*(prob.side_only or [])], [*(expected.side_only or [])])
            prob.side_only = expected.side_only = None
        if any(abs(v - mu) <= SIDE_MARGIN * abs(mu) for k, mu in followed for v in refused[k]):
            break
        q = statistics()
        lower = [mu for (k, mu), v in followed.items() if v - q[k](mu) > 2.0 * DNLL_TOL]
        prob.scan = expected.scan = True        # and once from the minima at the limits on both sides, which a search at one of them can miss
        try:
            prob.side_only, expected.side_only = [], []
            beside = statistics()
            wrong = [(k, mu) for k, mu in followed if q[k](mu) - beside[k](mu) > 2.0 * DNLL_TOL]
        except Exception:  # noqa: BLE001 - as above
            break
        finally:
            prob.scan = expected.scan = False
            prob.side_only = expected.side_only = None
        for k, mu in wrong:
            kept[(prob, expected)[k]].pop(mu, None)
        if not lower and not wrong and all(stands(f(*q), mu, hi) for mu, (f, _, hi) in zip(values, equations)):
            return values, *q
    q = statistics()
    values = roots(q)
    for mu, (f, _, hi) in zip(values, equations):
        if not stands(f(*q), mu, hi):
            raise FitFailed(f"fit-converged: no limit: near {prob.poi} = {mu:g} the fits end in different minima, so that the test statistic "
                            "jumps over the value that defines the limit")
    return values, *q


def _impossible(prob: Problem, mu: float) -> bool:
    """True when some bin with events has no expected counts at POI = mu whatever the nuisances are: also not with all free factors at 1."""
    theta = [mu if i == prob.p else prob._inside(i, 0.0 if i in prob._centres and prob._centres[i][0] == 0.0 else 1.0)
             for i in range(len(prob.model.names))]
    counts, observed = expected_counts(prob.model, theta), prob.model.blocks.get("observed")
    return bool(counts) and bool(observed) and any(n > 0 and v == 0.0 for n, v in zip(observed, counts or []))


def cls_asymptotic(prob: Problem, sel, cl: float, hi: float | None = None) -> dict:
    """Asymptotic CLs and CLs+b limits with the background-only Asimov data set (builtin binned-poisson models). The
    search starts at _poi_reach of the data and of the Asimov data set, or at hi when that is lower; the CLs+b
    search ends at scan_top: 64 times the given hi, else 2^20 times the start (a nuisance can make the limit much
    wider), at most the POI's upper bound."""
    from core.stats.likelihood_limits import LikelihoodError, _cls_asymptotic, cls_band_target
    lo_b = prob.poi_bounds[0]
    mu_b = 0.0 if lo_b is None or lo_b <= 0.0 else lo_b
    glob = prob.fit(None, None)
    if not glob.usable:
        raise FitFailed("fit-converged: the global fit on the data failed" + why_refused(glob))
    cond0 = prob.fit(None, mu_b, [glob.x])
    if cond0.nll == math.inf and _impossible(prob, mu_b):
        raise FitFailed(f"fit-converged: without a signal ({prob.poi} = {mu_b:g}) the observed data are impossible: a bin with events has no "
                        "expected counts. There is no background-only hypothesis, and so no CLs limit; use an interval (profile, neyman)")
    if not cond0.usable:
        raise FitFailed("fit-converged: the background-only fit on the data failed" + why_refused(cond0))
    lower = cond0.x if cond0.nll < glob.nll - DNLL_TOL else prob.below(glob, cond0.x)
    if lower is not None:
        raise LowerMinimum(lower, prob)
    asimov = asimov_dataset(prob.model, cond0.x)
    if asimov is None:
        raise IntervalsError("asymptotic-model: asymptotic CLs needs the Asimov data set, available for builtin "
                             "binned-poisson card models; give --toys and --ensemble for this model")
    prob.asimov = expected = prob.on(asimov)

    def ratio(q_o, q_e):                       # the equations are those of likelihood_limits._asymptotic_cls_results
        def observed(m):
            p = math.exp(-0.5 * q_o(m)) if level(m, q_e) else _cls_asymptotic(q_o(m), q_e(m))        # its limit for a small q_e
            return math.log(p / (1.0 - cl)) if p > 0.0 else -math.inf
        return observed

    def level(m, q_e) -> bool:                 # q of the Asimov data is rounding only: elsewhere it grows with the square of the distance
        return q_e(m) <= LEVEL_Q and m - mu_b > LEVEL_NEAR * (reach - mu_b)

    def upper(q_o, q_e):
        def observed(m):
            return _clsb_asymptotic(q_o(m), 0.0 if level(m, q_e) else q_e(m)) / (1.0 - cl) - 1.0
        observed.ends = lambda m: level(mu_b + (1.0 - 1e-6) * (m - mu_b), q_e)      # the formula steps down there: _searched_limits
        return observed

    def band(target):
        return lambda q_o, q_e: lambda m: target - math.sqrt(max(q_e(m), 0.0))

    def equations(far: float) -> list:         # the CLs limits are searched up to far, the CLs+b limits up to scan_top
        return [(ratio, MEASURED + ASIMOV, far), *((band(cls_band_target(cl, k)), ASIMOV, far) for _, k in BANDS), (upper, MEASURED + ASIMOV, top),
                *((band(max(_ND.inv_cdf(cl) + k, 0.0)), ASIMOV, top) for _, k in BANDS)]        # as expected_band_limit_asymptotic

    def beyond_bound(best) -> str | None:       # the message for a limit above the POI's upper bound
        if highest is None:
            return None
        with contextlib.suppress(te.ToyFailure, FitFailed):     # no fit at the bound: the first message stands
            return _beyond_bound(lambda m: sel.statistic(m, prob.fit_record(None, glob)),
                                 lambda m: sel.statistic(m, expected.fit_record(None, best)), cl, highest)
        return None

    highest = prob.poi_bounds[1]
    start = [cond0.x]
    for left in range(MAX_RESTARTS, -1, -1):
        glob_a = expected.fit(None, None, start)
        if not glob_a.usable:
            raise FitFailed("fit-converged: the fit on the Asimov data failed" + why_refused(glob_a))
        reach = max(_poi_reach(prob, glob, None, mu_b), _poi_reach(expected, glob_a, None, mu_b))
        top = 2.0 ** 20 * reach if hi is None else 64.0 * hi
        top = top if highest is None else min(top, highest)
        far = 2.0 ** 20 * reach if highest is None else min(2.0 ** 20 * reach, highest)
        first = mu_b + 0.1 * (reach - mu_b)
        try:
            limits, q_obs, q_a = _searched_limits(prob, expected, (glob, glob_a), sel, equations(far), (mu_b, first))
            if None in limits[:1 + len(BANDS)]:
                raise LikelihoodError("the limit lies beyond the scan range")
            break
        except LowerMinimum as exc:
            if exc.problem is not expected or not left:
                raise
            start = [exc.x, *start]          # the best fit of the Asimov data again, from the lower point
        except Exception as exc:  # noqa: BLE001 - LikelihoodError: the limit lies beyond the range
            beyond = beyond_bound(glob_a)
            if beyond is None and isinstance(exc, te.ToyFailure):
                raise FitFailed(f"fit-converged: {exc}") from exc
            raise IntervalsError(f"asymptotic CLs: {beyond or exc}") from exc
    observed, *bands = limits[:1 + len(BANDS)]
    clsb_obs, *bands_clsb = limits[1 + len(BANDS):]
    if clsb_obs is not None and (level(clsb_obs, q_a) or abs((at := upper(q_obs, q_a))(clsb_obs)) > SOLVED and at.ends(clsb_obs)):
        prob.no_width = clsb_obs
    expected_clsb = {nm: v for (nm, _), v in zip(BANDS, bands_clsb)}
    return {"observed_upper_limit": observed,
            "observed_clsb_upper_limit": clsb_obs, "b_only_generated_at": mu_b,
            "expected": {nm: v for (nm, _), v in zip(BANDS, bands)},
            # not likelihood_limits' clsb bands: below the median they use the first branch of eq. (66) outside its
            # domain (record INF-1, Open issues: the likelihood_limits follow-up)
            "expected_clsb": expected_clsb, "scan_top": top, "asimov_at": cond0.x,
            "q_asimov": q_a, "q_observed": q_obs}


# --------------------------------------------------------------------------------------------------- LRT
def likelihood_ratio_test(prob: Problem, glob: Fit, mu0: float, sides: str) -> dict:
    t, glob, cond = prob.t_stat(None, mu0, glob)
    if not cond.usable or not math.isfinite(t):
        raise FitFailed("fit-converged: the fit at mu0 failed")
    q = one_sided(t, glob.x[prob.p], mu0, sides)
    lo, hi = prob.poi_bounds
    on_bound = (lo is not None and mu0 == lo) or (hi is not None and mu0 == hi)
    others_at_bound = [prob.model.names[i] for i in cond.at_bound if i != prob.p] if isinstance(cond.at_bound, dict) \
        else []
    return {"t": t, "q": q, "mu_hat": glob.x[prob.p], "mu0_on_bound": on_bound,
            "nuisances_at_bound_under_h0": others_at_bound, "glob": glob, "cond": cond}


def p_reference(q: float, reference: str) -> float:
    if q <= 0:
        return 1.0 if reference == "chi2-1" else 0.5
    tail = math.erfc(math.sqrt(0.5 * q))   # P(chi2_1 >= q)
    return tail if reference == "chi2-1" else 0.5 * tail


def z_reference(q: float, reference: str) -> float | None:
    """One-sided significance of p_reference, finite also where p underflows; None for p = 1."""
    p = p_reference(q, reference)
    if p > 1e-300:
        return 0.0 - _ND.inv_cdf(p) if p < 1.0 else None
    from core.stats.poisson_diagnostics import z_from_log_p
    from core.stats.shapes import erfcx
    return z_from_log_p(math.log(erfcx(math.sqrt(0.5 * q)) * (1.0 if reference == "chi2-1" else 0.5)) - 0.5 * q)


# ----------------------------------------------------------------------------- norm of a Gaussian vector (FUP4-DOM1)
NORM_MAX_COMPONENTS = 3            # the direction supremum is a grid search over the unit sphere: 1 to 3 components
NORM_ISOTROPY_RTOL = 1e-12          # eigenvalues equal within this relative tolerance: isotropic covariance
NORM_MAX_ANISOTROPY = 100.0         # [Proposal] largest eigenvalue ratio accepted (the quadrature was checked up to it)
NORM_GRID_DEG = {2: 5.0, 3: 10.0}   # direction grid over one quadrant / octant of the covariance's eigenbasis
NORM_REFINE_DEG = 0.1               # the best grid direction is refined by a pattern search down to this step
NORM_GRID_REFINE = 0.6              # quadrature node factor while scanning the grid (the pattern search uses 1)
NORM_PANEL_SIGMA = 12.0             # the angular panel around the mean direction spans this many sigma / s
NORM_AXIS_SIGMA = 4.0               # polar axis along the mean beyond this many sigma_max, else the largest-variance axis
_GL_CACHE: dict = {}
_EXPECTED_CACHE: dict = {}          # (covariance, cl) -> (median, expected limit): the expected limit depends on nothing else


def _gauss_legendre(n: int) -> tuple[list[float], list[float]]:
    """Nodes and weights of n-point Gauss-Legendre quadrature on [-1, 1] (Newton iteration on P_n)."""
    if n not in _GL_CACHE:
        xs, ws = [], []
        for i in range(1, n + 1):
            x = math.cos(math.pi * (i - 0.25) / (n + 0.5))
            dp = 1.0
            for _ in range(100):
                p0, p1 = 1.0, x
                for k in range(2, n + 1):
                    p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
                dp = n * (x * p1 - p0) / (x * x - 1.0)
                dx = p1 / dp
                x -= dx
                if abs(dx) < 1e-16:
                    break
            xs.append(x)
            ws.append(2.0 / ((1.0 - x * x) * dp * dp))
        _GL_CACHE[n] = (xs, ws)
    return _GL_CACHE[n]


def _gauss_segment(a: float, b: float, g: float) -> float:
    """int_a^b exp(-g y^2 / 2) dy (a <= b), with erfc for tails so that far segments keep their relative precision."""
    k = math.sqrt(0.5 * g)
    if a >= 0.0:
        d = math.erfc(k * a) - math.erfc(k * b)
    elif b <= 0.0:
        d = math.erfc(-k * b) - math.erfc(-k * a)
    else:
        d = math.erf(k * b) - math.erf(k * a)
    return math.sqrt(0.5 * math.pi / g) * d


def _radial(radius: float, g: float, h: float, c: float, dim: int) -> float:
    """exp(-c / 2) int_0^R t^(dim - 1) exp(-(g t^2 - 2 h t) / 2) dt in closed form: with m = h / g and y = t - m the
    exponent is -(q + g y^2) / 2, q = c - h m >= 0."""
    m = h / g
    q = max(c - h * m, 0.0)
    a, b = -m, radius - m
    i0 = _gauss_segment(a, b, g)
    ea, eb = math.exp(-0.5 * g * a * a), math.exp(-0.5 * g * b * b)
    i1 = (ea - eb) / g
    if dim == 2:
        val = i1 + m * i0
    else:
        i2 = (a * ea - b * eb) / g + i0 / g
        val = i2 + 2.0 * m * i1 + m * m * i0
    return math.exp(-0.5 * q) * max(val, 0.0)


def _frame(mean: list) -> list:
    """An orthonormal frame whose last vector is the direction of mean (the last eigen-axis when mean = 0)."""
    dim = len(mean)
    s = math.sqrt(sum(x * x for x in mean))
    e = [x / s for x in mean] if s > 0.0 else [0.0] * (dim - 1) + [1.0]
    if dim == 2:
        return [[e[1], -e[0]], e]
    j = min(range(3), key=lambda i: abs(e[i]))
    t = [1.0 if i == j else 0.0 for i in range(3)]
    d = sum(t[i] * e[i] for i in range(3))
    u = [t[i] - d * e[i] for i in range(3)]
    nu = math.sqrt(sum(x * x for x in u))
    u = [x / nu for x in u]
    w = [e[1] * u[2] - e[2] * u[1], e[2] * u[0] - e[0] * u[2], e[0] * u[1] - e[1] * u[0]]
    return [u, w, e]


def _ball_cdf(radius: float, mean, lam, refine: float = 1.0) -> float:
    """P(|x| <= radius) for x ~ N(mean, diag(lam)) in 2 or 3 dimensions (the eigenbasis of the covariance): polar
    coordinates about the mean direction, the radial integral in closed form (_radial), Gauss-Legendre panels in the
    polar angle (one within NORM_PANEL_SIGMA sqrt(max lam) / |mean| of the mean direction, where the mass is, and one
    beyond; near the origin, |mean| < NORM_AXIS_SIGMA sqrt(max lam), one panel about the largest-variance axis) and
    the periodic trapezoid in the azimuth (3 dimensions). Node counts grow with sqrt(max lam / min lam)."""
    dim = len(lam)
    if radius <= 0.0:
        return 0.0
    mean = [float(x) for x in mean]
    s = math.sqrt(sum(x * x for x in mean))
    lmax, lmin = max(lam), min(lam)
    c = sum(mean[j] * mean[j] / lam[j] for j in range(dim))
    if dim == 2:
        base = max(64, math.ceil(40.0 * math.sqrt(lmax / lmin)))
    else:
        base = max(20, math.ceil(8.0 * math.sqrt(lmax / lmin)))
    n_pol = min(1024, math.ceil(base * refine))
    if s >= NORM_AXIS_SIGMA * math.sqrt(lmax):  # the mass sits about the mean direction: a panel around it
        edge, frame = min(math.pi, NORM_PANEL_SIGMA * math.sqrt(lmax) / s), _frame(mean)
    else:  # near the origin the integrand peaks along the largest-variance axis: the polar axis there
        edge, frame = math.pi, _frame([1.0 if j == lam.index(lmax) else 0.0 for j in range(dim)])
    panels = [(0.0, edge, n_pol)] + ([(edge, math.pi, max(16, n_pol // 2))] if edge < math.pi else [])
    total = 0.0
    inv = [1.0 / x for x in lam]
    mw = [mean[j] * inv[j] for j in range(dim)]

    def point(w):
        g = sum(w[j] * w[j] * inv[j] for j in range(dim))
        h = sum(w[j] * mw[j] for j in range(dim))
        return _radial(radius, g, h, c, dim)
    if dim == 2:
        a_, b_ = frame
        for lo, hi, n in panels:
            xs, ws = _gauss_legendre(n)
            half, mid = 0.5 * (hi - lo), 0.5 * (hi + lo)
            for x, wt in zip(xs, ws):
                psi = mid + half * x
                cp, sp = math.cos(psi), math.sin(psi)
                for sign in (1.0, -1.0):  # psi and -psi about the mean direction
                    w = [b_[j] * cp + sign * a_[j] * sp for j in range(2)]
                    total += wt * half * point(w)
        return min(max(total / (2.0 * math.pi * math.sqrt(lam[0] * lam[1])), 0.0), 1.0)
    u, v, e = frame
    n_az = 2 * n_pol
    trig = [(math.cos(2.0 * math.pi * (k + 0.5) / n_az), math.sin(2.0 * math.pi * (k + 0.5) / n_az))
            for k in range(n_az)]
    for lo, hi, n in panels:
        xs, ws = _gauss_legendre(n)
        half, mid = 0.5 * (hi - lo), 0.5 * (hi + lo)
        for x, wt in zip(xs, ws):
            th = mid + half * x
            ct, st = math.cos(th), math.sin(th)
            ring = 0.0
            for cf, sf in trig:
                w = [st * (cf * u[j] + sf * v[j]) + ct * e[j] for j in range(3)]
                ring += point(w)
            total += wt * half * st * ring * (2.0 * math.pi / n_az)
    return min(max(total / ((2.0 * math.pi) ** 1.5 * math.sqrt(lam[0] * lam[1] * lam[2])), 0.0), 1.0)


def _iso_cdf(radius: float, s: float, var: float, dim: int) -> float:
    """P(|x| <= radius) for x ~ N(s e, var I): closed forms for 1 (folded normal) and 3 dimensions; the quadrature
    for 2."""
    if radius <= 0.0:
        return 0.0
    sig = math.sqrt(var)
    if dim == 1:
        return min(max(_ND.cdf((radius - s) / sig) - _ND.cdf((-radius - s) / sig), 0.0), 1.0)
    if dim == 3:
        r, t = radius / sig, s / sig
        if t == 0.0:
            val = math.erf(r / math.sqrt(2.0)) - 2.0 * r * _ND.pdf(r)
        else:
            val = _ND.cdf(r - t) - _ND.cdf(-r - t) - (_ND.pdf(r - t) - _ND.pdf(r + t)) / t
        return min(max(val, 0.0), 1.0)
    return _ball_cdf(radius, [0.0, s], [var, var])


def _sym_eigen(cov) -> tuple[list[float], list[list[float]]]:
    """Validated eigen-decomposition of a covariance of 1 to NORM_MAX_COMPONENTS components (IntervalsError if it is
    not a finite, symmetric, positive-definite matrix)."""
    if not isinstance(cov, (list, tuple)) or not 1 <= len(cov) <= NORM_MAX_COMPONENTS:
        raise IntervalsError(f"the covariance must be a k x k matrix with 1 <= k <= {NORM_MAX_COMPONENTS}")
    dim = len(cov)
    rows = []
    for row in cov:
        if not isinstance(row, (list, tuple)) or len(row) != dim:
            raise IntervalsError("the covariance must be a square matrix")
        vals = []
        for x in row:
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
                raise IntervalsError("covariance entries must be finite numbers")
            vals.append(float(x))
        rows.append(vals)
    for i in range(dim):
        for j in range(i + 1, dim):
            if abs(rows[i][j] - rows[j][i]) > 1e-12 * max(abs(rows[i][j]), abs(rows[j][i]), 1e-300):
                raise IntervalsError("the covariance must be symmetric")
    lam, vec = jacobi_eigh(rows, criterion="frobenius")
    if lam[0] <= 0.0 or lam[0] <= 1e-12 * lam[-1]:
        raise IntervalsError("the covariance must be positive definite (smallest eigenvalue <= 0 or singular)")
    if lam[-1] / lam[0] > NORM_MAX_ANISOTROPY:
        raise IntervalsError(f"covariance eigenvalue ratio {lam[-1] / lam[0]:.3g} above {NORM_MAX_ANISOTROPY:g} "
                             "(outside the validated quadrature range)")
    return lam, vec


def _vector(x, dim: int | None, what: str) -> list[float]:
    if not isinstance(x, (list, tuple)) or (dim is not None and len(x) != dim):
        raise IntervalsError(f"{what} must be a list of {dim} numbers matching the covariance")
    out = []
    for v in x:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise IntervalsError(f"{what} entries must be finite numbers")
        out.append(float(v))
    return out


class _NormModel:
    """|a-hat| for a-hat ~ N(a, C): probabilities in the eigenbasis of C."""

    def __init__(self, cov) -> None:
        self.lam, self.vec = _sym_eigen(cov)
        self.dim = len(self.lam)
        self.isotropic = self.lam[-1] - self.lam[0] <= NORM_ISOTROPY_RTOL * self.lam[-1]
        self.var = sum(self.lam) / self.dim

    def to_eigen(self, x) -> list[float]:
        return [sum(self.vec[i][j] * x[i] for i in range(self.dim)) for j in range(self.dim)]

    def cdf_eigen(self, radius: float, mean_eigen, refine: float = 1.0) -> float:
        if self.isotropic or self.dim == 1:
            return _iso_cdf(radius, math.sqrt(sum(x * x for x in mean_eigen)), self.var, self.dim)
        return _ball_cdf(radius, mean_eigen, self.lam, refine)

    def direction(self, angles) -> list[float]:
        """A unit vector of the first quadrant / octant of the eigenbasis from angles in degrees."""
        if self.dim == 2:
            p = math.radians(angles[0])
            return [math.cos(p), math.sin(p)]
        th, ph = math.radians(angles[0]), math.radians(angles[1])
        return [math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)]

    def sup_cdf(self, radius: float, s: float) -> float:
        """sup over directions u of P(|a-hat| <= radius | a = s u): reflections about the eigen-axes leave the law
        of |a-hat| unchanged, so one quadrant / octant is searched, on the grid NORM_GRID_DEG and then by a pattern
        search from the best grid point down to NORM_REFINE_DEG."""
        if self.isotropic or self.dim == 1 or s == 0.0:
            return self.cdf_eigen(radius, [0.0] * (self.dim - 1) + [s])

        def f(ang, refine=1.0):
            return self.cdf_eigen(radius, [s * x for x in self.direction(ang)], refine)
        step = NORM_GRID_DEG[self.dim]
        ticks = [i * step for i in range(round(90.0 / step) + 1)]
        grid = [(t,) for t in ticks] if self.dim == 2 else [(t, p) for t in ticks for p in (ticks if t > 0 else [0.0])]
        best: tuple = max((f(a, NORM_GRID_REFINE), a) for a in grid)[1]  # a coarser quadrature only locates the basin
        best_val = f(best)
        while step > NORM_REFINE_DEG:
            step *= 0.5
            moved = True
            while moved:
                moved = False
                for i in range(self.dim - 1):
                    for d in (-step, step):
                        cand = list(best)
                        cand[i] = min(90.0, max(0.0, cand[i] + d))
                        val = f(tuple(cand))
                        if val > best_val:
                            best_val, best, moved = val, tuple(cand), True
        return best_val

    def neyman(self, r_obs: float, cl: float) -> float | None:
        """Largest s not excluded for any direction: P(|a-hat| <= r_obs | s u) is non-increasing in s for every u
        (a centrally symmetric unimodal density and a ball), so the allowed set is [0, s_up]; None when s = 0 is
        excluded (an empty set)."""
        target = 1.0 - cl
        if self.sup_cdf(r_obs, 0.0) < target:
            return None
        sig = math.sqrt(self.lam[-1])
        g_lo = self.sup_cdf(r_obs, 0.0) - target
        lo, hi = 0.0, r_obs + 10.0 * sig
        g_hi = self.sup_cdf(r_obs, hi) - target
        while g_hi >= 0.0:
            lo, g_lo, hi = hi, g_hi, 2.0 * hi
            g_hi = self.sup_cdf(r_obs, hi) - target
        # Illinois (regula falsi with halving) on the bracket g(lo) >= 0 > g(hi); bisection steps keep it shrinking
        side = 0
        for it in range(200):
            if hi - lo <= 1e-11 * hi:
                break
            if it % 4 == 3:
                mid = 0.5 * (lo + hi)
            else:
                mid = hi - g_hi * (hi - lo) / (g_hi - g_lo)
                mid = min(max(mid, lo + 1e-3 * (hi - lo)), hi - 1e-3 * (hi - lo))
            g_mid = self.sup_cdf(r_obs, mid) - target
            if g_mid >= 0.0:
                lo, g_lo = mid, g_mid
                if side == 1:
                    g_hi *= 0.5
                side = 1
            else:
                hi, g_hi = mid, g_mid
                if side == -1:
                    g_lo *= 0.5
                side = -1
        return 0.5 * (lo + hi)

    def median_null(self) -> float:
        lo, hi = 0.0, 2.0 * math.sqrt(sum(self.lam))
        while self.cdf_eigen(hi, [0.0] * self.dim) < 0.5:
            lo, hi = hi, 2.0 * hi
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            if self.cdf_eigen(mid, [0.0] * self.dim) < 0.5:
                lo = mid
            else:
                hi = mid
            if hi - lo <= 1e-14 * hi:
                break
        return 0.5 * (lo + hi)


def _unit_scale(covariance) -> tuple:
    """(4**j C, j) with 4**j max|C_ij| in [1/4, 1): the norm functions run on 4**j C, 2**j a-hat and 2**j radius.
    A power of two rescales binary floating point exactly, so results at ordinary scales are unchanged, while the
    quadrature never sees eigenvalue products that underflow or overflow (covariances scaled by 1e-200 or 1e150).
    A matrix that is not a square list of finite numbers is returned as it is (j = 0) for validation to report."""
    try:
        dim = len(covariance)
        if not all(isinstance(r, (list, tuple)) and len(r) == dim for r in covariance):
            return covariance, 0
        vals = [x for r in covariance for x in r]
    except TypeError:
        return covariance, 0
    if not vals or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in vals):
        return covariance, 0
    top = max(abs(float(x)) for x in vals)
    if top == 0.0:
        return covariance, 0
    j = -(math.frexp(top)[1] // 2)
    return [[math.ldexp(float(x), 2 * j) for x in r] for r in covariance], j


def _ldexp(x: float, j: int) -> float:
    try:
        return math.ldexp(x, j)
    except OverflowError:
        raise IntervalsError("a value is outside the floating-point range after rescaling to the covariance scale") from None


def _finite_result(value, what: str):
    if value is not None and not math.isfinite(value):
        raise IntervalsError(f"non-finite {what} ({value!r}): the covariance or estimate is outside the numerical range")
    return value


def norm_cdf(radius, mean, covariance) -> float:
    """P(|x| <= radius) for x ~ N(mean, covariance) with 1 to 3 components (IntervalsError for malformed input or a
    non-finite result)."""
    if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius < 0:
        raise IntervalsError("the radius must be a finite number >= 0")
    cov, j = _unit_scale(covariance)
    model = _NormModel(cov)
    mu = [_ldexp(x, j) for x in _vector(mean, model.dim, "the mean")]
    return _finite_result(model.cdf_eigen(_ldexp(float(radius), j), model.to_eigen(mu)), "probability")


def norm_upper_limit(estimate, covariance, cl: float = 0.95, power_constrained: bool = True) -> dict:
    """Neyman upper limit on the norm s = |a| from an estimate a-hat ~ N(a, covariance) of 1 to 3 components, the
    direction of a a nuisance: s is excluded at level cl when P(|a-hat| <= |a-hat_obs| | a = s u) < 1 - cl for every
    unit vector u (the supremum over the nuisance; exact for an isotropic covariance, a grid and pattern search in
    the eigenbasis otherwise). With power_constrained (default) the reported limit is never below the expected limit,
    the limit at the median of |a-hat| under a = 0 (a power-constrained limit, Cowan, Cranmer, Gross, Vitells 2011),
    so it is never empty. cl must lie in [0.5, 1): below 1/2 the expected limit is empty. The covariance is taken
    as known and the same at every s (a Gaussian-limit statement); the one-sided choice is the caller's declaration
    made before the data (flip-flopping)."""
    if isinstance(cl, bool) or not isinstance(cl, (int, float)) or not 0.5 <= cl < 1.0:
        raise IntervalsError(f"the confidence level must lie in [0.5, 1), got {cl!r} (below 0.5 the expected limit is "
                             "empty and the power constraint undefined)")
    cov, j = _unit_scale(covariance)  # exact power-of-two rescaling; every length below is scaled back by 2**-j
    model = _NormModel(cov)
    a_hat = [_ldexp(x, j) for x in _vector(estimate, model.dim, "the estimate")]
    r_unit = math.sqrt(sum(x * x for x in a_hat))
    key = (tuple(tuple(float(x) for x in row) for row in covariance), float(cl))
    if key not in _EXPECTED_CACHE:
        median = model.median_null()
        expected = model.neyman(median, cl)
        if expected is None:  # only at (or within rounding of) cl = 1/2, where the expected limit is 0 analytically
            expected = 0.0
        if len(_EXPECTED_CACHE) >= 64:
            _EXPECTED_CACHE.clear()
        _EXPECTED_CACHE[key] = (_finite_result(_ldexp(median, -j), "median null norm"),
                                _finite_result(_ldexp(expected, -j), "expected limit"))
    median, expected = _EXPECTED_CACHE[key]
    r_obs = _finite_result(_ldexp(r_unit, -j), "norm")
    ney_unit = model.neyman(r_unit, cl)
    ney = None if ney_unit is None else _finite_result(_ldexp(ney_unit, -j), "Neyman limit")
    if power_constrained:
        limit: float | None = max(ney if ney is not None else 0.0, expected)
        constrained = ney is None or ney < expected
    else:
        limit, constrained = ney, False
    aniso = not (model.isotropic or model.dim == 1)
    return {"components": model.dim, "confidence_level": float(cl), "norm": r_obs, "upper_limit": limit,
            "neyman_limit": ney, "expected_limit": expected, "power_constrained": constrained,
            "median_null_norm": median, "isotropic_covariance": model.isotropic or model.dim == 1,
            "direction_search": ({"grid_deg": NORM_GRID_DEG[model.dim], "refined_to_deg": NORM_REFINE_DEG,
                                  "region": "one quadrant/octant of the covariance eigenbasis (reflection symmetry)"}
                                 if aniso else None),
            "construction": "Neyman upper limit on the norm |a| of a Gaussian estimate with known covariance, the "
                            "direction a nuisance (s excluded only if excluded for every direction)"
                            + (", power-constrained at the expected limit" if power_constrained else "")}


# ------------------------------------------------------------------------------------------------- the CLI
class Run:
    """One CLI run: the model, the applicability Context, the R8 selections and the toy settings."""

    def __init__(self, args, options) -> None:
        self.args, self.options = args, options
        self.contexts: list = []
        self.selections: list = []
        self.reg = xp.registry()
        if getattr(args, "extension_registry", None):
            try:
                xp.load_user_file(self.reg, args.extension_registry, allow_plugin=args.allow_plugin)
            except xp.ExtensionError as exc:
                raise IntervalsError(str(exc)) from exc
        self.model = load_model(args.model, allow_plugin=args.allow_plugin, dataset_path=args.dataset)
        self.prob = Problem(self.model, args.poi)
        self.ensemble_sample: list = []

    def context(self, op: str) -> applicability.Context:
        ctx = applicability.Context(applicability.load(ENTRY, op), self.options, error=IntervalsError)
        self.contexts.append(ctx)
        return ctx

    def select(self, point: str, cid: str, params=None):
        try:
            sel = xp.select(self.reg, point, cid, params=params or {}, options=self.options, error=IntervalsError)
        except xp.ExtensionError as exc:
            raise IntervalsError(str(exc)) from exc
        self.selections.append(sel)
        return sel

    def toy_settings(self) -> tuple | None:
        a = self.args
        toys = getattr(a, "toys", 0) or 0
        if not toys:
            return None
        if a.seed is None or a.ensemble is None:
            raise IntervalsError("toys need --seed and --ensemble (the ensemble kind has no default)")
        if toys < 1 or toys > MAX_TOYS:
            raise IntervalsError(f"--toys must lie in [1, {MAX_TOYS}] (partition larger studies)")
        plug = json.loads(a.theta_gen) if getattr(a, "theta_gen", None) else None
        if plug is not None and not isinstance(plug, dict):
            raise IntervalsError("--theta-gen must be a JSON object {nuisance: value}")
        return toys, a.seed, a.ensemble, plug


def _min_expected(prob: Problem, theta) -> float | None:
    nu = expected_counts(prob.model, theta)
    return min(nu) if nu else None


def _boundary_checks(run: Run, ctx, glob: Fit) -> bool:
    """regular-mle and boundary-minimum: True when a parameter sits on a valid boundary minimum (route)."""
    if glob.at_bound:
        ctx.check("boundary-minimum", glob.ok, evidence={"parameters": {run.model.names[i]: s for i, s in
                                                                         glob.at_bound.items()}})
    regular = not glob.at_bound
    ctx.check("regular-mle", regular, evidence=None if regular else
              {"at_bound": [run.model.names[i] for i in glob.at_bound]})
    return not regular


def _global(run: Run, ctx, value_only: bool = False) -> Fit:
    """The best fit and its check. value_only: the method needs the minimum value of -ln L, not a unique best fit (Fit.level)."""
    glob = run.prob.fit(None, None)
    if value_only and glob.level is not None:
        ctx.check("fit-converged", True, evidence={"minimum_value_certified": True, "best_fit_unique": False, "level": glob.level})
        return glob
    if not glob.ok and glob.reasons[:1] == ["boundary_not_a_minimum"] and "boundary-minimum" in ctx.conditions:
        # a boundary stop that is not a valid minimum: boundary-minimum fails before fit-converged reports it
        ctx.check("boundary-minimum", False, evidence={"parameters": {run.model.names[i]: v for i, v in
                                                                     (glob.at_bound or {}).items()}})
    ctx.check("fit-converged", glob.ok, evidence={"reasons": glob.reasons} if not glob.ok else None)
    return glob


def _fit_out(run: Run, glob: Fit) -> dict:
    out: dict = {"global_fit": glob.as_dict(run.model.names), "fit_diagnostics": run.prob.log.summary()}
    if not glob.ok and not (glob.usable and run.args.command in VALUE_ONLY):
        out["error"] = "no result: the fit of the data was refused" + why_refused(glob)
    return out


def _common(run: Run, op: str) -> dict:
    a = run.args
    return {"label": LABEL, "operation": op, "poi": run.prob.poi, "cl": getattr(a, "cl", None),
            "model": {"implementation": (run.model.doc.get("nll") or {}).get("implementation",
                                                                              {"kind": "builtin", "ref": "binned-poisson"}),
                      "data_sha256": run.model.data_sha256() if run.model.blocks else None}}


def _sides_check(run: Run, ctx, sides: str) -> None:
    if sides != "unified":
        ctx.flip_flopping()


def _route_neyman(run: Run, reason: str, sides: str) -> dict:
    """Run the neyman construction in-process for a route: Feldman-Cousins for unified and for upper (Part B section
    6.2: switch to FC or toys; an upper-ordering construction can be empty exactly in the boundary case)."""
    a = run.args
    ordering = "feldman-cousins" if sides in ("unified", "upper") else None
    if ordering is None:
        raise RouteNeeded("a lower one-sided route has no neyman ordering here; use --sides unified")
    sub = argparse.Namespace(**vars(a))
    sub.ordering, sub.statistic = ordering, getattr(a, "statistic", None) or "q-mu"
    sub.plain_construction = getattr(a, "plain_construction", False)
    sub.step = getattr(a, "step", None)
    sub.points = getattr(a, "points", None) or 41
    sub.poi_range = getattr(a, "poi_range", None)
    single = single_count(run.prob)
    if single is None and (not getattr(a, "toys", 0) or sub.poi_range is None):
        raise RouteNeeded(f"{reason}: the route to neyman needs --toys, --seed, --ensemble and --poi-range")
    out = run_neyman(run, sub)
    out["method_switched_from"] = a.command
    return out


def run_wald(run: Run) -> dict:
    a = run.args
    cl = _check_cl(a.cl)
    ctx = run.context("wald")
    _sides_check(run, ctx, a.sides)
    glob = _global(run, ctx)
    out = _common(run, "wald")
    out.update(_fit_out(run, glob), sides=a.sides)
    if not glob.ok:
        return out
    if _boundary_checks(run, ctx, glob):
        return _route_or_incomplete(run, out, "regular-mle", a.sides)
    mexp = _min_expected(run.prob, glob.x)
    ctx.check("asymptotic-counts", mexp)
    w = wald_interval(run.prob, glob, cl, a.sides)
    unresolved = w.get("reason") == "sigma_step_error"
    ctx.check("hessian-pd", w["hessian_pd"] or unresolved)
    if unresolved or w["hessian_pd"]:
        size = w["step_error"] if math.isfinite(w["step_error"]) else 1.0    # no sigma at a step to compare with
        ctx.check("sigma-step-error", size, message=(
            f"the estimated error of sigma from the finite-difference step is {size:.2g} of its value or more (limit "
            f"{SIGMA_STEP_TOL:g}): no Wald error is given; use profile, or neyman") if unresolved else None)
    if not w["hessian_pd"]:
        return out
    ctx.check("hessian-conditioning", w["condition_number"])
    out.update(mu_hat=glob.x[run.prob.p], sigma=w["sigma"], interval={"lower": w["lower"], "upper": w["upper"]},
               method="Wald: mu-hat +- z sigma, sigma from the inverse finite-difference Hessian at the MLE",
               condition_number=w["condition_number"])
    return out


def _route_or_incomplete(run: Run, out: dict, cond: str, sides: str) -> dict:
    try:
        routed = _route_neyman(run, cond, sides)
    except RouteNeeded as exc:
        out["route"] = {"to": "neyman", "run": False, "reason": str(exc)}
        out["status"] = "incomplete"
        out["incomplete_reasons"] = ["route-target-not-run"]
        return out
    routed["route"] = {"to": "neyman", "run": True, "from": out["operation"], "condition": cond}
    routed["fit_before_route"] = out.get("global_fit")
    return routed


def _amid(prob: Problem, glob: Fit) -> Fit:
    """A best fit in the middle of the level part of -ln L (Fit.level), where no parameter need be on a bound: glob is one end of it.
    glob itself when no other point of the same height is found."""
    held: dict = {}
    level = prob.level

    def moved(i, v) -> bool:
        nonlocal glob
        there = prob.fit_held({**held, i: v}, [glob.x])
        if not there.usable or abs(there.nll - glob.nll) > DNLL_TOL:
            return False
        glob, held[i] = there, v
        return True
    for _ in range(2):                           # two combinations can be undetermined
        if glob.level is not None:
            i, low, high = prob.model.index(glob.level["parameter"]), glob.level["from"], glob.level["to"]
            if None not in (low, high) and not moved(i, 0.5 * (low + high)):
                break
    for i, side in list((glob.at_bound or {}).items()):         # a bound that holds nothing back: is the point inside it as high?
        size = max(1.0, abs(glob.x[i])) if i != prob.p else 0.1 * (_poi_reach(prob, glob, None, glob.x[i]) - glob.x[i])
        moved(i, prob._inside(i, glob.x[i] + (AMID_STEP if side == "lower" else -AMID_STEP) * size))
    prob.level = level                           # of all parameters, for the warning
    return glob


def run_profile(run: Run) -> dict:
    a = run.args
    cl = _check_cl(a.cl)
    ctx = run.context("profile")
    _sides_check(run, ctx, a.sides)
    glob = _global(run, ctx, True)
    out = _common(run, "profile")
    out.update(_fit_out(run, glob), sides=a.sides)
    if not glob.usable:
        return out
    level = glob.level
    if level is not None and "poi" in level:
        ctx.check("profile-bracketed", False)
        out["error"] = "no interval: " + UNLIMITED
        return out
    if level is not None:
        glob = _amid(run.prob, glob)
    if _boundary_checks(run, ctx, glob):
        return _route_or_incomplete(run, out, "regular-mle", a.sides)
    mexp = _min_expected(run.prob, glob.x)
    item = ctx.check("asymptotic-counts", mexp)
    if item.get("action") == "method-switched":
        return _route_or_incomplete(run, out, "asymptotic-counts", a.sides)
    if level is None:
        w = wald_interval(run.prob, glob, cl, a.sides)
        scale = w.get("sigma") or w.get("unresolved_sigma") or max(0.1, 0.1 * abs(glob.x[run.prob.p]))
    else:                                        # no Hessian there: the POI's own width, with the other parameters fixed
        scale = 0.1 * (_poi_reach(run.prob, glob, None, glob.x[run.prob.p]) - glob.x[run.prob.p]) or 0.1
    iv = profile_interval(run.prob, glob, cl, a.sides, scale)
    if iv.get("best_fit_replaced"):
        raise LowerMinimum(glob.x)               # main() repeats the run from there: fit, checks and interval
    bracketed = all(iv.get(f"{k}_bracketed", True) for k in ("lower", "upper"))
    ctx.check("profile-bracketed", bracketed)
    unique = level is None or level["parameter"] != run.prob.poi or not level["flat"]
    if level is not None and not unique:
        out["mu_hat_range"] = {"from": level["from"], "to": level["to"]}
    out.update(mu_hat=glob.x[run.prob.p] if unique else None, interval={k: iv.get(k) for k in ("lower", "upper")},
               interval_detail=iv, method="profile likelihood ratio: -ln L_profile rises by z^2/2 (asymptotic)")
    return out


def run_neyman(run: Run, a=None) -> dict:
    a = a or run.args
    cl = _check_cl(a.cl)
    ctx = run.context("neyman")
    ordering = a.ordering
    sides = "upper" if ordering == "upper" else "unified"
    _sides_check(run, ctx, sides)
    out = _common(run, "neyman")
    out.update(ordering=ordering)
    single = single_count(run.prob)
    toys = run.toy_settings()
    if single is not None and toys is None:
        sel = run.select("ordering", ordering, {"background": single["b"]})
        step = a.step if a.step is not None else EXACT_STEP / single["s0"]
        monotone = ordering == "feldman-cousins" and not a.plain_construction
        top = max(single["n"], 1) + 10.0 * math.sqrt(max(single["n"], 1)) + 10.0
        ctx.check("exact-enumeration-range", single["b"] + top + FC_MONOTONE_WINDOW)
        iv = exact_count_interval(sel, single["n"], single["s0"], single["b"], cl, step, monotone)
        if sel.component.user_supplied:
            # exact enumeration, no toys: n_toys is omitted (the ledger schema requires n_toys >= 1 when present)
            sel.fulfil("coverage-toys", {"method": "exact acceptance probability",
                                         "outcome": "holds" if iv["min_acceptance_probability"] >= cl else "fails",
                                         "verdict": f"min acceptance probability {iv['min_acceptance_probability']:.6g}"})
        out.update(interval={"lower": iv["lower"], "upper": iv["upper"]}, exact=iv,
                   method="Neyman construction, exact single Poisson count with known background")
        if iv["empty"]:
            out["empty"] = True
            out["warnings"] = [f"empty-interval: no POI value in the scan range accepts n = {single['n']} at cl {cl:g} "
                               f"with ordering {ordering} (the classical empty Neyman set); the interval is empty"]
            out["status"], out["incomplete_reasons"] = "incomplete", ["empty-interval"]
        return out
    if ordering not in ORDERING_STATISTIC:
        raise IntervalsError(f"ordering {ordering!r}: user orderings rank a single count; this model needs toys with "
                             "a built-in ordering (feldman-cousins, upper, central)")
    if toys is None:
        raise IntervalsError("neyman on this model needs toys: --toys, --seed, --ensemble and --poi-range")
    if a.poi_range is None:
        raise IntervalsError("neyman with toys needs --poi-range LO HI")
    glob = _global(run, ctx, True)
    if not glob.usable:
        out.update(_fit_out(run, glob))
        return out
    run.select("ordering", ordering)
    n_toys, seed, kind, plug = toys
    grid = _grid(a.poi_range[0], a.poi_range[1], a.points)
    stat_sel = run.select("test-statistic", a.statistic) if ordering in ("upper", "central") else None
    parts = 2 if ordering == "central" else 1
    _count_check(len(grid) * n_toys * parts)
    res = neyman_grid(run.prob, ordering, cl, grid, n_toys, seed, kind, plug, stat_sel, run.ensemble_sample)
    _ensemble_check(run, ctx, kind)
    ctx.check("grid-resolution", _resolution(res))
    ctx.check("toy-failure-rate", res["failed_toys"] / max(1, len(grid) * n_toys * parts))
    refine = None
    if not res.get("empty") and _degenerate_bound_only(run.prob, ordering, res):
        # only the POI's bound is accepted, by the q-mu test that is identically 0 there (mu-hat >= bound): that test
        # carries no information, so the grid cannot tell an upper end below the next grid value from an empty set
        # (R2-4, R3-1); not a result: incomplete, refine the grid; the construction rows are kept
        nxt = res["rows"][1]["mu"] if len(res["rows"]) > 1 else None
        res = dict(res, lower=None, upper=None, degenerate_bound_only=True, upper_end_below=nxt)
        refine = (f"refine-grid: only the POI's bound {run.prob.poi_bounds[0]:g} is accepted, by a q-mu test "
                  f"identically 0 there; the upper end lies below the next grid value "
                  f"{format(nxt, 'g') if nxt is not None else '(none)'}, or the set is empty; refine the grid between the "
                  f"bound and that value")
    if res.get("empty"):
        out["empty"] = True
        out["warnings"] = ["empty-interval: no grid value of the toy construction accepts the data; the interval is "
                           "empty"]
    if refine:
        out["warnings"] = [refine]
    out.update(interval={"lower": res["lower"], "upper": res["upper"]}, construction=res,
               ensemble=kind, toys=n_toys, seed=seed, fit_diagnostics=run.prob.log.summary(),
               method=f"Neyman construction with toys, ordering {ordering}")
    reasons = (["refine-grid"] if refine else []) + (["empty-interval"] if res.get("empty") else []) + (["toy-fits-failed"] if res["failed_toys"] else [])
    if reasons:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = reasons
    return out


def _degenerate_bound_only(prob: Problem, ordering: str, res: dict) -> bool:
    """True when the toy construction (ordering upper or central) accepts only the first grid value, that value is the
    POI's lower bound, and its upper test is degenerate there (q_obs = 0 and every toy at or above it: p = 1)."""
    if ordering not in ("upper", "central"):
        return False
    acc = [r for r in res["rows"] if r["accepted"]]
    lo = prob.poi_bounds[0]
    if len(acc) != 1 or lo is None or acc[0] is not res["rows"][0] or abs(acc[0]["mu"] - lo) > 1e-9 * (res["grid_step"] or 0.0):
        return False
    up = acc[0]["tests"].get("upper") or {}
    return up.get("n", 0) > 0 and abs(up.get("t_obs", 1.0)) <= 1e-12 and up.get("k") == up.get("n")


def _resolution(res: dict) -> float | None:
    if res.get("lower") is None or res.get("upper") is None or res.get("grid_step") is None:
        return None
    width = res["upper"] - res["lower"]
    return res["grid_step"] / width if width > 0 else math.inf


def _ensemble_check(run: Run, ctx, kind: str) -> None:
    sample = run.ensemble_sample
    if not sample:
        return
    aux = [s[0] for s in sample] if any(s[0] for s in sample) else None
    gen_rows = [s[1] for s in sample]
    gen = None if any(v is None for row in gen_rows for v in row) else gen_rows
    conditional = None
    if kind == "plug-in" and not (aux is None and run.prob.free == [run.prob.p]):
        # (a model with no nuisance and no auxiliary data: plug-in and the conditional kinds generate the same toys,
        # so the conditional point is not used to tell them apart)
        conditional = run.prob.fit(None, gen[0][run.prob.p] if gen else 0.0).x if gen else None
    ctx.ensemble(kind, aux, gen, conditional)


def _limit_common(run: Run, op: str) -> tuple:
    a = run.args
    cl = _check_cl(a.cl)
    ctx = run.context(op)
    ctx.flip_flopping()      # a limit is a one-sided choice
    out = _common(run, op)
    sel = run.select("test-statistic", a.statistic)
    glob = _global(run, ctx, True)
    out.update(_fit_out(run, glob))
    return a, cl, ctx, out, sel, glob


def _limits(run: Run, op: str) -> tuple:
    a, cl, ctx, out, sel, glob = _limit_common(run, op)
    if not glob.usable:
        return out, None, ctx, sel
    toys = run.toy_settings()
    mexp = _min_expected(run.prob, glob.x)
    mode = sel.calibration(mexp)
    out["calibration_mode"] = mode
    if toys is None:
        if mode == "toys":
            out["status"], out["incomplete_reasons"] = "incomplete", ["calibration-not-done"]
            out["route"] = {"to": "toys", "run": False, "reason": "asymptotic-counts failed or the statistic is "
                                                                    "user-defined: give --toys, --seed, --ensemble"}
            return out, None, ctx, sel
        res = cls_asymptotic(run.prob, sel, cl, a.poi_range[1] if a.poi_range is not None else None)
        res["q_asimov_fn"] = res.pop("q_asimov")
        res.pop("q_observed")
        out["method"] = "asymptotic (CCGV 2011, background-only Asimov data set)"
        beyond = ["clsb"] if res["observed_clsb_upper_limit"] is None else []
        beyond += [f"clsb_{nm}" for nm, _ in BANDS if res["expected_clsb"][nm] is None]
        if beyond:
            out["warnings"] = [f"limit-beyond-grid: {', '.join(beyond)} do not cross alpha up to {res['scan_top']:g}, the "
                               "end of the CLs+b search (64 times the upper end of --poi-range); extend it upwards"]
        return out, res, ctx, sel
    if a.poi_range is None:
        raise IntervalsError("toy CLs needs --poi-range LO HI (the grid of tested POI values)")
    n_toys, seed, kind, plug = toys
    grid = _grid(a.poi_range[0], a.poi_range[1], a.points)
    _count_check(len(grid) * n_toys * 2)
    res = cls_scan(run.prob, sel, cl, grid, n_toys, seed, kind, plug, run.ensemble_sample)
    _ensemble_check(run, ctx, kind)
    ctx.check("toy-failure-rate", res["failed_toys"] / max(1, len(grid) * n_toys * 2))
    out.update(method="toys (s+b at mu, b-only at the POI's lower bound, common seeds across the grid)",
               ensemble=kind, toys=n_toys, seed=seed)
    reasons = []
    if res["failed_toys"]:
        reasons.append("toy-fits-failed")
    flags = res["grid_flags"]
    if {"observed", "clsb"} & set(flags["limit_beyond_grid"]):
        reasons.append("limit-beyond-grid")
    warn = []
    if flags["limit_at_grid_start"]:
        warn.append("limit-at-grid-start: " + ", ".join(flags["limit_at_grid_start"]) + " cross alpha at or before the "
                    "first grid value; extend --poi-range downwards")
    if flags["limit_beyond_grid"]:
        warn.append("limit-beyond-grid: " + ", ".join(flags["limit_beyond_grid"]) + " do not cross alpha inside "
                    "--poi-range; extend it upwards")
    if flags["observed_cls_unresolved_at"]:
        warn.append(f"observed CLs unresolved (no b-only toy exceeds q_obs) at {len(flags['observed_cls_unresolved_at'])}"
                    " grid value(s); those points are skipped in the crossing (more b-only toys resolve them)")
    if warn:
        out["warnings"] = warn
    if reasons:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = reasons
    return out, res, ctx, sel


def run_cls(run: Run) -> dict:
    out, res, ctx, _ = _limits(run, "cls")
    if res is None:
        return out
    out.update(upper_limit=res["observed_upper_limit"], clsb_upper_limit=res["observed_clsb_upper_limit"],
               expected=res["expected"], expected_clsb=res["expected_clsb"], detail=res)
    _no_limit(out)
    if "cls_relative_mc_error_at_limit" in res:
        ctx.check("toy-cls-mc-error", res["cls_relative_mc_error_at_limit"])
    out["fit_diagnostics"] = run.prob.log.summary()
    return out


def run_pcl(run: Run) -> dict:
    a = run.args
    thr = a.power_threshold
    if isinstance(thr, bool) or not isinstance(thr, (int, float)) or not 0.0 < thr < 0.5:
        raise IntervalsError("power-threshold-declared: --power-threshold must lie in (0, 0.5)")
    band = next((nm for nm, k in BANDS if abs(_ND.cdf(k) - thr) <= BAND_MATCH_TOL), None)
    out, res, ctx, _ = _limits(run, "pcl")
    if res is None:
        return out
    if "q_asimov_fn" in res:
        exp = expected_band_limit_asymptotic(res["q_asimov_fn"], _check_cl(a.cl), _ND.inv_cdf(thr),
                                       res["b_only_generated_at"], res["scan_top"])
    elif band is not None:
        exp = res["expected_clsb"][band]
    else:
        listed = ", ".join(f"{_ND.cdf(k):.5f} ({nm})" for nm, k in BANDS)
        raise IntervalsError("power-threshold-declared: with toys the power threshold must be one of the reported "
                             f"bands, Phi(k) for k = -2..2 within {BAND_MATCH_TOL:g}: {listed}")
    res.pop("q_asimov_fn", None)
    obs = res["observed_clsb_upper_limit"]
    lim = None if obs is None or exp is None else max(obs, exp)
    out.update(upper_limit=lim, clsb_upper_limit=obs, power_constraint=exp, power_threshold=thr,
               constrained=bool(lim is not None and exp is not None and exp > obs), detail=res,
               fit_diagnostics=run.prob.log.summary())
    _no_limit(out)
    return out


def _no_limit(out: dict) -> None:
    """No upper limit found inside the scanned range is not a result: incomplete (exit 3)."""
    if out.get("upper_limit") is None and out.get("status", "ok") == "ok":
        out["status"], out["incomplete_reasons"] = "incomplete", ["limit-beyond-grid"]


def _lrt_base(run: Run, op: str):
    a = run.args
    ctx = run.context(op)
    if a.sides != "unified":
        ctx.flip_flopping()
    glob = _global(run, ctx, True)
    out = _common(run, op)
    out.update(_fit_out(run, glob), mu0=a.mu0, sides=a.sides)
    if not glob.usable:
        return ctx, out, None
    lo, hi = run.prob.poi_bounds
    if (lo is not None and a.mu0 < lo) or (hi is not None and a.mu0 > hi):
        raise IntervalsError("--mu0 lies outside the POI's bounds")
    for name in a.undefined_under_h0 or []:
        if name not in run.model.names:
            raise IntervalsError(f"--undefined-under-h0: {name!r} is not a parameter")
    r = likelihood_ratio_test(run.prob, glob, a.mu0, a.sides)
    # half chi2(0) + half chi2(1): a one-sided q at any mu0 (CCGV 2011), or the two-sided t with mu0 on its bound
    reference = "half-chi2" if (r["mu0_on_bound"] or a.sides != "unified") else "chi2-1"
    if r["glob"] is not glob:                    # the fit at mu0 found a lower minimum: that one is the best fit
        out.update(_fit_out(run, r["glob"]))
    out.update(t=r["t"], q=r["q"], mu_hat=r["mu_hat"], reference=reference,
               conditional_fit=r["cond"].as_dict(run.model.names))
    return ctx, out, r


def run_likelihood_ratio(run: Run) -> dict:
    """Asymptotic LRT; the Davies, Chernoff and asymptotic-counts conditions route to lrt-toys (run in-process when
    the toy settings are given)."""
    a = run.args
    ctx, out, r = _lrt_base(run, "lrt")
    if r is None:
        return out
    undefined = list(a.undefined_under_h0 or [])
    routed = []
    dav = ctx.davies(undefined, True)
    if dav is not None and dav.get("action") == "method-switched":
        routed.append("davies")
    if r["mu0_on_bound"] or r["nuisances_at_bound_under_h0"]:
        it = ctx.check("chernoff-single-boundary", not r["nuisances_at_bound_under_h0"],
                       evidence={"nuisances_at_bound": r["nuisances_at_bound_under_h0"]})
        if it.get("action") == "method-switched":
            routed.append("chernoff-single-boundary")
    it = ctx.check("asymptotic-counts", _min_expected(run.prob, r["cond"].x))
    if it.get("action") == "method-switched":
        routed.append("asymptotic-counts")
    if routed:
        if not run.toy_settings():
            out["route"] = {"to": "lrt-toys", "run": False, "conditions": routed,
                            "reason": "give --toys, --seed and --ensemble to run the toy-calibrated test"}
            out["not_used"] = {"p_asymptotic": None if undefined else p_reference(r["q"], out["reference"])}
            out["status"], out["incomplete_reasons"] = "incomplete", ["route-target-not-run"]
            return out
        res = run_likelihood_ratio_toys(run)
        res["method_switched_from"] = "lrt"
        res["route"] = {"to": "lrt-toys", "run": True, "conditions": routed}
        return res
    out["p_asymptotic"] = p_reference(r["q"], out["reference"])
    out["z_asymptotic"] = z_reference(r["q"], out["reference"])
    out["method"] = ("asymptotic: chi2(1)" if out["reference"] == "chi2-1" else
                     "asymptotic: half chi2(0) + half chi2(1) (Chernoff, one parameter on its bound)"
                     if r["mu0_on_bound"] else
                     "asymptotic: half chi2(0) + half chi2(1) (one-sided q, CCGV 2011)")
    return out


def run_likelihood_ratio_toys(run: Run) -> dict:
    a = run.args
    toys = run.toy_settings()
    if toys is None:
        raise IntervalsError("lrt-toys needs --toys, --seed and --ensemble")
    ctx, out, r = _lrt_base(run, "lrt-toys")
    if r is None:
        return out
    ctx.davies(list(a.undefined_under_h0 or []), False)
    n_toys, seed, kind, plug = toys
    _count_check(n_toys)
    part = a.sides if a.sides != "unified" else "two-sided"
    run.prob.log.context = "toy"
    res = _toy_values(run.prob, kind, seed, n_toys, a.mu0, lambda ds: _stat_on(run.prob, ds, a.mu0, part), plug,
                      run.ensemble_sample)
    run.prob.log.context = "observed"
    vals = _ok_values(res)
    fails = res["generated"] - len(vals)
    ctx.check("toy-failure-rate", fails / max(1, n_toys))
    from core.stats.tail_estimation import toy_tail
    k = sum(1 for v in vals if v >= r["q"] - 1e-9)
    out.update(p_toys=toy_tail(k, len(vals)) if vals else None, exceedances=k, toys_ok=len(vals), toys=n_toys,
               seed=seed, ensemble=kind, failed_toys=fails,
               p_asymptotic_for_comparison=None if a.undefined_under_h0 else p_reference(r["q"], out["reference"]),
               method="toy-calibrated likelihood-ratio test")
    _ensemble_check(run, ctx, kind)
    if fails:
        out["status"], out["incomplete_reasons"] = "incomplete", ["toy-fits-failed"]
    out["fit_diagnostics"] = run.prob.log.summary()
    return out


RUNNERS = {"wald": run_wald, "profile": run_profile, "neyman": run_neyman, "cls": run_cls, "pcl": run_pcl,
           "lrt": run_likelihood_ratio, "lrt-toys": run_likelihood_ratio_toys}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p, cl: float):
        p.add_argument("--model", required=True, help="model-spec document (JSON)")
        p.add_argument("--dataset", help="JSON object of data blocks overriding the model's")
        p.add_argument("--poi", help="the parameter of interest (default: the single poi row)")
        p.add_argument("--cl", type=float, default=cl, help=f"confidence level (default {cl})")
        p.add_argument("--allow-plugin", action="store_true", help="run user code (plugin NLL, user components)")
        p.add_argument("--extension-registry", help="extension-registry/1 file with user components (R8)")
        applicability.add_argument(p)

    def toys(p, required_range=False):
        p.add_argument("--toys", type=int, default=0, help=f"toys per hypothesis and grid value (1 to {MAX_TOYS})")
        p.add_argument("--seed", type=int, help="required with --toys")
        p.add_argument("--ensemble", choices=te.ENSEMBLES, help="required with --toys: the toy ensemble kind")
        p.add_argument("--theta-gen", help="plug-in ensemble: JSON object of nuisance values the toys are made at")
        p.add_argument("--poi-range", type=float, nargs=2, metavar=("LO", "HI"),
                       help="POI grid range of a toy construction" + (" (required with --toys)" if required_range
                                                                         else ""))
        p.add_argument("--points", type=int, default=41, help="grid values in --poi-range (default 41)")

    for name, cl in (("wald", 0.6827), ("profile", 0.6827)):
        p = sub.add_parser(name, help=f"{name} interval")
        common(p, cl)
        p.add_argument("--sides", choices=SIDES, default="unified", help="unified (two-sided, default), upper, lower")
        toys(p)
        p.add_argument("--step", type=float, help="exact single-count route: POI grid step (default: 0.001 signal events)")
        p.add_argument("--plain-construction", action="store_true", help="exact route: no monotone-in-b adjustment")
    p = sub.add_parser("neyman", help="Neyman / Feldman-Cousins construction")
    common(p, 0.6827)
    p.add_argument("--ordering", default="feldman-cousins", help="feldman-cousins (default), upper, central, or a user "
                                                                 "ordering id (single count only)")
    p.add_argument("--statistic", default="q-mu", help="test statistic of upper/central (R8; default q-mu)")
    p.add_argument("--step", type=float, help="exact single-count path: POI grid step (default: 0.001 signal events)")
    p.add_argument("--plain-construction", action="store_true",
                   help="exact Feldman-Cousins: no monotone-in-b adjustment of the upper ends")
    toys(p, True)
    for name in ("cls", "pcl"):
        p = sub.add_parser(name, help=f"{name} upper limit")
        common(p, 0.95)
        p.add_argument("--statistic", default="q-tilde-mu", help="test statistic (R8; default q-tilde-mu)")
        if name == "pcl":
            p.add_argument("--power-threshold", type=float, default=_ND.cdf(-1.0),
                           help="power threshold (default Phi(-1) = 0.1587, the -1 sigma expected limit)")
        toys(p, True)
    for name in ("lrt", "lrt-toys"):
        p = sub.add_parser(name, help="likelihood-ratio test of POI = mu0" + (" (toy-calibrated)" if name != "lrt"
                                                                                 else ""))
        common(p, 0.95)
        p.add_argument("--mu0", type=float, default=0.0, help="tested POI value (default 0)")
        p.add_argument("--sides", choices=SIDES, default="unified",
                       help="unified (two-sided t, default), upper (q = 0 when mu-hat > mu0), lower")
        p.add_argument("--undefined-under-h0", nargs="+", metavar="NAME",
                       help="parameters undefined when POI = mu0 (a Davies case: toys only)")
        p.add_argument("--toys", type=int, default=0, help=f"toys (1 to {MAX_TOYS})" +
                       ("; lrt: used only when a route to lrt-toys fires" if name == "lrt" else ""))
        p.add_argument("--seed", type=int, help="required with --toys")
        p.add_argument("--ensemble", choices=te.ENSEMBLES, help="required with --toys: the toy ensemble kind")
        p.add_argument("--theta-gen", help="plug-in ensemble: JSON object of nuisance values the toys are made at")
    return parser


def restarted(run: Run, runner) -> dict:
    """runner(run), repeated with a further start of the global fit when a conditional fit of the data lies below it."""
    for left in range(MAX_RESTARTS, -1, -1):
        try:
            return runner(run)
        except LowerMinimum as exc:
            if not left:
                raise
            run.prob.observed_starts.append(exc.x)
            run.contexts.clear()
            run.selections.clear()
            run.ensemble_sample.clear()
            run.prob.log = FitLog()
            run.prob.no_width = None
    raise AssertionError("not reached")


def finish(run: Run, result: dict) -> dict:
    """The ledgers of the operations run (routing one first) and the R8 selections, warnings and the worst status."""
    base = result.get("status", "ok")
    ledger: list = []
    warnings: list = list(result.get("warnings") or [])
    status = base
    reasons = list(result.get("incomplete_reasons") or [])
    for ctx in run.contexts:
        part = ctx.finish({"status": "ok"})
        ledger += part["assumption_ledger"]
        warnings += [w for w in part.get("warnings", []) if w not in warnings]
        status = ctx.status(status)
        reasons += [r for r in part.get("incomplete_reasons", []) if r not in reasons]
    result["assumption_ledger"] = ledger
    result["status"] = status
    seen = run.prob.several_minima()
    if seen:
        result["several_minima"] = seen
    warnings += run.prob.minima_warnings()
    if warnings:
        result["warnings"] = warnings
    if reasons and status == "incomplete":
        result["incomplete_reasons"] = reasons
    xp.finish(result, run.selections)
    led = run.model.ledger_items()
    if led:
        result["assumption_ledger"] = result["assumption_ledger"] + [i for i in led if i not in result["assumption_ledger"]]
    return result


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        options = applicability.read_options(args.applicability, IntervalsError)
        run = Run(args, options)
        try:
            result = restarted(run, RUNNERS[args.command])
        except RouteNeeded as exc:
            raise IntervalsError(str(exc)) from exc
        except FitFailed as exc:
            # a fit on the data failed inside a construction: fit-converged fails (on_fail fail: failed, exit 1)
            ctx = run.contexts[-1] if run.contexts else None
            if ctx is not None and "fit-converged" in ctx.conditions:
                ctx.check("fit-converged", False, evidence={"reasons": [str(exc)]})
            result = {**_common(run, args.command), "status": "failed", "error": str(exc),
                      "fit_diagnostics": run.prob.log.summary()}
        result = finish(run, result)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=2))
        return 3
    except (IntervalsError, ms.ModelSpecError, xp.ComponentRefused) as exc:
        if isinstance(exc, xp.ComponentRefused):
            print(json.dumps({"label": LABEL, "status": "refused", "error": str(exc)}, indent=2))
            return 1
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=2))
        return 2
    except xp.UserCodeError as exc:
        print(json.dumps({"label": LABEL, "status": "failed", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps({**result, "trace": trace.provenance()}, indent=2, default=_jsonable))
    from core.status import exit_code
    return exit_code(result["status"])


def _jsonable(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return str(x)


if __name__ == "__main__":
    sys.exit(main())
