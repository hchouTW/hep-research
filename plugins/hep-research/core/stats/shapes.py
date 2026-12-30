"""Library of normalized signal and resolution shapes, resolution convolution and lifetime fits (hep-statistics MOD-4).

Shapes (make(family, params, lo, hi, options)): each family is a raw density f(x) and its integral over the declared
range [lo, hi] (either end may be infinite where the family is normalizable there); pdf(x) = f(x) / N is normalized
over that range and zero outside it. N is a closed form where one exists (norm method "analytic"; Argus "series": a
positive-term series, or incomplete gamma functions with a continued fraction for c < 0, quadrature where these over-
or underflow and on ranges narrower than 1e-4 u_b in u = 1 - (m/m0)^2, there over Delta u = (b - a)(b + a) / m0^2 and
checked by the quadrature in m; a tabulated FFT result "piecewise-linear", the exact integral of the
interpolant), otherwise adaptive Gauss-Kronrod (7-15) quadrature ("quadrature"), finite ends direct and infinite ends
after the substitution x = a + s t / (1 - t).

  gauss                mu, sigma
  crystal-ball         mu, sigma, alpha, n; option side low (default) or high: Gaussian core, power tail beyond
                       |t| = alpha, t = (x - mu) / sigma (RooCBShape with alpha > 0 on the low side); n = 1 is the
                       logarithmic case of the tail integral
  double-crystal-ball  mu, sigma, alpha_low, n_low, alpha_high, n_high (RooCrystalBall with one sigma)
  voigtian             mu, sigma, width (Breit-Wigner FWHM, RooVoigtian convention): Re w(z) / (sigma sqrt(2 pi)),
                       z = (x - mu + i width / 2) / (sigma sqrt 2) (needs SciPy for the Faddeeva function w)
  breit-wigner         mu, width (FWHM; non-relativistic, RooBreitWigner)
  relativistic-bw      m0, gamma0; options width constant (default) or running, l (0, 1, 2), m_a, m_b, radius:
                       2 m |1 / (m0^2 - m^2 - i m0 Gamma(m))|^2, the density in m of the Breit-Wigner of hep-theory's
                       amplitudes-and-widths.md (BW parameters, not pole parameters); running width
                       Gamma(m) = gamma0 (q / q0)^(2l + 1) (m0 / m) B_l^2(q, q0) with Blatt-Weisskopf ratios
                       B_1^2 = (1 + z0) / (1 + z), B_2^2 = ((z0 - 3)^2 + 9 z0) / ((z - 3)^2 + 9 z), z = (q radius)^2
  novosibirsk          peak, width, tail (RooNovosibirsk)
  johnson-su           mu, lambda, gamma, delta (RooJohnson; CDF Phi(gamma + delta asinh((x - mu) / lambda)))
  argus                m0, c, p (RooArgusBG: m (1 - (m/m0)^2)^p exp(c (1 - (m/m0)^2)) below m0)
  exponential          slope: exp(slope x)
  decay                tau, sigma_t, bias; option acceptance {kind none | power (a, b) | histogram (edges, values),
                       time true (default) | measured}: with time true, [acceptance(t) exp(-t / tau) / tau for true
                       time t >= 0] convolved with a Gaussian resolution (mean bias, width sigma_t; sigma_t = 0 is the
                       bare exponential shifted by bias), the lifetime model of the MOD-4 spec; histogram in closed
                       form, power by one-dimensional quadrature per point; with time measured, acceptance(t_measured)
                       times the resolved exponential (the acceptance applied after the resolution)

Normalizability and moments (MOD-4 correctness conditions): a Crystal Ball tail with n <= 1 on an unbounded side is
not normalizable (reject); on a bounded side any n > 0 is allowed. Moments on an unbounded range: the mean needs
n > 2 and the variance n > 3 on a tail whose side of the range is unbounded (a tail on a bounded side is cut off);
Voigtian and Breit-Wigner with an unbounded side have no mean; the relativistic Breit-Wigner unbounded above has a
mean but no variance (density ~ m^-3), except a running width with l = 2 and radius 0 (density ~ m^-7); Johnson SU
moments are closed forms on any half line; on a
bounded range every moment exists (computed by quadrature). A moment quadrature that does not converge is reported
with converged false and null values (moments-exist not-checked), never as a missing moment.

Convolution (convolve(shape, resolution, ...)): analytic where a closed form exists (gauss x gauss -> gauss,
breit-wigner x gauss -> voigtian, decay without acceptance x gauss -> decay with the widths added in quadrature),
otherwise FFT (NumPy) on the range extended by `extend` on both sides (boundary "extend": the shape evaluated beyond
the range; "mirror": the shape inside the range reflected at both ends), zero padded so that the convolution is linear
(no wrap-around), then cut back to [lo, hi] and normalized there; the method, grid step, extension and boundary are
recorded. The resolution is gauss (sigma, mean) or any shape spec with a finite kernel range.

Fits (fit_spec): unbinned maximum likelihood of one shape (not extended) or of a sum of components with yields
(extended), through the model-spec/1 adapter "shapes-unbinned" (hep-statistics R1b; registered when this module is
imported): the NLL is model_spec.ModelSpec.nll of a spec-form document, minimized with fit_diagnostics.newton_fit in
coordinates where each free parameter is measured in units of its estimated error (newton_fit's finite-difference
steps are absolute, so narrow peaks at large locations need this), errors from the inverse Hessian (errors_note says
why errors are missing). When the search does not converge, a minimum on a bound of the parameter table (a yield at
0) is tested (_bound_kkt): the free parameters within three errors of their nearer bound (lower or upper) are set to
it, the others refitted (newton_fit verdict), the value must not exceed the search's end value, and
fit_diagnostics.boundary_minimum judges the point in units of each parameter's error, measured one-sided from the bound
(first order: the derivative into the range not below -1e-4 per error; second order for weakly active bounds). Not
accepted either: a boundary_minimum result that needs a profile scan (boundary_hessian_singular), a first-order step
that does not move the parameter, an error at the bound below 0.1 of the error one error inside (at most half the
range inside: a collapsed unit), or -ln L at that inside point below its value on the bound (a shallow bound minimum
on a plateau). The accepted point is a local minimum on the bound (as newton_fit's are local); a
weakly active bound with a flat direction needs a profile scan, and the fit stays failed. If the test fails, the
search restarts one error inside the bounds (a start on a bound with the minimum inside) and the restarted minimum is
taken if it is not above the first search's end value. That restart is tested for yields (440 and 20 200 events,
started at 0) and Gaussian locations (errors up to 1.4e4 in their own units, e.g. width 1e5 with 50 events); for a
location of a heavy-tailed or concave shape (Johnson SU, Voigtian, Breit-Wigner, relativistic Breit-Wigner, Crystal
Ball) started on a bound far from the data, where -ln L is concave, it can stay failed: start inside the range.
Accepted: fit-converged pass, parameter-at-bound warn, no Hessian error for the parameter at the bound.
Limitation: candidates are tested together; a set of several near-bound parameters of which only some are active is
not split, and such a fit stays failed. A lifetime fit is a fit of the decay family.

Applicability (tool contract contracts/tool_contracts/shapes.json, read through applicability_table.json): operations
evaluate, convolve and fit; conditions parameters-in-domain (reject), normalizable-on-range (reject), moments-exist
(reject, when moments are asked for), normalization-verified (fail: the normalization checked against an independent
integral (direct quadrature of the raw density, after the endpoint substitution for Argus, interval by interval for
a tabulated FFT result), relative difference at most 1e-8; not-checked when the check integral cannot converge, as
for very heavy power tails on an unbounded range), fft-extension and fft-grid-step (warn; a kernel with a step, see
the record's kernel_max_step, limits the FFT accuracy to ~1e-4 of the peak), events-inside-range (reject),
fit-converged (fail), parameter-at-bound (warn), fft-discretization (warn: the FFT result's discretization
estimate, trapezoid on the grid against every second point, at most 1e-8: a Richardson estimate of the error of the
interpolant's integral, not a pointwise accuracy of the convolution (about 1e-6 of the peak for smooth kernels); the
normalization check of an FFT result re-integrates the same interpolant).

CLI: python3 core/stats/shapes.py evaluate|convolve|fit --input FILE [--applicability FILE] prints JSON labeled
[General method]. Exit codes: 0 ok; 1 failed (a fail condition fired); 2 rejected input; 3 the applicability
declaration is missing.
Standard library only, except the voigtian family (SciPy) and FFT convolution (NumPy), imported when used.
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

import bisect as _bisect
import heapq
import json
import math
from pathlib import Path
from typing import Any, cast

LABEL = "[General method]"
ENTRY = "core/stats/shapes.py"   # the key of the declarations in the applicability table
MODEL_SPEC_ID = "shapes-unbinned"
NORM_TOL = 1e-8                  # normalization-verified: relative difference of two independent integrals
QUAD_REL = 1e-12                 # target relative accuracy of the adaptive quadrature
QUAD_MAX_INTERVALS = 4000
FOURIER_EXTEND_WIDTHS = 10.0         # default extension of the FFT range, in resolution widths
FOURIER_POINTS = 1 << 14             # default FFT grid points over the extended range
SQRT2 = math.sqrt(2.0)
SQRT_HALF_PI = math.sqrt(0.5 * math.pi)
SQRT_2PI = math.sqrt(2.0 * math.pi)
INF = math.inf


class ShapeError(ValueError):
    """Unusable input: exit 2 (rejected). cond names the applicability condition, when one applies."""

    def __init__(self, message: str, cond: str | None = None):
        super().__init__(message)
        self.cond = cond


# ------------------------------------------------------------------------------------------- quadrature
_XGK = (0.991455371120812639206854697526329, 0.949107912342758524526189684047851, 0.864864423359769072789712788640926,
        0.741531185599394439863864773280788, 0.586087235467691130294144845693013, 0.405845151377397166906606412076961,
        0.207784955007898467600689403773245, 0.0)
_WGK = (0.022935322010529224963732008058970, 0.063092092629978553290700663189204, 0.104790010322250183839876322541518,
        0.140653259715525918745189590510238, 0.169004726639267902826583426598550, 0.190350578064785409913256402421014,
        0.204432940075298892414161999234649, 0.209482141084727828012999174891714)
_WG = (0.129484966168869693270611432679082, 0.279705391489276667901467771423780, 0.381830050505118944950369775488975,
       0.417959183673469387755102040816327)


def _gk15(f, a: float, b: float) -> tuple[float, float]:
    c, h = 0.5 * (a + b), 0.5 * (b - a)
    fc = f(c)
    k, g = fc * _WGK[7], fc * _WG[3]
    for j in range(7):
        x = h * _XGK[j]
        s = f(c - x) + f(c + x)
        k += _WGK[j] * s
        if j % 2 == 1:
            g += _WG[j // 2] * s
    return k * h, abs((k - g) * h)


def integrate(f, a: float, b: float, breaks=(), rel: float = QUAD_REL, abs_tol: float = 0.0,
              max_intervals: int = QUAD_MAX_INTERVALS, scale: float | None = None) -> tuple[float, float, bool]:
    """Adaptive Gauss-Kronrod 7-15 integral of f over [a, b] (ends may be infinite; breaks split the range first).
    scale: the length scale s of the infinite-end substitution (at least the distance of the farthest break; 1 when
    neither is given). Returns (value, error estimate, converged)."""
    if not a < b:
        return 0.0, 0.0, True
    lo, hi, integrand = a, b, f
    if math.isinf(a) and math.isinf(b):
        pts = sorted(x for x in breaks if math.isfinite(x))
        c = pts[len(pts) // 2] if pts else 0.0
        v1, e1, ok1 = integrate(f, -INF, c, [x for x in breaks if x < c], rel, abs_tol, max_intervals, scale)
        v2, e2, ok2 = integrate(f, c, INF, [x for x in breaks if x > c], rel, abs_tol, max_intervals, scale)
        return v1 + v2, e1 + e2, ok1 and ok2
    if math.isinf(b) or math.isinf(a):
        # x = base + sign * s t / (1 - t), t in [0, 1): the finite breaks map to interior t points
        base, sign = (a, 1.0) if math.isinf(b) else (b, -1.0)
        fin = [x for x in breaks if math.isfinite(x) and (x - base) * sign > 0]
        s = max([abs(x - base) for x in fin] + [scale if scale and scale > 0 else (0.0 if fin else 1.0)])

        def mapped(t, f=f, base=base, sign=sign, s=s):
            if t >= 1.0:
                return 0.0
            u = s * t / (1.0 - t)
            return f(base + sign * u) * s / (1.0 - t) ** 2
        lo, hi, integrand = 0.0, 1.0, mapped
        breaks = [abs(x - base) / (abs(x - base) + s) for x in fin]
    pts = [lo] + sorted({x for x in breaks if lo < x < hi}) + [hi]
    heap: list[tuple[float, float, float, float]] = []
    total, err = 0.0, 0.0
    for x1, x2 in zip(pts, pts[1:]):
        v, e = _gk15(integrand, x1, x2)
        heapq.heappush(heap, (-e, x1, x2, v))
        total += v
        err += e
    while err > max(abs_tol, rel * abs(total)) and len(heap) < max_intervals:
        ne, x1, x2, v = heapq.heappop(heap)
        m = 0.5 * (x1 + x2)
        if not x1 < m < x2:
            heapq.heappush(heap, (ne, x1, x2, v))
            break
        va, ea = _gk15(integrand, x1, m)
        vb, eb = _gk15(integrand, m, x2)
        total += va + vb - v
        err += ea + eb + ne
        heapq.heappush(heap, (-ea, x1, m, va))
        heapq.heappush(heap, (-eb, m, x2, vb))
    err = sum(-h[0] for h in heap)
    total = math.fsum(h[3] for h in heap)
    if not math.isfinite(total):
        return total, INF, False
    return total, err, err <= max(abs_tol, rel * abs(total)) * 10.0


# ------------------------------------------------------------------------------------------- special functions
def _phi(z: float) -> float:
    """Standard normal CDF, accurate in both tails."""
    return 0.5 * math.erfc(-z / SQRT2)


def erfcx(z: float) -> float:
    """exp(z^2) erfc(z) for z >= 0 without overflow (asymptotic series above 25)."""
    if z < 25.0:
        return math.exp(z * z) * math.erfc(z)
    z2 = 1.0 / (2.0 * z * z)
    series, term = 1.0, 1.0
    for k in range(1, 8):
        term *= -(2 * k - 1) * z2
        series += term
    return series / (z * math.sqrt(math.pi))


def _gauss_t_integral(a: float, b: float) -> float:
    """Integral of exp(-t^2/2) over [a, b] (infinite ends allowed), erfc in either tail."""
    if b <= a:
        return 0.0
    if a >= 0.0:
        return SQRT_HALF_PI * (math.erfc(a / SQRT2) - math.erfc(b / SQRT2))
    if b <= 0.0:
        return SQRT_HALF_PI * (math.erfc(-b / SQRT2) - math.erfc(-a / SQRT2))
    return SQRT_HALF_PI * (math.erf(b / SQRT2) - math.erf(a / SQRT2))


def _power_integral(n: float, v1: float, v2: float) -> float:
    """Integral of v^-n over [v1, v2], 0 < v1 <= v2 (v2 may be inf for n > 1); n = 1 is the logarithm."""
    if v2 <= v1:
        return 0.0
    u = 1.0 - n
    if math.isinf(v2):
        return v1 ** u / (n - 1.0)
    d = math.log(v2) - math.log(v1)
    if u == 0.0:
        return d
    return math.exp(u * math.log(v1)) * math.expm1(u * d) / u


# ------------------------------------------------------------------------------------------- families
def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


class Family:
    """One raw density with its parameters; subclasses define raw(), and integral() where a closed form exists."""
    name = ""
    params: tuple = ()
    options: dict = {}

    def __init__(self, p: dict, opts: dict, lo: float, hi: float):
        self.p, self.opts, self.lo, self.hi = p, opts, lo, hi

    def check(self) -> None:          # parameters-in-domain and normalizable-on-range; raise ShapeError(cond=...)
        pass

    def raw(self, x: float) -> float:
        raise NotImplementedError

    norm_label = "analytic"            # how integral() is computed (closed form; "series" for a convergent series)
    check_label = "direct adaptive quadrature"
    check_rel = 1e-13                  # target relative accuracy of the check quadrature

    def integral(self, a: float, b: float):   # closed-form integral of raw over [a, b], or None
        return None

    def integral_numeric(self, a: float, b: float):
        """(value, error, converged) of a numeric integral of raw over [a, b] that is better than the direct
        quadrature of raw (e.g. one dimension less), or None (direct quadrature)."""
        return None

    def check_integral(self, a: float, b: float):
        """(value, error, converged) of the independent integral used by the normalization check, or None (direct
        adaptive quadrature of raw at check_rel)."""
        return None

    def range_moments(self, order: int):
        """(mean, variance) on a half-unbounded or unbounded range in closed form, used when unbounded_moments() has
        none; None if not available."""
        return None

    def breaks(self) -> list:
        return []

    def scale(self) -> float:          # a typical width, for the infinite-range substitution
        return 1.0

    def unbounded_moments(self, order: int):
        """(mean, variance) on (-inf, inf) or a half line in closed form, None if not available; raise ShapeError
        (moments-exist) if a requested moment diverges."""
        return None

    def bounded_needed(self) -> bool:  # numeric families without a closed form on infinite ranges still work
        return False


def _need(cond: bool, message: str, cond_id: str = "parameters-in-domain") -> None:
    if not cond:
        raise ShapeError(message, cond_id)


class Gauss(Family):
    name, params = "gauss", ("mu", "sigma")

    def check(self):
        _need(self.p["sigma"] > 0, "gauss: sigma must be > 0")

    def raw(self, x):
        t = (x - self.p["mu"]) / self.p["sigma"]
        return math.exp(-0.5 * t * t)

    def integral(self, a, b):
        mu, s = self.p["mu"], self.p["sigma"]
        return s * _gauss_t_integral((a - mu) / s, (b - mu) / s)

    def breaks(self):
        return [self.p["mu"]]

    def scale(self):
        return self.p["sigma"]

    def unbounded_moments(self, order):
        return self.p["mu"], self.p["sigma"] ** 2


def _cb_t_integral(t1: float, t2: float, low, high) -> float:
    """Integral over t in [t1, t2] of the Gaussian core with tails low = (alpha, n) below t = -alpha and high above
    t = alpha (None: no tail). Tail beyond the join at s = |t| - alpha >= 0: exp(-alpha^2/2) (1 + alpha s / n)^-n."""
    if t2 <= t1:
        return 0.0
    al = low[0] if low else INF
    ah = high[0] if high else INF
    total = 0.0
    if low and t1 < -al:
        a, n = low
        c = a / n
        s1, s2 = -a - min(t2, -a), -a - t1                 # 0 <= s1 < s2 (s2 may be inf)
        total += math.exp(-0.5 * a * a) / c * _power_integral(n, 1.0 + c * s1, 1.0 + c * s2 if math.isfinite(s2) else INF)
    c1, c2 = max(t1, -al), min(t2, ah)
    if c2 > c1:
        total += _gauss_t_integral(c1, c2)
    if high and t2 > ah:
        a, n = high
        c = a / n
        s1, s2 = max(t1, a) - a, t2 - a
        total += math.exp(-0.5 * a * a) / c * _power_integral(n, 1.0 + c * s1, 1.0 + c * s2 if math.isfinite(s2) else INF)
    return total


def _cb_t_density(t: float, low, high) -> float:
    if low and t < -low[0]:
        a, n = low
        return math.exp(-0.5 * a * a - n * math.log1p(a * (-a - t) / n))
    if high and t > high[0]:
        a, n = high
        return math.exp(-0.5 * a * a - n * math.log1p(a * (t - a) / n))
    return math.exp(-0.5 * t * t)


def _cb_t_moments(low, high, order: int):
    """(mean, variance) of t over (-inf, inf) for the core with tails; ShapeError if a requested moment diverges."""
    al = low[0] if low else INF
    ah = high[0] if high else INF
    ea = (lambda a: math.exp(-0.5 * a * a))
    m = [_gauss_t_integral(-al, ah),
         (ea(al) if low else 0.0) - (ea(ah) if high else 0.0),
         0.0]
    m[2] = ((-al) * ea(al) if low else 0.0) - (ah * ea(ah) if high else 0.0) + m[0]
    for side, spec in (("low", low), ("high", high)):
        if not spec:
            continue
        a, n = spec
        c = a / n
        for k, need in ((1, 2.0), (2, 3.0)):
            if order >= k and not n > need:
                raise ShapeError(f"the {'mean' if k == 1 else 'variance'} of a Crystal Ball tail on an unbounded range "
                                 f"needs n > {need:g} (n_{side} = {n:g})", "moments-exist")
        e = ea(a)
        s0 = e / (c * (n - 1.0))
        s1 = e / (c ** 2 * (n - 1.0) * (n - 2.0)) if n > 2 else 0.0
        s2 = 2.0 * e / (c ** 3 * (n - 1.0) * (n - 2.0) * (n - 3.0)) if n > 3 else 0.0
        sign = -1.0 if side == "low" else 1.0
        m[0] += s0
        m[1] += sign * (a * s0 + s1)
        m[2] += a * a * s0 + 2.0 * a * s1 + s2
    mean = m[1] / m[0]
    return mean, (m[2] / m[0] - mean * mean) if order >= 2 else None


class CrystalBall(Family):
    name = "crystal-ball"
    params: tuple = ("mu", "sigma", "alpha", "n")
    options = {"side": "low"}

    def tails(self):
        spec = (self.p["alpha"], self.p["n"])
        return (spec, None) if self.opts.get("side", "low") == "low" else (None, spec)

    def check(self):
        _need(self.opts.get("side", "low") in ("low", "high"), "crystal-ball: option side is low or high")
        for k in ("sigma", "alpha", "n"):
            _need(self.p[k] > 0, f"{self.name}: {k} must be > 0")
        self._check_tails()

    def _check_tails(self):
        low, high = self.tails()
        if low and math.isinf(self.lo) and not low[1] > 1.0:
            raise ShapeError(f"{self.name}: a low tail with n = {low[1]:g} <= 1 is not normalizable on a range "
                             "unbounded below; bound the range or use n > 1", "normalizable-on-range")
        if high and math.isinf(self.hi) and not high[1] > 1.0:
            raise ShapeError(f"{self.name}: a high tail with n = {high[1]:g} <= 1 is not normalizable on a range "
                             "unbounded above; bound the range or use n > 1", "normalizable-on-range")

    def _t(self, x):
        return (x - self.p["mu"]) / self.p["sigma"]

    def raw(self, x):
        low, high = self.tails()
        return _cb_t_density(self._t(x), low, high)

    def integral(self, a, b):
        low, high = self.tails()
        return self.p["sigma"] * _cb_t_integral(self._t(a), self._t(b), low, high)

    def breaks(self):
        low, high = self.tails()
        mu, s = self.p["mu"], self.p["sigma"]
        return [mu] + ([mu - low[0] * s] if low else []) + ([mu + high[0] * s] if high else [])

    def scale(self):
        return self.p["sigma"]

    def unbounded_moments(self, order):
        low, high = self.tails()
        if not (math.isinf(self.lo) and math.isinf(self.hi)):
            return None
        mean, var = _cb_t_moments(low, high, order)
        return self.p["mu"] + self.p["sigma"] * mean, (self.p["sigma"] ** 2 * var if var is not None else None)


class DoubleCrystalBall(CrystalBall):
    name, params, options = "double-crystal-ball", ("mu", "sigma", "alpha_low", "n_low", "alpha_high", "n_high"), {}

    def tails(self):
        return (self.p["alpha_low"], self.p["n_low"]), (self.p["alpha_high"], self.p["n_high"])

    def check(self):
        for k in ("sigma", "alpha_low", "n_low", "alpha_high", "n_high"):
            _need(self.p[k] > 0, f"{self.name}: {k} must be > 0")
        self._check_tails()


class Voigtian(Family):
    name, params = "voigtian", ("mu", "sigma", "width")

    def check(self):
        _need(self.p["sigma"] > 0, "voigtian: sigma must be > 0 (sigma = 0 is breit-wigner)")
        _need(self.p["width"] >= 0, "voigtian: width must be >= 0")
        from scipy.special import wofz   # noqa: F401  (needs SciPy)

    def raw(self, x):
        from scipy.special import wofz
        s = self.p["sigma"] * SQRT2
        return float(wofz(complex(x - self.p["mu"], 0.5 * self.p["width"]) / s).real) / (self.p["sigma"] * SQRT_2PI)

    def integral(self, a, b):
        return 1.0 if math.isinf(a) and math.isinf(b) else None

    def breaks(self):
        return [self.p["mu"]]

    def scale(self):
        return self.p["sigma"] + self.p["width"]

    def unbounded_moments(self, order):
        if self.p["width"] > 0 and (math.isinf(self.lo) or math.isinf(self.hi)):
            raise ShapeError("a Voigtian with width > 0 has Lorentzian tails: no mean on an unbounded range",
                             "moments-exist")
        if math.isinf(self.lo) and math.isinf(self.hi):
            return self.p["mu"], self.p["sigma"] ** 2
        return None


class BreitWigner(Family):
    name, params = "breit-wigner", ("mu", "width")

    def check(self):
        _need(self.p["width"] > 0, "breit-wigner: width must be > 0")

    def raw(self, x):
        d = x - self.p["mu"]
        return 1.0 / (d * d + 0.25 * self.p["width"] ** 2)

    def integral(self, a, b):
        g = 0.5 * self.p["width"]

        def anti(x):
            return 0.5 * math.pi if x == INF else (-0.5 * math.pi if x == -INF else math.atan((x - self.p["mu"]) / g))
        return (anti(b) - anti(a)) / g

    def breaks(self):
        return [self.p["mu"]]

    def scale(self):
        return self.p["width"]

    def unbounded_moments(self, order):
        if math.isinf(self.lo) or math.isinf(self.hi):
            raise ShapeError("a Breit-Wigner (Cauchy) has no mean on an unbounded range", "moments-exist")
        return None


class RelativisticBreitWigner(Family):
    name, params = "relativistic-bw", ("m0", "gamma0")
    options = {"width": "constant", "l": 0, "m_a": 0.0, "m_b": 0.0, "radius": 0.0}

    def check(self):
        _need(self.p["m0"] > 0 and self.p["gamma0"] > 0, "relativistic-bw: m0 and gamma0 must be > 0")
        o = self.opts
        _need(o.get("width", "constant") in ("constant", "running"), "relativistic-bw: option width is constant or running")
        _need(o.get("l", 0) in (0, 1, 2), "relativistic-bw: option l is 0, 1 or 2")
        for k in ("m_a", "m_b", "radius"):
            _need(_finite(o.get(k, 0.0)) and o.get(k, 0.0) >= 0, f"relativistic-bw: option {k} must be >= 0")
        if o.get("width") == "running":
            thr = o.get("m_a", 0.0) + o.get("m_b", 0.0)
            _need(self.p["m0"] > thr, "relativistic-bw: a running width needs m0 above the threshold m_a + m_b")
            if self.lo < thr:
                raise ShapeError(f"relativistic-bw: the range starts below the threshold m_a + m_b = {thr:g}, where the "
                                 "running width is undefined", "normalizable-on-range")
        if self.lo < 0:
            raise ShapeError("relativistic-bw: a mass range starts at >= 0", "normalizable-on-range")

    def _q(self, m):
        ma, mb = self.opts.get("m_a", 0.0), self.opts.get("m_b", 0.0)
        v = (m * m - (ma + mb) ** 2) * (m * m - (ma - mb) ** 2)
        return math.sqrt(max(v, 0.0)) / (2.0 * m)

    def gamma(self, m):
        if self.opts.get("width", "constant") == "constant":
            return self.p["gamma0"]
        m0, l, r = self.p["m0"], self.opts.get("l", 0), self.opts.get("radius", 0.0)
        q, q0 = self._q(m), self._q(m0)
        z, z0 = (q * r) ** 2, (q0 * r) ** 2
        b2 = 1.0 if l == 0 else ((1.0 + z0) / (1.0 + z) if l == 1 else ((z0 - 3.0) ** 2 + 9.0 * z0) / ((z - 3.0) ** 2 + 9.0 * z))
        return self.p["gamma0"] * (q / q0) ** (2 * l + 1) * (m0 / m) * b2

    def raw(self, x):
        if x <= 0.0:
            return 0.0
        m0 = self.p["m0"]
        g = self.gamma(x)
        return 2.0 * x / ((m0 * m0 - x * x) ** 2 + (m0 * g) ** 2)

    def breaks(self):
        m0, g = self.p["m0"], self.p["gamma0"]
        return [m0 - 3 * g, m0 - g, m0, m0 + g, m0 + 3 * g]

    def unbounded_moments(self, order):
        """Unbounded above, the density 2m / ((m0^2 - m^2)^2 + m0^2 Gamma^2) falls as m^-3 unless m0 Gamma grows
        faster than m^2: a constant width, l = 0, a Blatt-Weisskopf radius > 0 (Gamma tends to a constant) and l = 1
        with radius 0 (Gamma ~ m^2, the same order as m^2 - m0^2) all give m^-3: the mean exists, the variance does
        not. Only l = 2 with radius 0 (Gamma ~ m^4, density ~ m^-7) has a variance. The values come from quadrature."""
        o = self.opts
        steep = o.get("width", "constant") == "running" and o.get("l", 0) == 2 and o.get("radius", 0.0) == 0
        if order >= 2 and math.isinf(self.hi) and not steep:
            raise ShapeError("relativistic-bw: unbounded above the density falls as m^-3, so the variance does not "
                             "exist (the mean does)", "moments-exist")
        return None

    def scale(self):
        return self.p["gamma0"]


class Novosibirsk(Family):
    name, params = "novosibirsk", ("peak", "width", "tail")
    XI = 2.3548200450309494   # 2 sqrt(ln 4)

    def check(self):
        _need(self.p["width"] > 0, "novosibirsk: width must be > 0")

    def raw(self, x):
        peak, width, tail = self.p["peak"], self.p["width"], self.p["tail"]
        if abs(tail) < 1e-7:
            return math.exp(-0.5 * ((x - peak) / width) ** 2)
        arg = 1.0 - (x - peak) * tail / width
        if arg < 1e-7:
            return 0.0
        lg = math.log(arg)
        w0 = (2.0 / self.XI) * math.asinh(tail * self.XI * 0.5)
        w2 = w0 * w0
        return math.exp(-0.5 / w2 * lg * lg - 0.5 * w2)

    def breaks(self):
        peak, width, tail = self.p["peak"], self.p["width"], self.p["tail"]
        out = [peak - 2 * width, peak, peak + 2 * width]
        if abs(tail) >= 1e-7:
            out.append(peak + width / tail * (1.0 - 1e-7))
        return out

    def scale(self):
        return self.p["width"]


class JohnsonUnbounded(Family):
    name, params = "johnson-su", ("mu", "lambda", "gamma", "delta")

    def check(self):
        _need(self.p["lambda"] > 0 and self.p["delta"] > 0, "johnson-su: lambda and delta must be > 0")

    def raw(self, x):
        z = (x - self.p["mu"]) / self.p["lambda"]
        e = self.p["gamma"] + self.p["delta"] * math.asinh(z)
        return self.p["delta"] / (self.p["lambda"] * SQRT_2PI) / math.sqrt(1.0 + z * z) * math.exp(-0.5 * e * e)

    def _u(self, x):
        if math.isinf(x):
            return x
        return self.p["gamma"] + self.p["delta"] * math.asinh((x - self.p["mu"]) / self.p["lambda"])

    def integral(self, a, b):
        ua, ub = self._u(a), self._u(b)
        return _gauss_t_integral(ua, ub) / SQRT_2PI

    def breaks(self):
        return [self.p["mu"]]

    def scale(self):
        return self.p["lambda"]

    def unbounded_moments(self, order):
        if not (math.isinf(self.lo) and math.isinf(self.hi)):
            return None
        lam, g, d = self.p["lambda"], self.p["gamma"], self.p["delta"]
        w = math.exp(1.0 / (d * d))
        mean = self.p["mu"] - lam * math.sqrt(w) * math.sinh(g / d)
        var = 0.5 * lam * lam * (w - 1.0) * (w * math.cosh(2.0 * g / d) + 1.0)
        return mean, var

    def range_moments(self, order):
        """Truncated moments in closed form: u = gamma + delta asinh((x - mu)/lambda) is a standard normal truncated
        to [u(lo), u(hi)] and x = mu + lambda sinh((u - gamma)/delta), so E exp(k w), w = (u - gamma)/delta, is
        exp(s^2/2 - k gamma/delta) Z(u_lo - s, u_hi - s) / Z(u_lo, u_hi) with s = k/delta (all moments exist)."""
        lam, g, d = self.p["lambda"], self.p["gamma"], self.p["delta"]
        ua, ub = self._u(self.lo), self._u(self.hi)
        z = _gauss_t_integral(ua, ub)
        try:
            def e(k):
                sk = k / d
                return math.exp(0.5 * sk * sk - k * g / d) * _gauss_t_integral(ua - sk, ub - sk) / z
            sh = 0.5 * (e(1) - e(-1))
            mean = self.p["mu"] + lam * sh
            var = lam * lam * (0.25 * (e(2) + e(-2) - 2.0) - sh * sh) if order >= 2 else None
        except (OverflowError, ZeroDivisionError):
            return None
        if not math.isfinite(mean) or (var is not None and not (math.isfinite(var) and var >= 0)):
            return None
        return mean, var


def _argus_g(u: float, p: float, c: float) -> float:
    """Integral of t^p exp(c t) over [0, u] (p > -1, c >= 0) as a series of positive terms (Argus.integral)."""
    if u <= 0.0:
        return 0.0
    a = p + 1.0
    x, term, total, k = c * u, 1.0, 0.0, 0
    while k < 100000:
        t = term / (a + k)
        total += t
        if t <= 1e-17 * total and k > x:
            break
        k += 1
        term *= x / k
    return u ** a * total


def _gamma_lower_scaled(a: float, x: float) -> float:
    """gamma(a, x) / (exp(-x) x^a), the series of positive terms sum_k x^k / (a (a+1) ... (a+k)); for x < a + 1."""
    term = 1.0 / a
    total, k = term, 0
    while k < 100000 and term > 1e-17 * total:
        k += 1
        term *= x / (a + k)
        total += term
    return total


def _gamma_upper_scaled(a: float, x: float) -> float:
    """Gamma(a, x) / (exp(-x) x^a) by its continued fraction (modified Lentz); for x >= a + 1."""
    tiny = 1e-300
    b = x + 1.0 - a
    c, d = 1.0 / tiny, 1.0 / b
    h = d
    for i in range(1, 100000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = tiny if abs(d) < tiny else d
        c = b + an / c
        c = tiny if abs(c) < tiny else c
        d = 1.0 / d
        step = d * c
        h *= step
        if abs(step - 1.0) < 1e-16:
            break
    return h


def _argus_negative_c(ub: float, ua: float, p: float, b: float) -> float:
    """Integral of u^p exp(-b u) over [ub, ua] (b > 0) through incomplete gamma functions without subtracting nearly
    equal numbers: (Gamma(a, x_b) - Gamma(a, x_a)) / b^a with x = b u, a = p + 1, each written as exp(-x) x^a times its
    scaled series or continued fraction, in logarithms (no overflow for large b u)."""
    a = p + 1.0
    xb, xa = b * ub, b * ua

    def pre(x):   # log of exp(-x) x^a / b^a
        return -x + a * math.log(x) - a * math.log(b)
    if xb >= a + 1.0:
        # both upper: Gamma(a, x_b) [1 - Gamma(a, x_a) / Gamma(a, x_b)]
        hb, ha = _gamma_upper_scaled(a, xb), _gamma_upper_scaled(a, xa)
        return math.exp(pre(xb)) * (hb - math.exp(pre(xa) - pre(xb)) * ha)
    lower_b = math.exp(pre(xb)) * _gamma_lower_scaled(a, xb) if xb > 0.0 else 0.0
    if xa < a + 1.0:
        return math.exp(pre(xa)) * _gamma_lower_scaled(a, xa) - lower_b
    upper_a = math.exp(pre(xa)) * _gamma_upper_scaled(a, xa)
    return math.exp(math.lgamma(a) - a * math.log(b)) - upper_a - lower_b


class Argus(Family):
    name, params = "argus", ("m0", "c", "p")

    def check(self):
        _need(self.p["m0"] > 0, "argus: m0 must be > 0")
        _need(self.p["p"] > -1, "argus: p must be > -1")
        if not (self.lo >= 0 and self.lo < self.p["m0"]):
            raise ShapeError("argus: the range must start at >= 0 and below the endpoint m0", "normalizable-on-range")

    def raw(self, x):
        m0 = self.p["m0"]
        if x < 0 or x >= m0:
            return 0.0
        u = (m0 - x) * (m0 + x) / (m0 * m0)   # factored: no cancellation near the endpoint
        return x * u ** self.p["p"] * math.exp(self.p["c"] * u)

    norm_label = "series"
    check_label = "adaptive quadrature after the endpoint substitution v = u^(p+1)"

    def _u_range(self, a, b):
        m0 = self.p["m0"]
        a, b = max(a, 0.0), min(b, m0)
        if b <= a:
            return None
        return (m0 - b) * (m0 + b) / (m0 * m0), (m0 - a) * (m0 + a) / (m0 * m0)

    def _narrow(self, a, b):
        """(u_b, Delta u) for a range whose width in u is below 1e-4 u_b (u_b > 0), else None. Delta u = (b - a)
        (b + a) / m0^2 is computed from the range itself: the difference u_a - u_b of the two rounded endpoints, and
        any closed form evaluated at them, would lose the digits that the narrowness cancels."""
        m0 = self.p["m0"]
        a, b = max(a, 0.0), min(b, m0)
        if b <= a or b >= m0:
            return None
        ub = (m0 - b) * (m0 + b) / (m0 * m0)
        du = (b - a) * (b + a) / (m0 * m0)
        return (ub, du) if du <= 1e-4 * ub else None

    def integral(self, a, b):
        """With u = 1 - (m/m0)^2 the integral is (m0^2 / 2) times the integral of u^p exp(c u) over [u_b, u_a]. For
        c >= 0: G(u_a) - G(u_b), G(U) = sum_k c^k U^(p+1+k) / (k! (p+1+k)) (positive terms). For c < 0: incomplete
        gamma functions, the upper one by its continued fraction where x = -c u >= p + 2, so that ranges far below m0
        with strongly negative c do not cancel (_argus_negative_c). None (quadrature instead) if the result is not a
        finite positive number (floating-point overflow or underflow), or for a range narrower than 1e-4 u_b in u
        (integral_numeric)."""
        r = self._u_range(a, b)
        if r is None:
            return 0.0
        if self._narrow(a, b) is not None:
            return None
        m0, c, p = self.p["m0"], self.p["c"], self.p["p"]
        try:
            if c >= 0.0:
                v = _argus_g(r[1], p, c) - _argus_g(r[0], p, c)
            else:
                v = _argus_negative_c(r[0], r[1], p, -c)
        except (OverflowError, ValueError, ZeroDivisionError):
            return None
        if not (math.isfinite(v) and v > 0.0):
            return None
        return 0.5 * m0 * m0 * v

    def integral_numeric(self, a, b):
        """Fallback when the series is not used. A narrow range (_narrow): (m0^2 / 2) times the adaptive quadrature
        of (u_b + t)^p exp(c (u_b + t)) over t in [0, Delta u], with Delta u from the range itself; the check is then
        the direct quadrature of the density in m (check_integral returns None). Otherwise (floating-point overflow
        or underflow of the series) the endpoint-substituted quadrature of check_integral."""
        nr = self._narrow(a, b)
        if nr is not None:
            ub, du = nr
            m0, c, p = self.p["m0"], self.p["c"], self.p["p"]
            v, e, ok = integrate(lambda t: (ub + t) ** p * math.exp(c * (ub + t)), 0.0, du)
            return 0.5 * m0 * m0 * v, 0.5 * m0 * m0 * e, ok
        return self.check_integral(a, b, force=True)

    def check_integral(self, a, b, force=False):
        """Independent of the series: through u = v^(1/(p+1)) the integral is (m0^2 / (2 (p+1))) times the integral
        of exp(c v^(1/(p+1))) dv, a smooth integrand without the endpoint singularity, by adaptive quadrature. When
        that quadrature is itself the normalization (the series fell back), the check is the direct quadrature."""
        if (not force and self.integral(a, b) is None) or self._narrow(a, b) is not None:
            return None
        r = self._u_range(a, b)
        if r is None:
            return 0.0, 0.0, True
        m0, c, p = self.p["m0"], self.p["c"], self.p["p"]
        k = 1.0 / (p + 1.0)
        v, e, ok = integrate(lambda v: math.exp(c * v ** k) if v > 0 else 1.0, r[0] ** (p + 1.0), r[1] ** (p + 1.0),
                             rel=self.check_rel)
        f = m0 * m0 / (2.0 * (p + 1.0))
        return f * v, f * e, ok

    def breaks(self):
        return [self.p["m0"]]

    def scale(self):
        return self.p["m0"]


class Exponential(Family):
    name, params = "exponential", ("slope",)

    def check(self):
        sl = self.p["slope"]
        if (math.isinf(self.hi) and not sl < 0) or (math.isinf(self.lo) and not sl > 0):
            raise ShapeError("exponential: not normalizable on this range (an unbounded end needs the slope to fall "
                             "towards it)", "normalizable-on-range")

    def _x0(self):
        return self.lo if math.isfinite(self.lo) else (self.hi if math.isfinite(self.hi) else 0.0)

    def raw(self, x):
        return math.exp(self.p["slope"] * (x - self._x0()))

    def integral(self, a, b):
        sl, x0 = self.p["slope"], self._x0()
        if sl == 0.0:
            return b - a
        ea = 0.0 if math.isinf(a) else math.exp(sl * (a - x0))
        eb = 0.0 if math.isinf(b) else math.exp(sl * (b - x0))
        return (eb - ea) / sl

    def scale(self):
        return 1.0 / abs(self.p["slope"]) if self.p["slope"] else 1.0

    def unbounded_moments(self, order):
        sl = self.p["slope"]
        if math.isinf(self.hi) and math.isfinite(self.lo):
            return self.lo - 1.0 / sl, 1.0 / (sl * sl)
        if math.isinf(self.lo) and math.isfinite(self.hi):
            return self.hi - 1.0 / sl, 1.0 / (sl * sl)
        return None


class Decay(Family):
    name, params, options = "decay", ("tau", "sigma_t", "bias"), {"acceptance": {"kind": "none"}}

    def check(self):
        _need(self.p["tau"] > 0, "decay: tau must be > 0")
        _need(self.p["sigma_t"] >= 0, "decay: sigma_t must be >= 0")
        acc = self.opts.get("acceptance", {"kind": "none"})
        _need(isinstance(acc, dict) and acc.get("kind") in ("none", "power", "histogram"),
              "decay: option acceptance is {kind: none | power | histogram, time?: true | measured}")
        _need(acc.get("time", "true") in ("true", "measured"),
              "decay: acceptance.time is true (default: acceptance of the true decay time, before the resolution) or "
              "measured (acceptance of the measured time)")
        if acc["kind"] == "power":
            _need(_finite(acc.get("a")) and acc["a"] > 0 and _finite(acc.get("b")) and acc["b"] > 0,
                  "decay: a power acceptance needs a > 0 and b > 0")
        elif acc["kind"] == "histogram":
            edges, vals = acc.get("edges"), acc.get("values")
            _need(isinstance(edges, list) and isinstance(vals, list) and len(edges) == len(vals) + 1 and len(vals) >= 1
                  and all(_finite(e) for e in edges) and all(e1 < e2 for e1, e2 in zip(edges, edges[1:]))
                  and all(_finite(v) and v >= 0 for v in vals),
                  "decay: a histogram acceptance needs increasing edges and len(edges) - 1 values >= 0")
        if self.p["sigma_t"] == 0 and self.hi <= self.p["bias"]:
            raise ShapeError("decay: the range lies before the decay starts (t < bias, sigma_t = 0)",
                             "normalizable-on-range")

    def acceptance(self, t):
        acc = self.opts.get("acceptance", {"kind": "none"})
        k = acc["kind"]
        if k == "none":
            return 1.0
        if k == "power":
            if t <= 0:
                return 0.0
            v = (acc["a"] * t) ** acc["b"]
            return v / (1.0 + v)
        edges = acc["edges"]
        if t < edges[0] or t >= edges[-1]:
            return 0.0
        return acc["values"][_bisect.bisect_right(edges, t) - 1]

    def resolved(self, t):
        """exp(-t/tau)/tau for t >= bias convolved with N(bias, sigma_t): the exponentially modified Gaussian."""
        tau, s, b = self.p["tau"], self.p["sigma_t"], self.p["bias"]
        u = t - b
        if s == 0.0:
            return math.exp(-u / tau) / tau if u >= 0 else 0.0
        z = (s / tau - u / s) / SQRT2
        if z >= 0:
            return 0.5 / tau * math.exp(-0.5 * (u / s) ** 2) * erfcx(z)
        return 0.5 / tau * math.exp(0.5 * (s / tau) ** 2 - u / tau) * math.erfc(z)

    def _acc(self):
        acc = self.opts.get("acceptance", {"kind": "none"})
        return acc["kind"], acc.get("time", "true")

    def _segments(self):
        """Histogram acceptance on the true time: (value, start, end) with the edges cut at t_true = 0."""
        acc = self.opts["acceptance"]
        e = acc["edges"]
        out = []
        for v, e1, e2 in zip(acc["values"], e, e[1:]):
            e1, e2 = max(e1, 0.0), max(e2, 0.0)
            if v > 0 and e2 > e1:
                out.append((v, e1, e2))
        return out

    def _gauss_window(self, x):
        return self.p["sigma_t"], x - self.p["bias"]

    def raw(self, x):
        kind, time = self._acc()
        if kind == "none":
            return self.resolved(x)
        if time == "measured":
            a = self.acceptance(x)
            return a * self.resolved(x) if a else 0.0
        tau, s, b = self.p["tau"], self.p["sigma_t"], self.p["bias"]
        if s == 0.0:
            a = self.acceptance(x - b)
            return a * self.resolved(x) if a else 0.0
        if kind == "histogram":
            # exp(-t/tau)/tau on [e1, e2) of the true time, smeared: exp(-e/tau) R(x - e) differences, R = resolved
            return math.fsum(v * (math.exp(-e1 / tau) * self.resolved(x - e1) - math.exp(-e2 / tau) * self.resolved(x - e2))
                             for v, e1, e2 in self._segments())
        # power acceptance on the true time: integral over t of acc(t) exp(-t/tau)/tau N(x - bias - t; 0, s)
        c = x - b
        t1, t2 = max(0.0, c - 12.0 * s), c + 12.0 * s
        if t2 <= 0.0:
            return 0.0
        v, _, _ = integrate(lambda t: self.acceptance(t) * math.exp(-t / tau - 0.5 * ((c - t) / s) ** 2),
                            t1, t2, [c] if t1 < c < t2 else [], rel=1e-13)
        return v / (tau * s * SQRT_2PI)

    def cdf_resolved(self, t):
        tau, s, b = self.p["tau"], self.p["sigma_t"], self.p["bias"]
        if t == INF:
            return 1.0
        if t == -INF:
            return 0.0
        u = t - b
        if s == 0.0:
            return -math.expm1(-u / tau) if u > 0 else 0.0
        return _phi(u / s) - tau * self.resolved(t)

    def integral(self, a, b):
        kind, time = self._acc()
        if kind == "none":
            return self.cdf_resolved(b) - self.cdf_resolved(a)
        if kind == "histogram" and time == "true" and self.p["sigma_t"] > 0:
            tau = self.p["tau"]

            def part(e):   # integral over [a, b] of exp(-e/tau) R(x - e)
                return math.exp(-e / tau) * (self.cdf_resolved(b - e) - self.cdf_resolved(a - e))
            return math.fsum(v * (part(e1) - part(e2)) for v, e1, e2 in self._segments())
        return None

    def integral_numeric(self, a, b):
        """Power acceptance on the true time: integral over t of acc(t) exp(-t/tau)/tau [Phi((b - bias - t)/s) -
        Phi((a - bias - t)/s)], one dimension instead of two."""
        kind, time = self._acc()
        if not (kind == "power" and time == "true" and self.p["sigma_t"] > 0):
            return None
        tau, s, bias = self.p["tau"], self.p["sigma_t"], self.p["bias"]
        hi = b - bias + 12.0 * s if math.isfinite(b) else INF
        if hi <= 0.0:
            return 0.0, 0.0, True

        def f(t):
            w = _gauss_t_integral((a - bias - t) / s, (b - bias - t) / s) / SQRT_2PI
            return self.acceptance(t) * math.exp(-t / tau) / tau * w
        brk = [x for x in (a - bias, b - bias, tau) if math.isfinite(x) and 0.0 < x < hi]
        return integrate(f, 0.0, hi, brk, scale=tau + s)

    @property
    def check_rel(self):   # the power true-time density is itself a quadrature (relative accuracy ~1e-13)
        kind, time = self._acc()
        return 1e-10 if kind == "power" and time == "true" and self.p["sigma_t"] > 0 else 1e-13

    def breaks(self):
        out = [self.p["bias"], self.p["bias"] + self.p["tau"]]
        kind, time = self._acc()
        if kind == "histogram":
            shift = self.p["bias"] if time == "true" else 0.0
            out += [e + shift for e in self.opts["acceptance"]["edges"]]
        return out

    def scale(self):
        return self.p["tau"] + self.p["sigma_t"]

    def unbounded_moments(self, order):
        if self.opts.get("acceptance", {"kind": "none"})["kind"] != "none" or not math.isinf(self.hi):
            return None
        if math.isinf(self.lo) or (self.p["sigma_t"] == 0 and self.lo <= self.p["bias"]):
            return self.p["bias"] + self.p["tau"], self.p["sigma_t"] ** 2 + self.p["tau"] ** 2
        return None


FAMILIES = {c.name: c for c in (Gauss, CrystalBall, DoubleCrystalBall, Voigtian, BreitWigner, RelativisticBreitWigner,
                                Novosibirsk, JohnsonUnbounded, Argus, Exponential, Decay)}


# ------------------------------------------------------------------------------------------- shapes
class Shape:
    """A family with parameter values on a range, normalized there. norm, norm_method ("analytic" or "quadrature")
    and norm_error (relative error bound of the integral used) describe the normalization."""

    def __init__(self, fam: Family):
        self.fam, self.lo, self.hi = fam, fam.lo, fam.hi
        val = fam.integral(self.lo, self.hi)
        if val is not None:
            self.norm, self.norm_method, self.norm_error, self.converged = val, fam.norm_label, 0.0, True
        else:
            try:
                v, e, ok = fam.integral_numeric(self.lo, self.hi) or integrate(fam.raw, self.lo, self.hi,
                                                                               self._breaks(), scale=fam.scale())
            except OverflowError:
                v, e, ok = INF, INF, False
            self.norm, self.norm_method = v, "quadrature"
            self.norm_error = e / abs(v) if v else INF
            self.converged = ok
        if not (math.isfinite(self.norm) and self.norm > 0):
            raise ShapeError(f"{fam.name}: the integral over [{self.lo:g}, {self.hi:g}] is {self.norm!r}, not a "
                             "finite positive number (the range misses the support, or the density over- or "
                             "underflows in floating point there)", "normalizable-on-range")

    def _breaks(self):
        return [x for x in self.fam.breaks() if self.lo < x < self.hi]

    @property
    def family(self) -> str:
        return self.fam.name

    def pdf(self, x: float) -> float:
        if x < self.lo or x > self.hi:
            return 0.0
        return self.fam.raw(x) / self.norm

    def integral(self, a: float, b: float) -> float:
        """Probability of [a, b] under the normalized shape."""
        a, b = max(a, self.lo), min(b, self.hi)
        if b <= a:
            return 0.0
        v = self.fam.integral(a, b)
        if v is None:
            v, _, _ = self.fam.integral_numeric(a, b) or integrate(self.fam.raw, a, b,
                                                                   [x for x in self.fam.breaks() if a < x < b],
                                                                   scale=self.fam.scale())
        return v / self.norm

    def cdf(self, x: float) -> float:
        return self.integral(self.lo, x)

    @property
    def check_method(self) -> str:
        return self.fam.check_label

    def verify_normalization(self):
        """Relative difference between the normalization in use and an independent integral: the family's check
        integral (check_integral) or a direct adaptive quadrature of the raw density at check_rel. For a closed-form,
        series or piecewise-linear normalization the difference itself; for a quadrature normalization the larger of
        the difference and the first quadrature's error bound. None (not-checked) when the check integral does not
        converge, as for very heavy tails on an unbounded range."""
        fam = self.fam
        v, e, ok = fam.check_integral(self.lo, self.hi) or integrate(fam.raw, self.lo, self.hi, self._breaks(),
                                                                      rel=fam.check_rel, scale=fam.scale())
        if self.norm_method != "quadrature":
            if not ok:
                return None
            return abs(v - self.norm) / self.norm
        if not (ok and self.converged):
            return max(self.norm_error, e / abs(v) if v else INF)
        return max(abs(v - self.norm) / self.norm, self.norm_error)

    def moments(self, order: int = 2) -> dict:
        """Mean (order >= 1) and variance (order >= 2) of the normalized shape on its range."""
        fam = self.fam
        unbounded = math.isinf(self.lo) or math.isinf(self.hi)
        if unbounded:
            # unbounded_moments raises moments-exist where a moment diverges
            closed = fam.unbounded_moments(order)
            if closed is not None:
                return {"mean": closed[0], "variance": closed[1] if order >= 2 else None, "method": "analytic",
                        "converged": True}
            if isinstance(fam, CrystalBall):
                # the n > 2 (mean) and n > 3 (variance) rule applies to a tail on an unbounded side only
                low, high = fam.tails()
                _cb_t_moments(low if math.isinf(self.lo) else None, high if math.isinf(self.hi) else None, order)
            closed = fam.range_moments(order)
            if closed is not None:
                return {"mean": closed[0], "variance": closed[1] if order >= 2 else None,
                        "method": "analytic (truncated)", "converged": True}
        bk = self._breaks()
        # the mean about a centre c, with an absolute tolerance on the scale of the shape (a relative one cannot be
        # met when the mean is close to the centre)
        fin = [x for x in (self.lo, self.hi) if math.isfinite(x)]
        c = 0.5 * (self.lo + self.hi) if len(fin) == 2 else (bk[len(bk) // 2] if bk else fin[0] if fin else 0.0)
        width = (self.hi - self.lo) if len(fin) == 2 else fam.scale()
        mean_v, _, ok1 = integrate(lambda x: (x - c) * fam.raw(x), self.lo, self.hi, bk,
                                   abs_tol=QUAD_REL * self.norm * width, scale=fam.scale())
        mean = c + mean_v / self.norm
        var = None
        ok2 = True
        if order >= 2:
            v2, _, ok2 = integrate(lambda x: (x - mean) ** 2 * fam.raw(x), self.lo, self.hi, bk, scale=fam.scale())
            var = v2 / self.norm
        if not (ok1 and ok2):
            # the moments exist (or a rule above would have rejected them); the quadrature did not converge
            return {"mean": None, "variance": None, "method": "quadrature", "converged": False}
        return {"mean": mean, "variance": var, "method": "quadrature", "converged": True}

    def sampler(self, nodes: int = 2048):
        """Inverse-CDF sampler on a finite range: nodes segments, the density linear within each (the CDF of each
        segment from the quadrature integral); returns draw(rng) -> x."""
        if math.isinf(self.lo) or math.isinf(self.hi):
            raise ShapeError("sampling needs a finite range", "normalizable-on-range")
        xs = [self.lo + (self.hi - self.lo) * i / nodes for i in range(nodes + 1)]
        for b in self._breaks():
            _bisect.insort(xs, b)
        cum = [0.0]
        for x1, x2 in zip(xs, xs[1:]):
            cum.append(cum[-1] + self.integral(x1, x2))
        dens = [self.pdf(x) for x in xs]
        total = cum[-1]

        def draw(rng):
            u = rng.random() * total
            i = min(max(_bisect.bisect_right(cum, u) - 1, 0), len(xs) - 2)
            w = xs[i + 1] - xs[i]
            mass = cum[i + 1] - cum[i]
            if mass <= 0:
                return xs[i] + w * rng.random()
            r = (u - cum[i]) / mass
            f0, f1 = dens[i], dens[i + 1]
            if abs(f1 - f0) < 1e-12 * max(f0, f1, 1e-300):
                return xs[i] + w * r
            # linear density f0 + (f1 - f0) y on y in [0, 1]: solve its normalized CDF for r
            a2, b1 = 0.5 * (f1 - f0), f0
            c0 = -r * (0.5 * (f0 + f1))
            disc = max(b1 * b1 - 4 * a2 * c0, 0.0)
            y = (-b1 + math.sqrt(disc)) / (2 * a2) if a2 else -c0 / b1
            return xs[i] + w * min(max(y, 0.0), 1.0)
        return draw


def _num(v, what: str) -> float:
    if not _finite(v):
        raise ShapeError(f"{what} must be a finite number", "parameters-in-domain")
    return float(v)


def read_range(r) -> tuple[float, float]:
    """[lo, hi] with null or +-"inf" for an unbounded end."""
    if not isinstance(r, (list, tuple)) or len(r) != 2:
        raise ShapeError("range must be [lo, hi] (null or \"-inf\"/\"inf\" for an unbounded end)")

    def end(v, sign):
        if v is None or (isinstance(v, str) and v.strip().lstrip("+") in ("inf", "-inf") and v.strip().startswith("-") == (sign < 0)):
            return sign * INF
        if isinstance(v, str):
            raise ShapeError(f"range end {v!r}: a number, null, \"-inf\" (low) or \"inf\" (high)")
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isinf(v) and (v > 0) == (sign > 0):
            return float(v)
        return _num(v, "a range end")
    lo, hi = end(r[0], -1), end(r[1], 1)
    if not lo < hi:
        raise ShapeError("range: lo must be below hi")
    return lo, hi


def make(family: str, params: dict, lo: float = -INF, hi: float = INF, options: dict | None = None) -> Shape:
    """The normalized shape of a family on [lo, hi] (module docstring). ShapeError names the failed condition."""
    cls = FAMILIES.get(family)
    if cls is None:
        raise ShapeError(f"unknown family {family!r}: one of {sorted(FAMILIES)}")
    if not isinstance(params, dict):
        raise ShapeError("params must be an object")
    missing = [k for k in cls.params if k not in params]
    extra = sorted(set(params) - set(cls.params))
    if missing or extra:
        raise ShapeError(f"{family}: parameters are {list(cls.params)} (missing {missing}, unknown {extra})")
    p = {k: _num(params[k], f"{family}.{k}") for k in cls.params}
    opts = dict(cls.options)
    if options:
        if not isinstance(options, dict):
            raise ShapeError("options must be an object")
        unknown = sorted(set(options) - set(cls.options))
        if unknown:
            raise ShapeError(f"{family}: options are {sorted(cls.options)} (unknown {unknown})")
        opts.update(options)
    fam = cls(p, opts, float(lo), float(hi))
    fam.check()
    return Shape(fam)


def shape_from_spec(spec: Any, lo=None, hi=None) -> Shape:
    if not isinstance(spec, dict) or not isinstance(spec.get("family"), str):
        raise ShapeError("a shape is {family, params, options?, range?}")
    if lo is None:
        lo, hi = read_range(spec.get("range", [None, None]))
    return make(spec["family"], spec.get("params", {}), lo, hi, spec.get("options"))


# ------------------------------------------------------------------------------------------- convolution
class Tabulated(Family):
    """A tabulated density (piecewise linear between grid points), normalized by the exact integral of the
    interpolant (trapezoid sum, norm method "piecewise-linear"); the check integrates the interpolant by Gauss-Kronrod
    quadrature on every grid interval (exact for a linear piece, so independent of the trapezoid arithmetic only)."""
    name = "tabulated"
    norm_label = "piecewise-linear"
    check_label = "Gauss-Kronrod quadrature on every grid interval"

    def __init__(self, xs, ys, lo, hi):
        super().__init__({}, {}, lo, hi)
        self.xs, self.ys = list(xs), [max(float(y), 0.0) for y in ys]

    def raw(self, x):
        xs = self.xs
        if x < xs[0] or x > xs[-1]:
            return 0.0
        i = min(_bisect.bisect_right(xs, x) - 1, len(xs) - 2)
        w = (x - xs[i]) / (xs[i + 1] - xs[i])
        return self.ys[i] * (1 - w) + self.ys[i + 1] * w

    def integral(self, a, b):
        xs = self.xs
        a, b = max(a, xs[0]), min(b, xs[-1])
        if b <= a:
            return 0.0
        pts = [a] + [x for x in xs if a < x < b] + [b]
        return math.fsum(0.5 * (self.raw(x1) + self.raw(x2)) * (x2 - x1) for x1, x2 in zip(pts, pts[1:]))

    def breaks(self):
        return self.xs[1:-1]

    def scale(self):
        return self.xs[1] - self.xs[0]


def _resolution(res: Any):
    """(kind, kernel callable, width, kernel half range, gauss parameters or None) of a resolution spec."""
    if not isinstance(res, dict):
        raise ShapeError("resolution must be {family: gauss, sigma, mean?} or a shape spec with a finite range")
    if res.get("family", "gauss") == "gauss" and "params" not in res:
        sigma, mean = _num(res.get("sigma"), "resolution.sigma"), _num(res.get("mean", 0.0), "resolution.mean")
        if not sigma > 0:
            raise ShapeError("resolution.sigma must be > 0", "parameters-in-domain")
        g = make("gauss", {"mu": mean, "sigma": sigma})
        return "gauss", g.pdf, sigma, abs(mean) + FOURIER_EXTEND_WIDTHS * sigma, (mean, sigma)
    lo, hi = read_range(res.get("range", [None, None]))
    if math.isinf(lo) or math.isinf(hi):
        raise ShapeError("a resolution shape other than gauss needs a finite kernel range", "normalizable-on-range")
    k = shape_from_spec(res, lo, hi)
    mom = k.moments(2)
    return "shape", k.pdf, math.sqrt(mom["variance"]), max(abs(lo), abs(hi)), None


def convolve(shape: Shape, res: Any, *, method: str = "auto", boundary: str = "extend", extend=None,
             points: int = FOURIER_POINTS):
    """The shape convolved with the resolution, normalized over the shape's range. Returns (Shape, record): record
    holds method (analytic:<pair> or fft), and for FFT the boundary handling, extension, grid step and points, the
    resolution width and the kernel's half range."""
    if method not in ("auto", "analytic", "fft"):
        raise ShapeError("method is auto, analytic or fft")
    if boundary not in ("extend", "mirror"):
        raise ShapeError("boundary is extend or mirror")
    kind, kern, width, half, gp = _resolution(res)
    fam, lo, hi = shape.fam, shape.lo, shape.hi
    if method in ("auto", "analytic") and gp is not None:
        mean, s = gp
        out = None
        if fam.name == "gauss":
            out = make("gauss", {"mu": fam.p["mu"] + mean, "sigma": math.hypot(fam.p["sigma"], s)}, lo, hi), "analytic:gauss*gauss"
        elif fam.name == "breit-wigner":
            out = make("voigtian", {"mu": fam.p["mu"] + mean, "sigma": s, "width": fam.p["width"]}, lo, hi), \
                "analytic:breit-wigner*gauss=voigtian"
        elif fam.name == "decay" and (cast(Decay, fam)._acc()[0] == "none" or cast(Decay, fam)._acc()[1] == "true"):
            # an acceptance of the true time commutes with the resolution: the Gaussian widths add in quadrature
            out = make("decay", {"tau": fam.p["tau"], "sigma_t": math.hypot(fam.p["sigma_t"], s),
                                 "bias": fam.p["bias"] + mean}, lo, hi, dict(fam.opts)), "analytic:decay*gauss"
        if out is not None:
            return out[0], {"method": out[1], "resolution_width": width}
    if method == "analytic":
        raise ShapeError(f"no closed form for {fam.name} convolved with this resolution: use method fft or auto")
    if math.isinf(lo) or math.isinf(hi):
        raise ShapeError("FFT convolution needs a finite range", "normalizable-on-range")
    import numpy as np
    ext = float(extend) if extend is not None else FOURIER_EXTEND_WIDTHS * width
    if not (math.isfinite(ext) and ext >= 0):
        raise ShapeError("extend must be a finite number >= 0")
    if not (isinstance(points, int) and 256 <= points <= 1 << 22):
        raise ShapeError("points must be an integer from 256 to 4194304")
    a, b = lo - ext, hi + ext
    h = (b - a) / (points - 1)
    xs = a + h * np.arange(points)
    if boundary == "extend":
        fv = np.array([fam.raw(float(x)) for x in xs])
    else:
        def mirrored(x):
            span = hi - lo
            y = (x - lo) % (2 * span)
            return lo + (y if y <= span else 2 * span - y)
        fv = np.array([fam.raw(mirrored(float(x))) for x in xs])
    m = int(math.ceil(max(half, ext) / h))
    ks = h * np.arange(-m, m + 1)
    gv = np.array([kern(float(k)) for k in ks])
    size = 1
    while size < points + 2 * m + 1:
        size <<= 1
    conv = np.fft.irfft(np.fft.rfft(fv, size) * np.fft.rfft(gv, size), size)[m:m + points] * h
    keep = (xs >= lo - 0.5 * h) & (xs <= hi + 0.5 * h)
    gx, gy = xs[keep].tolist(), conv[keep].tolist()
    gx[0], gx[-1] = lo, hi
    tab = Tabulated(gx, gy, lo, hi)
    shp = Shape(tab)
    # discretization estimate: the trapezoid integral on the grid against the one on every second point
    coarse = math.fsum(0.5 * (gy[i] + gy[i + 2]) * (gx[i + 2] - gx[i]) for i in range(0, len(gx) - 2, 2))
    tail = tab.integral(gx[len(gx) - 1 - (len(gx) - 1) % 2], gx[-1])
    grid_rel = abs(shp.norm - coarse - tail) / shp.norm / 3.0
    return shp, {"method": "fft", "boundary": boundary, "extend": ext, "grid_step": h, "points": points,
                 "resolution_width": width, "kernel_half_range": m * h, "renormalized_on": [lo, hi],
                 "normalization_grid_estimate": grid_rel,
                 # largest jump between neighbouring kernel samples over the kernel's peak: above ~0.2 the kernel has
                 # a step (e.g. a one-sided resolution) and the FFT result is accurate to ~1e-4 of the peak, not 1e-6
                 "kernel_max_step": float(np.max(np.abs(np.diff(gv))) / np.max(gv)) if np.max(gv) > 0 else None}


