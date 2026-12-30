#!/usr/bin/env python3
"""Fit and evaluate the three-term calorimeter energy-resolution parameterization.

Purpose: separate a calorimeter's stochastic, noise, and constant terms instead of
quoting a single "resolution", and identify which term dominates at a given energy -
the constant term is what limits high-energy performance and is the one most often
omitted.

What it does: fits (sigma_E/E)^2 = a^2/E + b^2/E^2 + c^2 to measured (E, sigma_E/E)
points. The model is *linear* in the parameters (a^2, b^2, c^2) over the basis
{1/E, 1/E^2, 1}, so this is an exact linear least squares solved from the 3x3 normal
equations - no minimizer, no starting values, no local minima. A point may carry a third
entry, the uncertainty of sigma_E/E; the fit is then weighted by 1/(2 r dr)^2 (the
uncertainty of r^2) and the covariance of (a^2, b^2, c^2) is the inverse of the weighted
normal matrix. Without uncertainties the fit assumes a constant relative uncertainty of
sigma_E/E (dr proportional to r), so it is weighted by 1/r^4; unit weights would let the
low-energy points, with the largest r^2, dominate and bias the constant term (2000 toys
with 2% scatter on c = 0.0070: unit weights give c^2 < 0 in a quarter of the fits and a
mean c of 0.0083 in the rest; 1/r^4 weights give 0.0070). The covariance is then
scaled by the residual variance, which needs more than three points; 'weighting' in the
output says which weights were used. Also evaluates the
resolution and the term-crossover energies for given a, b, c.

Usage notes / assumptions: standard library only. Energies in GeV; a in sqrt(GeV),
b in GeV, c dimensionless; sigma_E/E is a fraction, not a percentage (a value above 1 is
refused). Needs at least
three distinct energies to separate three terms; with exactly three points there are
zero degrees of freedom and the output warns. A fitted squared coefficient can come
out negative on noisy or narrow-range input - that is a failed separation: all three
roots are null, ok is false, the reason is in warnings and the exit code is 1; status still echoes the input's
status label, so read ok and the exit code, not status, for the failure. An evaluation energy outside the
fitted range (or outside --valid-range in --evaluate mode) is marked extrapolated. In --evaluate mode every term
defaults to 0: all three zero is refused (exit 2), and a zero noise or constant term is a warning (a zero constant
term leaves the resolution without its high-energy floor). See
<plugin root>/skills/hep-detector/references/calorimetry-ecal-hcal.md.
--shape-fit JSON fits a parametric line shape to a weighted sample or histogram of a residual or response, as the
Tool hooks of <plugin root>/skills/hep-detector/references/resolution-shape-models.md specify: models gauss, cb_low,
cb_high (the mirror image t -> -t, never a negative alpha), dscb, gaussexp, expgaussexp, gauss_plus_const and
gauss_late_tail_const (g_late an exponential with free tau or a fixed table; no user code is run). The fit is an
extended binned likelihood on bins fixed before the fit (at most half the central sigma_68 wide, an edge at each
pre-fit join, merged to at least 5 effective entries), minimized by core.stats.fit_diagnostics.newton_fit; its minimum
is the saturated-model likelihood ratio, tested over the range and over the bins beyond each join, each at gof_p_min
over the number of tests. A free parameter ending at its bound is fixed there and reported at_bound; a fixed value
outside its bounds is refused (exit 2). Outputs:
parameters with uncertainties, correlations and bounds, the three effective sigmas and the FWHM with bootstrap
uncertainties, the tail fraction, p-values, minimizer and covariance status, the status set (ok, tail_unconstrained,
moments_undefined, shape_mismatch, floor_from_tails, floor_from_sideband, insufficient_entries, fit_failed; fit_failed
reports no parameter), the floor record and the systematics (sourced fixed parameters, floor uncertainty, alternative
models and fit ranges, the n grid). Needs the plugin's core package (the other modes are standard library only).
Status (--fit, --evaluate): --status (default: the --fit file's "status", else unvalidated; one of the core
artifact_statuses) is echoed as status.
Labels (--shape-fit; vocabularies imported from contracts/validate.py STICKY_STATUSES, NOT_OBSERVED_STATUSES,
UPGRADED and core/status.py ARTIFACT_LABELS, RUN_STATUSES, artifact_labels): "status" is the run status (ok: the fit
passes; failed: it does not; rejected). The input's sticky labels are carried from its "status", "status_label" and
"status_labels" (keys case-insensitive; a string or list of strings, tokens split on commas, semicolons and whitespace;
a run-status token s in "status" carries core.status.artifact_labels(s, ()): nothing for ok, failed for fail; a
status that leaves no artifact (rejected, error, ...) or an unknown token is rejected) and from a "note" whose first
word is SYNTHETIC or ASIMOV. --status (default none) is added to them, never replaces them; observed or
validated-in-scope with a sticky label carried is rejected. The input's own non-sticky label is never adopted. A fit
that does not pass adds failed. The output gives status_label (first of failed, synthetic, asimov, the other sticky
labels, unvalidated last; else the first given), status_labels (all) and not_observed (synthetic or asimov carried);
the shipped example is synthetic. --shape-fit writes no file, only stdout.
Outputs named by the contract (contracts/tool_contracts/calorimeter_resolution.json): status and method in every mode;
status is the echoed artifact label for --fit and --evaluate, and the run status (ok, failed, rejected) for
--shape-fit, whose labels are the further outputs status_label, status_labels and not_observed (with ok); --fit and
--evaluate write no status_label, status_labels or not_observed.
Exit codes: 0 ok (--shape-fit: the fit passes); 1 the computation failed or the input file's content is invalid
(JSON with ok false; --shape-fit: the full result whenever the fit does not pass, or input that is not JSON); 2 invalid
input: an argument, an input file that is missing or unreadable, or a --shape-fit specification outside what the tool
accepts (a threshold beyond its limit, an unknown key or model, a label rejected as above; JSON with error_kind
invalid-input on stdout, for --shape-fit also status rejected, status_label, status_labels and not_observed; the reason
on stderr).
Run: python3 <plugin root>/skills/hep-detector/scripts/calorimeter_resolution.py --fit <plugin root>/skills/hep-detector/assets/calorimeter-response.example.json
     python3 <plugin root>/skills/hep-detector/scripts/calorimeter_resolution.py --evaluate --stochastic 0.10 --noise 0.20 --constant 0.007 --energy 100
     python3 <plugin root>/skills/hep-detector/scripts/calorimeter_resolution.py --shape-fit <plugin root>/skills/hep-detector/assets/resolution-shape.example.json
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
import bisect
import json
import math
import os
import random
import re
import sys

STATUSES = ('failed', 'unvalidated', 'preliminary', 'synthetic', 'asimov', 'observed', 'user-supplied',
            'validated-in-scope', 'projection', 'outside-validated-range',
            'optimization-biased', 'component-unclosed', 'illustrative', 'provisional')  # contracts/vocab/core.json artifact_statuses


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input. Subparsers inherit it."""

    def error(self, message):
        print(json.dumps({'status': 'failed', 'ok': False, 'error_kind': 'invalid-input', 'error': message}, indent=2))
        self.print_usage(sys.stderr)
        self.exit(2, f'{self.prog}: error: {message}\n')


TERM_NAMES = ('stochastic', 'noise', 'constant')


def _finite_positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{name} must be a number')
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be finite and greater than zero')
    return float(value)


def _solve_3x3(matrix, rhs):
    """Gaussian elimination with partial pivoting on a 3x3 system."""
    augmented = [list(row) + [rhs[i]] for i, row in enumerate(matrix)]
    size = 3
    for column in range(size):
        pivot_row = max(range(column, size), key=lambda r: abs(augmented[r][column]))
        if abs(augmented[pivot_row][column]) < 1e-300:
            raise ValueError(
                'normal equations are singular - the input energies do not constrain '
                'three independent terms (need at least three distinct energies, '
                'ideally spanning a wide range)')
        augmented[column], augmented[pivot_row] = augmented[pivot_row], augmented[column]
        for row in range(column + 1, size):
            factor = augmented[row][column] / augmented[column][column]
            for col in range(column, size + 1):
                augmented[row][col] -= factor * augmented[column][col]
    solution = [0.0] * size
    for row in reversed(range(size)):
        total = augmented[row][size] - math.fsum(
            augmented[row][col] * solution[col] for col in range(row + 1, size))
        solution[row] = total / augmented[row][row]
    return solution


def _invert_3x3(matrix):
    """Inverse of a 3x3 matrix, one column per unit right-hand side."""
    columns = [_solve_3x3(matrix, [1.0 if row == column else 0.0 for row in range(3)])
               for column in range(3)]
    return [[columns[column][row] for column in range(3)] for row in range(3)]


def fit_resolution(points):
    """Least-squares fit of (sigma/E)^2 against the basis {1/E, 1/E^2, 1}.

    points: sequence of (energy_gev, relative_resolution) or
    (energy_gev, relative_resolution, uncertainty_of_relative_resolution); either all
    points carry an uncertainty or none does.
    Returns a dict with the squared coefficients, their square roots where real, any
    coefficient that came out negative, and the covariance of the squared coefficients.
    """
    if not isinstance(points, (list, tuple)):
        raise ValueError('points must be a list of [energy, resolution] or '
                         '[energy, resolution, uncertainty] entries')
    cleaned = []
    for index, point in enumerate(points):
        if not isinstance(point, (list, tuple)) or len(point) not in (2, 3):
            raise ValueError(f'point {index} must be a two-element [energy, resolution] pair '
                             'or a three-element [energy, resolution, uncertainty] triple')
        energy = _finite_positive(point[0], f'point {index} energy')
        resolution = _finite_positive(point[1], f'point {index} resolution')
        if resolution > 1.0:
            raise ValueError(f'point {index} resolution {resolution:g} > 1: sigma_E/E must be a fraction, '
                             'not a percentage')
        uncertainty = (_finite_positive(point[2], f'point {index} uncertainty')
                       if len(point) == 3 else None)
        cleaned.append((energy, resolution, uncertainty))

    weighted = cleaned and cleaned[0][2] is not None
    if any((p[2] is not None) != weighted for p in cleaned):
        raise ValueError('either every point carries an uncertainty or none does')
    if len({energy for energy, _, _ in cleaned}) < 3:
        raise ValueError('need at least three distinct energies to separate three terms')

    # Design row for each point: [1/E, 1/E^2, 1]; target y = (sigma/E)^2 with
    # uncertainty 2 r dr, so weight 1/(2 r dr)^2; without uncertainties dr is taken
    # proportional to r, weight 1/r^4 (the scale cancels: the covariance is scaled by chi2/ndof).
    rows = []
    for energy, _, _ in cleaned:
        inverse = 1.0 / energy
        rows.append((inverse, inverse * inverse, 1.0))
    targets = [resolution * resolution for _, resolution, _ in cleaned]
    variances = [(2.0 * r * dr) ** 2 if weighted else (r * r) ** 2 for _, r, dr in cleaned]
    numbers = [value for row in rows for value in row] + targets + variances
    if not all(math.isfinite(value) for value in numbers) or min(variances) <= 0.0:
        raise ValueError('an energy, resolution or uncertainty is too small or too large for '
                         'the normal equations to be represented in floating point')
    weights = [1.0 / variance for variance in variances]

    matrix = [[math.fsum(w * row[i] * row[j] for row, w in zip(rows, weights)) for j in range(3)]
              for i in range(3)]
    rhs = [math.fsum(w * row[i] * target for row, target, w in zip(rows, targets, weights))
           for i in range(3)]
    if not all(math.isfinite(v) for v in rhs + [x for line in matrix for x in line]):
        raise ValueError('the normal equations overflow for this energy range; rescale or '
                         'drop the extreme points')
    squared = _solve_3x3(matrix, rhs)

    negative = [name for name, value in zip(TERM_NAMES, squared) if value < 0]
    ndof = len(cleaned) - 3
    roots = [None if negative else math.sqrt(value) for value in squared]
    result = {
        'points': len(cleaned),
        'weighted': weighted,
        'weighting': 'input-uncertainties' if weighted else 'constant-relative',
        'ndof': ndof,
        'energy_range_gev': [min(e for e, _, _ in cleaned), max(e for e, _, _ in cleaned)],
        'stochastic_squared': squared[0],
        'noise_squared': squared[1],
        'constant_squared': squared[2],
        'stochastic': roots[0],
        'noise': roots[1],
        'constant': roots[2],
        'negative_squared_terms': negative,
    }
    residuals = [
        target - (squared[0] * row[0] + squared[1] * row[1] + squared[2])
        for row, target in zip(rows, targets)
    ]
    result['max_abs_residual_in_squared_resolution'] = max(abs(r) for r in residuals)
    chi2 = math.fsum(w * r * r for w, r in zip(weights, residuals))

    warnings = []
    if negative:
        warnings.append(
            f'squared coefficients fitted negative ({", ".join(negative)}): the three terms are not '
            'separated by this input (too few energies, too narrow a range, or scatter larger than the term '
            'being fitted); no term is reported')
    inverse_normal = _invert_3x3(matrix)
    if weighted:
        result['chi2'] = chi2
        covariance = inverse_normal
        result['covariance_source'] = 'inverse weighted normal matrix (input uncertainties)'
    elif ndof > 0:
        scale = chi2 / ndof
        covariance = [[scale * value for value in line] for line in inverse_normal]
        result['covariance_source'] = ('inverse normal matrix scaled by the residual variance '
                                       '(no input uncertainties)')
    else:
        covariance = None
        result['covariance_source'] = None
    if ndof == 0:
        warnings.append('three points for three parameters: zero degrees of freedom, so the '
                        'fit interpolates exactly and gives no goodness of fit'
                        + ('' if weighted else ' and no scatter-based covariance'))
    result['covariance_parameters'] = ['stochastic_squared', 'noise_squared', 'constant_squared']
    result['covariance_squared_terms'] = covariance
    result['warnings'] = warnings
    return result


