#!/usr/bin/env python3
"""Coverage gate for regularized unfolding over a declared family of truths (hep-statistics CMB-2).

Purpose: the coverage of a regularized unfolding depends on the unknown truth, so a coverage check passed at one Monte
Carlo truth is not general. This tool runs the outer-toy coverage of core/stats/unfolding_diagnostics.py
outer-coverage (data, and when declared the MC response and the efficiency, redrawn in every toy; the regularization
chosen inside every toy; the covariance built per toy) at every truth of a family declared in advance, and turns it
into a gate: each of the m = (n_bins + 1) x n_truths tests (every bin, plus the joint test, at every truth) must have
its coverage point estimate >= nominal - delta. On failure the run status is failed (on_fail fail, exit 1).

Subcommands (operations of contracts/tool_contracts/unfolding_coverage_gate.json):
  plan    the toy count the gate needs: N >= z^2_{1 - alpha/m} C (1 - C) / delta^2 (a procedure with exactly nominal
          coverage then passes all m tests with probability >= 1 - alpha) and N >= C (1 - C) / 0.01^2 (binomial error
          of each coverage <= 0.01); the larger is required. No toys.
  gate    the coverage of one procedure at every truth of the family: per bin and joint coverage, bias, the one-sided
          Clopper-Pearson upper bound of each coverage at confidence 1 - alpha/m (information only, never a second
          pass condition), and the verdict.
  choose  the regularization strength chosen by coverage: the gate of every fixed setting of "values" on the same
          toys, the strongest setting that passes, and then that setting's gate again on independent toys (seeds
          seed + 1000 + t); the verification decides the status, because picking the strongest pass on the same toys
          favours a setting whose coverage fluctuated up.

Gate rule (Part B CMB-2): delta = min(0.03, 0.3 (1 - C)) [Proposal] (0.03 at 68.27% CL, 0.015 at 95%); a coverage
point estimate below nominal - delta in any test fails (status failed, exit 1, even with fewer toys than required: a
gate never passes on a deficit); all tests at or above it with at least the required toys pass (exit 0); all at or
above it with fewer toys than required is incomplete (calibrate: give --toys >= toys_required, exit 3). A delta larger
than the default loosens the gate and warns. Failed toys (a near-singular covariance, an empty redrawn response
column, a missing L-curve corner) count as not covering.

Procedure ("procedure" in the input):
  method       tikhonov | tsvd (the linear methods of unfolding_diagnostics.py; analytic covariance per toy)
  values       settings (Tikhonov relative strength, or TSVD number of singular values); sorted internally from the
               weakest to the strongest regularization (Tikhonov: small to large strength; TSVD: many to few values)
  criterion    gcv | loo_cv | l_curve_corner | fixed (fixed needs one value; choose always uses fixed settings)
  undersmooth_steps  0 [Proposal] or k > 0: undersmoothing, the setting the criterion picks moved k grid steps toward
               weaker regularization (not with criterion fixed)
  interval     standard (x_j +- z sigma_j from the toy's own covariance) | bias-corrected (iterated plug-in bias
               correction, Kuusela and Panaretos 2015: x_bc = P A n with P = sum_{i=0..K} (I - A R)^i, so K = 1 gives
               x - (A R - I) x; covariance P C P^T to first order)
  bias_correction_iterations  K, 1 [Proposal] (1..10; only with interval bias-corrected)
Joint test ("joint" in the input, declared in advance): the Delta chi^2 region (x - t)^T C^-1 (x - t) <= chi^2
  quantile with k degrees of freedom. rule "inverse" [Proposal default], k = n_truth bins: a covariance whose smallest
  eigenvalue is <= rcond x the largest (rcond 1e-12 [Proposal]) is near singular and the toy fails (not covering).
  rule "pseudo-inverse" with a declared "rank" r: the r largest eigenpairs, k = r (for example TSVD with r kept
  values); a toy whose r-th eigenvalue is <= rcond x the largest fails. The null space is not tested by the joint test
  (the per-bin tests still are).

Input JSON (one problem; truths in expected counts per truth bin):
  {"response": [[...]] (rows reco, columns truth, P(reco | truth); columns sum to the efficiency, at most 1),
   "orientation"?: "rows_reco_cols_truth" | "rows_truth_cols_reco",
   "truth": [the analyst's model truth: weights 1/max(R t, 1) of the linear methods, as in unfolding_diagnostics],
   "truths": [{"name": "...", "values": [...]}, ...]  (the declared family, at least 3 [Proposal]: the model truth
              and at least two alternatives; at most 20),
   "procedure": {...}, "joint"?: {"rule": "inverse"} | {"rule": "pseudo-inverse", "rank": r}, "rcond"?: 1e-12,
   "nominal"?: 0.6827, "alpha"?: 0.05, "delta"?: (default from nominal),
   "mc_events_per_truth_bin"?: [...] (the analyst's response redrawn per toy, multinomial, with its first-order
              covariance term), "efficiency_uncertainty"?: {"sigma": s or [...], "correlation": {"kind": "full" |
              "none" | "exponential", "length": l}}, "covariance_omits"?: ["response", "efficiency"] (a source generated
              but left out of the covariance: the negative baseline of outer-coverage)}
Seeds: truth t (0-based position in "truths") uses toy i = random.Random(toy_ensemble.toy_seed(seed + t, i)), the
  plug-in ensemble at that truth; all procedures of one run share these toys. choose verifies with seed + 1000 + t.
Output JSON: label, operation, status, method, nominal, delta, alpha, tests (m), toys, toys_required, seed, procedure,
  joint, truths (per bin: coverage, covered, generated, failed, upper bound, bias and its standard error, pass; joint;
  failures by outcome; settings chosen), failing_tests, min_margin (smallest coverage - (nominal - delta)), verdict,
  coverage_report (the calibration record of the R8 regularization obligation coverage-report), assumption_ledger,
  warnings. choose adds candidates (one gate summary per setting), chosen_setting and verification.
Library: toys_required(), Problem(doc), run_family(problem, procedures, seed, start, stop) (additive counts, mergeable
  with merge_counts) and verdict(problem, counts, ...) are the pieces the gate uses; a batch study calls them on index
  ranges and merges the counts.
The applicability conditions are declared in the tool contract (through core/stats/applicability_table.json);
--applicability FILE gives overrides and declarations (skills/hep-statistics/references/applicability.md).
Usage:
  python3 unfolding_coverage_gate.py plan --bins 10 --truths 5
  python3 unfolding_coverage_gate.py gate --input family.json --toys 2400 --seed 1
  python3 unfolding_coverage_gate.py choose --input family.json --toys 2400 --seed 1
Exit codes: 0 ok; 1 failed (a coverage test below nominal - delta, or no setting passes); 2 rejected input;
3 incomplete (fewer toys than required, or the applicability declaration missing).
Standard library only. Output labeled [General method]; all examples SYNTHETIC.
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

sys.dont_write_bytecode = True  # importing plugin packages leaves no __pycache__ (F-10)
_ROOT = str(Path(__file__).resolve().parents[3])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

ENTRY = "skills/hep-statistics/scripts/unfolding_coverage_gate.py"  # key of the declarations in the applicability table
LABEL = "[General method]"
OPERATIONS = ("plan", "gate", "choose")
METHODS = ("tikhonov", "tsvd")
CRITERIA = ("gcv", "loo_cv", "l_curve_corner", "fixed")
INTERVALS = ("standard", "bias-corrected")
JOINT_RULES = ("inverse", "pseudo-inverse")
OUTCOMES = ("fit_failed", "invalid_data", "error")
NOMINAL_DEFAULT = 0.6827
ALPHA_DEFAULT = 0.05
BINOMIAL_ERROR_MAX = 0.01      # Part B CMB-2: binomial error of each coverage <= 0.01
DELTA_CAP, DELTA_FRACTION = 0.03, 0.3   # [Proposal] delta = min(0.03, 0.3 (1 - C)) (Part B section 7.1)
MIN_TRUTHS = 3                 # [Proposal] the model truth plus at least two alternatives (Part B CMB-2)
MAX_TRUTHS = 20
MAX_BINS = 60
MAX_SETTINGS = 30
MAX_TOYS = 100000
RCOND_DEFAULT = 1e-12          # [Proposal] near-singular covariance: smallest eigenvalue <= rcond x largest
BIAS_CORRECTION_ITERATIONS_DEFAULT = 1      # [Proposal] one plug-in bias-correction step
VERIFY_SEED_OFFSET = 1000      # choose: verification toys of truth t use seed + 1000 + t
JOINT_KEY = "joint"


class GateError(ValueError):
    """Rejected input (exit 2)."""


# ------------------------------------------------------------------------------------------------ toy count
def default_delta(nominal: float) -> float:
    return min(DELTA_CAP, DELTA_FRACTION * (1.0 - nominal))


def _check_rule(nominal, alpha, delta):
    nominal = _number(nominal, "nominal", 0.5, 0.999)
    alpha = _number(alpha, "alpha", 1e-6, 0.5)
    if delta is None:
        delta = default_delta(nominal)
    delta = _number(delta, "delta", 1e-4, 0.5)
    if delta >= nominal:
        raise GateError("delta must be smaller than the nominal coverage")
    return nominal, alpha, delta


def toys_required(n_bins: int, n_truths: int, nominal: float = NOMINAL_DEFAULT, delta: float | None = None,
                  alpha: float = ALPHA_DEFAULT) -> dict:
    """Toy count of the gate: m = (n_bins + 1) n_truths tests; N_bonferroni = ceil(z^2_{1 - alpha/m} C (1 - C) /
    delta^2) makes an exactly nominal procedure pass all m tests with probability >= 1 - alpha (Bonferroni, normal
    approximation of each binomial); N_binomial = ceil(C (1 - C) / 0.01^2); required = the larger."""
    nominal, alpha, delta = _check_rule(nominal, alpha, delta)
    m = (int(n_bins) + 1) * int(n_truths)
    z = NormalDist().inv_cdf(1.0 - alpha / m)
    var = nominal * (1.0 - nominal)
    n_bonf = math.ceil(z * z * var / (delta * delta) - 1e-9)
    n_bin = math.ceil(var / BINOMIAL_ERROR_MAX ** 2 - 1e-9)
    return {"tests": m, "z": z, "toys_bonferroni": n_bonf, "toys_binomial_error": n_bin,
            "required": max(n_bonf, n_bin), "nominal": nominal, "delta": delta, "alpha": alpha,
            "rule": ("N >= z^2_{1-alpha/m} C (1 - C) / delta^2 so that a procedure with exactly nominal coverage passes "
                     "all m tests with probability >= 1 - alpha; N >= C (1 - C) / 0.01^2 so that each binomial error "
                     "is <= 0.01; the larger is required")}


# ------------------------------------------------------------------------------------------------ input
def _number(x, name, low=None, high=None):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
        raise GateError(f"{name} must be a finite number")
    x = float(x)
    if (low is not None and x < low) or (high is not None and x > high):
        raise GateError(f"{name} must lie in [{low}, {high}]")
    return x


def _int(x, name, low, high):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or float(x) != int(x):
        raise GateError(f"{name} must be an integer")
    x = int(x)
    if not low <= x <= high:
        raise GateError(f"{name} must lie in [{low}, {high}]")
    return x


def _vector(x, n, name, high=1e7):
    if not isinstance(x, list) or len(x) != n:
        raise GateError(f"{name} must list {n} values")
    return [_number(v, name, 0.0, high) for v in x]


class Procedure:
    """One unfolding procedure: method, settings (weakest first), criterion, undersmoothing, interval."""

    def __init__(self, spec, n_truth: int):
        from core.stats.statistical_toys import ToyError
        from core.stats.unfolding_diagnostics import _check_method
        if not isinstance(spec, dict):
            raise GateError("procedure must be a JSON object")
        unknown = set(spec) - {"method", "values", "criterion", "undersmooth_steps", "interval",
                               "bias_correction_iterations", "name"}
        if unknown:
            raise GateError(f"unknown procedure keys {sorted(unknown)}")
        self.method = spec.get("method")
        if self.method not in METHODS:
            raise GateError(f"procedure.method must be one of {METHODS}")
        values = spec.get("values")
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_SETTINGS:
            raise GateError(f"procedure.values must list 1 to {MAX_SETTINGS} settings")
        try:
            settings = [_check_method(self.method, v, n_truth) for v in values]
        except ToyError as exc:
            raise GateError(f"procedure.values: {exc}") from None
        if len(set(settings)) != len(settings):
            raise GateError("procedure.values repeats a setting")
        # weakest regularization first: Tikhonov small strength, TSVD many singular values
        self.settings = sorted(settings, reverse=(self.method == "tsvd"))
        self.criterion = spec.get("criterion", "gcv")
        if self.criterion not in CRITERIA:
            raise GateError(f"procedure.criterion must be one of {CRITERIA}")
        if self.criterion == "fixed" and len(self.settings) != 1:
            raise GateError("criterion fixed needs exactly one setting in procedure.values")
        if self.criterion != "fixed" and len(self.settings) < 3:
            raise GateError("a selection criterion needs at least 3 settings")
        self.undersmooth = _int(spec.get("undersmooth_steps", 0), "procedure.undersmooth_steps", 0, MAX_SETTINGS)
        if self.undersmooth and self.criterion == "fixed":
            raise GateError("undersmooth_steps needs a selection criterion (not fixed)")
        self.interval = spec.get("interval", "standard")
        if self.interval not in INTERVALS:
            raise GateError(f"procedure.interval must be one of {INTERVALS}")
        k = spec.get("bias_correction_iterations")
        if k is not None and self.interval != "bias-corrected":
            raise GateError("bias_correction_iterations needs interval bias-corrected")
        self.bias_correction_iterations = _int(BIAS_CORRECTION_ITERATIONS_DEFAULT if k is None else k, "procedure.bias_correction_iterations",
                                  1, 10) if self.interval == "bias-corrected" else 0
        self.name = spec.get("name") or self.label()

    def label(self) -> str:
        base = (f"{self.method} {self.settings[0]}" if self.criterion == "fixed"
                else f"{self.method} by {self.criterion}")
        if self.undersmooth:
            base += f", undersmoothed {self.undersmooth} step(s)"
        return base + (f", bias-corrected (K={self.bias_correction_iterations})" if self.interval == "bias-corrected" else "")

    def record(self) -> dict:
        return {"name": self.name, "method": self.method, "settings_weakest_first": self.settings,
                "criterion": self.criterion, "undersmooth_steps": self.undersmooth, "interval": self.interval,
                "bias_correction_iterations": self.bias_correction_iterations}


class Problem:
    """A parsed gate input: response, weights truth, the family of truths, generation sources, joint rule, gate rule."""

    def __init__(self, doc: dict, *, need_procedure: bool = True):
        if not isinstance(doc, dict):
            raise GateError("input must be a JSON object")
        raw = doc.get("response")
        if not isinstance(raw, list) or not raw or not all(isinstance(r, list) and r for r in raw):
            raise GateError("response must be a non-empty matrix (list of rows)")
        if len({len(r) for r in raw}) != 1:
            raise GateError("response rows have different lengths")
        orient = doc.get("orientation", "rows_reco_cols_truth")
        if orient not in ("rows_reco_cols_truth", "rows_truth_cols_reco"):
            raise GateError("orientation must be rows_reco_cols_truth or rows_truth_cols_reco")
        m = [[_number(v, "response entry") for v in row] for row in raw]
        if orient == "rows_truth_cols_reco":
            m = [list(c) for c in zip(*m)]
        self.r = m
        self.n_reco, self.n_truth = len(m), len(m[0])
        if max(self.n_reco, self.n_truth) > MAX_BINS:
            raise GateError(f"at most {MAX_BINS} bins per axis")
        if self.n_truth < 2:
            raise GateError("at least 2 truth bins")
        self.column_sums = [sum(m[i][j] for i in range(self.n_reco)) for j in range(self.n_truth)]
        self.probabilities = (all(0.0 <= v <= 1.0 for row in m for v in row)
                              and all(s <= 1.0 + 1e-9 for s in self.column_sums))
        self.weights_truth = _vector(doc.get("truth"), self.n_truth, "truth")
        fam = doc.get("truths")
        if not isinstance(fam, list) or not fam:
            raise GateError("truths must list the declared family of truths ({name, values} objects)")
        if len(fam) > MAX_TRUTHS:
            raise GateError(f"at most {MAX_TRUTHS} truths")
        self.names, self.truths = [], []
        for k, t in enumerate(fam):
            if not isinstance(t, dict) or not isinstance(t.get("name"), str) or not t["name"]:
                raise GateError(f"truths[{k}] needs a name and values")
            self.names.append(t["name"])
            self.truths.append(_vector(t.get("values"), self.n_truth, f"truths[{k}].values"))
        if len(set(self.names)) != len(self.names):
            raise GateError("truth names must be unique")
        if any(sum(t) <= 0 for t in self.truths):
            raise GateError("every truth needs a positive total")
        self.efficiency_ok = all(self.column_sums[j] > 0 or all(t[j] == 0 for t in self.truths + [self.weights_truth])
                                 for j in range(self.n_truth))
        gen = doc.get("mc_events_per_truth_bin")
        self.mc_events = None
        if gen is not None:
            self.mc_events = [int(round(v)) for v in _vector(gen, self.n_truth, "mc_events_per_truth_bin", 1e5)]
            if min(self.mc_events) < 1:
                raise GateError("mc_events_per_truth_bin must be >= 1")
        self.sig_e, self.rho_e, self.chol_e = None, None, None
        eff = doc.get("efficiency_uncertainty")
        if eff is not None:
            from core.stats._linalg import cholesky
            from core.stats.statistical_toys import ToyError
            from core.stats.unfolding_diagnostics import _corr_matrix
            sg = eff.get("sigma") if isinstance(eff, dict) else None
            sg = [sg] * self.n_truth if isinstance(sg, (int, float)) and not isinstance(sg, bool) else sg
            self.sig_e = [_number(v, "efficiency_uncertainty.sigma", 0.0, 0.5)
                          for v in _vector(sg, self.n_truth, "efficiency_uncertainty.sigma")]
            try:
                self.rho_e = _corr_matrix(eff.get("correlation"), self.n_truth)
            except ToyError as exc:
                raise GateError(f"efficiency_uncertainty: {exc}") from None
            cov_e = [[self.sig_e[a] * self.sig_e[b] * self.rho_e[a][b] for b in range(self.n_truth)]
                     for a in range(self.n_truth)]
            self.chol_e = cholesky(cov_e, "efficiency covariance", semidefinite=True, error=GateError)[0]
        omits = doc.get("covariance_omits", [])
        if not isinstance(omits, list) or not set(omits) <= {"response", "efficiency"}:
            raise GateError("covariance_omits lists response and/or efficiency")
        self.omits = set(omits)
        joint = doc.get("joint", {"rule": "inverse"})
        if not isinstance(joint, dict) or joint.get("rule") not in JOINT_RULES:
            raise GateError(f"joint.rule must be one of {JOINT_RULES}")
        self.joint_rule = joint["rule"]
        if self.joint_rule == "pseudo-inverse":
            self.joint_rank = _int(joint.get("rank"), "joint.rank", 1, self.n_truth)
        else:
            if "rank" in joint:
                raise GateError("joint.rank is only for the pseudo-inverse rule")
            self.joint_rank = self.n_truth
        self.rcond = _number(doc.get("rcond", RCOND_DEFAULT), "rcond", 1e-300, 1e-3)
        self.nominal, self.alpha, self.delta = _check_rule(doc.get("nominal", NOMINAL_DEFAULT),
                                                           doc.get("alpha", ALPHA_DEFAULT), doc.get("delta"))
        self.delta_source = "user" if doc.get("delta") is not None else "default min(0.03, 0.3 (1 - C))"
        self.z = NormalDist().inv_cdf(0.5 + self.nominal / 2.0)
        from core.stats.unfolding_diagnostics import _chi2_quantile
        self.q_joint = _chi2_quantile(self.nominal, self.joint_rank)
        self.mu_w = [sum(m[i][j] * self.weights_truth[j] for j in range(self.n_truth)) for i in range(self.n_reco)]
        self.procedure_spec = doc.get("procedure")
        if need_procedure and self.procedure_spec is None:
            raise GateError("procedure is required")
        self._mats: dict = {}

    def record(self) -> dict:
        return {"bins_truth": self.n_truth, "bins_reco": self.n_reco, "truths": list(self.names),
                "sources_generated": {"data": True, "response_statistics": self.mc_events is not None,
                                      "efficiency": self.sig_e is not None},
                "sources_in_covariance": {"data": True,
                                          "response_statistics": self.mc_events is not None and "response" not in self.omits,
                                          "efficiency": self.sig_e is not None and "efficiency" not in self.omits},
                "joint": {"rule": self.joint_rule, "degrees_of_freedom": self.joint_rank, "rcond": self.rcond,
                          "chi2_quantile": self.q_joint},
                "interval_half_width_in_sigma": self.z}

    def nominal_mats(self, proc: Procedure):
        """Unfolding matrices of the procedure's settings with the nominal response (cached; the response is the same
        in every toy unless mc_events_per_truth_bin redraws it)."""
        from core.stats.unfolding_diagnostics import linear_matrix
        key = (proc.method, tuple(proc.settings))
        if key not in self._mats:
            self._mats[key] = [linear_matrix(proc.method, v, self.r, self.mu_w) for v in proc.settings]
        return self._mats[key]


# ------------------------------------------------------------------------------------------------ toys
def _generate(problem: Problem, truth, rng):
    """One toy at a declared truth: efficiency scale factors (when declared), Poisson counts through the true response,
    the analyst's response redrawn from mc_events_per_truth_bin (when declared). The order of draws is that of
    unfolding_diagnostics.outer_coverage."""
    from core.stats.statistical_toys import poisson_draw
    from core.stats.toy_ensemble import ToyFailure
    from core.stats.unfolding_diagnostics import _multinomial_column
    r, nt, nr = problem.r, problem.n_truth, problem.n_reco
    delta = [0.0] * nt
    if problem.chol_e is not None:
        u = [rng.gauss(0.0, 1.0) for _ in range(nt)]
        delta = [sum(problem.chol_e[a][b] * u[b] for b in range(a + 1)) for a in range(nt)]
    mu_true = [sum(r[i][j] * (1.0 + delta[j]) * truth[j] for j in range(nt)) for i in range(nr)]
    counts = [float(poisson_draw(rng, max(v, 0.0))) for v in mu_true]
    r_hat = None
    if problem.mc_events is not None:
        r_hat = [[0.0] * nt for _ in range(nr)]
        for j in range(nt):
            ks = _multinomial_column(rng, problem.mc_events[j], [r[i][j] for i in range(nr)])
            for i in range(nr):
                r_hat[i][j] = ks[i] / problem.mc_events[j]
        if any(sum(r_hat[i][j] for i in range(nr)) <= 0 for j in range(nt)):
            raise ToyFailure("invalid_data", "a redrawn response column is empty")
    return counts, r_hat


def _select(proc: Procedure, mats, r_hat, mu_w, counts) -> int:
    from core.stats.toy_ensemble import ToyFailure
    from core.stats.unfolding_diagnostics import _corner, _criteria
    if proc.criterion == "fixed":
        return 0
    crit = [_criteria(a, r_hat, mu_w, counts) for a in mats]
    if proc.criterion == "gcv":
        k = min(range(len(crit)), key=lambda c: crit[c][2])
    elif proc.criterion == "loo_cv":
        k = min(range(len(crit)), key=lambda c: crit[c][3])
    else:
        k = _corner(proc.settings, [x[0] for x in crit], [x[1] for x in crit])
        if k is None:
            raise ToyFailure("fit_failed", "no L-curve corner")
    return max(k - proc.undersmooth, 0)


def bias_correction_matrix(a, r, iterations: int):
    """P = sum_{i=0..K} (I - A R)^i: the iterated plug-in bias correction x_bc = P A n (K = 1: 2I - A R)."""
    n = len(a)
    ar = [[sum(a[j][i] * r[i][k] for i in range(len(r))) for k in range(n)] for j in range(n)]
    m = [[(1.0 if j == k else 0.0) - ar[j][k] for k in range(n)] for j in range(n)]
    p = [[1.0 if j == k else 0.0 for k in range(n)] for j in range(n)]
    term = [row[:] for row in p]
    for _ in range(iterations):
        term = [[sum(term[j][l] * m[l][k] for l in range(n)) for k in range(n)] for j in range(n)]
        p = [[p[j][k] + term[j][k] for k in range(n)] for j in range(n)]
    return p


def joint_statistic(cov, d, rule: str, rank: int, rcond: float):
    """(chi^2, degrees of freedom) of d under the declared rule; ToyFailure when the covariance is near singular (inverse)
    or the declared rank is not available (pseudo-inverse)."""
    from core.stats._linalg import jacobi_eigh
    from core.stats.toy_ensemble import ToyFailure
    info: dict = {}
    vals, vecs = jacobi_eigh(cov, 200, criterion="diagonal", sort=True, info=info)
    if not info.get("converged"):
        raise ToyFailure("fit_failed", "the covariance eigen-decomposition did not converge")
    n = len(vals)
    order = list(range(n - 1, -1, -1))  # descending
    top = vals[order[0]]
    if not top > 0:
        raise ToyFailure("fit_failed", "the covariance has no positive eigenvalue")
    keep = order[:rank]
    if vals[keep[-1]] <= rcond * top:
        raise ToyFailure("fit_failed", ("near-singular covariance" if rule == "inverse" else
                                        f"the declared rank {rank} is not available") + f" (rcond {rcond:g})")
    chi2 = 0.0
    for k in keep:
        proj = sum(vecs[j][k] * d[j] for j in range(n))
        chi2 += proj * proj / vals[k]
    return chi2, rank


def evaluate(problem: Problem, proc: Procedure, toy_draw, truth) -> dict:
    """One toy, one procedure: the estimate, its covariance, the per-bin and joint coverage outcomes, the setting."""
    from core.stats.statistical_toys import ToyError
    from core.stats.toy_ensemble import ToyFailure
    from core.stats.unfolding_diagnostics import linear_matrix
    counts, r_hat = toy_draw
    r_use = problem.r if r_hat is None else r_hat
    nt, nr = problem.n_truth, problem.n_reco
    try:
        mats = problem.nominal_mats(proc) if r_hat is None else [linear_matrix(proc.method, v, r_hat, problem.mu_w)
                                                                  for v in proc.settings]
    except ToyError as exc:
        raise ToyFailure("fit_failed", str(exc)) from None
    k = _select(proc, mats, r_use, problem.mu_w, counts)
    a = mats[k]
    x = [sum(a[j][i] * counts[i] for i in range(nr)) for j in range(nt)]
    cov = [[sum(a[j][i] * a[m][i] * counts[i] for i in range(nr)) for m in range(nt)] for j in range(nt)]
    if problem.mc_events is not None and "response" not in problem.omits:
        for j in range(nt):
            col = [r_use[i][j] for i in range(nr)]
            cr = [[((col[i] if i == i2 else 0.0) - col[i] * col[i2]) / problem.mc_events[j] for i2 in range(nr)]
                  for i in range(nr)]
            ac = [[sum(a[t][i] * cr[i][i2] for i in range(nr)) for i2 in range(nr)] for t in range(nt)]
            for t in range(nt):
                for u in range(nt):
                    cov[t][u] += x[j] * x[j] * sum(ac[t][i2] * a[u][i2] for i2 in range(nr))
    if problem.sig_e is not None and "efficiency" not in problem.omits:
        ar = [[sum(a[t][i] * r_use[i][j] for i in range(nr)) * x[j] for j in range(nt)] for t in range(nt)]
        s, rho = problem.sig_e, problem.rho_e
        for t in range(nt):
            for u in range(nt):
                cov[t][u] += sum(ar[t][c] * s[c] * s[e] * rho[c][e] * ar[u][e] for c in range(nt) for e in range(nt))
    if proc.interval == "bias-corrected":
        p = bias_correction_matrix(a, r_use, proc.bias_correction_iterations)
        x = [sum(p[j][l] * x[l] for l in range(nt)) for j in range(nt)]
        pc = [[sum(p[j][l] * cov[l][m] for l in range(nt)) for m in range(nt)] for j in range(nt)]
        cov = [[sum(pc[j][l] * p[m][l] for l in range(nt)) for m in range(nt)] for j in range(nt)]
    d = [x[j] - truth[j] for j in range(nt)]
    marginal = [abs(d[j]) <= problem.z * math.sqrt(max(cov[j][j], 0.0)) for j in range(nt)]
    chi2, _ = joint_statistic(cov, d, problem.joint_rule, problem.joint_rank, problem.rcond)
    return {"x": x, "marginal": marginal, "joint": chi2 <= problem.q_joint, "setting": proc.settings[k]}


def _empty_cell(nt: int) -> dict:
    return {"generated": 0, "covered": [0] * nt, "joint_covered": 0, "failed": {o: 0 for o in OUTCOMES},
            "sum_estimate": [0.0] * nt, "sum_estimate_sq": [0.0] * nt, "chosen": {}}


def run_family(problem: Problem, procedures: list, seed: int, start: int, stop: int) -> dict:
    """Additive counts of toys start <= i < stop at every truth for every procedure (all procedures on the same toys):
    {procedure name: {truth name: cell}}; a cell holds generated, covered per bin, joint_covered, failed by outcome,
    sum_estimate and sum_estimate_sq per bin over the successful toys, and the settings chosen."""
    from core.stats.toy_ensemble import ToyFailure, toy_seed
    nt = problem.n_truth
    out = {p.name: {n: _empty_cell(nt) for n in problem.names} for p in procedures}
    for t, (name, truth) in enumerate(zip(problem.names, problem.truths)):
        for i in range(start, stop):
            rng = random.Random(toy_seed(seed + t, i))
            try:
                toy_draw, gen_fail = _generate(problem, truth, rng), None
            except ToyFailure as exc:
                toy_draw, gen_fail = None, exc.outcome
            except Exception:  # noqa: BLE001  (an outcome, never hidden)
                toy_draw, gen_fail = None, "error"
            for proc in procedures:
                cell = out[proc.name][name]
                cell["generated"] += 1
                if gen_fail is not None:
                    cell["failed"][gen_fail if gen_fail in OUTCOMES else "error"] += 1
                    continue
                try:
                    v = evaluate(problem, proc, toy_draw, truth)
                except ToyFailure as exc:
                    cell["failed"][exc.outcome if exc.outcome in OUTCOMES else "error"] += 1
                    continue
                except Exception:  # noqa: BLE001
                    cell["failed"]["error"] += 1
                    continue
                for j in range(nt):
                    cell["covered"][j] += int(v["marginal"][j])
                    cell["sum_estimate"][j] += v["x"][j]
                    cell["sum_estimate_sq"][j] += v["x"][j] ** 2
                cell["joint_covered"] += int(v["joint"])
                key = repr(v["setting"])
                cell["chosen"][key] = cell["chosen"].get(key, 0) + 1
    return out


def merge_counts(parts: list) -> dict:
    """Sum run_family outputs of disjoint index ranges (same problem, procedures and seed)."""
    if not parts:
        raise GateError("nothing to merge")
    out = json.loads(json.dumps(parts[0]))
    for part in parts[1:]:
        if set(part) != set(out):
            raise GateError("cannot merge counts of different procedures")
        for pname, cells in part.items():
            if set(cells) != set(out[pname]):
                raise GateError("cannot merge counts of different truth families")
            for tname, c in cells.items():
                o = out[pname][tname]
                o["generated"] += c["generated"]
                o["joint_covered"] += c["joint_covered"]
                for j, v in enumerate(c["covered"]):
                    o["covered"][j] += v
                    o["sum_estimate"][j] += c["sum_estimate"][j]
                    o["sum_estimate_sq"][j] += c["sum_estimate_sq"][j]
                for k, v in c["failed"].items():
                    o["failed"][k] = o["failed"].get(k, 0) + v
                for k, v in c["chosen"].items():
                    o["chosen"][k] = o["chosen"].get(k, 0) + v
    return out


# ------------------------------------------------------------------------------------------------ verdict
def _coverage_test(k: int, n: int, threshold: float, level: float) -> dict:
    from core.stats.tail_estimation import one_sided_upper
    c = k / n if n else float("nan")
    return {"coverage": c, "covered": k, "generated": n, "binomial_error": math.sqrt(c * (1 - c) / n) if n else None,
            "upper_bound_one_sided": one_sided_upper(k, n, level) if n else None,
            "pass": bool(n) and c >= threshold - 1e-12}


def verdict(problem: Problem, counts_one: dict, toys_req: dict) -> dict:
    """The gate of one procedure from its merged counts {truth name: cell}: every (bin, truth) and joint test against
    nominal - delta, failing tests, smallest margin, failure rates, and the verdict pass | fail | insufficient-toys."""
    threshold = problem.nominal - problem.delta
    m = toys_req["tests"]
    level = 1.0 - problem.alpha / m
    rows, failing, margins, rates = [], [], [], []
    for t, name in enumerate(problem.names):
        cell = counts_one[name]
        n = cell["generated"]
        ok = n - sum(cell["failed"].values())
        per_bin = []
        for j in range(problem.n_truth):
            row = _coverage_test(cell["covered"][j], n, threshold, level)
            mean = cell["sum_estimate"][j] / ok if ok else float("nan")
            var = (cell["sum_estimate_sq"][j] / ok - mean * mean) * ok / (ok - 1) if ok > 1 else float("nan")
            row.update(bin=j, truth=problem.truths[t][j], bias=mean - problem.truths[t][j],
                       bias_standard_error=math.sqrt(max(var, 0.0) / ok) if ok > 1 else None)
            per_bin.append(row)
            margins.append(row["coverage"] - threshold)
            if not row["pass"]:
                failing.append({"truth": name, "test": f"bin {j}", "coverage": row["coverage"]})
        joint = _coverage_test(cell["joint_covered"], n, threshold, level)
        margins.append(joint["coverage"] - threshold)
        if not joint["pass"]:
            failing.append({"truth": name, "test": JOINT_KEY, "coverage": joint["coverage"]})
        rates.append(sum(cell["failed"].values()) / n if n else 0.0)
        rows.append({"name": name, "generated": n, "failed": dict(cell["failed"]), "per_bin": per_bin,
                     JOINT_KEY: joint, "settings_chosen": dict(cell["chosen"])})
    n_min = min(r["generated"] for r in rows)
    if failing:
        result = "fail"
    elif n_min < toys_req["required"]:
        result = "insufficient-toys"
    else:
        result = "pass"
    return {"truths": rows, "failing_tests": failing, "min_margin": min(margins), "threshold": threshold,
            "upper_bound_confidence": level, "max_failed_fraction": max(rates), "toys_min": n_min, "verdict": result}


def coverage_report(gate_out: dict) -> dict:
    """The calibration record for the R8 regularization obligation coverage-report (core/stats/extension_points.py
    Selection.fulfil("coverage-report", ...)): outcome holds | fails | undecided from this gate."""
    v = gate_out.get("verdict")
    return {"method": "unfolding-coverage-gate", "outcome": {"pass": "holds", "fail": "fails"}.get(v, "undecided"),
            "verdict": f"gate {v}: {len(gate_out.get('failing_tests', []))} of {gate_out.get('tests')} tests below "
                       f"nominal - delta", "n_toys": gate_out.get("toys")}


# ------------------------------------------------------------------------------------------------ operations
def _toys(toys) -> int:
    return _int(toys, "--toys", 20, MAX_TOYS)


def _seed(seed) -> int:
    return _int(seed, "--seed", 0, 2 ** 62)


def _common_checks(ctx, problem: Problem) -> None:
    ctx.check("response-probabilities", problem.probabilities,
              evidence={"max_column_sum": max(problem.column_sums)})
    ctx.check("truth-efficiency", problem.efficiency_ok)
    ctx.check("truth-family-size", len(problem.truths))
    default = default_delta(problem.nominal)
    ctx.check("delta-default", problem.delta <= default + 1e-12,
              evidence={"delta": problem.delta, "default": default, "source": problem.delta_source},
              message=f"delta {problem.delta:g} is larger than the default {default:g}: the gate is looser than Part B's "
                      "rule (recorded)")


def _failure_rate_check(ctx, problem: Problem, rate: float, n: int) -> None:
    se = math.sqrt(problem.nominal * (1 - problem.nominal) / n) if n else 0.0
    ctx.check("toy-failure-rate", rate <= se, evidence={"max_failed_fraction": rate, "standard_error_at_nominal": se})


def _gate_summary(problem, res, toys_req) -> dict:
    return {"verdict": res["verdict"], "failing_tests": res["failing_tests"], "min_margin": res["min_margin"],
            "max_failed_fraction": res["max_failed_fraction"]}


def op_plan(ctx, bins, truths, nominal, alpha, delta) -> dict:
    n_bins = _int(bins, "--bins", 1, MAX_BINS)
    n_truths = _int(truths, "--truths", 1, MAX_TRUTHS)
    req = toys_required(n_bins, n_truths, nominal, delta, alpha)
    default = default_delta(req["nominal"])
    ctx.check("delta-default", req["delta"] <= default + 1e-12, evidence={"delta": req["delta"], "default": default},
              message=f"delta {req['delta']:g} is larger than the default {default:g}: the gate is looser than Part B's "
                      "rule (recorded)")
    return {"operation": "plan", "status": "ok", "method": "toy count of the unfolding coverage gate",
            "bins": n_bins, "truths": n_truths, **req}


def op_gate(ctx, problem: Problem, toys: int, seed: int) -> dict:
    proc = Procedure(problem.procedure_spec, problem.n_truth)
    _common_checks(ctx, problem)
    req = toys_required(problem.n_truth, len(problem.truths), problem.nominal, problem.delta, problem.alpha)
    counts = run_family(problem, [proc], seed, 0, toys)
    res = verdict(problem, counts[proc.name], req)
    _failure_rate_check(ctx, problem, res["max_failed_fraction"], toys)
    per_bin_ok = not any(f["test"] != JOINT_KEY for f in res["failing_tests"])
    joint_ok = not any(f["test"] == JOINT_KEY for f in res["failing_tests"])
    ctx.check("coverage-per-bin", per_bin_ok, evidence={"failing": [f for f in res["failing_tests"]
                                                                     if f["test"] != JOINT_KEY][:20]})
    ctx.check("coverage-joint", joint_ok, evidence={"failing": [f for f in res["failing_tests"]
                                                                 if f["test"] == JOINT_KEY]})
    ctx.check("toy-count-sufficient", toys >= req["required"], evidence={"toys": toys, "required": req["required"]})
    out = {"operation": "gate", "status": "ok",
           "method": f"coverage gate of {proc.label()} over {len(problem.truths)} declared truths",
           "nominal": problem.nominal, "delta": problem.delta, "delta_source": problem.delta_source,
           "alpha": problem.alpha, "tests": req["tests"], "toys": toys, "toys_required": req, "seed": seed,
           "seeds": {n: seed + t for t, n in enumerate(problem.names)},
           "ensemble": "plug-in at each declared truth", "failure_policy": "count-as-noncovering",
           "procedure": proc.record(), "problem": problem.record(), **res}
    out["coverage_report"] = coverage_report(out)
    out["note"] = ("a gate passed on this family is evidence for these truths only; the Clopper-Pearson upper bounds "
                   "(confidence 1 - alpha/m) are information, not a pass condition; regularized intervals are expected "
                   "to undercover where the truth curves; the response and efficiency terms are first-order")
    return out


def choose_procedures(spec, n_truth: int) -> list:
    """One fixed-setting Procedure per entry of procedure.values, ordered from the weakest to the strongest
    regularization (choose)."""
    if not isinstance(spec, dict):
        raise GateError("procedure must be a JSON object")
    if spec.get("criterion", "fixed") != "fixed" or spec.get("undersmooth_steps"):
        raise GateError("choose gates fixed settings: leave out criterion and undersmooth_steps")
    full = spec.get("values")
    if not isinstance(full, list) or not 2 <= len(full) <= MAX_SETTINGS:
        raise GateError(f"choose needs procedure.values with 2 to {MAX_SETTINGS} settings")
    procs = [Procedure(dict(spec, criterion="fixed", values=[v], name=f"setting {v!r}"), n_truth) for v in full]
    settings = [p.settings[0] for p in procs]
    if len(set(settings)) != len(settings):
        raise GateError("procedure.values repeats a setting")
    return sorted(procs, key=lambda p: -p.settings[0] if p.method == "tsvd" else p.settings[0])


def op_choose(ctx, problem: Problem, toys: int, seed: int) -> dict:
    procs = choose_procedures(problem.procedure_spec, problem.n_truth)
    base, settings = procs[0], [p.settings[0] for p in procs]
    _common_checks(ctx, problem)
    req = toys_required(problem.n_truth, len(problem.truths), problem.nominal, problem.delta, problem.alpha)
    counts = run_family(problem, procs, seed, 0, toys)
    cands = []
    for p in procs:
        res = verdict(problem, counts[p.name], req)
        cands.append({"setting": p.settings[0], **_gate_summary(problem, res, req)})
    passing = [c for c in cands if c["verdict"] != "fail"]
    chosen = passing[-1] if passing else None   # strongest regularization not failing
    rate = max(c["max_failed_fraction"] for c in cands)
    ver = None
    if chosen is not None:
        vp = next(p for p in procs if p.settings[0] == chosen["setting"])
        vcounts = run_family(problem, [vp], seed + VERIFY_SEED_OFFSET, 0, toys)
        vres = verdict(problem, vcounts[vp.name], req)
        rate = max(rate, vres["max_failed_fraction"])
        ver = {"setting": chosen["setting"], "seeds": {n: seed + VERIFY_SEED_OFFSET + t
                                                      for t, n in enumerate(problem.names)}, **vres}
    _failure_rate_check(ctx, problem, rate, toys)
    ctx.check("setting-passes", chosen is not None,
              evidence={"settings": settings, "verdicts": [c["verdict"] for c in cands]},
              message="no setting of procedure.values passes the coverage gate on the family")
    if ver is not None:
        ctx.check("verification-passes", ver["verdict"] != "fail",
                  evidence={"setting": ver["setting"], "failing": ver["failing_tests"][:20]})
    ctx.check("toy-count-sufficient", toys >= req["required"], evidence={"toys": toys, "required": req["required"]})
    out = {"operation": "choose", "status": "ok",
           "method": (f"regularization strength chosen by coverage ({base.method}, {base.interval} intervals) over "
                      f"{len(problem.truths)} declared truths, verified on independent toys"),
           "nominal": problem.nominal, "delta": problem.delta, "delta_source": problem.delta_source,
           "alpha": problem.alpha, "tests": req["tests"], "toys": toys, "toys_required": req, "seed": seed,
           "ensemble": "plug-in at each declared truth", "failure_policy": "count-as-noncovering",
           "problem": problem.record(), "candidates": cands,
           "chosen_setting": chosen["setting"] if chosen else None, "verification": ver,
           "verdict": (ver["verdict"] if ver else "fail"),
           "failing_tests": ver["failing_tests"] if ver else [], "note": (
               "the strongest setting whose gate does not fail on the selection toys is verified on independent toys; "
               "the verification decides; a choice is evidence for the declared truths only")}
    out["coverage_report"] = coverage_report(out)
    return out


# ------------------------------------------------------------------------------------------------ CLI
class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse errors are JSON on stdout, exit 2, like every other input error
        print(json.dumps({"label": LABEL, "status": "rejected", "error": message}))
        sys.exit(2)


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="command", required=True, parser_class=_Parser)
    from core.stats import applicability
    g = sub.add_parser("plan", help="toy count the gate needs (no toys)", allow_abbrev=False)
    g.add_argument("--bins", required=True, type=int, help="number of truth bins")
    g.add_argument("--truths", required=True, type=int, help="number of declared truths")
    g.add_argument("--nominal", type=float, default=NOMINAL_DEFAULT, help="nominal coverage C (default 0.6827)")
    g.add_argument("--alpha", type=float, default=ALPHA_DEFAULT, help="family-wise alpha (default 0.05)")
    g.add_argument("--delta", type=float, default=None, help="tolerance (default min(0.03, 0.3 (1 - C)))")
    applicability.add_argument(g)
    helps = {"gate": "coverage gate of one procedure over the declared truths",
             "choose": "regularization strength chosen by coverage, verified on independent toys"}
    for name in ("gate", "choose"):
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        g.add_argument("--toys", required=True, type=int, help="toys per truth (plan gives the required count)")
        g.add_argument("--seed", required=True, type=int, help="seed; truth t uses seed + t (echoed)")
        applicability.add_argument(g)
    return p


def _json_safe(x):
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json_safe(v) for v in x]
    return x


def read_json(path) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GateError(f"cannot read {path}: {exc}") from None
    if not isinstance(doc, dict):
        raise GateError("input must be a JSON object")
    return doc


def run(command: str, options: dict, doc: dict | None = None, toys=None, seed=None, **plan_args) -> dict:
    """One operation (library entry; raises GateError for a rejected input)."""
    from core.stats import applicability
    ctx = applicability.Context(applicability.load(ENTRY, command), options, error=GateError)
    if command == "plan":
        out = op_plan(ctx, plan_args.get("bins"), plan_args.get("truths"), plan_args.get("nominal", NOMINAL_DEFAULT),
                      plan_args.get("alpha", ALPHA_DEFAULT), plan_args.get("delta"))
    else:
        problem = Problem(doc)
        toys, seed = _toys(toys), _seed(seed)
        out = (op_gate if command == "gate" else op_choose)(ctx, problem, toys, seed)
    return ctx.finish(out, out.pop("status"))


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    from core.stats import applicability
    from core.status import exit_code
    try:
        options = applicability.read_options(args.applicability, GateError)
        if args.command == "plan":
            out = run("plan", options, bins=args.bins, truths=args.truths, nominal=args.nominal, alpha=args.alpha,
                      delta=args.delta)
        else:
            out = run(args.command, options, read_json(args.input), args.toys, args.seed)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except (GateError, applicability.ApplicabilityError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "operation": args.command, "error": str(exc)}))
        return 2
    print(json.dumps(_json_safe({"label": LABEL, **out}), indent=1, allow_nan=False))
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