# ------------------------------------------------------------------------------------------- model-spec adapter
def _model_parts(model: Any):
    """Validate shapes_model {range, components: [{family, params, options?, yield?}]}: returns (lo, hi, comps,
    extended) with params mapped to a parameter name (str) or a fixed number."""
    if not isinstance(model, dict):
        raise ShapeError("the shapes model is {range, components}")
    lo, hi = read_range(model.get("range"))
    comps = model.get("components")
    if not isinstance(comps, list) or not comps:
        raise ShapeError("components must be a non-empty list")
    yields = [c.get("yield") for c in comps if isinstance(c, dict)]
    extended = any(y is not None for y in yields)
    if extended and any(y is None for y in yields):
        raise ShapeError("either every component has a yield (extended fit) or none does")
    if not extended and len(comps) != 1:
        raise ShapeError("a fit without yields has exactly one component; give each component a yield")
    out = []
    for i, c in enumerate(comps):
        if not isinstance(c, dict) or c.get("family") not in FAMILIES:
            raise ShapeError(f"components[{i}]: family must be one of {sorted(FAMILIES)}")
        params = c.get("params")
        cls = FAMILIES[c["family"]]
        if not isinstance(params, dict) or sorted(params) != sorted(cls.params):
            raise ShapeError(f"components[{i}] ({c['family']}): params are {list(cls.params)}")
        for k, v in params.items():
            if not (isinstance(v, str) and v) and not _finite(v):
                raise ShapeError(f"components[{i}].params.{k}: a parameter name or a finite number")
        y = c.get("yield")
        if extended and not (isinstance(y, str) and y):
            raise ShapeError(f"components[{i}].yield: a parameter name")
        out.append({"family": c["family"], "params": dict(params), "options": c.get("options"), "yield": y})
    return lo, hi, out, extended