def evaluate(stochastic, noise, constant, energy_gev, valid_range=None):
    """Relative resolution and per-term breakdown at one energy.

    valid_range: optional (low, high) energy range the coefficients were fitted over;
    the result then says whether energy_gev is an extrapolation (None when unknown).
    """
    for value, name in ((stochastic, 'stochastic'), (noise, 'noise'), (constant, 'constant')):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f'{name} term must be finite and nonnegative')
    energy_gev = _finite_positive(energy_gev, 'energy')
    noise_over_energy = noise / energy_gev
    terms = {
        'stochastic': stochastic * stochastic / energy_gev,
        'noise': noise_over_energy * noise_over_energy,
        'constant': constant * constant,
    }
    total_squared = math.fsum(terms.values()) if all(map(math.isfinite, terms.values())) else math.inf
    if not math.isfinite(total_squared) or not math.isfinite(math.sqrt(total_squared) * energy_gev):
        raise ValueError('the resolution overflows at this energy; the energy is outside any '
                         'range where the three-term model applies')
    extrapolated = None
    if valid_range is not None:
        low, high = valid_range
        extrapolated = not low <= energy_gev <= high
    return {
        'energy_gev': energy_gev,
        'relative_resolution': math.sqrt(total_squared),
        'absolute_resolution_gev': math.sqrt(total_squared) * energy_gev,
        'term_contributions_squared': terms,
        'dominant_term': None if total_squared == 0 else max(terms, key=terms.get),
        'extrapolated': extrapolated,
    }


def crossover_energies(stochastic, noise, constant):
    """Energies at which pairs of terms contribute equally. None where undefined."""
    crossings = {}
    crossings['noise_equals_stochastic_gev'] = (
        noise * noise / (stochastic * stochastic) if stochastic > 0 and noise > 0 else None)
    crossings['stochastic_equals_constant_gev'] = (
        stochastic * stochastic / (constant * constant) if constant > 0 and stochastic > 0 else None)
    crossings['noise_equals_constant_gev'] = (
        noise / constant if constant > 0 and noise > 0 else None)
    return crossings


# ----------------------------------------------------------------------------------------- shape fits (--shape-fit)
# Line shapes of resolution-shape-models.md (Relations), fitted as their Tool hooks say. Conventions, written down
# before the first run: t = (x - mu) / sigma; a low-side tail beyond the join at t = -alpha is, with s = -alpha - t
# the distance beyond the join, exp(-alpha^2/2) (1 + alpha s / n)^(-n) (Das, arXiv:1603.08591, eq. 1, rewritten) or
# exp(-k^2/2 - k s) (eq. 2; eq. 3 on both sides); a high-side tail is the mirror image t -> -t with alpha > 0
# (arXiv:2012.06888, eq. 4 for both sides). The fit is an extended binned likelihood on the goodness-of-fit bins, so
# its minimum is the saturated-model likelihood ratio; weighted bins enter as effective counts sum_w / s with
# s = sum_w2 / sum_w.

SQRT2 = math.sqrt(2.0)
SQRT2PI = math.sqrt(2.0 * math.pi)
SQRT_HALF_PI = math.sqrt(math.pi / 2.0)
P68 = 0.6826894921370859
Q16, Q84 = 0.15865525393145707, 0.84134474606854293
SHAPE_MODELS = ('gauss', 'cb_low', 'cb_high', 'dscb', 'gaussexp', 'expgaussexp', 'gauss_plus_const',
                'gauss_late_tail_const')
THRESHOLD_DEFAULTS = {'gof_p_min': 0.05, 'tail_rel_unc_max': 0.5, 'n_max': 50.0, 'min_entries': 100.0,
                      'min_tail_entries': 10.0, 'k_tail': 3.0}
MINIMIZER_DEFAULTS = {'strategy': 'damped-newton', 'edm_tol': 1e-5, 'max_iter': 60, 'max_calls': 100000}
N_GRID_DEFAULT = (2.0, 3.0, 5.0, 10.0, 20.0, 50.0)
BOOTSTRAP_DEFAULTS = {'replicas': 50, 'seed': 20261123}
STATISTIC = 'saturated-poisson-lr'
SLOPE_TEST = 'linear-slope-zero'
MODE_ESTIMATOR = 'half-sample mode (weighted, recursive shortest half; bin centres for a histogram)'
SPEC_KEYS = {'format', 'status', 'unit', 'sample', 'histogram', 'model', 'g_late', 'r_1', 'fixed', 'fixed_sources',
             'start', 'bounds', 'fit_range', 'alternatives', 'gof', 'minimizer', 'n_scan', 'n_grid', 'slope_test',
             'thresholds', 'floor', 'bootstrap', 'note', 'status_label', 'status_labels'}
PASS_BLOCKERS = ('shape_mismatch', 'insufficient_entries', 'fit_failed', 'tail_unconstrained')
PENALTY = 1e8


class ShapeInputError(ValueError):
    """A --shape-fit specification the tool refuses: exit 2, invalid input."""


class _CallLimit(Exception):
    """The minimizer reached the call limit (minimizer.max_calls)."""


