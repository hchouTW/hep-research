#!/usr/bin/env python3
"""A minimum that is judged independently of the search, and a bounded search that does not depend on the parameters' units.

fit_diagnostics.newton_fit searches and judges with the same finite differences, taken with a fixed step in each parameter's own
unit. Where that step does not suit the minimum (a parameter much narrower or much wider than its unit), or where the rounding of
-ln L enters the differences, the search can stop beside the minimum and its verdict cannot see it. This module adds

- certificate(): the point is judged again with differences along the principal axes of the Hessian that the search found, each a
  fixed part of one standard deviation long. In these coordinates -ln L rises as u^2 / 2 in every direction, so the
  new Hessian must be the unit matrix (within CURVATURE_TOL per entry) and the expected decrease (EDM) must vanish. A Hessian made
  of rounding noise, or taken with a step of the wrong size, fails the first test;
- minimum(): a trust-region Newton search in the same coordinates, for the fits without a certificate. The first step of each
  parameter is found by growing or shrinking it until -ln L changes by an amount in PROBE_CHANGE; after that the axes follow the
  Hessian. Bounds are an active set. A result is accepted only when the last Hessian, taken along the axes of the one before, is
  the unit matrix;
- descent_from_bound(): -ln L from a bound inwards over all scales; a lower value means that the bound is no minimum.

All find or judge a local minimum. Standard library only.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from core.stats._linalg import LinAlgError, jacobi_eigh, solve

EDM_TOL = 1e-5              # as fit_diagnostics.EDM_TOL
EDM_TARGET = 1e-9           # a fit above it is refined (an end of an almost flat profile moves by per cents with 1e-5)
CURVATURE_TOL = 0.1         # [Proposal] largest deviation of an accepted Hessian from the unit matrix
STEP_RANGE = (5e-3, 0.5)    # length of the differences in standard deviations; it grows with the rounding of -ln L
PROBE_CHANGE = (1e-4, 1e-1)  # change of -ln L over the first step of a parameter
MAX_ITERATIONS = 300
AXIS_GROWTH = 100.0         # largest growth of an axis in one iteration (a curvature that is not visible yet)
BOUND_NOISE = 1e-9          # rounding of -ln L above which a stop on a bound is also tried from inside
MAX_NEAR_EDGE = 2           # iterations in a row beside the edge of the domain: f falls towards the edge, no minimum inside
MAX_ENTRY = 1e150           # a larger entry of a Hessian overflows when it is squared
MAX_RELEASES = 3            # releases of one parameter from its bound
_EPS = 2.220446049250313e-16


def rounding_of(fval: float) -> float:
    """The rounding error of one value of -ln L that its size implies."""
    return _EPS * max(1.0, abs(fval))


def noise_step(noise: float) -> float:
    """The length of the differences in standard deviations: it balances the rounding error of -ln L against the change of
    the curvature over the step."""
    return min(max((40.0 * noise) ** (1.0 / 3.0), STEP_RANGE[0]), STEP_RANGE[1])


def rounding(f, x, axes, fx) -> float:
    """The rounding error of f near x: at least eps |f|, and the scatter (third differences) of f at five points 1e-8 standard
    deviations apart, over which f itself changes along a straight line."""
    line = [f(_moved(x, axes, [m * 1e-8] * len(axes))) for m in range(5)]
    scatter = 0.0
    if all(math.isfinite(v) for v in line):
        third = [line[m + 3] - 3.0 * line[m + 2] + 3.0 * line[m + 1] - line[m] for m in range(2)]
        scatter = math.sqrt(math.fsum(v * v for v in third) / 2.0)
    return max(rounding_of(fx), scatter)


def valley_step(noise: float) -> float:
    """The length of fine_differences: between the shortest useful one (rounding 1e-3 of the curvature) and noise_step."""
    return math.sqrt(math.sqrt(1e3 * noise) * noise_step(noise))


def _moved(x, axes, u):
    return [v + math.fsum(c * axis[i] for c, axis in zip(u, axes) if c) for i, v in enumerate(x)]


def _inside(z, lower, upper) -> bool:
    return all((lo is None or v >= lo) and (up is None or v <= up) for v, lo, up in zip(z, lower, upper))


def _clip(z, lower, upper) -> list:
    return [v if lo is None or v >= lo else lo for v, lo in zip([v if up is None or v <= up else up for v, up in zip(z, upper)], lower)]


def _center(x, axes, t, lower, upper):
    """The shift u of the centre of the differences that keeps them inside the bounds, the shortest in standard deviations;
    None when the bounds are closer to each other than the differences reach."""
    u = [0.0] * len(axes)
    for i, (lo, up) in enumerate(zip(lower, upper)):
        if lo is None and up is None:
            continue
        row = [axis[i] for axis in axes]
        norm = math.fsum(v * v for v in row)
        if norm == 0.0:
            continue
        reach = 1.01 * t * sum(sorted((abs(v) for v in row), reverse=True)[:2])
        if lo is not None and up is not None and up - lo < 2.0 * reach:
            return None
        at, move = x[i] + math.fsum(a * b for a, b in zip(u, row)), 0.0
        if lo is not None and at - reach < lo:
            move = lo + reach - at
        elif up is not None and at + reach > up:
            move = up - reach - at
        if move:
            u = [a + b * move / norm for a, b in zip(u, row)]
    return u


def differences(f, x, axes, t, lower, upper, fx):
    """(gradient at x, Hessian) of f along the axes from central differences of t axes; None where f is not finite, or huge."""
    k = len(axes)
    shift = _center(x, axes, t, lower, upper)
    if shift is None:
        return None
    beside = any(shift)
    c = _moved(x, axes, shift) if beside else list(x)
    f0 = f(c) if beside else fx
    if not math.isfinite(f0):
        return None

    def pair(*which):
        out = []
        for sign in (1.0, -1.0):
            z = _moved(c, axes, [sign * t if a in which else 0.0 for a in range(k)])
            out.append(f(z) if _inside(z, lower, upper) else math.inf)
        return out
    g, hess = [0.0] * k, [[0.0] * k for _ in range(k)]
    for a in range(k):
        up, down = pair(a)
        if not (math.isfinite(up) and math.isfinite(down)):
            return None
        g[a], hess[a][a] = (up - down) / (2.0 * t), ((up - f0) + (down - f0)) / (t * t)
    for a in range(k):
        for b in range(a):
            up, down = pair(a, b)
            if not (math.isfinite(up) and math.isfinite(down)):
                return None
            hess[a][b] = hess[b][a] = 0.5 * (((up - f0) + (down - f0)) / (t * t) - hess[a][a] - hess[b][b])
    if not all(abs(v) < MAX_ENTRY for row in hess for v in row):
        return None
    if beside:
        g = [v - math.fsum(h * s for h, s in zip(row, shift)) for v, row in zip(g, hess)]
    return g, hess


def fine_differences(f, x, axes, t, lower, upper, fx):
    """differences() at t and 2 t combined, so that the next order of f (its change of curvature) drops out."""
    one, two = (differences(f, x, axes, m * t, lower, upper, fx) for m in (1.0, 2.0))
    if one is None or two is None:
        return None
    return ([(4.0 * a - b) / 3.0 for a, b in zip(one[0], two[0])],
            [[(4.0 * a - b) / 3.0 for a, b in zip(ra, rb)] for ra, rb in zip(one[1], two[1])])


def _unit_error(hess) -> float:
    return max((abs(v - (a == b)) for a, row in enumerate(hess) for b, v in enumerate(row)), default=0.0)


def _edm(g, hess) -> float:
    step = solve(hess, [[v] for v in g], what="Hessian")
    return 0.5 * math.fsum(v * s[0] for v, s in zip(g, step))


def principal_axes(hess) -> list | None:
    """Vectors along which f rises as u^2 / 2: the eigenvectors of the unit-diagonal Hessian. None when it is not positive."""
    k = len(hess)
    if not all(math.isfinite(v) for row in hess for v in row) or not all(hess[a][a] > 0 for a in range(k)):
        return None
    s = [1.0 / math.sqrt(hess[a][a]) for a in range(k)]
    w, vec = jacobi_eigh([[hess[a][b] * s[a] * s[b] for b in range(k)] for a in range(k)])
    if not w or not min(w) > 0.0:
        return None if w else []
    return [[vec[i][m] * s[i] / math.sqrt(w[m]) for i in range(k)] for m in range(k)]


@dataclass
class Certificate:
    ok: bool
    edm: float | None = None
    curvature_error: float | None = None      # largest deviation of the Hessian from the unit matrix


def certificate(f, x, hess, fval, lower=None, upper=None) -> Certificate:
    """The test of a minimum x of f, found with the Hessian hess (module docstring)."""
    none = [None] * len(x)
    axes = principal_axes(hess) if hess is not None and math.isfinite(fval) else None
    if axes is None:
        return Certificate(False)
    noise = rounding_of(fval)
    got = differences(f, x, axes, noise_step(noise), lower or none, upper or none, fval)
    if got is None or not _unit_error(got[1]) <= CURVATURE_TOL:     # a curved valley needs a shorter step
        noise = rounding(f, x, axes, fval)
        got = fine_differences(f, x, axes, valley_step(noise), lower or none, upper or none, fval)
    if got is None:
        return Certificate(False)
    error = _unit_error(got[1])
    if not error <= CURVATURE_TOL:
        return Certificate(False, None, error)
    edm = _edm(*got)
    return Certificate(0.0 <= edm <= EDM_TARGET, edm, error)


def _finite_start(f, x, lower, upper):
    """x, or, where f is not finite on a bound, the best of the points inside at steps of a factor 10; None without one."""
    if math.isfinite(f(x)):
        return x
    on = [(i, s) for i in range(len(x)) for b, s in ((lower[i], 1.0), (upper[i], -1.0)) if b is not None and x[i] == b]
    best, least = None, math.inf
    for k in range(-12, 13) if on else ():
        z = list(x)
        for i, s in on:
            z[i] = x[i] + s * 10.0 ** k * max(1.0, abs(x[i]))
        fz = f(z) if _inside(z, lower, upper) else math.inf
        if fz < least:
            best, least = z, fz
    return best


def first_step(f, x, fx, i, lower, upper) -> float:
    """A step of parameter i over which f changes by an amount in PROBE_CHANGE; max(1, |x|) for one without effect."""
    least = max(PROBE_CHANGE[0], 1e3 * _EPS * abs(fx))
    most = max(PROBE_CHANGE[1], 1e2 * least)
    h, small, large = 1e-2 * max(1.0, abs(x[i])), 0.0, math.inf
    for _ in range(400):
        change = None
        for sign in (1.0, -1.0):
            z = list(x)
            z[i] += sign * h
            if (lower[i] is None or z[i] >= lower[i]) and (upper[i] is None or z[i] <= upper[i]):
                change = max(change or 0.0, abs(f(z) - fx))
        if change is not None and least <= change <= most:
            return h
        if change is not None and change < least:
            small = h
            h = 10.0 * h if large == math.inf else math.sqrt(h) * math.sqrt(large)
        else:
            large = h
            h = 0.1 * h if small == 0.0 else math.sqrt(h) * math.sqrt(small)
        if not 1e-290 < h < 1e290 or small > 0.999 * large:
            break
    return small if small and large < math.inf else max(1.0, abs(x[i]))


def descent_from_bound(f, x, fx, i, sign) -> tuple:
    """(lower point or None, step inwards over which f rises by about 0.5) for parameter i on a bound. sign: inwards."""
    def rise(step):
        return f([v + sign * step if j == i else v for j, v in enumerate(x)]) - fx
    h, noise = 1e-4 * max(1.0, abs(x[i])), max(EDM_TARGET, 8.0 * _EPS * abs(fx))      # less does not move the fit
    for _ in range(290):         # a small slope wins only over steps shorter than 2 slope / curvature
        if abs(rise(h)) <= noise:
            break
        h *= 0.1
    best, lowest = None, -noise
    while h < 1e290:
        d = rise(h)
        if d < lowest:
            best, lowest = h, d
        elif best is not None or d > 0.5 or not math.isfinite(d):
            break
        h *= 4.0
    return (None if best is None else [v + sign * best if j == i else v for j, v in enumerate(x)]), h


@dataclass
class Minimum:
    x: list
    fval: float
    ok: bool
    reasons: list = field(default_factory=list)
    pinned: dict = field(default_factory=dict)       # index -> "lower" | "upper"
    widths: dict = field(default_factory=dict)       # index of a pinned parameter -> step inwards that raises f by about 0.5
    edm: float | None = None
    axes: list = field(default_factory=list)         # principal axes of the free parameters
    iterations: int = 0


class _Model:
    """The quadratic model of one iteration: gradient, Hessian and the curvature |H| that the step uses."""

    def __init__(self, g, hess):
        self.g, self.hess, self.k = g, hess, len(g)
        w, self.vec = jacobi_eigh(hess)
        self.lowest = min(range(self.k), key=lambda m: w[m]) if min(w) < 0 else None     # axis of the largest negative curvature
        self.w = [max(abs(v), AXIS_GROWTH ** -2, 1e-14 * max(map(abs, w))) for v in w]

    def solve(self, v, damping):
        along = [math.fsum(self.vec[a][m] * v[a] for a in range(self.k)) / (self.w[m] + damping) for m in range(self.k)]
        return [math.fsum(self.vec[a][m] * along[m] for m in range(self.k)) for a in range(self.k)]

    def size(self, u) -> float:
        """The length of u in standard deviations."""
        return math.sqrt(math.fsum(self.w[m] * math.fsum(self.vec[a][m] * u[a] for a in range(self.k)) ** 2 for m in range(self.k)))

    def step(self, radius):
        """The damped Newton step no longer than radius, and its damping."""
        damping = 0.0
        while True:
            u = [-v for v in self.solve(self.g, damping)]
            if self.size(u) <= radius or damping > 1e300:
                return u, damping
            damping = 3.0 * damping + 1e-2

    def constrained(self, u, damping, rows, gaps):
        """u corrected so that rows . u = gaps."""
        back = [self.solve(r, damping) for r in rows]
        lam = solve([[math.fsum(a * b for a, b in zip(r, c)) for c in back] for r in rows],
                    [[d - math.fsum(a * b for a, b in zip(r, u))] for r, d in zip(rows, gaps)])
        return [v + math.fsum(c[a] * m[0] for c, m in zip(back, lam)) for a, v in enumerate(u)]

    def decrease(self, u) -> float:
        return -math.fsum(a * b for a, b in zip(self.g, u)) - 0.5 * math.fsum(
            self.hess[a][b] * u[a] * u[b] for a in range(self.k) for b in range(self.k))

    def axes(self, axes) -> list:
        return [[math.fsum(self.vec[a][m] * axes[a][i] for a in range(self.k)) / math.sqrt(self.w[m]) for i in range(len(axes[0]))]
                for m in range(self.k)]


def _without(axes, i) -> list:
    """Axes of the parameters other than i, which is now held: the combinations of the axes that do not move it."""
    row = [axis[i] for axis in axes]
    norm = math.sqrt(math.fsum(v * v for v in row))
    if norm == 0.0:
        return axes
    k, lead = len(axes), max(range(len(axes)), key=lambda a: abs(row[a]))
    v = [r / norm for r in row]
    sign = 1.0 if v[lead] >= 0 else -1.0
    v[lead] += sign                                     # Householder: maps the row to the axis lead, which is dropped
    beta = 2.0 / math.fsum(c * c for c in v)
    out = []
    for a in range(k):
        if a != lead:
            mix = [(1.0 if b == a else 0.0) - beta * v[a] * v[b] for b in range(k)]
            axis = [math.fsum(m * axes[b][j] for b, m in enumerate(mix)) for j in range(len(axes[0]))]
            axis[i] = 0.0
            out.append(axis)
    return out


def _trial(f, x, axes, model, radius, lower, upper, pinned):
    """(point, its f, parameters that reached a bound, expected decrease, size) of one step of the length radius."""
    u, damping = model.step(radius)
    rows: list = []
    gaps: list = []
    reached: dict = {}
    for _ in range(len(axes)):
        z = _moved(x, axes, u)
        over = [(i, b, side) for i in range(len(x)) if i not in pinned and i not in reached for b, side in (
            (lower[i], "lower"), (upper[i], "upper")) if b is not None and (z[i] < b if side == "lower" else z[i] > b)]
        if not over:
            break
        for i, b, side in over[:len(axes) - len(rows)]:
            reached[i] = side
            rows.append([axis[i] for axis in axes])
            gaps.append(b - x[i])
        u = model.constrained(u, damping, rows, gaps)
    size = model.size(u)
    if size > 3.0 * radius:                             # the bounds are reached by a later step
        u, reached = [v * radius / size for v in u], {}
        size = radius
    z = _clip(_moved(x, axes, u), lower, upper)
    for i, side in reached.items():
        z[i] = lower[i] if side == "lower" else upper[i]
    return z, f(z), reached, model.decrease(u), size


def _bend(f, x, axes, model, u, t, lower, upper):
    """The second-order part a of the path x + s u + s^2 a along a curved valley: a = -H^-1 T[u, u] / 2 with the third
    derivatives T of f. None when a point is outside the domain."""
    k, size = len(axes), model.size(u)
    if size == 0.0:
        return None
    h = min(t / size, 1.0)
    grads = []
    for m in (-h, 0.0, h):
        g = []
        for a in range(k):
            pair = []
            for sign in (1.0, -1.0):
                z = _moved(x, axes, [m * v + (sign * t if b == a else 0.0) for b, v in enumerate(u)])
                pair.append(f(z) if _inside(z, lower, upper) else math.inf)
            if not all(math.isfinite(v) for v in pair):
                return None
            g.append((pair[0] - pair[1]) / (2.0 * t))
        grads.append(g)
    third = [(a - 2.0 * b + c) / (h * h) for a, b, c in zip(*grads)]
    return [-0.5 * v for v in model.solve(third, 0.0)]


def _on_a_maximum(f, x, axes, model, t, fx, noise, lower, upper) -> bool:
    """A start without a gradient where f falls to both sides along one axis (a symmetric point between two minima): no step
    of the search can leave it."""
    if model.lowest is None or 0.5 * model.size(model.step(1e9)[0]) ** 2 > EDM_TARGET:
        return False
    v = [t * row[model.lowest] for row in model.vec]
    ends = [_moved(x, axes, [sign * c for c in v]) for sign in (1.0, -1.0)]
    return all(_inside(z, lower, upper) and f(z) < fx - 8.0 * noise for z in ends)


def minimum(f, x0, lower=None, upper=None, start=None) -> Minimum:
    """The minimum of f within the bounds, from x0 (module docstring). start: (axes, {index: "lower" or "upper"}) at x0 where they are
    known: vectors along which f rises as u^2 / 2, of the parameters that are not on a bound. Two parameters that compensate each other
    to 1e-6 have axes that the first steps along the parameters do not show."""
    n = len(x0)
    lower, upper = list(lower or [None] * n), list(upper or [None] * n)
    x = _finite_start(f, _clip([float(v) for v in x0], lower, upper), lower, upper)
    if x is None:
        return Minimum(list(x0), math.inf, False, ["invalid_domain"])
    fx, pinned = f(x), dict(start[1]) if start else {}
    releases = [0] * n
    axes = [list(axis) for axis in start[0]] if start else [[first_step(f, x, fx, i, lower, upper) if j == i else 0.0 for j in range(n)] for i in range(n)]
    noise = rounding_of(fx)
    radius, length, curved, widened, edm, it, uneven, slow, near = 1.0, noise_step(noise), False, False, None, 0, 0, 0, 0

    def failed(reason):
        return Minimum(x, fx, False, [reason], dict(pinned), {}, edm, axes, it)
    for it in range(1, MAX_ITERATIONS + 1):  # noqa: B007
        if axes:
            t, got = length, None
            for _ in range(12):
                got = (fine_differences if curved else differences)(f, x, axes, t, lower, upper, fx)
                if got is not None:
                    break
                t *= 0.25
            near = near + 1 if t < 0.07 * length else 0
            if got is None or near > MAX_NEAR_EDGE:
                return failed("invalid_domain_nearby")
            unit = _unit_error(got[1]) <= CURVATURE_TOL
            edm = _edm(*got) if unit else None
            settled = edm is not None and edm <= 1e-3 * EDM_TARGET
            model = _Model(*got)
            if it == 1 and _on_a_maximum(f, x, axes, model, t, fx, noise, lower, upper):
                return failed("hessian_not_positive_definite")
            moved, uneven = False, 0 if unit else uneven + 1
            best: tuple | None = None                   # (f, point, bounds reached) of the lowest trial point
            if curved and not settled:                  # along the valley
                u = model.step(10.0)[0]
                bend, part = _bend(f, x, axes, model, u, t, lower, upper), 1.0
                while bend is not None and part > 1e-4:
                    z = _moved(x, axes, [part * v + part * part * a for v, a in zip(u, bend)])
                    fz = f(z) if _inside(z, lower, upper) else math.inf
                    if best is not None and fz >= best[0]:
                        break
                    if fz < fx:
                        best = (fz, z, {})
                    part *= 0.4
            for tries in range(40) if not settled else ():
                try:
                    z, fz, reached, expected, size = _trial(f, x, axes, model, radius, lower, upper, pinned)
                except LinAlgError:
                    radius *= 0.25
                    continue
                if fz < fx or fz == fx and reached:         # the second: a parameter that is on its bound already
                    ratio = (fx - fz) / expected if expected > 0 else 1.0
                    radius = min(3.0 * radius, 1e6) if ratio > 0.5 else max(0.3 * radius, 1e-6) if ratio < 0.1 else radius
                    if best is None or fz < best[0]:
                        best = (fz, z, reached)
                    break
                radius = 0.25 * min(radius, size)
                if best is not None or edm is not None and edm <= EDM_TOL and tries >= 1:
                    break                               # nothing left to gain within the rounding of f
            if best is not None:
                gain, moved = fx - best[0], True
                fx, x, reached = best
                axes = model.axes(axes)
                for i, side in reached.items():
                    pinned[i] = side
                    axes = _without(axes, i)
                slow = slow + 1 if gain < 0.3 * model.decrease(model.step(1e9)[0]) else 0
            enough = settled or edm is not None and edm <= EDM_TOL and not moved
            if axes and not enough and not curved and (not moved or uneven >= 3 and slow >= 3):
                # a long difference leaves a curved valley (large counts), a short one drowns in the rounding of f
                curved, radius = True, 1.0
                axes = axes if moved else model.axes(axes)
                noise = rounding(f, x, axes, fx)
                length = valley_step(noise)
                continue
            if moved:
                continue
            if not enough:
                if widened and length >= STEP_RANGE[1]:
                    return failed("no_certificate" if edm is None else "gradient_not_small")
                if not widened and length > 1.01 * math.sqrt(1e3 * noise):
                    length = max(0.25 * length, math.sqrt(1e3 * noise))
                else:
                    length, widened = min(4.0 * (length if widened else noise_step(noise)), STEP_RANGE[1]), True
                radius, axes = 1.0, model.axes(axes)
                continue
        for i, (lo, up) in enumerate(zip(lower, upper)):      # beside its bound by rounding only: on it
            reach = 1e-6 * math.sqrt(math.fsum(axis[i] ** 2 for axis in axes))
            side = "lower" if lo is not None and x[i] - lo <= reach else "upper" if up is not None and up - x[i] <= reach else None
            if side and i not in pinned and not releases[i]:
                z = [(lo if side == "lower" else up) if j == i else v for j, v in enumerate(x)]
                if math.isfinite(f(z)):
                    x, fx, pinned[i], axes = z, f(z), side, _without(axes, i)
        widths, back = {}, None
        for i, side in pinned.items():
            low, widths[i] = descent_from_bound(f, x, fx, i, 1.0 if side == "lower" else -1.0)
            if low is None and noise > BOUND_NOISE and not releases[i]:     # a descent may hide in the rounding: search from inside
                low = [v + (widths[i] if side == "lower" else -widths[i]) if j == i else v for j, v in enumerate(x)]
                low = low if _inside(low, lower, upper) and math.isfinite(f(low)) else None
            if low is not None:
                back = (i, low)
                break
        if back is None:
            return Minimum(x, fx, True, [], dict(pinned), widths, edm, axes, it)
        i, low = back
        releases[i] += 1
        if releases[i] > MAX_RELEASES:
            return failed("boundary_not_a_minimum")
        axes, radius = axes + [[abs(low[i] - x[i]) if j == i else 0.0 for j in range(n)]], 1.0
        x, fx = low, f(low)
        del pinned[i]
    return failed("max_iterations")


def _newton_point(x, axes, got):
    """x moved by the Newton step of the differences got, when the expected decrease is between 1e-13 and EDM_TOL; else x."""
    g, hess = got
    if not 1e-13 < _edm(g, hess) <= EDM_TOL:
        return x
    return _moved(x, axes, [-s[0] for s in solve(hess, [[v] for v in g], what="Hessian")])


def sigma_change(f, x, hess, watch) -> float:
    """Largest relative change of the sigmas of the parameters watch when the Hessian hess at x is replaced by differences along its
    own principal axes, at x and at the point one Newton step further (at large counts sigma follows the last digits of the
    minimum); inf when these are not possible, or are not the unit matrix within CURVATURE_TOL."""
    axes, fx = principal_axes(hess), f(x)
    if not axes or not math.isfinite(fx):
        return math.inf
    none = [None] * len(x)
    rows = [[axis[i] for axis in axes] for i in watch]

    def change(h):
        back = solve(h, [list(col) for col in zip(*rows)], what="Hessian")
        size = [math.fsum(row[a] * back[a][m] for a in range(len(axes))) / math.fsum(v * v for v in row) for m, row in enumerate(rows)]
        return max(abs(math.sqrt(v) - 1.0) if v > 0 else math.inf for v in size)
    noise = rounding_of(fx)
    for take, step in ((differences, noise_step), (fine_differences, valley_step)):
        got = take(f, x, axes, step(noise), none, none, fx)
        if got is not None and _unit_error(got[1]) <= CURVATURE_TOL:
            z = _newton_point(x, axes, got)
            if z is x:
                return change(got[1])
            moved = take(f, z, axes, step(noise), none, none, f(z))
            return math.inf if moved is None else max(change(got[1]), change(moved[1]))
        noise = rounding(f, x, axes, fx)
    return math.inf


def scaled_hessian(f, x, lower=None, upper=None):
    """Candidates (Hessian of f at x, the same from steps twice as long, the same one Newton step before) in the parameters' own
    coordinates, taken along the principal axes: one for each length of the differences for which all are the unit matrix within
    CURVATURE_TOL. x is first moved by up to two Newton steps when it lies at most EDM_TOL above the minimum."""
    n, fx = len(x), f(x)
    lower, upper = list(lower or [None] * n), list(upper or [None] * n)
    if not n or not math.isfinite(fx):
        return
    start = [[first_step(f, x, fx, i, lower, upper) if j == i else 0.0 for j in range(n)] for i in range(n)]
    axes, noise = start, rounding_of(fx)
    lengths = [noise_step(noise)]
    while lengths:
        t = lengths.pop(0)
        for _turn in range(12):
            got = differences(f, x, axes, t, lower, upper, fx)
            if got is None:
                t *= 0.25
                continue
            if _unit_error(got[1]) <= CURVATURE_TOL:
                at, before = x, None
                for _ in range(3):
                    now = fine_differences(f, at, axes, t, lower, upper, f(at))
                    if now is None or not _unit_error(now[1]) <= CURVATURE_TOL:
                        break
                    z = _newton_point(at, axes, now)
                    if z is at or _ == 2:
                        twice = fine_differences(f, at, axes, 2.0 * t, lower, upper, f(at))
                        if twice is not None and _unit_error(twice[1]) <= CURVATURE_TOL:
                            back = solve([[axis[i] for axis in axes] for i in range(n)],
                                         [[float(r == c) for c in range(n)] for r in range(n)], what="axes")    # d u / d x
                            yield tuple([[math.fsum(back[a][i] * h[a][b] * back[b][j] for a in range(n) for b in range(n))
                                          for j in range(n)] for i in range(n)] for h in (now[1], twice[1], (before or now)[1]))
                        break
                    at, before = z, now
                break
            axes = _Model(*got).axes(axes)
            if not all(math.isfinite(v) for axis in axes for v in axis):
                break
        if noise is not None:       # a curved valley needs a shorter step, a noisy f a longer one
            noise = rounding(f, x, axes, fx)
            lengths, noise = [valley_step(noise), min(4.0 * noise_step(noise), 0.25)], None