def _bound_shapes(comps, values: dict, lo, hi):
    shapes = []
    for c in comps:
        p = {k: values[v] if isinstance(v, str) else float(v) for k, v in c["params"].items()}
        shapes.append(make(c["family"], p, lo, hi, c["options"]))
    return shapes


def _model_spec_factory(doc, *, blocks, allow_plugin=False, base_dir=None):
    """model-spec adapter shapes-unbinned: metadata.provenance.shapes_model {range, components}; data block x (the
    events). -ln L = sum of yields - sum_i ln(sum_c nu_c pdf_c(x_i)) (extended, the theta-free ln n! dropped) or
    -sum_i ln pdf(x_i) (full constants).
    +inf where a shape is outside its domain or not normalizable at the parameter point. Generator: plug-in toys from
    the inverse-CDF sampler (python-random), Poisson total for an extended model, the observed count otherwise."""
    from core.stats.model_spec import Binding, ModelSpecError, Toy, parameters_from, poisson_draw
    prov = ((doc.get("metadata") or {}).get("provenance") or {})
    try:
        lo, hi, comps, extended = _model_parts(prov.get("shapes_model"))
    except ShapeError as exc:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: metadata.provenance.shapes_model: {exc}") from None
    if "x" not in blocks:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: the data block x (the events) is required")
    params = parameters_from(doc["parameters"]) if doc.get("parameters") else None
    if params is None:
        raise ModelSpecError(f"{MODEL_SPEC_ID} needs a parameter table")
    names = [p.name for p in params]
    used = {v for c in comps for v in c["params"].values() if isinstance(v, str)} | {c["yield"] for c in comps if c["yield"]}
    unknown = sorted(used - set(names))
    if unknown:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: parameters {unknown} are used by the components but not in the table")
    events = [float(x) for x in blocks["x"]]

    def shapes_at(th):
        values = dict(zip(names, th))
        try:
            return values, _bound_shapes(comps, values, lo, hi)
        except ShapeError:
            return values, None

    def value(th, b):
        values, shapes = shapes_at(th)
        if shapes is None:
            return INF
        xs = b["x"] if b is not None and "x" in b else events
        if extended:
            nus = [values[c["yield"]] for c in comps]
            if any(nu < 0 for nu in nus):
                return INF
            total = math.fsum(nus)
            acc = []
            for x in xs:
                d = math.fsum(nu * s.pdf(x) for nu, s in zip(nus, shapes))
                if not d > 0:
                    return INF
                acc.append(math.log(d))
            return total - math.fsum(acc)
        acc = []
        s = shapes[0]
        for x in xs:
            d = s.pdf(x)
            if not d > 0:
                return INF
            acc.append(math.log(d))
        return -math.fsum(acc)

    def magnitude(th, b):
        values, shapes = shapes_at(th)
        if shapes is None:
            return INF
        xs = b["x"] if b is not None and "x" in b else events
        if extended:
            nus = [values[c["yield"]] for c in comps]
            return math.fsum(abs(n) for n in nus) + math.fsum(
                abs(math.log(max(math.fsum(nu * s.pdf(x) for nu, s in zip(nus, shapes)), 1e-300))) for x in xs)
        return math.fsum(abs(math.log(max(shapes[0].pdf(x), 1e-300))) for x in xs)

    def generator(kind, th, aux_obs):
        values, shapes = shapes_at(th)
        if shapes is None:
            raise ModelSpecError(f"{MODEL_SPEC_ID}: the parameter point is outside the shapes' domain")
        try:
            draws = [s.sampler() for s in shapes]
        except ShapeError as exc:
            raise ModelSpecError(f"{MODEL_SPEC_ID}: {exc}") from None
        nus = [values[c["yield"]] for c in comps] if extended else [1.0]
        total = math.fsum(nus)

        def generate(rng, index):
            n = poisson_draw(rng, total) if extended else len(events)
            xs = []
            for _ in range(n):
                u, k = rng.random() * total, 0
                while k < len(nus) - 1 and u > nus[k]:
                    u -= nus[k]
                    k += 1
                xs.append(draws[k](rng))
            return Toy({"x": xs}, (), tuple(th))
        return generate

    return Binding(value, {"x": events}, {"x": [len(events)]}, magnitude, generator, None, ("plug-in",),
                   "python-random", None, {"tool": "core/stats/shapes.py fit"}), params