def _snum(value, name, low=None, high=None, low_open=False, high_open=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ShapeInputError(f'{name} must be a finite number')
    value = float(value)
    if low is not None and (value < low or (low_open and value == low)):
        raise ShapeInputError(f'{name} = {value:g} must be {">" if low_open else ">="} {low:g}')
    if high is not None and (value > high or (high_open and value == high)):
        raise ShapeInputError(f'{name} = {value:g} must be {"<" if high_open else "<="} {high:g}')
    return value


def _sint(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ShapeInputError(f'{name} must be an integer from {low} to {high}')
    return value


def _range(value, name):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ShapeInputError(f'{name} must be [low, high]')
    low, high = (_snum(v, name) for v in value)
    if not low < high:
        raise ShapeInputError(f'{name}: low must be below high')
    return low, high


def _gauss_int(a, b):
    """Integral of exp(-t^2/2) over [a, b] (infinite ends allowed), using erfc in either tail."""
    if b <= a:
        return 0.0
    if a >= 0.0:
        return SQRT_HALF_PI * (math.erfc(a / SQRT2) - math.erfc(b / SQRT2))
    if b <= 0.0:
        return SQRT_HALF_PI * (math.erfc(-b / SQRT2) - math.erfc(-a / SQRT2))
    return SQRT_HALF_PI * (math.erf(b / SQRT2) - math.erf(a / SQRT2))


def _tail_int(kind, a, n, s1, s2):
    """Integral over s in [s1, s2] (0 <= s1 <= s2, s2 may be inf) of a tail beyond its join at |t| = a."""
    if s2 <= s1:
        return 0.0
    e = math.exp(-0.5 * a * a)
    if kind == 'power':
        c = a / n

        def anti(s):
            return 0.0 if math.isinf(s) else (1.0 + c * s) ** (1.0 - n)
        return e / (c * (n - 1.0)) * (anti(s1) - anti(s2))

    def anti_exp(s):
        return 0.0 if math.isinf(s) else math.exp(-a * s)
    return e / a * (anti_exp(s1) - anti_exp(s2))


def _tail_density(kind, a, n, s):
    e = math.exp(-0.5 * a * a)
    return e * (1.0 + a * s / n) ** (-n) if kind == 'power' else e * math.exp(-a * s)


def _tail_moments(kind, a, n):
    """(S0, S1, S2): integrals of s^m times the tail over s >= 0; None where a moment diverges (power n <= m + 1)."""
    e = math.exp(-0.5 * a * a)
    if kind == 'exp':
        return e / a, e / a ** 2, 2.0 * e / a ** 3
    c = a / n
    s0 = e / (c * (n - 1.0))
    s1 = e / (c ** 2 * (n - 1.0) * (n - 2.0)) if n > 2 else None
    s2 = 2.0 * e / (c ** 3 * (n - 1.0) * (n - 2.0) * (n - 3.0)) if n > 3 else None
    return s0, s1, s2


def _cb_int(low, high, t1, t2):
    """Integral over [t1, t2] of the Gaussian core with optional tails: low, high are (kind, a, n) or None."""
    if t2 <= t1:
        return 0.0
    a_low = low[1] if low else math.inf
    a_high = high[1] if high else math.inf
    total = 0.0
    if low and t1 < -a_low:
        total += _tail_int(low[0], a_low, low[2], -a_low - min(t2, -a_low), -a_low - t1)
    c1, c2 = max(t1, -a_low), min(t2, a_high)
    if c2 > c1:
        total += _gauss_int(c1, c2)
    if high and t2 > a_high:
        total += _tail_int(high[0], a_high, high[2], max(t1, a_high) - a_high, t2 - a_high)
    return total


def _cb_density(low, high, t):
    if low and t < -low[1]:
        return _tail_density(low[0], low[1], low[2], -low[1] - t)
    if high and t > high[1]:
        return _tail_density(high[0], high[1], high[2], t - high[1])
    return math.exp(-0.5 * t * t)


class _CBFamily:
    """Gaussian core with optional low and high tails (power: Crystal Ball, exponential: GaussExp), optional flat term."""

    def __init__(self, name, low=None, high=None, flat=False):
        self.name, self.low, self.high = name, low, high
        self.names = ['N_s', 'mu', 'sigma']
        self.kinds = {'N_s': 'yield', 'mu': 'location', 'sigma': 'width'}
        self.tail_names, self.power_names, self.sides = [], [], []
        for side, spec in (('low', low), ('high', high)):
            if spec:
                self.sides.append(side)
                for par in spec[1:]:
                    if par:
                        self.names.append(par)
                        self.kinds[par] = 'shape'
                        self.tail_names.append(par)
                if spec[2]:
                    self.power_names.append(spec[2])
        self.flat = 'c' if flat else None
        if flat:
            self.names.append('c')
            self.kinds['c'] = 'density'
        self.width = 'sigma'

    def prepare(self, scale):
        return self

    def _tails(self, p):
        low = (self.low[0], p[self.low[1]], p[self.low[2]] if self.low[2] else None) if self.low else None
        high = (self.high[0], p[self.high[1]], p[self.high[2]] if self.high[2] else None) if self.high else None
        return low, high

    def valid(self, p):
        if not (p['sigma'] > 0 and p['N_s'] >= 0) or (self.flat and p['c'] < 0):
            return False
        return all(p[a] > 0 for a in self.tail_names if a not in self.power_names) and \
            all(p[n] > 1 for n in self.power_names)

    def fractions(self, p, edges):
        low, high = self._tails(p)
        ts = [(e - p['mu']) / p['sigma'] for e in edges]
        total = _cb_int(low, high, -math.inf, math.inf)
        return [_cb_int(low, high, ts[i], ts[i + 1]) / total for i in range(len(ts) - 1)]

    def density(self, p, x):
        low, high = self._tails(p)
        return _cb_density(low, high, (x - p['mu']) / p['sigma']) / (_cb_int(low, high, -math.inf, math.inf) * p['sigma'])

    def joins(self, p):
        out = []
        if self.low:
            out.append(('low', p['mu'] - p[self.low[1]] * p['sigma']))
        if self.high:
            out.append(('high', p['mu'] + p[self.high[1]] * p['sigma']))
        return out

    def mode(self, p):
        return p['mu']

    def std(self, p):
        """Standard deviation of the line shape (no flat term), None where it is infinite."""
        if self.flat:
            return None
        low, high = self._tails(p)
        a_low = low[1] if low else math.inf
        a_high = high[1] if high else math.inf
        m0 = _gauss_int(-a_low, a_high)
        ea = 0.0 if math.isinf(a_low) else math.exp(-0.5 * a_low * a_low)
        eb = 0.0 if math.isinf(a_high) else math.exp(-0.5 * a_high * a_high)
        m1 = ea - eb
        m2 = (0.0 if math.isinf(a_low) else -a_low * ea) - (0.0 if math.isinf(a_high) else a_high * eb) + m0
        for spec, sign in ((low, -1.0), (high, 1.0)):
            if not spec:
                continue
            s0, s1, s2 = _tail_moments(*spec)
            if s1 is None or s2 is None:
                return None
            a = spec[1]  # t = sign (a + s)
            m0 += s0
            m1 += sign * (a * s0 + s1)
            m2 += a * a * s0 + 2.0 * a * s1 + s2
        var = m2 / m0 - (m1 / m0) ** 2
        return math.sqrt(var) * p['sigma'] if var > 0 else None


class _LateTail:
    """gauss_late_tail_const: half Gaussian (r < 0), cubic join (0 <= r < r_1), g_late (r >= r_1), flat c_r."""

    def __init__(self, g_late, r_1):
        self.name = 'gauss_late_tail_const'
        if not isinstance(g_late, dict) or g_late.get('kind') not in ('exponential', 'table'):
            raise ShapeInputError('gauss_late_tail_const needs g_late {"kind": "exponential"} or '
                                  '{"kind": "table", "edges": [...], "density": [...]} (no user code is run)')
        self.g_kind = g_late['kind']
        self.r_1_input = None if r_1 is None else _snum(r_1, 'r_1', 0.0, low_open=True)
        self.names = ['N_s', 'mu', 'sigma_g'] + (['tau'] if self.g_kind == 'exponential' else []) + ['c_r']
        self.kinds = {'N_s': 'yield', 'mu': 'location', 'sigma_g': 'width', 'tau': 'width', 'c_r': 'density'}
        self.tail_names = ['tau'] if self.g_kind == 'exponential' else []
        self.power_names, self.sides, self.flat, self.width = [], ['high'], 'c_r', 'sigma_g'
        if self.g_kind == 'table':
            edges, dens = g_late.get('edges'), g_late.get('density')
            if not isinstance(edges, list) or not isinstance(dens, list) or len(edges) != len(dens) + 1 or len(dens) < 1:
                raise ShapeInputError('g_late table: edges (n+1) and density (n) lists')
            edges = [_snum(e, 'g_late edge', 0.0) for e in edges]
            dens = [_snum(d, 'g_late density', 0.0) for d in dens]
            if any(b <= a for a, b in zip(edges, edges[1:])) or not sum(dens) > 0:
                raise ShapeInputError('g_late table: edges strictly increasing, density not all zero')
            self.table_input = (edges, dens)

    def prepare(self, scale):
        """Internal units: r in units of the sample's central sigma_68."""
        self.r_1 = None if self.r_1_input is None else self.r_1_input / scale
        if self.g_kind == 'table':
            edges = [e / scale for e in self.table_input[0]]
            mass = [d * (b - a) for d, a, b in zip(self.table_input[1], edges, edges[1:])]
            total = sum(mass)
            self.t_edges = edges
            self.t_dens = [m / total / (b - a) for m, a, b in zip(mass, edges, edges[1:])]
            self.t_cum = [0.0]
            for m in mass:
                self.t_cum.append(self.t_cum[-1] + m / total)
        return self

    def _g(self, p, r):
        if self.g_kind == 'exponential':
            return math.exp(-r / p['tau']) / p['tau'] if r >= 0 else 0.0
        k = bisect.bisect_right(self.t_edges, r) - 1
        return self.t_dens[k] if 0 <= k < len(self.t_dens) else 0.0

    def _gcdf(self, p, r):
        if self.g_kind == 'exponential':
            return 0.0 if r <= 0 else (1.0 if math.isinf(r) else 1.0 - math.exp(-r / p['tau']))
        if r <= self.t_edges[0]:
            return 0.0
        if r >= self.t_edges[-1]:
            return 1.0
        k = bisect.bisect_right(self.t_edges, r) - 1
        return self.t_cum[k] + self.t_dens[k] * (r - self.t_edges[k])

    def _parts(self, p):
        sg = p['sigma_g']
        r1 = self.r_1 if self.r_1 is not None else SQRT2PI * sg
        g1 = self._g(p, r1)
        g1p = -g1 / p['tau'] if self.g_kind == 'exponential' else 0.0
        big_g1 = self._gcdf(p, r1)
        ng = (big_g1 - 0.5 * g1 * r1 + g1p * r1 * r1 / 12.0) / (sg * SQRT_HALF_PI + 0.5 * r1)
        a3 = (2.0 * (ng - g1) + g1p * r1) / r1 ** 3
        a2 = (g1p - 3.0 * a3 * r1 * r1) / (2.0 * r1)
        return sg, r1, ng, a2, a3

    def valid(self, p):
        if not (p['sigma_g'] > 0 and p['N_s'] >= 0 and p['c_r'] >= 0) or (self.g_kind == 'exponential' and not p['tau'] > 0):
            return False
        sg, r1, ng, a2, a3 = self._parts(p)
        if not ng > 0:
            return False
        checks = [0.0, r1]
        if a3 != 0:
            r_star = -2.0 * a2 / (3.0 * a3)
            if 0 < r_star < r1:
                checks.append(r_star)
        return all(ng + a2 * r * r + a3 * r ** 3 >= 0 for r in checks)

    def _int_r(self, p, parts, ra, rb):
        sg, r1, ng, a2, a3 = parts
        total = 0.0
        if ra < 0:
            total += ng * sg * _gauss_int(ra / sg, min(rb, 0.0) / sg)
        a, b = max(ra, 0.0), min(rb, r1)
        if b > a:
            def anti(r):
                return ng * r + a2 * r ** 3 / 3.0 + a3 * r ** 4 / 4.0
            total += anti(b) - anti(a)
        a, b = max(ra, r1), rb
        if b > a:
            total += self._gcdf(p, b) - self._gcdf(p, a)
        return total

    def fractions(self, p, edges):
        parts = self._parts(p)
        rs = [e - p['mu'] for e in edges]
        return [self._int_r(p, parts, rs[i], rs[i + 1]) for i in range(len(rs) - 1)]

    def density(self, p, x):
        sg, r1, ng, a2, a3 = self._parts(p)
        r = x - p['mu']
        if r < 0:
            return ng * math.exp(-0.5 * (r / sg) ** 2)
        if r < r1:
            return ng + a2 * r * r + a3 * r ** 3
        return self._g(p, r)

    def joins(self, p):
        return [('high', p['mu'] + self._parts(p)[1])]

    def mode(self, p):
        sg, r1, _, _, _ = self._parts(p)
        reach = r1 + (10.0 * p['tau'] if self.g_kind == 'exponential' else self.t_edges[-1])
        grid = [p['mu'] - 3.0 * sg + (reach + 3.0 * sg) * i / 4000.0 for i in range(4001)]
        return max(grid, key=lambda x: self.density(p, x))

    def std(self, p):
        return None  # a flat term: the standard deviation depends on the fit range


def _make_model(name, spec):
    if name == 'gauss':
        return _CBFamily(name)
    if name == 'cb_low':
        return _CBFamily(name, low=('power', 'alpha', 'n'))
    if name == 'cb_high':
        return _CBFamily(name, high=('power', 'alpha', 'n'))
    if name == 'dscb':
        return _CBFamily(name, low=('power', 'alpha_L', 'n_L'), high=('power', 'alpha_R', 'n_R'))
    if name == 'gaussexp':
        return _CBFamily(name, low=('exp', 'k', None))
    if name == 'expgaussexp':
        return _CBFamily(name, low=('exp', 'k_L', None), high=('exp', 'k_H', None))
    if name == 'gauss_plus_const':
        return _CBFamily(name, flat=True)
    if name == 'gauss_late_tail_const':
        return _LateTail(spec.get('g_late'), spec.get('r_1'))
    raise ShapeInputError(f'model must be one of {list(SHAPE_MODELS)}, got {name!r}')


# ------------------------------------------------------------------------------------------ entries and widths
class _Entries:
    """A weighted sample (sorted values and weights) or a histogram (edges, sum of weights, sum of squared weights)."""

    def __init__(self, block, name):
        if not isinstance(block, dict):
            raise ShapeInputError(f'{name} must be an object')
        if 'values' in block:
            self.kind = 'sample'
            values = block['values']
            if not isinstance(values, list) or len(values) < 2:
                raise ShapeInputError(f'{name}.values must be a list of at least two numbers')
            weights = block.get('weights')
            if weights is None:
                weights = [1.0] * len(values)
            if not isinstance(weights, list) or len(weights) != len(values):
                raise ShapeInputError(f'{name}.weights must match values in length')
            pairs = sorted((_snum(v, f'{name} value'), _snum(w, f'{name} weight', 0.0)) for v, w in zip(values, weights))
            self.xs = [v for v, _ in pairs]
            self.ws = [w for _, w in pairs]
            self.cw, self.cw2 = [0.0], [0.0]
            for w in self.ws:
                self.cw.append(self.cw[-1] + w)
                self.cw2.append(self.cw2[-1] + w * w)
            self.lo, self.hi = self.xs[0], self.xs[-1]
        elif 'edges' in block:
            self.kind = 'histogram'
            edges, counts = block.get('edges'), block.get('counts')
            if not isinstance(edges, list) or not isinstance(counts, list) or len(edges) != len(counts) + 1 or not counts:
                raise ShapeInputError(f'{name}: edges (n+1) and counts (n) lists')
            self.edges = [_snum(e, f'{name} edge') for e in edges]
            if any(b <= a for a, b in zip(self.edges, self.edges[1:])):
                raise ShapeInputError(f'{name}: edges must increase strictly')
            self.sumw = [_snum(c, f'{name} count', 0.0) for c in counts]
            sumw2 = block.get('sumw2')
            if sumw2 is None:
                self.sumw2 = list(self.sumw)
            elif not isinstance(sumw2, list) or len(sumw2) != len(counts):
                raise ShapeInputError(f'{name}.sumw2 must match counts in length')
            else:
                self.sumw2 = [_snum(c, f'{name} sumw2', 0.0) for c in sumw2]
            if any((w > 0) != (w2 > 0) for w, w2 in zip(self.sumw, self.sumw2)):
                raise ShapeInputError(f'{name}: a bin with weight needs sumw2 > 0 and an empty bin sumw2 = 0')
            self.index = {e: i for i, e in enumerate(self.edges)}
            self.lo, self.hi = self.edges[0], self.edges[-1]
        else:
            raise ShapeInputError(f'{name} needs "values" (a sample) or "edges" and "counts" (a histogram)')
        total, total2 = self.window(self.lo, self.hi)
        if not total > 0:
            raise ShapeInputError(f'{name} has no weight')

    def window(self, a, b):
        """(sum_w, sum_w2) of the entries in [a, b] (histogram: the bins wholly inside)."""
        if self.kind == 'sample':
            i, j = bisect.bisect_left(self.xs, a), bisect.bisect_right(self.xs, b)
            return self.cw[j] - self.cw[i], self.cw2[j] - self.cw2[i]
        tol = 1e-9 * (self.hi - self.lo)
        sw = sw2 = 0.0
        for k in range(len(self.sumw)):
            if self.edges[k] >= a - tol and self.edges[k + 1] <= b + tol:
                sw += self.sumw[k]
                sw2 += self.sumw2[k]
        return sw, sw2

    def sums(self, edges):
        """Per-bin (sum_w, sum_w2) on edges (a histogram's edges must be its own); the last bin is closed."""
        if self.kind == 'sample':
            idx = [bisect.bisect_left(self.xs, e) for e in edges[:-1]] + [bisect.bisect_right(self.xs, edges[-1])]
            return ([self.cw[j] - self.cw[i] for i, j in zip(idx, idx[1:])],
                    [self.cw2[j] - self.cw2[i] for i, j in zip(idx, idx[1:])])
        idx = [self.index[e] for e in edges]
        return ([sum(self.sumw[i:j]) for i, j in zip(idx, idx[1:])], [sum(self.sumw2[i:j]) for i, j in zip(idx, idx[1:])])

    def restrict(self, a, b):
        """The entries in [a, b] (a histogram: the bins wholly inside)."""
        clone = object.__new__(_Entries)
        clone.kind = self.kind
        if self.kind == 'sample':
            i, j = bisect.bisect_left(self.xs, a), bisect.bisect_right(self.xs, b)
            if j - i < 2:
                raise ShapeInputError('fewer than two entries in the fit range')
            clone.xs, clone.ws = self.xs[i:j], self.ws[i:j]
            clone.cw = [c - self.cw[i] for c in self.cw[i:j + 1]]
            clone.cw2 = [c - self.cw2[i] for c in self.cw2[i:j + 1]]
            clone.lo, clone.hi = clone.xs[0], clone.xs[-1]
        else:
            tol = 1e-9 * (self.hi - self.lo)
            inside = [k for k in range(len(self.sumw)) if self.edges[k] >= a - tol and self.edges[k + 1] <= b + tol]
            if not inside:
                raise ShapeInputError('the fit range holds no whole histogram bin')
            clone.edges = self.edges[inside[0]:inside[-1] + 2]
            clone.sumw = self.sumw[inside[0]:inside[-1] + 1]
            clone.sumw2 = self.sumw2[inside[0]:inside[-1] + 1]
            clone.index = {e: i for i, e in enumerate(clone.edges)}
            clone.lo, clone.hi = clone.edges[0], clone.edges[-1]
        if not clone.window(clone.lo, clone.hi)[0] > 0:
            raise ShapeInputError('no weight in the fit range')
        return clone

    def pairs(self):
        if self.kind == 'sample':
            return list(zip(self.xs, self.ws))
        return [(0.5 * (a + b), w) for a, b, w in zip(self.edges, self.edges[1:], self.sumw) if w > 0]

    def resample(self, rng, poisson_draw):
        """A bootstrap replica: entries drawn with replacement (sample), or per-bin Poisson effective counts (histogram)."""
        clone = object.__new__(_Entries)
        clone.kind, clone.lo, clone.hi = self.kind, self.lo, self.hi
        if self.kind == 'sample':
            n = len(self.xs)
            picks = sorted(rng.randrange(n) for _ in range(n))
            clone.xs = [self.xs[i] for i in picks]
            clone.ws = [self.ws[i] for i in picks]
            clone.cw, clone.cw2 = [0.0], [0.0]
            for w in clone.ws:
                clone.cw.append(clone.cw[-1] + w)
                clone.cw2.append(clone.cw2[-1] + w * w)
        else:
            clone.edges, clone.index = self.edges, self.index
            clone.sumw, clone.sumw2 = [], []
            for w, w2 in zip(self.sumw, self.sumw2):
                s = w2 / w if w > 0 else 1.0
                k = poisson_draw(rng, w / s) if w > 0 else 0
                clone.sumw.append(k * s)
                clone.sumw2.append(k * s * s)
        return clone


def _neff(sw, sw2):
    return sw * sw / sw2 if sw2 > 0 else 0.0


def _wquantile(pairs, q):
    """Weighted quantile of sorted (value, weight) pairs, interpolating between midpoints of the cumulative weight
    (the convention of build_response.py, re-implemented here)."""
    total = sum(w for _, w in pairs)
    acc, mids = 0.0, []
    for _, w in pairs:
        mids.append((acc + 0.5 * w) / total)
        acc += w
    k = bisect.bisect_left(mids, q)
    if k == 0:
        return pairs[0][0]
    if k >= len(pairs):
        return pairs[-1][0]
    f = (q - mids[k - 1]) / (mids[k] - mids[k - 1])
    return pairs[k - 1][0] + f * (pairs[k][0] - pairs[k - 1][0])


def _half_sample_mode(pairs):
    xs = [x for x, w in pairs if w > 0]
    ws = [w for _, w in pairs if w > 0]
    while len(xs) > 3:
        target = 0.5 * sum(ws)
        best, j, acc = None, 0, 0.0
        for i in range(len(xs)):
            while j < len(xs) and acc < target:
                acc += ws[j]
                j += 1
            if acc < target:
                break
            if best is None or xs[j - 1] - xs[i] < best[0]:
                best = (xs[j - 1] - xs[i], i, j)
            acc -= ws[i]
        if best[2] - best[1] >= len(xs):
            break
        xs, ws = xs[best[1]:best[2]], ws[best[1]:best[2]]
    if len(xs) == 3:
        if xs[1] - xs[0] < xs[2] - xs[1]:
            xs, ws = xs[:2], ws[:2]
        elif xs[1] - xs[0] > xs[2] - xs[1]:
            xs, ws = xs[1:], ws[1:]
        else:
            return xs[1]
    return sum(x * w for x, w in zip(xs, ws)) / sum(ws)


def _sample_widths(pairs, k_tail):
    """Median, central sigma_68 (q84 - q16)/2, smallest and mode-symmetric 68.27% half-widths, tail fraction."""
    total = sum(w for _, w in pairs)
    target = P68 * total * (1.0 - 1e-12)
    med = _wquantile(pairs, 0.5)
    central = 0.5 * (_wquantile(pairs, Q84) - _wquantile(pairs, Q16))
    xs = [x for x, _ in pairs]
    ws = [w for _, w in pairs]
    best, j, acc = math.inf, 0, 0.0
    for i in range(len(xs)):
        while j < len(xs) and acc < target:
            acc += ws[j]
            j += 1
        if acc < target:
            break
        best = min(best, xs[j - 1] - xs[i])
        acc -= ws[i]
    mode = _half_sample_mode(pairs)
    acc, symmetric = 0.0, None
    for d, w in sorted((abs(x - mode), w) for x, w in pairs):
        acc += w
        if acc >= target:
            symmetric = d
            break
    tail = sum(w for x, w in pairs if abs(x - med) > k_tail * central) / total if central > 0 else None
    return {'median': med, 'central': central, 'smallest': 0.5 * best, 'symmetric': symmetric, 'mode': mode,
            'tail_fraction': tail}


def _hist_widths(distribution, k_tail):
    """The same widths from a histogram, its cumulative weight interpolated linearly inside each bin."""
    edges, w = distribution.edges, distribution.sumw
    cum = [0.0]
    for v in w:
        cum.append(cum[-1] + v)
    total = cum[-1]

    def cdf(x):
        if x <= edges[0]:
            return 0.0
        if x >= edges[-1]:
            return 1.0
        k = bisect.bisect_right(edges, x) - 1
        return (cum[k] + w[k] * (x - edges[k]) / (edges[k + 1] - edges[k])) / total

    def quantile(q):
        target = q * total
        k = min(max(bisect.bisect_left(cum, target) - 1, 0), len(w) - 1)
        while k < len(w) - 1 and w[k] == 0:
            k += 1
        return edges[k] + (edges[k + 1] - edges[k]) * ((target - cum[k]) / w[k] if w[k] > 0 else 0.0)

    med = quantile(0.5)
    central = 0.5 * (quantile(Q84) - quantile(Q16))
    best = math.inf
    for e in edges:
        f = cdf(e)
        if f + P68 <= 1.0:
            best = min(best, quantile(f + P68) - e)
        if f - P68 >= 0.0:
            best = min(best, e - quantile(f - P68))
    mode = _half_sample_mode(distribution.pairs())
    lo, hi = 0.0, edges[-1] - edges[0]
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if cdf(mode + mid) - cdf(mode - mid) >= P68:
            hi = mid
        else:
            lo = mid
    tail = (cdf(med - k_tail * central) + 1.0 - cdf(med + k_tail * central)) if central > 0 else None
    return {'median': med, 'central': central, 'smallest': 0.5 * best, 'symmetric': hi, 'mode': mode,
            'tail_fraction': tail}


def _widths(distribution, k_tail):
    return _sample_widths(distribution.pairs(), k_tail) if distribution.kind == 'sample' else _hist_widths(distribution, k_tail)


# ------------------------------------------------------------------------------------------------- binning and fit
def _fit_bins(distribution, lo, hi, width, joins, min_bin):
    """Bins fixed before the fit: a grid of at most `width` over [lo, hi] (a histogram's own bins), an edge at each
    pre-fit join, merged left to right to at least `min_bin` effective entries without crossing a join edge."""
    if distribution.kind == 'sample':
        nb = max(1, int(math.ceil((hi - lo) / width - 1e-9)))
        grid = [lo + (hi - lo) * i / nb for i in range(nb + 1)]
        grid[-1] = hi
        cuts = []
        for x in joins:
            if lo < x < hi and min(abs(x - g) for g in grid) > 1e-9 * (hi - lo):
                bisect.insort(grid, x)
            if lo < x < hi:
                cuts.append(min(grid, key=lambda g: abs(g - x)))
    else:
        tol = 1e-9 * (distribution.hi - distribution.lo)
        grid = [e for e in distribution.edges if lo - tol <= e <= hi + tol]
        if len(grid) < 2:
            raise ShapeInputError('the fit range holds no whole histogram bin')
        cuts = [min(grid, key=lambda g: abs(g - x)) for x in joins if grid[0] < x < grid[-1]]
    sw, sw2 = distribution.sums(grid)
    cut_set = set(cuts)
    groups, current = [], None  # each group: [start edge index, end edge index, sw, sw2, region]
    region = 0
    for i in range(len(sw)):
        if current is None:
            current = [i, i + 1, 0.0, 0.0, region]
        current[1] = i + 1
        current[2] += sw[i]
        current[3] += sw2[i]
        boundary = grid[i + 1] in cut_set or i == len(sw) - 1
        if _neff(current[2], current[3]) >= min_bin and not boundary:
            groups.append(current)
            current = None
        elif boundary:
            if _neff(current[2], current[3]) < min_bin and groups and groups[-1][4] == region:
                last = groups[-1]
                last[1], last[2], last[3] = current[1], last[2] + current[2], last[3] + current[3]
            else:
                groups.append(current)
            current = None
            region += 1
    edges = [grid[g[0]] for g in groups] + [grid[groups[-1][1]]]
    return edges, [g[2] for g in groups], [g[3] for g in groups]


def _dev(n, nu):
    """Half the saturated-model Poisson deviance of one bin: nu - n + n ln(n / nu)."""
    if nu <= 0:
        return 0.0 if n <= 0 and nu == 0 else math.inf
    if n <= 0:
        return nu
    return nu - n + n * math.log(n / nu)


FLOOR_RELEASES = 3   # times a flat term that rests on a bound beside its minimum is released


class _Problem:
    """Binned extended likelihood in internal units (x in units of the sample's central sigma_68 about its median)."""

    def __init__(self, model, edges, sumw, sumw2, bounds, w_all, constraint=None):
        self.model, self.edges, self.bounds, self.constraint, self.w_all = model, edges, bounds, constraint, w_all
        tot, tot2 = sum(sumw), sum(sumw2)
        s_global = tot2 / tot if tot > 0 else 1.0
        self.scale = [w2 / w if w > 0 else s_global for w, w2 in zip(sumw, sumw2)]
        self.counts = [w / s for w, s in zip(sumw, self.scale)]
        self.widths = [b - a for a, b in zip(edges, edges[1:])]

    def nu(self, p):
        frac = self.model.fractions(p, self.edges)
        flat = p[self.model.flat] if self.model.flat else 0.0
        return [self.w_all * (p['N_s'] * f + flat * w) for f, w in zip(frac, self.widths)]

    def devs(self, p):
        return [_dev(n, nu / s) for n, nu, s in zip(self.counts, self.nu(p), self.scale)]

    def objective(self, p):
        try:
            if not self.model.valid(p):
                return math.inf
            total = math.fsum(self.devs(p))
        except (ValueError, OverflowError, ZeroDivisionError):
            return math.inf
        if self.constraint:
            name, c0, sc = self.constraint
            total += 0.5 * ((p[name] - c0) / sc) ** 2
        return total if math.isfinite(total) else math.inf

    def flat_minimum(self, p):
        """Minimum of the objective in the flat term within its bounds, the other parameters held at p: (value, decrease of
        the objective from the bound where p holds it). The objective is convex in the flat term, so the sign of its
        derivative locates the minimum; a derivative that points into the range is not lost to a step."""
        key = self.model.flat
        lo, hi = self.bounds[key]
        peak = self.nu(dict(p, **{key: 0.0}))
        unit = [self.w_all * w for w in self.widths]

        def slope(c):
            total = 0.0
            for n, nu, u, s in zip(self.counts, peak, unit, self.scale):
                mean = nu + c * u
                if n > 0 and not mean > 0:
                    return -math.inf
                total += u / s * (1.0 - (n * s / mean if n > 0 else 0.0))
            if self.constraint and self.constraint[0] == key:
                total += (c - self.constraint[1]) / self.constraint[2] ** 2
            return total
        if slope(lo) >= 0:
            best = lo
        elif slope(hi) <= 0:
            best = hi
        else:
            a, b = lo, hi
            for _ in range(2000):
                m = math.sqrt(a * b) if a > 0 and b > 4 * a else 0.5 * (a + b) if a > 0 or b < 1e-30 else 1e-3 * b
                if not a < m < b:
                    break
                a, b = (m, b) if slope(m) < 0 else (a, m)
            best = 0.5 * (a + b)
        here = self.objective(p)
        return best, here - self.objective(dict(p, **{key: best})) if math.isfinite(here) else math.inf

    def penalized(self, p, held=()):
        """Objective with free parameters clipped to their bounds plus a quadratic penalty; held (fixed) parameters
        enter unclipped, so the fit runs at the value it reports."""
        clipped, penalty = {}, 0.0
        for key, value in p.items():
            if key in held:
                clipped[key] = value
                continue
            lo, hi = self.bounds[key]
            clipped[key] = min(max(value, lo), hi)
            penalty += (value - clipped[key]) ** 2
        return self.objective(clipped) + PENALTY * penalty


def _hessian(f, x, room, unit):
    """Central-difference Hessian; each step 1e-4 of the parameter's unit (_minimize), at most half the distance to the
    parameter's nearest bound."""
    n = len(x)
    h = [min(1e-4 * u, 0.5 * r) if r > 0 else 1e-4 * u for u, r in zip(unit, room)]
    f0 = f(x)

    def at(d):
        z = list(x)
        for i, v in d.items():
            z[i] += v
        return f(z)
    hess = [[0.0] * n for _ in range(n)]
    for i in range(n):
        hess[i][i] = (at({i: h[i]}) - 2.0 * f0 + at({i: -h[i]})) / h[i] ** 2
        for j in range(i + 1, n):
            hess[i][j] = hess[j][i] = (at({i: h[i], j: h[j]}) - at({i: h[i], j: -h[j]}) - at({i: -h[i], j: h[j]})
                                       + at({i: -h[i], j: -h[j]})) / (4.0 * h[i] * h[j])
    return hess


def _spd_inverse(a):
    """Inverse of a symmetric positive definite matrix by Cholesky; None if it is not positive definite."""
    n = len(a)
    if not all(math.isfinite(v) for row in a for v in row):
        return None
    big = max([abs(a[i][i]) for i in range(n)] + [0.0])
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = a[i][j] - math.fsum(low[i][k] * low[j][k] for k in range(j))
            if i == j:
                if not s > 1e-10 * big:
                    return None
                low[i][i] = math.sqrt(s)
            else:
                low[i][j] = s / low[j][j]
    inv_low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        inv_low[i][i] = 1.0 / low[i][i]
        for j in range(i):
            inv_low[i][j] = -math.fsum(low[i][k] * inv_low[k][j] for k in range(j, i)) / low[i][i]
    return [[math.fsum(inv_low[k][i] * inv_low[k][j] for k in range(max(i, j), n)) for j in range(n)] for i in range(n)]


def _minimize(problem, names, fixed, start, settings):
    """Minimize over the free parameters. The steps of newton_fit are 1e-4 max(1, |x|) in the internal units, wider than
    a small flat term, or than its error. A fit that fails, or whose step is not shown to be fine enough (step_edm), is
    repeated from the start in units of the conditional widths (fit_diagnostics.conditional_units); 'unit' is the unit of
    each parameter in the accepted fit."""
    from core.stats.fit_diagnostics import EDM_TOL, STEP_REFITS, STEP_TARGET, conditional_units, newton_fit  # noqa: E501  hep-statistics steward: the verdict (EDM, positive Hessian)
    free = [k for k in names if k not in fixed]
    calls = [0]

    def full(xf):
        p = dict(fixed)
        p.update(zip(free, xf))
        return p

    def f(xf):
        calls[0] += 1
        if calls[0] > settings['max_calls']:
            raise _CallLimit()
        return problem.penalized(full(xf), fixed)
    def resolved(r):
        return r.ok and (r.step_edm is None or r.step_edm <= STEP_TARGET)
    x = [start[k] for k in free]
    try:
        res = newton_fit(f, x, max_iter=settings['max_iter'], edm_tol=settings['edm_tol'])
        unit = [max(1.0, abs(v)) for v in res.x]
        if not resolved(res) and math.isfinite(f(x)):
            best, best_unit = res, unit
            minima = [res.fval] if res.ok else []
            for _ in range(STEP_REFITS):
                unit = conditional_units(f, x, range(len(x)))

                def scaled(u, _x=x, _unit=unit):
                    return f([v + w * t for v, w, t in zip(_x, _unit, u)])
                r = newton_fit(scaled, [0.0] * len(x), max_iter=settings['max_iter'], edm_tol=settings['edm_tol'])
                r.x = x = [v + w * t for v, w, t in zip(x, unit, r.x)]
                if not math.isfinite(r.fval):
                    break
                if r.ok:
                    minima.append(r.fval)
                if not best.ok or r.ok and (r.step_edm or 0.0) < (best.step_edm or 0.0):
                    best, best_unit = r, unit
                if resolved(r):
                    break
            res, unit = best, best_unit
            # a direction far from parabolic (a tail power) keeps step_edm large; fits with other steps then have to agree
            agree = len(minima) > 1 and max(res.fval, minima[-1]) - min(minima) <= EDM_TOL
            if res.ok and res.step_edm is not None and res.step_edm > EDM_TOL and not agree:
                res.status, res.reasons = 'failed', ['step_too_coarse']
    except _CallLimit:
        return {'converged': False, 'reasons': ['call_limit'], 'p': None, 'free': free, 'calls': calls[0],
                'edm': None, 'iterations': None}
    return {'converged': res.ok, 'reasons': list(res.reasons), 'p': full(res.x), 'free': free, 'calls': calls[0], 'unit': unit,
            'edm': res.edm, 'iterations': res.iterations, 'warnings': list(getattr(res, 'warnings', []) or [])}


def _fit(problem, model, user_fixed, start, settings, min_tail):
    """Minimize; a free parameter that ends at (or beyond) a bound is fixed there and the fit repeated; a tail with
    fewer than min_tail expected entries whose parameters leave the Hessian not positive definite is fixed likewise.
    A flat term fixed at a bound stays there only if the minimum in it is at the bound; otherwise it is released and the
    fit repeated from that minimum. If it still ends at the bound, the fit has not converged."""
    fixed, at_bound, no_entries = dict(user_fixed), {}, {}
    st = dict(start)
    total_calls, released = 0, 0
    for _ in range(len(model.names) + 1 + 2 * FLOOR_RELEASES):
        res = _minimize(problem, model.names, fixed, st, settings)
        total_calls += res['calls']
        if res['p'] is None:
            break
        p = res['p']
        newly = {}
        for k in res['free']:
            lo, hi = problem.bounds[k]
            rel = 1e-3 if k in model.tail_names else 1e-6
            near = p[k] <= lo + rel * max(abs(lo), 1e-3 * (hi - lo))
            if near and (k != model.flat or p[k] <= lo or problem.flat_minimum(p)[0] <= lo):   # a floor can be tiny
                newly[k] = lo
            elif p[k] >= hi - rel * max(abs(hi), 1e-3 * (hi - lo)):
                newly[k] = hi
        if newly:
            fixed.update(newly)
            at_bound.update(newly)
            st = {k: min(max(v, problem.bounds[k][0]), problem.bounds[k][1]) for k, v in p.items()}
            continue
        if not res['converged'] and 'hessian_not_positive_definite' in res['reasons'] and model.valid(p):
            empty = []
            for side, xj in model.joins(p):
                beyond = sum(nu for a, b, nu in zip(problem.edges, problem.edges[1:], problem.nu(p))
                             if (b <= xj if side == 'low' else a >= xj))
                if beyond < min_tail:
                    spec = model.low if side == 'low' else model.high
                    empty += [k for k in (spec[1:] if spec else model.tail_names) if k and k not in fixed]
            if empty:
                for k in empty:
                    fixed[k] = no_entries[k] = p[k]
                st = dict(p)
                continue
        if not res['converged'] and model.flat in res['free'] and released < FLOOR_RELEASES:
            released += 1               # stopped beside the minimum in the flat term: once more from there
            st = {k: min(max(v, problem.bounds[k][0]), problem.bounds[k][1]) for k, v in p.items()}
            if model.valid(st):
                st[model.flat] = problem.flat_minimum(st)[0]
                continue
        if model.flat in at_bound:
            inside, decrease = problem.flat_minimum(p)
            if decrease > settings['edm_tol']:
                if released < FLOOR_RELEASES:
                    released += 1
                    del at_bound[model.flat], fixed[model.flat]
                    st = dict(p, **{model.flat: inside})
                    continue
                res['converged'] = False
                res['reasons'].append('flat_term_not_at_its_minimum')
        break
    res['calls'] = total_calls
    res['at_bound'], res['no_tail_entries'], res['fixed'] = at_bound, no_entries, fixed
    if res['p'] is not None and res['converged']:
        free = res['free']

        def f(xf):
            q = dict(fixed)
            q.update(zip(free, xf))
            return problem.objective(q)
        room = [min(res['p'][k] - problem.bounds[k][0], problem.bounds[k][1] - res['p'][k]) for k in free]
        # inverted in the units of the fit: a flat term's second derivative is larger by many orders of magnitude
        unit = res['unit']
        at = [res['p'][k] for k in free]
        if unit != [max(1.0, abs(v)) for v in at]:   # units found at an earlier point, where a floor can be far smaller
            from core.stats.fit_diagnostics import conditional_units
            unit = conditional_units(f, at, range(len(at)))
        hess = _hessian(f, at, room, unit) if free else []
        cov = _spd_inverse([[h * u * v for h, v in zip(row, unit)] for row, u in zip(hess, unit)]) if free else []
        if cov:
            cov = [[c * u * v for c, v in zip(row, unit)] for row, u in zip(cov, unit)]
        if cov is None:
            res['converged'] = False
            res['reasons'].append('covariance_not_positive_definite')
        res['cov'] = cov
    return res


def _slope_test(distribution, a, b, gof_p_min):
    """Linear fit of the density in up to ten bins of [a, b], variances from the flat hypothesis; two-sided p-value
    of the slope against zero (not the line's goodness of fit)."""
    sw_all, sw2_all = distribution.window(a, b)
    if distribution.kind == 'sample':
        nb = max(2, min(10, int(_neff(sw_all, sw2_all) // 5)))
        edges = [a + (b - a) * i / nb for i in range(nb + 1)]
        sw, _ = distribution.sums(edges)
    else:
        tol = 1e-9 * (distribution.hi - distribution.lo)
        inside = [k for k in range(len(distribution.sumw)) if distribution.edges[k] >= a - tol and distribution.edges[k + 1] <= b + tol]
        if len(inside) < 2:
            return {'test': SLOPE_TEST, 'p_value': None, 'passes': False, 'bins': len(inside),
                    'note': 'fewer than two histogram bins in the range'}
        step = max(1, int(math.ceil(len(inside) / 10.0)))
        groups = [inside[i:i + step] for i in range(0, len(inside), step)]
        edges = [distribution.edges[g[0]] for g in groups] + [distribution.edges[groups[-1][-1] + 1]]
        sw = [sum(distribution.sumw[k] for k in g) for g in groups]
    if not sw_all > 0:
        return {'test': SLOPE_TEST, 'p_value': None, 'passes': False, 'bins': len(sw), 'note': 'no entries'}
    s_bar = sw2_all / sw_all
    length = edges[-1] - edges[0]
    xs = [0.5 * (u + v) for u, v in zip(edges, edges[1:])]
    ys = [w / (v - u) for w, u, v in zip(sw, edges, edges[1:])]
    wts = [(v - u) * length / (s_bar * sw_all) for u, v in zip(edges, edges[1:])]  # 1 / var(y) under H0
    sw_ = sum(wts)
    xbar = sum(w * x for w, x in zip(wts, xs)) / sw_
    ybar = sum(w * y for w, y in zip(wts, ys)) / sw_
    sxx = sum(w * (x - xbar) ** 2 for w, x in zip(wts, xs))
    slope = sum(w * (x - xbar) * (y - ybar) for w, x, y in zip(wts, xs, ys)) / sxx
    unc = 1.0 / math.sqrt(sxx)
    p = math.erfc(abs(slope / unc) / SQRT2)
    return {'test': SLOPE_TEST, 'slope': slope, 'slope_uncertainty': unc, 'p_value': p, 'passes': p >= gof_p_min,
            'bins': len(sw)}


# -------------------------------------------------------------------------------------------------- the floor
def _floor_setup(spec, model, distribution, fit_range, th, unit):
    """How the flat term enters: ('free'|'fixed'|'constrained', c0, sigma_c), its statuses and its record."""
    block = spec.get('floor')
    statuses = set()
    if not model.flat:
        if block not in (None, {}):
            raise ShapeInputError(f'floor given for {model.name}, which has no flat term')
        return ('none', None, None), statuses, None
    if block is None or block == {'source': 'free'}:
        statuses.add('floor_from_tails')
        return ('free', None, None), statuses, {'source': 'free', 'note': 'floated with the core (floor_from_tails)'}
    if not isinstance(block, dict) or block.get('source') not in ('control', 'sideband', 'random_hit_rate'):
        raise ShapeInputError('floor.source must be control, sideband, random_hit_rate or free')
    source = block['source']
    reasons = []
    rec = {'source': source, 'unit': f'sum of weights per {unit}'}
    use = block.get('use', 'fixed')
    if use != 'fixed' and not (isinstance(use, dict) and set(use) == {'constraint_sigma'}):
        raise ShapeInputError('floor.use must be "fixed" or {"constraint_sigma": value}')
    if source == 'control':
        if 'control' not in block:
            raise ShapeInputError('floor.control: the signal-free control sample or histogram')
        ctrl = _Entries(block['control'], 'floor.control')
        a, b = _range(block.get('range'), 'floor.range')
        factor = _snum(block.get('scale_factor'), 'floor.scale_factor', 0.0, low_open=True)
        factor_unc = _snum(block.get('scale_factor_unc'), 'floor.scale_factor_unc', 0.0)
        kind = block.get('kind', 'other')
        sw, sw2 = ctrl.window(a, b)
        dens, dens_unc = sw / (b - a), math.sqrt(sw2) / (b - a)
        c0 = factor * dens
        sc = math.sqrt((factor * dens_unc) ** 2 + (factor_unc * dens) ** 2)
        slope = _slope_test(ctrl, a, b, th['gof_p_min'])
        neff = _neff(sw, sw2)
        rec.update({'kind': kind, 'range': [a, b], 'effective_entries': neff, 'scale_factor': factor,
                    'scale_factor_unc': factor_unc, 'slope_test': slope})
        if neff < th['min_entries']:
            statuses.add('insufficient_entries')
            reasons.append(f'control has {neff:.1f} effective entries < min_entries')
        if not slope['passes']:
            reasons.append('control slope fails the slope test')
        if block.get('outside_fitted_distribution') is not True:
            reasons.append('control not stated to lie outside the fitted distribution')
        if kind == 'other-channels':
            rc, rf = block.get('noise_rate_control'), block.get('noise_rate_fit')
            if rc is None or rf is None:
                reasons.append('other channels without the noise rates of control and fit channels')
            else:
                rc, rf = _snum(rc, 'floor.noise_rate_control', 0.0), _snum(rf, 'floor.noise_rate_fit', 0.0)
                uc = _snum(block.get('noise_rate_control_unc', 0.0), 'floor.noise_rate_control_unc', 0.0)
                uf = _snum(block.get('noise_rate_fit_unc', 0.0), 'floor.noise_rate_fit_unc', 0.0)
                rec['noise_rates'] = {'control': rc, 'fit': rf, 'control_unc': uc, 'fit_unc': uf}
                if abs(rc - rf) > max(math.hypot(uc, uf), 1e-12 * max(rc, rf)):
                    reasons.append('other channels at an unequal noise rate (difference above the combined '
                                   'uncertainty)')
    elif source == 'sideband':
        a, b = _range(block.get('range'), 'floor.range')
        lo, hi = fit_range
        sw, sw2 = distribution.window(a, b)
        neff = _neff(sw, sw2)
        c0, sc = sw / (b - a), math.sqrt(sw2) / (b - a)
        tail = (None if block.get('signal_tail_estimate') is None
                else _snum(block['signal_tail_estimate'], 'floor.signal_tail_estimate', 0.0))
        tail_src = block.get('signal_tail_source')
        slope = _slope_test(distribution, a, b, th['gof_p_min'])
        rec.update({'range': [a, b], 'effective_entries': neff, 'flatness_argument': block.get('flatness_argument'),
                    'signal_tail_estimate': tail, 'signal_tail_source': tail_src, 'slope_test': slope,
                    'range_fixed_before_fit': block.get('range_fixed_before_fit')})
        if use != 'fixed':
            raise ShapeInputError('a sideband floor is fixed ("use": "fixed")')
        if block.get('range_fixed_before_fit') is not True:
            reasons.append('sideband range not fixed before the fit')
        if not (b <= lo or a >= hi):
            reasons.append('sideband overlaps the core fit range')
        if not isinstance(block.get('flatness_argument'), str) or not block['flatness_argument'].strip():
            reasons.append('no flatness argument recorded')
        if neff < th['min_entries']:
            statuses.add('insufficient_entries')
            reasons.append(f'sideband has {neff:.1f} effective entries < min_entries')
        if not slope['passes']:
            reasons.append('sideband slope fails the slope test')
        if tail is None or tail_src not in ('simulation', 'independent-sample'):
            reasons.append('signal-tail estimate missing or not from simulation or an independent sample')
        elif not tail < math.sqrt(sw2):
            reasons.append('signal tail in the sideband not below the floor\'s statistical uncertainty')
        rec['signal_tail_vs_stat_unc'] = None if tail is None else [tail, math.sqrt(sw2)]
    else:
        if model.name != 'gauss_late_tail_const':
            raise ShapeInputError('a random-hit rate is a floor of gauss_late_tail_const only')
        rate = _snum(block.get('rate'), 'floor.rate', 0.0)
        rate_unc = _snum(block.get('rate_unc'), 'floor.rate_unc', 0.0)
        entries = _snum(block.get('entries'), 'floor.entries', 0.0)
        factor = _snum(block.get('factor_to_c_r'), 'floor.factor_to_c_r', 0.0, low_open=True)
        c0, sc = rate * factor, rate_unc * factor
        rec.update({'rate': rate, 'rate_unc': rate_unc, 'entries': entries, 'sample': block.get('sample'),
                    'factor_to_c_r': factor})
        if entries < th['min_entries']:
            statuses.add('insufficient_entries')
            reasons.append(f'rate from {entries:g} effective entries < min_entries')
        if block.get('sample') != 'signal-free-outside':
            reasons.append('rate not from a signal-free sample outside the fitted distribution')
    mode = 'fixed'
    if isinstance(use, dict):
        sig = _snum(use['constraint_sigma'], 'floor.use.constraint_sigma', 0.0, low_open=True)
        mode = 'constrained'
        rec['constraint_sigma'] = sig
        if sig > sc * (1.0 + 1e-9):
            reasons.append('constrained more loosely than the floor\'s uncertainty')
        sc_use = sig
    else:
        sc_use = sc
    rec.update({'floor_given': c0, 'floor_given_unc': sc, 'use': mode, 'reasons_not_qualifying': reasons})
    if reasons:
        statuses.add('floor_from_tails')
    elif source == 'sideband':
        statuses.add('floor_from_sideband')
    return (mode, c0, sc_use), statuses, rec


# --------------------------------------------------------------------------------------------------- one fit
def _bounds_and_start(model, spec, ctx, lo_i, hi_i, w_range):
    med, s68, w_all = ctx['median'], ctx['s68'], ctx['w_all']
    width_i = hi_i - lo_i
    frac = w_range / w_all
    bounds = {'N_s': (0.0, 10.0), 'mu': (lo_i, hi_i), 'sigma': (1e-3, 10.0), 'sigma_g': (1e-3, 10.0),
              'tau': (1e-3, 1e3), 'c': (0.0, 10.0 * frac / width_i), 'c_r': (0.0, 10.0 * frac / width_i)}
    start = {'N_s': frac, 'mu': min(max((ctx['mode'] - med) / s68, lo_i), hi_i), 'sigma': 1.0 if model.name == 'gauss' else 0.9,
             'sigma_g': 0.5, 'tau': 2.0, 'c': 0.05 * frac / width_i, 'c_r': 0.05 * frac / width_i}
    for k in model.tail_names:
        if k.startswith('n'):
            bounds[k], start[k] = (1.01, 100.0), 5.0
        elif k != 'tau':
            bounds[k], start[k] = (0.05, 5.0), 1.5
    for k, (b, s0) in getattr(model, 'extra_defaults', {}).items():  # a test's model hook (internal units)
        bounds[k], start[k] = b, s0
    for key, value in (spec.get('bounds') or {}).items():
        if key not in model.names:
            raise ShapeInputError(f'bounds: {key!r} is not a parameter of {model.name}')
        lo, hi = _range(value, f'bounds.{key}')
        bounds[key] = (_to_internal(model, key, lo, med, s68, w_all), _to_internal(model, key, hi, med, s68, w_all))
    for key, value in (spec.get('start') or {}).items():
        if key not in model.names:
            raise ShapeInputError(f'start: {key!r} is not a parameter of {model.name}')
        start[key] = _to_internal(model, key, _snum(value, f'start.{key}'), med, s68, w_all)
    for k in model.power_names:
        if bounds[k][0] <= 1.0:
            raise ShapeInputError(f'bounds.{k}: a power must stay above 1 (normalizable only for n > 1)')
    for k in model.tail_names:
        if k not in model.power_names and bounds[k][0] <= 0:
            raise ShapeInputError(f'bounds.{k}: a tail join or slope must stay above 0 (a high side is cb_high, '
                                  'never a negative alpha)')
    return ({k: bounds[k] for k in model.names},
            {k: min(max(start[k], bounds[k][0]), bounds[k][1]) for k in model.names})


def _to_internal(model, key, v, med, s68, w_all):
    kind = model.kinds.get(key, 'shape')
    return {'yield': v / w_all, 'location': (v - med) / s68, 'width': v / s68, 'shape': v,
            'density': v * s68 / w_all}[kind]


def _to_external(model, key, v, med, s68, w_all, delta=False):
    kind = model.kinds.get(key, 'shape')
    if kind == 'location':
        return v * s68 if delta else med + v * s68
    return v * {'yield': w_all, 'width': s68, 'shape': 1.0, 'density': w_all / s68}[kind]


def _fwhm(model, p):
    """Full width at half maximum of the signal shape (no flat term), from its mode outwards."""
    m = model.mode(p)
    half = 0.5 * model.density(p, m)
    step = 0.01 * p[model.width]
    out = []
    for direction in (-1.0, 1.0):
        k = 0
        while model.density(p, m + direction * step * (k + 1)) > half and k < 100000:
            k += 1
        a, b = m + direction * step * k, m + direction * step * (k + 1)
        for _ in range(60):
            c = 0.5 * (a + b)
            if model.density(p, c) > half:
                a = c
            else:
                b = c
        out.append(0.5 * (a + b))
    return out[1] - out[0]


def _one_fit(ctx, model, fit_range, user_fixed_ext, floor_cfg, detail=True, bins=None, check_fixed=False):
    """Fit one model over one range; statuses and outputs in input units (resolution-shape-models.md, Tool hooks).
    check_fixed (the nominal fit): a caller's fixed value outside its parameter's bounds is refused."""
    spec, th, distribution = ctx['spec'], ctx['thresholds'], ctx['distribution']
    med, s68, w_all = ctx['median'], ctx['s68'], ctx['w_all']
    model.prepare(s68)
    lo, hi = fit_range
    lo_i, hi_i = (lo - med) / s68, (hi - med) / s68
    w_range, w2_range = distribution.window(lo, hi)
    bounds, start = _bounds_and_start(model, spec, ctx, lo_i, hi_i, w_range)
    fixed = {k: _to_internal(model, k, v, med, s68, w_all) for k, v in user_fixed_ext.items() if k in model.names}
    mode, c0, sc = floor_cfg
    constraint = None
    if model.flat and mode == 'fixed':
        fixed[model.flat] = _to_internal(model, model.flat, c0, med, s68, w_all)
    elif model.flat and mode == 'constrained':
        constraint = (model.flat, _to_internal(model, model.flat, c0, med, s68, w_all),
                      _to_internal(model, model.flat, sc, med, s68, w_all))
    for k in (user_fixed_ext if check_fixed else ()):
        if k in fixed and not bounds[k][0] <= fixed[k] <= bounds[k][1]:
            lo_e, hi_e = (_to_external(model, k, b, med, s68, w_all) for b in bounds[k])
            raise ShapeInputError(f'fixed.{k} = {user_fixed_ext[k]:g} lies outside its bounds [{lo_e:g}, {hi_e:g}]: '
                                  f'widen bounds.{k}')
    for k, v in fixed.items():
        start[k] = v
    if bins is None:
        pre = dict(start)
        joins = [med + s68 * x for _, x in model.joins(pre)] if model.valid(pre) else []
        bins = _fit_bins(distribution, lo, hi, ctx['bin_width'], joins, ctx['min_bin_entries'])
    edges_x, sumw, sumw2 = bins
    edges_i = [(e - med) / s68 for e in edges_x]
    problem = _Problem(model, edges_i, sumw, sumw2, bounds, w_all, constraint)
    res = _fit(problem, model, fixed, start, ctx['minimizer'], th['min_tail_entries'])
    statuses = set()
    out = {'model': model.name, 'fit_range': [lo, hi], 'tail_sides': list(model.sides),
           'effective_entries_in_range': _neff(w_range, w2_range)}
    if _neff(w_range, w2_range) < th['min_entries']:
        statuses.add('insufficient_entries')
    failed = res['p'] is None or not res['converged']
    reasons = list(res['reasons'])
    if not failed:
        for k in ('N_s', 'mu', model.width):
            if k in res['at_bound']:
                failed = True
                reasons.append(f'core_parameter_at_bound:{k}')
    out['minimizer'] = {'strategy': 'damped-newton (core.stats.fit_diagnostics.newton_fit)',
                        'converged': not failed, 'reasons': reasons, 'edm': res['edm'], 'iterations': res['iterations'],
                        'calls': res['calls'],
                        'covariance': ('positive definite' if not failed else
                                       ('not positive definite' if any('positive_definite' in r for r in reasons)
                                        else 'not evaluated'))}
    if not failed and res.get('warnings'):
        # a converged fit whose Hessian is ill-conditioned or singular within its noise (hessian_ill_conditioned,
        # core/stats/fit_diagnostics.py; hep-statistics R7b): its Hessian uncertainties are unreliable
        out['minimizer']['warnings'] = list(res['warnings'])
    out['bins'] = {'edges': edges_x, 'sum_w': sumw, 'sum_w2': sumw2}
    if failed:
        statuses.add('fit_failed')
        out.update({'statuses': sorted(statuses), 'parameters': None, 'core_sigma': None, 'passes': False,
                    'note': 'fit_failed: no parameter is reported as measured'})
        return out, res
    p, free, cov = res['p'], res['free'], res['cov']
    unc_i = {k: math.sqrt(cov[i][i]) for i, k in enumerate(free)}
    params = {}
    for k in model.names:
        ext = _to_external(model, k, p[k], med, s68, w_all)
        unc = _to_external(model, k, unc_i[k], med, s68, w_all, delta=True) if k in unc_i else None
        lo_b, hi_b = bounds[k]
        params[k] = {'value': ext, 'uncertainty': unc,
                     'fixed': k in fixed and k not in res['at_bound'] and k not in res['no_tail_entries'],
                     'at_bound': k in res['at_bound'], 'no_tail_entries': k in res['no_tail_entries'],
                     'bounds': [_to_external(model, k, lo_b, med, s68, w_all), _to_external(model, k, hi_b, med, s68, w_all)],
                     'unit': ctx['units'].get(k)}
    corr = [[cov[i][j] / math.sqrt(cov[i][i] * cov[j][j]) for j in range(len(free))] for i in range(len(free))]
    out['parameters'] = params
    out['correlation'] = {'parameters': free, 'matrix': corr}
    out['core_sigma'] = {'value': params[model.width]['value'], 'uncertainty': params[model.width]['uncertainty'],
                         'parameter': model.width}
    # goodness of fit: over the range (bins less free parameters) and over the bins wholly beyond each fitted join
    devs = problem.devs(p)
    nus = problem.nu(p)
    joins = model.joins(p)
    ntests = 1 + len(joins)
    level = th['gof_p_min'] / ntests
    from core.stats.statistical_toys import chi2_sf
    tests = []
    ndof = len(devs) - len(free) - len(res['at_bound']) - len(res['no_tail_entries'])
    d_all = 2.0 * math.fsum(devs)
    tests.append({'region': 'fit range', 'statistic': d_all, 'ndof': ndof,
                  'p_value': chi2_sf(max(d_all, 0.0), ndof) if ndof > 0 else None, 'level': level})
    tail_info = {}
    for side, xj in joins:
        idx = [i for i, (a, b) in enumerate(zip(edges_i, edges_i[1:])) if (b <= xj + 1e-12 if side == 'low'
                                                                           else a >= xj - 1e-12)]
        d_part = 2.0 * math.fsum(devs[i] for i in idx)
        tests.append({'region': f'beyond the {side} join', 'join': med + s68 * xj, 'statistic': d_part, 'ndof': len(idx),
                      'p_value': chi2_sf(max(d_part, 0.0), len(idx)) if idx else None, 'level': level})
        tail_neff = _neff(sum(sumw[i] for i in idx), sum(sumw2[i] for i in idx))
        tail_info[side] = {'join': med + s68 * xj, 'bins': len(idx), 'effective_entries': tail_neff,
                           'expected': sum(nus[i] for i in idx)}
        if not idx or tail_neff < th['min_tail_entries']:
            statuses.add('insufficient_entries')
    if any(t['p_value'] is None or t['p_value'] < t['level'] for t in tests):
        statuses.add('shape_mismatch')
    out['gof'] = {'statistic': STATISTIC, 'tests': tests,
                  'rule': f'each test at gof_p_min / {ntests} (Bonferroni over the tests); degrees of freedom: bins '
                          'less free parameters over the range, the number of bins beyond a join',
                  'binning': {'bins': len(devs), 'max_width': ctx['bin_width'], 'min_entries_per_bin': ctx['min_bin_entries'],
                              'rule': 'grid of at most half the central sigma_68 (a histogram: its own bins), an '
                                      'edge at each pre-fit join, merged to the minimum entries within each side'}}
    out['tails'] = tail_info
    # tail parameters
    fitted_tail_bad = []
    for k in model.tail_names:
        if k in fixed and k not in res['at_bound'] and k not in res['no_tail_entries']:
            continue
        v, u = params[k]['value'], params[k]['uncertainty']
        if params[k]['at_bound'] or params[k]['no_tail_entries']:
            fitted_tail_bad.append(f'{k} at its bound' if params[k]['at_bound'] else f'{k} with no entries beyond its join')
        elif u is None or v == 0 or u / abs(v) > th['tail_rel_unc_max']:
            fitted_tail_bad.append(f'{k} relative uncertainty above tail_rel_unc_max')
        if k in model.power_names and v > th['n_max']:
            fitted_tail_bad.append(f'{k} = {v:.4g} above n_max')
    fixed_tail_bad = []
    for k in model.tail_names:
        if k not in user_fixed_ext:
            continue
        if k in ctx['sources']:
            continue
        on_grid = k in model.power_names and any(abs(user_fixed_ext[k] - g) <= 1e-9 * max(1.0, g) for g in ctx['n_grid'])
        clean = not (statuses & {'shape_mismatch', 'insufficient_entries', 'fit_failed'}) and not fitted_tail_bad
        if not (on_grid and clean):
            fixed_tail_bad.append(f'{k} fixed without a stated source'
                                  + (' and not at a passing point of the n grid' if k in model.power_names else ''))
    if fitted_tail_bad or fixed_tail_bad:
        statuses.add('tail_unconstrained')
    out['tail_checks'] = fitted_tail_bad + fixed_tail_bad
    moments_bad = False
    for k in model.power_names:
        v, u = params[k]['value'], params[k]['uncertainty']
        if params[k]['fixed']:
            moments_bad = moments_bad or v <= 3.0
        else:
            moments_bad = moments_bad or u is None or v - u <= 3.0
    if moments_bad:
        statuses.add('moments_undefined')
    std = None if moments_bad or model.flat else model.std(p)
    out['model_std'] = None if std is None else std * s68
    out['model_std_note'] = ('not reported: a flat term (it depends on the fit range)' if model.flat else
                             ('not reported: moments_undefined' if moments_bad else 'finite'))
    if model.flat:
        out['fitted_floor'] = {'value': params[model.flat]['value'], 'uncertainty': params[model.flat]['uncertainty']}
    out['fwhm'] = _fwhm(model, p) * s68 if detail else None
    out['statuses'] = sorted(statuses)
    out['_internal'] = {'p': p, 'fixed': res['fixed']}
    return out, res


def _finish_statuses(out, floor_statuses, model):
    statuses = set(out['statuses']) | floor_statuses
    if not model.flat:
        statuses.discard('floor_from_tails')
    blockers = set(PASS_BLOCKERS) | ({'floor_from_tails'} if model.flat else set())
    out['passes'] = not (statuses & blockers)
    if not (statuses - {'floor_from_sideband'}):
        statuses.add('ok')
    out['statuses'] = sorted(statuses)
    return out


def _settings(spec):
    th = dict(THRESHOLD_DEFAULTS)
    given = spec.get('thresholds') or {}
    if not isinstance(given, dict) or set(given) - set(th):
        raise ShapeInputError(f'thresholds: keys are {sorted(th)}')
    limits = {'gof_p_min': dict(low=0.05, high=1.0, high_open=True),
              'tail_rel_unc_max': dict(low=0.0, high=0.5, low_open=True),
              'n_max': dict(low=1.0, high=50.0, low_open=True),
              'min_entries': dict(low=100.0), 'min_tail_entries': dict(low=10.0),
              'k_tail': dict(low=0.0, high=3.0, low_open=True)}
    for key, value in given.items():
        th[key] = _snum(value, f'thresholds.{key}', **limits[key])
    mn = dict(MINIMIZER_DEFAULTS)
    given = spec.get('minimizer') or {}
    if not isinstance(given, dict) or set(given) - set(mn):
        raise ShapeInputError(f'minimizer: keys are {sorted(mn)}')
    if given.get('strategy', 'damped-newton') != 'damped-newton':
        raise ShapeInputError('minimizer.strategy: only damped-newton is implemented')
    if 'edm_tol' in given:
        mn['edm_tol'] = _snum(given['edm_tol'], 'minimizer.edm_tol', 0.0, MINIMIZER_DEFAULTS['edm_tol'], low_open=True)
    if 'max_iter' in given:
        mn['max_iter'] = _sint(given['max_iter'], 'minimizer.max_iter', 1, 1000)
    if 'max_calls' in given:
        mn['max_calls'] = _sint(given['max_calls'], 'minimizer.max_calls', 1, 10 ** 7)
    return th, mn


def shape_fit(spec, model_hook=None):
    """Run the --shape-fit specification (a dict); returns the result dict. Raises ShapeInputError on invalid input.
    model_hook: a model object to use instead of the named one (tests only; never reachable from the CLI)."""
    from core.stats.statistical_toys import poisson_draw
    if not isinstance(spec, dict):
        raise ShapeInputError('the --shape-fit input must be a JSON object')
    unknown = set(spec) - SPEC_KEYS
    if unknown:
        raise ShapeInputError(f'unknown keys {sorted(unknown)}; allowed: {sorted(SPEC_KEYS)}')
    unit = spec.get('unit')
    if not isinstance(unit, str) or not unit.strip():
        raise ShapeInputError('unit: the unit of the residual or response (a string; "1" if dimensionless)')
    if ('sample' in spec) == ('histogram' in spec):
        raise ShapeInputError('give exactly one of sample and histogram')
    distribution = _Entries(spec.get('sample') if 'sample' in spec else spec['histogram'], 'sample' if 'sample' in spec else 'histogram')
    name = spec.get('model')
    model = model_hook if model_hook is not None else _make_model(name, spec)
    th, mn = _settings(spec)
    if spec.get('slope_test', SLOPE_TEST) != SLOPE_TEST:
        raise ShapeInputError(f'slope_test: only {SLOPE_TEST} is implemented (a linear fit\'s slope against zero)')
    gof = spec.get('gof') or {}
    if not isinstance(gof, dict) or set(gof) - {'statistic', 'bin_width', 'min_bin_entries'}:
        raise ShapeInputError('gof: keys statistic, bin_width, min_bin_entries')
    if gof.get('statistic', STATISTIC) != STATISTIC:
        raise ShapeInputError(f'gof.statistic: only {STATISTIC} is implemented')
    fit_range = (distribution.lo, distribution.hi) if spec.get('fit_range') is None else _range(spec['fit_range'], 'fit_range')
    in_range = distribution.restrict(*fit_range)
    w_all, w2_all = in_range.window(in_range.lo, in_range.hi)
    widths = _widths(in_range, th['k_tail'])
    s68 = widths['central']
    if not s68 > 0:
        raise ShapeInputError('the central sigma_68 of the entries in the fit range is zero: no width to fit')
    max_width = 0.5 * s68
    bin_width = max_width if gof.get('bin_width') is None else _snum(gof['bin_width'], 'gof.bin_width', 0.0,
                                                                        max_width, low_open=True)
    min_bin = 5.0 if gof.get('min_bin_entries') is None else _snum(gof['min_bin_entries'], 'gof.min_bin_entries', 5.0)
    if distribution.kind == 'histogram':
        tol = 1e-9 * (distribution.hi - distribution.lo)
        inside = [k for k in range(len(distribution.sumw)) if distribution.edges[k] >= fit_range[0] - tol and
                  distribution.edges[k + 1] <= fit_range[1] + tol]
        if not inside:
            raise ShapeInputError('fit_range holds no whole histogram bin')
        fit_range = (distribution.edges[inside[0]], distribution.edges[inside[-1] + 1])
        widest = max(distribution.edges[k + 1] - distribution.edges[k] for k in inside)
        if widest > max_width * (1.0 + 1e-9):
            raise ShapeInputError(f'histogram bins up to {widest:g} wide; the statistic needs bins at most half the '
                                  f'central sigma_68 ({max_width:g}): give a finer histogram or the sample')
    units = {'N_s': 'sum of weights', 'mu': unit, 'sigma': unit, 'sigma_g': unit, 'tau': unit, 'c': f'sum of weights per {unit}',
             'c_r': f'sum of weights per {unit}', 'alpha': 'sigma', 'alpha_L': 'sigma', 'alpha_R': 'sigma', 'k': 'sigma',
             'k_L': 'sigma', 'k_H': 'sigma', 'n': '1', 'n_L': '1', 'n_R': '1'}
    fixed = spec.get('fixed') or {}
    if not isinstance(fixed, dict):
        raise ShapeInputError('fixed: {parameter: value}')
    for k, v in fixed.items():
        if k not in model.names:
            raise ShapeInputError(f'fixed: {k!r} is not a parameter of {model.name}')
        if k == model.flat:
            raise ShapeInputError('the flat term is fixed or constrained through the floor block, never "fixed"')
        _snum(v, f'fixed.{k}')
        if k in model.power_names and not v > 1:
            raise ShapeInputError(f'fixed.{k}: a power must be above 1')
        if k in model.tail_names and k not in model.power_names and not v > 0:
            raise ShapeInputError(f'fixed.{k}: must be above 0 (a high-side tail is cb_high, never a negative alpha)')
    sources = spec.get('fixed_sources') or {}
    if not isinstance(sources, dict):
        raise ShapeInputError('fixed_sources: {parameter: {"source": text, "uncertainty": value}}')
    for k, v in sources.items():
        if k not in fixed:
            raise ShapeInputError(f'fixed_sources: {k!r} is not fixed')
        if not isinstance(v, dict) or not isinstance(v.get('source'), str) or not v['source'].strip():
            raise ShapeInputError(f'fixed_sources.{k}: needs a "source" text and an "uncertainty"')
        _snum(v.get('uncertainty'), f'fixed_sources.{k}.uncertainty', 0.0)
    n_grid = spec.get('n_grid')
    n_grid = list(N_GRID_DEFAULT) if n_grid is None else n_grid
    if not isinstance(n_grid, list) or not all(isinstance(g, (int, float)) and not isinstance(g, bool) for g in n_grid):
        raise ShapeInputError('n_grid: a list of powers')
    n_grid = sorted({_snum(g, 'n_grid value', 1.0, 50.0, low_open=True) for g in n_grid})
    if not set(N_GRID_DEFAULT) <= set(n_grid):
        raise ShapeInputError(f'n_grid must contain at least {list(N_GRID_DEFAULT)} (Methods, row 3)')
    for k in model.power_names:
        if k in fixed and float(fixed[k]) not in n_grid and float(fixed[k]) <= 50:
            n_grid = sorted(set(n_grid) | {float(fixed[k])})
    boot = dict(BOOTSTRAP_DEFAULTS)
    given = spec.get('bootstrap') or {}
    if not isinstance(given, dict) or set(given) - set(boot):
        raise ShapeInputError('bootstrap: keys replicas, seed')
    if 'replicas' in given:
        boot['replicas'] = _sint(given['replicas'], 'bootstrap.replicas', 0, 10000)
    if 'seed' in given:
        boot['seed'] = _sint(given['seed'], 'bootstrap.seed', 0, 2 ** 63)
    ctx = {'spec': spec, 'thresholds': th, 'minimizer': mn, 'distribution': distribution, 'median': widths['median'], 's68': s68,
           'w_all': w_all, 'mode': widths['mode'], 'bin_width': bin_width, 'min_bin_entries': min_bin, 'units': units,
           'sources': sources, 'n_grid': n_grid}
    floor_cfg, floor_statuses, floor_rec = _floor_setup(spec, model, distribution, fit_range, th, unit)

    nominal, _ = _one_fit(ctx, model, fit_range, fixed, floor_cfg, check_fixed=True)
    _finish_statuses(nominal, floor_statuses, model)
    internal = nominal.pop('_internal', None)
    bins = (nominal['bins']['edges'], nominal['bins']['sum_w'], nominal['bins']['sum_w2'])
    sigma0 = nominal['core_sigma']['value'] if nominal['core_sigma'] else None

    def delta(other):
        return (other['core_sigma']['value'] - sigma0) if other.get('core_sigma') and sigma0 is not None else None

    systematics = {}
    # sourced fixed parameters, varied over the source's uncertainty
    variations = []
    for k, src in sources.items():
        u = float(src['uncertainty'])
        row = {'parameter': k, 'source': src['source'], 'uncertainty': u, 'delta_core_sigma': [0.0, 0.0] if u == 0 else []}
        if u > 0:
            for sign in (-1.0, 1.0):
                value = float(fixed[k]) + sign * u
                if k in model.power_names and not value > 1:
                    row['delta_core_sigma'].append(None)
                    continue
                alt, _ = _one_fit(ctx, model, fit_range, dict(fixed, **{k: value}), floor_cfg, detail=False, bins=bins)
                row['delta_core_sigma'].append(delta(alt))
        variations.append(row)
    systematics['fixed_parameter_variations'] = variations
    # floor uncertainty
    if model.flat and floor_cfg[0] == 'fixed' and floor_rec is not None:
        mode, c0, sc = floor_cfg
        ds = []
        for value in (max(c0 - sc, 0.0), c0 + sc):
            alt, _ = _one_fit(ctx, model, fit_range, fixed, ('fixed', value, sc), detail=False, bins=bins)
            ds.append(delta(alt))
        floor_rec['delta_core_sigma_from_floor_unc'] = ds
    # alternative models and fit ranges
    alts = spec.get('alternatives') or {}
    if not isinstance(alts, dict) or set(alts) - {'models', 'fit_ranges'}:
        raise ShapeInputError('alternatives: keys models, fit_ranges')
    rows = []
    for alt_name in alts.get('models') or []:
        alt_model = _make_model(alt_name, spec)
        alt_fixed = {k: v for k, v in fixed.items() if k in alt_model.names}
        alt_floor, alt_fs, _ = _floor_setup(spec if alt_model.flat else dict(spec, floor=None), alt_model, distribution,
                                            fit_range, th, unit)
        alt, _ = _one_fit(ctx, alt_model, fit_range, alt_fixed, alt_floor, detail=False, bins=bins)
        _finish_statuses(alt, alt_fs, alt_model)
        rows.append({'model': alt_name, 'fit_range': list(fit_range), 'statuses': alt['statuses'], 'passes': alt['passes'],
                     'core_sigma': alt['core_sigma'], 'delta_core_sigma': delta(alt)})
    ranges = []
    for rng_ in alts.get('fit_ranges') or []:
        r = _range(rng_, 'alternatives.fit_ranges item')
        alt, _ = _one_fit(ctx, model, r, fixed, floor_cfg, detail=False)
        _finish_statuses(alt, floor_statuses, model)
        ranges.append({'model': model.name, 'fit_range': list(alt['fit_range']), 'statuses': alt['statuses'],
                       'passes': alt['passes'], 'core_sigma': alt['core_sigma'], 'delta_core_sigma': delta(alt)})
    systematics['alternative_models'] = rows
    systematics['alternative_fit_ranges'] = ranges
    passing = [abs(r['delta_core_sigma']) for r in rows if r['passes'] and r['delta_core_sigma'] is not None]
    if rows:
        if passing:
            systematics['line_shape'] = {'delta_core_sigma': max(passing), 'from': 'the passing alternative models'}
        elif sigma0 is not None:
            systematics['line_shape'] = {'delta_core_sigma': abs(sigma0 - s68),
                                         'from': 'no alternative passes: the difference to the central effective sigma'}
    passing = [abs(r['delta_core_sigma']) for r in ranges if r['passes'] and r['delta_core_sigma'] is not None]
    if ranges:
        systematics['fit_range'] = {'delta_core_sigma': max(passing) if passing else None,
                                    'from': 'the passing alternative fit ranges' if passing else 'no alternative range passes'}
    # row 3: the n grid
    if spec.get('n_scan'):
        if model.name not in ('cb_low', 'cb_high'):
            raise ShapeInputError('n_scan: for cb_low and cb_high (one power)')
        scan = []
        for g in n_grid:
            alt, _ = _one_fit(ctx, model, fit_range, dict(fixed, n=g), floor_cfg, detail=False, bins=bins)
            blockers = set(alt['statuses']) & {'shape_mismatch', 'insufficient_entries', 'fit_failed'}
            ok_point = not blockers and not alt.get('tail_checks')
            _finish_statuses(alt, floor_statuses, model)
            scan.append({'n': g, 'passes': ok_point, 'statuses': alt['statuses'],
                         'alpha': alt['parameters']['alpha']['value'] if alt.get('parameters') else None,
                         'sigma': alt['core_sigma']['value'] if alt.get('core_sigma') else None})
        good = [s['n'] for s in scan if s['passes']]
        summary = {'grid': n_grid, 'points': scan}
        if not good:
            summary['result'] = 'no grid value passes: quote an effective sigma or FWHM with a tail fraction (row 7)'
        else:
            span = [s for s in scan if s['n'] >= good[0] and s['alpha'] is not None]
            summary.update({'smallest_passing_n': good[0], 'range_n': [good[0], 50.0],
                            'alpha_range': [min(s['alpha'] for s in span), max(s['alpha'] for s in span)],
                            'sigma_range': [min(s['sigma'] for s in span), max(s['sigma'] for s in span)]})
            if good[0] >= 50.0:
                summary['result'] = 'only n = 50 passes: zero span, variation not evaluated'
        systematics['n_scan'] = summary
    # bootstrap: quantile widths always; FWHM by refitting the nominal model on each replica
    rng = random.Random(boot['seed'])
    reps = {'smallest': [], 'symmetric': [], 'central': [], 'tail_fraction': [], 'fwhm': []}
    fwhm_failed = 0
    for _ in range(boot['replicas']):
        replica = distribution.resample(rng, poisson_draw)
        wr = _widths(replica.restrict(*fit_range), th['k_tail'])
        for key in ('smallest', 'symmetric', 'central', 'tail_fraction'):
            if wr[key] is not None:
                reps[key].append(wr[key])
        if internal is not None:
            rctx = dict(ctx, distribution=replica)
            sw, sw2 = replica.sums(bins[0])
            alt, _ = _one_fit(rctx, model, fit_range, fixed, floor_cfg, detail=True, bins=(bins[0], sw, sw2))
            if alt.get('fwhm') is not None:
                reps['fwhm'].append(alt['fwhm'])
            else:
                fwhm_failed += 1

    def spread(values):
        if len(values) < 2:
            return None
        mean = sum(values) / len(values)
        return math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))
    insufficient_quantile = _neff(w_all, w2_all) < th['min_entries']
    effective_sigma = {
        'smallest': {'value': widths['smallest'], 'bootstrap_uncertainty': spread(reps['smallest']),
                     'definition': 'half the smallest interval holding 68.27% of the weight'},
        'symmetric_about_mode': {'value': widths['symmetric'], 'bootstrap_uncertainty': spread(reps['symmetric']),
                                 'mode': widths['mode'], 'mode_estimator': MODE_ESTIMATOR,
                                 'definition': 'half-width of the interval about the mode holding 68.27% of the weight'},
        'central': {'value': s68, 'bootstrap_uncertainty': spread(reps['central']),
                    'definition': '(q84 - q16) / 2, the central sigma_68 of build_response.py'},
        'unit': unit, 'computed_on': 'the entries in the nominal fit range (the sample\'s central sigma_68 also sets the '
                                     'bin width)',
        'insufficient_entries': insufficient_quantile}
    if insufficient_quantile:
        nominal['statuses'] = sorted((set(nominal['statuses']) | {'insufficient_entries'}) - {'ok'})
        nominal['passes'] = False
    nominal['effective_sigma'] = effective_sigma
    nominal['fwhm'] = {'value': nominal.get('fwhm'), 'bootstrap_uncertainty': spread(reps['fwhm']),
                       'of': 'the fitted signal shape (no flat term)', 'replicas_failed': fwhm_failed, 'unit': unit}
    nominal['tail_fraction'] = {'value': widths['tail_fraction'], 'bootstrap_uncertainty': spread(reps['tail_fraction']),
                                'definition': f'|x - median| > {th["k_tail"]:g} sigma_68 (central)', 'median': widths['median']}
    nominal['bootstrap'] = {'replicas': boot['replicas'], 'seed': boot['seed'],
                            'method': ('entries drawn with replacement' if distribution.kind == 'sample'
                                       else 'per-bin Poisson effective counts')}
    nominal['floor'] = floor_rec
    nominal['systematics'] = systematics
    nominal['thresholds'] = th
    nominal['settings'] = {'minimizer': mn, 'statistic': STATISTIC, 'slope_test': SLOPE_TEST, 'n_grid': n_grid,
                           'bin_width': bin_width, 'min_bin_entries': min_bin}
    nondefault = {k: v for k, v in th.items() if v != THRESHOLD_DEFAULTS[k]}
    nondefault.update({f'minimizer.{k}': v for k, v in mn.items() if v != MINIMIZER_DEFAULTS[k]})
    if gof.get('bin_width') is not None:
        nondefault['gof.bin_width'] = bin_width
    if min_bin != 5.0:
        nondefault['gof.min_bin_entries'] = min_bin
    nominal['non_default_settings'] = nondefault
    nominal['units'] = {k: units[k] for k in model.names if k in units}
    nominal['input'] = {'kind': distribution.kind, 'unit': unit, 'sum_w': w_all, 'effective_entries': _neff(w_all, w2_all)}
    nominal['tail_side_encoding'] = ('a high-side tail is the mirror image t -> -t (cb_high, dscb alpha_R, '
                                     'expgaussexp k_H), every alpha and k > 0')
    nominal['fixed_parameters'] = {k: {'value': v, 'source': sources.get(k)} for k, v in fixed.items()}
    nominal['ok'] = 'ok' in nominal['statuses']
    return nominal


def _resolve_status(given, document):
    """--status when given, else the input file's 'status' (checked against STATUSES), else unvalidated."""
    if given:
        return given
    status = document.get('status') if isinstance(document, dict) else None
    if status is None:
        return 'unvalidated'
    if status not in STATUSES:
        raise ValueError(f'input status {status!r} is not one of {list(STATUSES)}')
    return status


def _fail(message, kind='failed'):
    print(json.dumps({'status': 'failed', 'ok': False, 'error_kind': kind, 'error': message}, indent=2))
    print(f'calorimeter_resolution.py: error: {message}', file=sys.stderr)
    return 1


def _unreadable(path, exc):
    """A missing or unreadable input file is bad input (exit 2, the shape of an argument error), not a failed run."""
    message = f'cannot read {path}: {exc}'
    print(json.dumps({'status': 'failed', 'ok': False, 'error_kind': 'invalid-input', 'error': message}, indent=2))
    print(f'calorimeter_resolution.py: error: {message}', file=sys.stderr)
    return 2


class _LabelRejection(ValueError):
    """An input label (or --status) the --shape-fit run rejects: exit 2, status rejected; .carried lists the sticky
    labels found so far."""

    def __init__(self, message, carried):
        ValueError.__init__(self, message)
        self.carried = list(carried)


LABEL_KEYS = ('status', 'status_label', 'status_labels')


def _maybe_round(doc):
    """doc with its floats rounded to 12 significant digits under HEP_RESEARCH_REPRODUCIBLE=1 (core/repro.py), else
    doc itself; the plugin core is imported only then, as for the labels."""
    if os.environ.get("HEP_RESEARCH_REPRODUCIBLE") != "1":
        return doc
    from core import repro
    return repro.round_floats(doc)


def _label_vocabularies():
    """The repository's label vocabularies, imported, never copied (bin rule: contracts/validate.py STICKY_STATUSES,
    NOT_OBSERVED_STATUSES, UPGRADED; core/status.py ARTIFACT_LABELS, RUN_STATUSES, artifact_labels). The precedence
    of status_label: failed, then the not-observed labels (synthetic, asimov), then the other sticky labels in
    STICKY_STATUSES order with unvalidated last."""
    from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED
    from core.status import ARTIFACT_LABELS, DEFAULT_LABEL, RUN_STATUSES, artifact_labels
    first = ['failed'] + [x for x in NOT_OBSERVED_STATUSES if x != 'failed']
    order = tuple(first + [x for x in STICKY_STATUSES if x not in first and x != DEFAULT_LABEL] + [DEFAULT_LABEL])
    return {'sticky': tuple(STICKY_STATUSES), 'not_observed': tuple(NOT_OBSERVED_STATUSES), 'upgraded': set(UPGRADED),
            'artifact': tuple(ARTIFACT_LABELS), 'run': dict(RUN_STATUSES), 'artifact_labels': artifact_labels,
            'default': DEFAULT_LABEL, 'order': order}


def _carried_labels(document, vocab):
    """The sticky labels a --shape-fit input carries (input-label rule). Keys are case-insensitive; values are strings
    or lists of strings, split into case-insensitive tokens on commas, semicolons and whitespace (any other value is
    rejected). 'status_label' and 'status_labels': every token an artifact label. 'status': each token an artifact
    label or a core run status s, which carries exactly core.status.artifact_labels(s, ()) (nothing for ok, failed for
    fail, unvalidated for incomplete; a status that allows no artifact, such as rejected, rejects the input). A 'note'
    whose first word is SYNTHETIC or ASIMOV carries that label. Non-sticky labels (observed, validated-in-scope,
    projection, ...) are never carried. Raises _LabelRejection."""
    found = []

    def carried():
        return [x for x in vocab['order'] if x in found]

    for raw_key, value in document.items():
        key = raw_key.lower()
        if key == 'note' and isinstance(value, str):
            words = re.split(r'[\s:;,.]+', value.strip(), maxsplit=1)
            if words and words[0].lower() in vocab['not_observed']:
                found.append(words[0].lower())
            continue
        if key not in LABEL_KEYS:
            continue
        items = [value] if isinstance(value, str) else value if isinstance(value, list) else None
        if items is None or not all(isinstance(x, str) for x in items):
            raise _LabelRejection(f'input {raw_key!r} must be a label string or a list of label strings', carried())
        for token in (t for t in re.split(r'[,;\s]+', ' '.join(items).lower()) if t):
            if token in vocab['artifact']:
                labels = [token]
            elif key == 'status' and token in vocab['run']:
                labels = vocab['artifact_labels'](token, ())
                if labels is None:
                    raise _LabelRejection(f"input 'status' {token!r}: a run with this status leaves no artifact to "
                                          'read', carried())
            else:
                known = f"known labels: {', '.join(vocab['artifact'])}"
                if key == 'status':
                    known += f"; run statuses: {', '.join(vocab['run'])}"
                raise _LabelRejection(f'input {raw_key!r}: unknown token {token!r}; {known}', carried())
            found.extend(x for x in labels if x in vocab['sticky'])
    return carried()


def _labels_record(labels, vocab):
    """status_label (the first label in the tool's precedence, else the first given), status_labels, not_observed."""
    labels = list(labels) or [vocab['default']]
    first = next((x for x in vocab['order'] if x in labels), labels[0])
    return {'status_label': first, 'status_labels': labels,
            'not_observed': any(x in vocab['not_observed'] for x in labels)}


def _resolve_labels(given, carried, vocab):
    """The carried sticky labels plus --status, which is added and never replaces them (a non-sticky value such as
    projection is kept); unvalidated when neither is given. An upgrading --status (observed, validated-in-scope) on
    an input that carries a sticky label is rejected."""
    if given in vocab['upgraded'] and carried:
        raise _LabelRejection(f"--status {given} would hide the input's sticky label(s) {', '.join(carried)}; a run "
                              "never upgrades an input's label", carried)
    return list(carried) + ([given] if given is not None and given not in carried else [])


def _rejected(message, labels, vocab):
    """Strict-JSON rejection (exit 2, nothing written): run status rejected and the labels carried so far."""
    out = {'status': 'rejected', 'ok': False, 'error_kind': 'invalid-input'}
    out.update(_labels_record(labels, vocab))
    out['error'] = message
    print(json.dumps(out, indent=2))
    print(f'calorimeter_resolution.py: error: {message}', file=sys.stderr)
    return 2


def _shape_fit_main(path, given_status):
    """--shape-fit: the run status under 'status' (ok: the fit passes; failed: it does not, exit 1; rejected: exit 2)
    and the input labels under status_label, status_labels and not_observed (input-label rule)."""
    try:
        with open(path, encoding='utf-8') as handle:
            payload = json.load(handle)
    except OSError as exc:
        return _unreadable(path, exc)
    except ValueError as exc:
        return _fail(f'{path} is not valid JSON: {exc}')
    try:
        vocab = _label_vocabularies()
    except ImportError as exc:
        return _fail(f'--shape-fit needs the plugin core package: {exc}')
    if not isinstance(payload, dict):
        return _rejected('the --shape-fit input must be a JSON object', [], vocab)
    try:
        labels = _resolve_labels(given_status, _carried_labels(payload, vocab), vocab)
    except _LabelRejection as exc:
        return _rejected(str(exc), exc.carried, vocab)
    spec = {k: v for k, v in payload.items() if k.lower() not in LABEL_KEYS}
    try:
        result = shape_fit(spec)
    except ShapeInputError as exc:
        return _rejected(str(exc), labels, vocab)
    except ImportError as exc:
        return _fail(f'--shape-fit needs the plugin core package: {exc}')
    except (ValueError, TypeError, OverflowError, ZeroDivisionError) as exc:
        return _fail(str(exc))
    run_status = 'ok' if result['passes'] else 'failed'
    record = _labels_record(vocab['artifact_labels'](run_status, labels or [vocab['default']]), vocab)
    method = ('extended binned likelihood fit of a parametric line shape (resolution-shape-models.md, Tool hooks); '
              'saturated-model likelihood-ratio goodness of fit')
    try:
        text = json.dumps(_maybe_round({'status': run_status, **record, 'method': method, **result}), indent=2,
                          allow_nan=False)
    except ValueError:
        return _fail('result contains a non-finite number')
    print(text)
    if not result['passes']:
        print(f"calorimeter_resolution.py: the fit does not pass: {', '.join(result['statuses'])}", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    parser = JsonArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--fit', metavar='JSON',
                      help='JSON file with {"points": [[energy_gev, sigma_over_e(, uncertainty)], ...]}')
    mode.add_argument('--evaluate', action='store_true',
                      help='evaluate a given (a, b, c) instead of fitting')
    mode.add_argument('--shape-fit', metavar='JSON', dest='shape_fit',
                      help='JSON specification of a line-shape fit (resolution-shape-models.md, Tool hooks)')
    parser.add_argument('--stochastic', type=float, default=0.0, help='a, in sqrt(GeV)')
    parser.add_argument('--noise', type=float, default=0.0, help='b, in GeV')
    parser.add_argument('--constant', type=float, default=0.0, help='c, dimensionless')
    parser.add_argument('--energy', type=float, default=100.0, help='energy in GeV (default 100)')
    parser.add_argument('--valid-range', type=float, nargs=2, metavar=('LOW', 'HIGH'),
                        dest='valid_range',
                        help='evaluate: energy range (GeV) the coefficients were fitted over')
    parser.add_argument('--status', choices=STATUSES, default=None,
                        help="status label of the inputs; --fit, --evaluate: echoed as status (default: the --fit "
                             "file's status, else unvalidated); --shape-fit: added to the input's carried labels, "
                             'never replacing them (status_label, status_labels)')
    args = parser.parse_args(argv)

    status = args.status or 'unvalidated'
    if args.shape_fit:
        return _shape_fit_main(args.shape_fit, args.status)
    if args.evaluate:
        try:
            valid_range = None
            if args.valid_range is not None:
                low, high = (_finite_positive(v, 'valid-range bound') for v in args.valid_range)
                if low > high:
                    raise ValueError('valid-range LOW must not exceed HIGH')
                valid_range = (low, high)
            if args.stochastic == 0 and args.noise == 0 and args.constant == 0:
                raise ValueError('--evaluate needs at least one nonzero term (--stochastic, --noise, --constant '
                                 'all default to 0)')
            result = evaluate(args.stochastic, args.noise, args.constant, args.energy, valid_range)
            result['crossovers'] = crossover_energies(
                args.stochastic, args.noise, args.constant)
        except ValueError as exc:
            parser.error(str(exc))
        # CHK-AT-04-04: a zero (or omitted) term is a warning; the key appears only then, so three-term
        # evaluations print what they printed before.
        zero_terms = [name for name, value in (('noise', args.noise), ('constant', args.constant)) if value == 0]
        if zero_terms:
            floors = {'noise': 'no fixed energy uncertainty (electronic noise, pileup), which dominates at low energy',
                      'constant': 'the resolution has no high-energy floor'}
            result['warnings'] = [f'{name} term 0: {floors[name]}; see calorimetry-ecal-hcal.md, The resolution '
                                  'decomposition' for name in zero_terms]
        method = 'direct evaluation of a^2/E + b^2/E^2 + c^2'
    else:
        try:
            with open(args.fit, encoding='utf-8') as handle:
                payload = json.load(handle)
            if not isinstance(payload, dict) or 'points' not in payload:
                raise ValueError('fit input must be a JSON object with a "points" list')
            status = _resolve_status(args.status, payload)
            result = fit_resolution(payload['points'])
            if not result['negative_squared_terms']:
                result['at_requested_energy'] = evaluate(
                    result['stochastic'], result['noise'], result['constant'], args.energy,
                    result['energy_range_gev'])
                result['crossovers'] = crossover_energies(
                    result['stochastic'], result['noise'], result['constant'])
                if result['at_requested_energy']['extrapolated']:
                    result['warnings'].append(
                        'the requested energy is outside the fitted energy range; the value '
                        'is an extrapolation of the fitted model')
        except OSError as exc:
            return _unreadable(args.fit, exc)
        except (ValueError, TypeError, OverflowError, ZeroDivisionError) as exc:
            return _fail(str(exc))
        if result['weighted']:
            method = 'linear least squares in (a^2, b^2, c^2), weighted by the input uncertainties'
        else:
            method = ('linear least squares in (a^2, b^2, c^2), weighted by a constant relative uncertainty '
                      'of sigma/E (no per-point uncertainties given)')
        if result['negative_squared_terms']:
            result['ok'] = False
            text = json.dumps(_maybe_round({'status': status, 'method': method, **result}), indent=2,
                              allow_nan=False)
            print(text)
            print(f"calorimeter_resolution.py: error: {result['warnings'][0]}", file=sys.stderr)
            return 1

    try:
        text = json.dumps(_maybe_round({'status': status, 'method': method, **result}), indent=2, allow_nan=False)
    except ValueError:
        return _fail('result contains a non-finite number; check the input energies')
    print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