def register_model_spec_adapter() -> bool:
    from core.stats.model_spec import register_adapter
    register_adapter(MODEL_SPEC_ID, _model_spec_factory)
    return True


register_model_spec_adapter()


def model_document(model: dict, parameters: list, events=None) -> dict:
    """A spec-form model-spec/1 document for a shapes model (the fit operation builds its NLL from it)."""
    lo, hi, comps, extended = _model_parts(model)
    shapes = None
    norm = "analytic"
    try:
        values = {r["name"]: r["init"] for r in parameters}
        shapes = _bound_shapes(comps, values, lo, hi)
        if any(s.norm_method == "quadrature" for s in shapes):
            norm = "quadrature"
    except (ShapeError, KeyError, TypeError):
        pass
    doc: dict[str, Any]
    doc = {"schema": "model-spec/1", "mode": "spec", "parameters": parameters,
           "nll": {"family": "unbinned-extended" if extended else "unbinned",
                   "implementation": {"kind": "adapter", "ref": MODEL_SPEC_ID},
                   "constants": "theta-free-dropped" if extended else "full",
                   "data_blocks": ["x"], "normalization": {"method": norm, "rel_error_bound": NORM_TOL}},
           "generator": {"provides": True, "kinds": ["plug-in"]},
           "metadata": {"provenance": {"shapes_model": model}}}
    if extended:
        doc["nll"]["dropped_terms"] = ["ln n! (the Poisson factorial of the event count)"]
    if shapes is None:
        del doc["nll"]["normalization"]
    return doc


# ------------------------------------------------------------------------------------------- operations
def _context(operation: str, options):
    from core.stats import applicability
    return applicability.Context(applicability.load(ENTRY, operation), options, error=ShapeError)


def _guarded(ctx, fn):
    """Run fn; a ShapeError naming a reject condition is recorded through that condition (it raises)."""
    try:
        return fn()
    except ShapeError as exc:
        if exc.cond in ctx.conditions:
            ctx.check(exc.cond, False, message=str(exc))
        raise


def _verify(ctx, shp: Shape) -> dict:
    rel = shp.verify_normalization()
    ctx.check("normalization-verified", rel, evidence={"relative_difference": rel, "method": shp.norm_method,
                                                       "check": shp.check_method},
              message=f"the normalization differs from an independent integral by {rel!r} (relative), above "
                      f"{NORM_TOL:g}")
    return {"value": shp.norm, "method": shp.norm_method, "check": shp.check_method, "relative_difference": rel}


def op_evaluate(doc: dict, options=None) -> dict:
    """evaluate {shape: {family, params, options?, range}, points?: [x], moments?: 0 | 1 | 2}."""
    ctx = _context("evaluate", options)
    spec = doc.get("shape") if isinstance(doc, dict) else None
    shp = _guarded(ctx, lambda: shape_from_spec(spec))
    ctx.check("parameters-in-domain", True)
    ctx.check("normalizable-on-range", True)
    norm = _verify(ctx, shp)
    pts = doc.get("points", [])
    if not isinstance(pts, list) or not all(_finite(x) for x in pts) or len(pts) > 100000:
        raise ShapeError("points must be a list of at most 100000 finite numbers")
    out = {"label": LABEL, "status": "ok", "operation": "evaluate", "family": shp.family,
           "range": [shp.lo, shp.hi], "normalization": norm,
           "pdf": [shp.pdf(float(x)) for x in pts], "cdf": [shp.cdf(float(x)) for x in pts]}
    order = doc.get("moments", 0)
    if order not in (0, 1, 2):
        raise ShapeError("moments is 0, 1 (mean) or 2 (mean and variance)")
    if order:
        mom = _guarded(ctx, lambda: shp.moments(order))
        out["moments"] = mom
        ctx.check("moments-exist", True if mom["converged"] else None, evidence={"method": mom["method"]},
                  message="the moments exist but their quadrature did not converge (not-checked; values null)")
    return ctx.finish(out)


def op_convolve(doc: dict, options=None) -> dict:
    """convolve {shape, resolution, method?: auto|analytic|fft, boundary?: extend|mirror, extend?, points?,
    evaluate?: [x]}."""
    ctx = _context("convolve", options)
    if not isinstance(doc, dict):
        raise ShapeError("the input is a JSON object")
    shp = _guarded(ctx, lambda: shape_from_spec(doc.get("shape")))
    conv, rec = _guarded(ctx, lambda: convolve(shp, doc.get("resolution"), method=doc.get("method", "auto"),
                                               boundary=doc.get("boundary", "extend"), extend=doc.get("extend"),
                                               points=doc.get("points", FOURIER_POINTS)))
    ctx.check("parameters-in-domain", True)
    ctx.check("normalizable-on-range", True)
    if rec["method"] == "fft":
        ctx.check("fft-extension", rec["extend"] / rec["resolution_width"] if rec["boundary"] == "extend" else None,
                  evidence={"extend": rec["extend"], "resolution_width": rec["resolution_width"],
                            "boundary": rec["boundary"]})
        ctx.check("fft-grid-step", rec["resolution_width"] / rec["grid_step"],
                  evidence={"grid_step": rec["grid_step"], "resolution_width": rec["resolution_width"]})
        ctx.check("fft-discretization", rec["normalization_grid_estimate"],
                  evidence={"normalization_grid_estimate": rec["normalization_grid_estimate"],
                            "kernel_max_step": rec["kernel_max_step"]},
                  message=f"the FFT grid's discretization estimate {rec['normalization_grid_estimate']:.3g} exceeds the "
                          "threshold: use more points")
    norm = _verify(ctx, conv)
    pts = doc.get("evaluate", [])
    if not isinstance(pts, list) or not all(_finite(x) for x in pts) or len(pts) > 100000:
        raise ShapeError("evaluate must be a list of at most 100000 finite numbers")
    out = {"label": LABEL, "status": "ok", "operation": "convolve", "family": shp.family, "range": [shp.lo, shp.hi],
           "convolution": rec, "normalization": norm, "pdf": [conv.pdf(float(x)) for x in pts]}
    if rec["method"].startswith("analytic"):
        out["result_shape"] = {"family": conv.family, "params": dict(conv.fam.p)}
    return ctx.finish(out)


def _hessian_cov(f, x, free):
    from core.stats import fit_diagnostics
    from core.stats._linalg import LinAlgError, solve
    fx = f(x)
    _, hess = fit_diagnostics._derivatives(f, x, free, fx)
    try:
        inv = solve(hess, [[1.0 if i == j else 0.0 for j in range(len(free))] for i in range(len(free))],
                    what="Hessian")
    except LinAlgError:
        return None
    return inv


def _second_difference(f, x, i, d, fx):
    """(second difference of f in coordinate i with step d, one-sided?): central, or one-sided into the feasible side
    (forward, then backward) where the central one is not finite (a bound within d). None if none is finite."""
    def at(t):
        y = list(x)
        y[i] += t
        return f(y)
    w = at(d) + at(-d) - 2.0 * fx
    if math.isfinite(w):
        return w, False
    for w in (at(2.0 * d) - 2.0 * at(d) + fx, at(-2.0 * d) - 2.0 * at(-d) + fx):
        if math.isfinite(w):
            return w, True
    return None


def _parameter_scales(f, x, free) -> list:
    """A step of each free parameter that changes f by about one unit of -ln L (about its error): starting from
    1e-4 max(1, |x|), the second difference f(x + d) + f(x - d) - 2 f(x) is brought into [1e-3, 10] by factors of 4
    (shrinking where it is not finite), and the scale is d / sqrt(second difference), with d and the second
    difference from the same step. Where a bound lies within d the second difference is one-sided into the feasible
    side (_second_difference): a one-sided value within the rounding floor 1e3 eps max(1, |f|) of zero (the step too
    short to see the curvature) grows the step, a clearly negative one (a step too long for the local curvature)
    shrinks it."""
    fx = f(x)
    floor = 1e3 * 2.220446049250313e-16 * max(1.0, abs(fx)) if math.isfinite(fx) else 0.0
    out = []
    for i in free:
        d = 1e-4 * max(1.0, abs(x[i]))
        last = None
        for _ in range(60):
            got = _second_difference(f, x, i, d, fx)
            if got is None:
                d *= 0.25
                continue
            v, one_sided = got
            last = (d, v)
            if v > 10.0 or (one_sided and v < -floor):
                d *= 0.25
            elif v < 1e-3:
                d *= 4.0
            else:
                break
        if last is not None and last[1] > 0 and math.isfinite(fx):
            out.append(last[0] / math.sqrt(last[1]))
        else:
            out.append(last[0] if last is not None else d)
    return out


def _near_bounds(f, x, params, free):
    """{index: (bound, upper, error)} of the free parameters within three estimated errors of their nearer bound
    (errors from _parameter_scales, one-sided at a bound)."""
    sc = _parameter_scales(f, x, free)
    out = {}
    for k, i in enumerate(free):
        p = params[i]
        opts = []
        if p.lower is not None:
            opts.append((x[i] - p.lower, p.lower, False))
        if p.upper is not None:
            opts.append((p.upper - x[i], p.upper, True))
        if not opts:
            continue
        dist, bound, upper = min(opts, key=lambda t: t[0])
        if dist <= 3.0 * sc[k]:
            out[i] = (bound, upper, sc[k])
    return out


def _inward_start(f, x, params, free):
    """A restart point for op_fit: each parameter near its bound (_near_bounds) moved to one estimated error inside
    it (at most half the parameter's range); None if none is near a bound or the value there is not finite."""
    near = _near_bounds(f, x, params, free)
    if not near:
        return None
    y = list(x)
    for i, (bound, upper, err) in near.items():
        p = params[i]
        step = err
        if p.lower is not None and p.upper is not None:
            step = min(step, 0.5 * (p.upper - p.lower))
        y[i] = bound - step if upper else bound + step
    return y if math.isfinite(f(y)) else None


def _bound_kkt(f, x, params, free, f_end):
    """Acceptance of a minimum on a bound by the first- and second-order (KKT) conditions.

    Candidates: free parameters within three estimated errors of their nearer bound at the end point x of the
    unconstrained search (errors from _parameter_scales, one-sided at a bound). They are set to that bound and the
    other free parameters are minimized with newton_fit (scaled as in op_fit); that fit must converge (positive-
    definite Hessian of the other parameters, EDM <= 1e-5), and the value there must not exceed the end point's value
    f_end by more than the EDM tolerance. The point is then judged by fit_diagnostics.boundary_minimum in coordinates
    measured from the point in units of each parameter's error, the active ones' errors measured one-sided from the
    bound into the allowed region: the derivative into the allowed region must not be negative beyond 1e-4 per error
    (first order, a step of 1e-6 error), and a weakly active bound needs the Hessian positive on the feasible
    directions (second order). Returns (x, FitResult, active names, evidence) or None (the fit then stays failed)."""
    from core.stats import fit_diagnostics
    cand = {i: (bound, upper) for i, (bound, upper, _) in _near_bounds(f, x, params, free).items()}
    if not cand:
        return None
    xb = list(x)
    for i, (v, _) in cand.items():
        xb[i] = v
    if not math.isfinite(f(xb)):
        return None
    rest = [i for i in free if i not in cand]
    if rest:
        sc = _parameter_scales(f, xb, rest)

        base_g = list(xb)

        def g(z, base=base_g):
            y = list(base)
            for k, i in enumerate(rest):
                y[i] = base[i] + sc[k] * z[k]
            return f(y)
        fr = fit_diagnostics.newton_fit(g, [0.0] * len(rest))
        if not fr.ok:
            return None
        for k, i in enumerate(rest):
            xb[i] = xb[i] + sc[k] * fr.x[k]
    else:
        fr = fit_diagnostics.FitResult([], f(xb), "converged", [], 0, 0.0, "all_free_parameters_at_bounds")
    f0 = f(xb)
    if not (math.isfinite(f0) and f0 <= f_end + fit_diagnostics.EDM_TOL):
        return None
    act = [i for i in free if i in cand]
    sa = _parameter_scales(f, xb, act)
    sr = _parameter_scales(f, xb, rest) if rest else []
    order = act + rest
    units = dict(zip(order, sa + sr))

    base_h = list(xb)

    def h(u, base=base_h):
        y = list(base)
        for k, i in enumerate(order):
            y[i] = base[i] + units[i] * u[k]
        return f(y)
    bm = fit_diagnostics.boundary_minimum(h, [0.0] * len(order), list(range(len(act))), [0.0] * len(act),
                                          free=list(range(len(act), len(order))),
                                          upper=[cand[i][1] for i in act], scale=[1.0] * len(act),
                                          free_verified=True)
    if not bm.ok or bm.needs_profile_scan or "boundary_hessian_singular" in (bm.warnings + bm.reasons):
        return None
    for i in act:
        # the first-order step (1e-6 error) must move the parameter, and the error at the bound must not have
        # collapsed against the error one error inside (at most half the range inside)
        step = units[i] * 1e-6
        if xb[i] + step == xb[i] or xb[i] - step == xb[i]:
            return None
        y = list(xb)
        p = params[i]
        inside = units[i]
        if p.lower is not None and p.upper is not None:   # at most half the range (as _inward_start)
            inside = min(inside, 0.5 * (p.upper - p.lower))
        y[i] = xb[i] + (-inside if cand[i][1] else inside)
        fy = f(y)
        # nor may -ln L there lie below its value on the bound (a shallow bound minimum on a plateau whose descent
        # starts within one error, e.g. a Crystal Ball tail parameter with a flat profile)
        if not math.isfinite(fy) or fy < f0 - fit_diagnostics.EDM_TOL \
                or units[i] < 0.1 * _parameter_scales(f, y, [i])[0]:
            return None
    names = [params[i].name for i in act]
    deriv = bm.derivative if isinstance(bm.derivative, list) else [bm.derivative]
    return xb, fr, names, {"active": names, "bound": {params[i].name: ("upper" if cand[i][1] else "lower")
                                                      for i in act},
                           "derivative_into_range_per_error": dict(zip(names, deriv)),
                           "error_at_bound": {params[i].name: units[i] for i in act},
                           "boundary_minimum": bm.as_dict()}


def op_fit(doc: dict, options=None) -> dict:
    """fit {model: {range, components}, parameters: [{name, init, lower?, upper?, role?}], events: [x]}: unbinned ML
    through the model-spec adapter shapes-unbinned."""
    from core.stats import fit_diagnostics
    from core.stats import model_spec as ms
    ctx = _context("fit", options)
    if not isinstance(doc, dict):
        raise ShapeError("the input is a JSON object")
    events = doc.get("events")
    if not isinstance(events, list) or not events or not all(_finite(x) for x in events):
        raise ShapeError("events must be a non-empty list of finite numbers")
    rows = doc.get("parameters")
    if not isinstance(rows, list) or not rows:
        raise ShapeError("parameters must be a non-empty list of {name, init, lower?, upper?, role?}")
    rows = [dict(r, role=r.get("role", "nuisance")) if isinstance(r, dict) else r for r in rows]
    lo, hi, comps, extended = _guarded(ctx, lambda: _model_parts(doc.get("model")))
    try:
        params = ms.parameters_from(rows)
    except ms.ModelSpecError as exc:
        raise ShapeError(str(exc)) from None
    values = {p.name: p.init for p in params}
    try:
        shapes = _guarded(ctx, lambda: _bound_shapes(comps, values, lo, hi))
    except KeyError as exc:
        raise ShapeError(f"parameter {exc} is used by a component but not in the parameter table") from None
    ctx.check("parameters-in-domain", True)
    ctx.check("normalizable-on-range", True)
    outside = [x for x in events if not lo <= x <= hi]
    ctx.check("events-inside-range", not outside, evidence={"outside": len(outside)},
              message=f"{len(outside)} events lie outside the fit range [{lo:g}, {hi:g}]")
    mdoc = model_document(doc["model"], rows)
    try:
        model = ms.from_document(mdoc, dataset={"x": events})
    except ms.ModelSpecError as exc:
        raise ShapeError(str(exc)) from None
    free = [i for i, p in enumerate(params) if p.role != "fixed"]

    def f(x):
        if any(not p.inside(v) for p, v in zip(params, x)):
            return INF
        return model.nll(x)
    start = model.init()

    def scaled(base, sc):
        """f of the free parameters in scaled coordinates z: x_i = base_i + sc_k z_k (the finite-difference steps of
        newton_fit are absolute, so each free parameter is measured in units of its estimated error)."""
        def g(z):
            x = list(base)
            for k, i in enumerate(free):
                x[i] = base[i] + sc[k] * z[k]
            return f(x)
        return g

    def unscale(base, sc, z):
        x = list(base)
        for k, i in enumerate(free):
            x[i] = base[i] + sc[k] * z[k]
        return x
    sc = _parameter_scales(f, start, free)
    fr = fit_diagnostics.newton_fit(scaled(start, sc), [0.0] * len(free))
    xhat = unscale(start, sc, fr.x)
    if not fr.ok and math.isfinite(fr.fval):
        # a second pass from the first one's end point, with the scales measured there
        sc = _parameter_scales(f, xhat, free)
        fr2 = fit_diagnostics.newton_fit(scaled(xhat, sc), [0.0] * len(free))
        if fr2.ok or fr2.fval < fr.fval:
            xhat, fr = unscale(xhat, sc, fr2.x), fr2
    active, kkt = [], None
    if not fr.ok and math.isfinite(fr.fval):
        # the minimum may lie on a bound (newton_fit sees the bound as +inf): KKT acceptance at an active bound
        got = _bound_kkt(f, xhat, params, free, fr.fval)
        x_in = _inward_start(f, xhat, params, free) if got is None else None
        if x_in is not None:
            # not a minimum on the bound (e.g. a start on the bound with the minimum inside, where the central
            # differences of newton_fit are not finite): a search from one error inside, then the KKT test again
            sc = _parameter_scales(f, x_in, free)
            fr3 = fit_diagnostics.newton_fit(scaled(x_in, sc), [0.0] * len(free))
            x3 = unscale(x_in, sc, fr3.x)
            if fr3.ok:
                if fr3.fval <= fr.fval + fit_diagnostics.EDM_TOL:   # not a higher minimum than the first end point
                    xhat, fr = x3, fr3
            elif math.isfinite(fr3.fval):
                got = _bound_kkt(f, x3, params, free, fr3.fval)
        if got is not None:
            xhat, fr, active, kkt = got
    flat = fr.ok and (fr.hessian or {}).get("class") == "singular"
    converged = fr.ok and not flat
    fit_evidence = dict(fr.as_dict(), flat_direction=flat)
    if kkt is not None:
        fit_evidence["kkt_at_bound"] = kkt
    ctx.check("fit-converged", converged, evidence=fit_evidence,
              message="the fit did not converge: " + ("the Hessian is singular (a flat direction: the parameters are "
                                                      "not identifiable)" if flat else (', '.join(fr.reasons) or fr.stop)))
    at_bound = []
    for i in free:
        p = params[i]
        distance = min(xhat[i] - p.lower if p.lower is not None else math.inf, p.upper - xhat[i] if p.upper is not None else math.inf)
        two_sided = p.lower is not None and p.upper is not None
        near = distance <= 1e-6 * ((p.upper - p.lower) if two_sided else max(1.0, abs(xhat[i])))
        # with one bound only there is no range to compare with: a value in a small unit is near it only within its error
        if near and not two_sided and distance > 0.0:
            near = distance <= 1e-3 * _parameter_scales(f, xhat, [i])[0]
        if near:
            at_bound.append(p.name)
    ctx.check("parameter-at-bound", not at_bound, evidence={"parameters": at_bound},
              message=f"parameters {at_bound} ended at a bound: their Hessian errors are not intervals; use a profile "
                      "scan")
    values = dict(zip([p.name for p in params], xhat))
    if math.isfinite(fr.fval):
        shapes = _bound_shapes(comps, values, lo, hi)
    norms = [_verify(ctx, s) for s in shapes]
    cov = None
    inner = [i for i in free if params[i].name not in active]
    if converged and inner:
        sc = _parameter_scales(f, xhat, inner)

        def g_inner(z):
            x = list(xhat)
            for k, i in enumerate(inner):
                x[i] = xhat[i] + sc[k] * z[k]
            return f(x)
        cz = _hessian_cov(g_inner, [0.0] * len(inner), list(range(len(inner))))
        if cz is not None and all(math.isfinite(v) for row in cz for v in row):
            cov = [[sc[a] * sc[b] * cz[a][b] for b in range(len(inner))] for a in range(len(inner))]
    names_inner = [params[i].name for i in inner]
    errors = {params[i].name: None for i in free}
    errors.update({n: math.sqrt(cov[k][k]) if cov is not None and cov[k][k] > 0 else None
                   for k, n in enumerate(names_inner)})
    names_free = names_inner
    if not converged:
        errors_note = "no errors: the fit did not converge"
    elif not inner:
        errors_note = "no Hessian errors: no free parameter is off its bound"
    elif cov is None:
        errors_note = ("no errors: the Hessian is not finite or not invertible at the estimate (a parameter within a "
                       "finite-difference step of its bound, or a flat direction); use a profile scan")
    elif any(errors[n] is None for n in names_inner):
        errors_note = f"no error for {[n for n in names_inner if errors[n] is None]}: non-positive Hessian diagonal"
    else:
        errors_note = "inverse finite-difference Hessian in units of each parameter's error, rescaled"
    if converged and active:
        errors_note += (f"; {active} at an active bound (KKT): no Hessian error" + (", the covariance is that of the "
                        "other free parameters with these fixed at the bound" if inner else "") +
                        "; use a profile scan for an interval")
    out = {"label": LABEL, "status": "ok", "operation": "fit", "extended": extended, "range": [lo, hi],
           "n_events": len(events), "estimates": values, "errors": errors, "errors_note": errors_note,
           "covariance": {"parameters": names_free, "matrix": cov} if cov is not None else None,
           "nll": fr.fval if math.isfinite(fr.fval) else None, "fit": fr.as_dict(),
           "normalization": [{"family": s.family, **n} for s, n in zip(shapes, norms)],
           "model_spec": {"adapter": MODEL_SPEC_ID, "data_sha256": model.data_sha256(),
                          "generator": {"kinds": list(model.generator_kinds), "rng": model.rng}}}
    out = ctx.finish(out)
    out["assumption_ledger"] += [i for i in model.ledger_items() if i not in out["assumption_ledger"]]
    return out


OPERATIONS = {"evaluate": op_evaluate, "convolve": op_convolve, "fit": op_fit}


def json_safe(x):
    """Strict JSON: an infinite float becomes "inf" or "-inf" (the range convention of read_range), NaN None."""
    if isinstance(x, float) and not math.isfinite(x):
        return None if math.isnan(x) else ("inf" if x > 0 else "-inf")
    if isinstance(x, dict):
        return {k: json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [json_safe(v) for v in x]
    return x


def build_parser():
    import argparse
    from core.stats import applicability
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    helps = {"evaluate": "normalized pdf, CDF, normalization check and moments of one shape on a range",
             "convolve": "a shape convolved with a resolution (analytic or FFT with boundary handling)",
             "fit": "unbinned ML fit of a shape or a sum of components with yields (lifetime fits: family decay)"}
    for name, text in helps.items():
        p = sub.add_parser(name, help=text)
        p.add_argument("--input", required=True, help="JSON input (module docstring)")
        applicability.add_argument(p)
    return parser


def main(argv=None) -> int:
    from core import trace
    from core.stats import applicability
    from core.status import exit_code
    args = build_parser().parse_args(argv)
    try:
        options = applicability.read_options(args.applicability, ShapeError)
        try:
            doc = json.loads(Path(args.input).read_text(encoding="utf-8"))
        except OSError as exc:
            raise ShapeError(f"cannot read the input file: {exc}") from None
        except ValueError as exc:
            raise ShapeError(f"the input file is not JSON: {exc}") from None
        if not isinstance(doc, dict):
            raise ShapeError("the input is a JSON object")
        result = OPERATIONS[args.command](doc, options)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=2))
        return 3
    except ImportError as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": f"missing dependency: {exc}"}, indent=2))
        return 3
    except (ArithmeticError, TypeError) as exc:   # an input whose numbers overflow the float range
        print(json.dumps({"label": LABEL, "status": "rejected", "error": f"{type(exc).__name__}: {exc}"}, indent=2))
        return 2
    except ShapeError as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc),
                          **({"condition": exc.cond} if exc.cond else {})}, indent=2))
        return 2
    print(json.dumps(json_safe({**result, "trace": trace.provenance()}), indent=2, allow_nan=False, default=str))
    return exit_code(result["status"])


if __name__ == "__main__":
    import sys
    from core.stats import shapes as _sh   # the package module: the adapter registers into model_spec's registry
    sys.exit(_sh.main())
