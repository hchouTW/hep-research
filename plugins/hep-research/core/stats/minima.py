"""The several minima of one -ln L (internal helper of intervals.py; no CLI).

A systematic whose up and down templates lie on the same side of the nominal one gives -ln L two valleys, and several nuisances
that can take up the same excess do the same. A local fit sees one of them. `explore` looks for the others with many cheap descents. It
is the one search of every tool: a tool gives -ln L, the nuisances to displace and the largest pull that a lower minimum can have.

- Starts (`displaced`). Each constrained nuisance displaced to both sides by 1.5, 3, 6, 12 ... widths of its constraint, up to the
  largest pull, with the others at the lowest point or at their centres; and pairs of nuisances displaced by 1.5 widths. `beside`:
  0.75 widths from the lowest point itself, for minima close to each other. The search is repeated around a new lowest point.
- Descent. Damped Gauss-Newton steps (Levenberg-Marquardt) within the bounds, from the gradient and a positive curvature matrix.
  The built-in binned model computes both (`ModelSpec.expansion`); for any other -ln L the gradient comes from differences and the matrix from
  the known minimum's Hessian with BFGS updates.
- A descent stops when it runs into a minimum that is known already.

The points are only starts: every number that a tool prints comes from a certified fit (intervals._bounded_fit) from the lowest of them.
A minimum that no start reaches is not found.
"""
from __future__ import annotations

import math
from itertools import combinations

from core.stats._linalg import LinAlgError, cholesky
from core.stats.fit_diagnostics import DNLL_TOL

DISPLACE = 1.5              # [Proposal] displacement of a constrained nuisance, in widths of its constraint
DISTINCT = 0.1              # squared distance above which two converged ends count as two minima
STEP = 0.75                  # displacement from the lowest point itself, for minima close to each other
MAX_ROUNDS = 3               # searches around a new lowest point, at most
FAR = 3.0                   # the larger displacement
MAX_LADDER = 9              # displacements from FAR on, each twice the one before
MAX_PAIRS = 15              # pairs of nuisances displaced together, at most
MAX_STEPS = 60              # accepted steps of one descent
MAX_LOOKS = 25              # the same for a descent from a displaced nuisance
PART = 0.1                  # part of a step at which its curvature is measured
STEP_EDM = 1e-7             # a descent ends when the expected decrease of -ln L is below this
NEAR = 1.0                  # and how much higher a passing descent may be to be compared with it
SAME = 1e-2                 # squared distance, in standard deviations, within which two ends are the same minimum


class Differences:
    """(f, rows, residuals) of any f, as `descend` needs them: a forward-difference gradient, and a curvature matrix that starts
    as the Hessian hess and takes BFGS updates."""

    def __init__(self, f, hess, free) -> None:
        self.f, self.free, self.first = f, list(free), [list(r) for r in hess]
        self.restart()

    def restart(self) -> None:
        self.h, self.last = [list(r) for r in self.first], None

    def __call__(self, x):
        fx = self.f(x)
        if not math.isfinite(fx):
            return math.inf, None, None
        g = []
        for a, i in enumerate(self.free):
            h = 1e-3 / math.sqrt(self.first[a][a])
            for t in (h, -h):
                z = list(x)
                z[i] += t
                v = self.f(z)
                if math.isfinite(v):
                    g.append((v - fx) / t - 0.5 * t * self.h[a][a])
                    break
            else:
                return math.inf, None, None
        h = [list(row) for row in self.h]
        if self.last is not None:
            s = [x[i] - v for i, v in zip(self.free, self.last[0])]
            y = [a - b for a, b in zip(g, self.last[1])]
            hs = [sum(a * b for a, b in zip(r, s)) for r in self.h]
            shs, sy = sum(a * b for a, b in zip(s, hs)), sum(a * b for a, b in zip(s, y))
            if shs > 0:
                if sy < 0.2 * shs:                      # Powell's damping keeps the matrix positive
                    t = 0.8 * shs / (shs - sy)
                    y = [t * a + (1.0 - t) * b for a, b in zip(y, hs)]
                    sy = sum(a * b for a, b in zip(s, y))
                for a in range(len(s)):
                    for b in range(len(s)):
                        h[a][b] += y[a] * y[b] / sy - hs[a] * hs[b] / shs
        if not all(math.isfinite(v) for row in (*h, g) for v in row):
            return math.inf, None, None                 # out of the range of a double: as outside the domain
        self.h, self.last = h, ([x[i] for i in self.free], g)
        try:
            low, _ = cholesky(self.h, "curvature", semidefinite=True)
        except LinAlgError:
            return fx, None, None
        if not all(low[a][a] > 0.0 for a in range(len(g))):
            return fx, None, None                       # singular within rounding
        k, res = len(g), []
        for a in range(k):
            res.append((g[a] - math.fsum(low[a][b] * res[b] for b in range(a))) / low[a][a])
        return fx, [[low[b][a] for b in range(k)] for a in range(k)], res


class Analytic:
    """The same from the model's own function (ModelSpec.expansion), restricted to the free parameters: f = |residuals|^2 / 2."""
    exact = True

    def __init__(self, expansion, free) -> None:
        self.expansion, self.free = expansion, list(free)

    def __call__(self, x):
        fx, rows, res = self.expansion(x)
        return fx, rows and [[r[i] for i in self.free] for r in rows], res


def _step(rows, res, act, damping):
    """(step s of the parameters act, expected decrease) that minimizes |rows s + res|^2 / 2 with the damping, by Householder
    reflections: the squared matrix would lose the direction in which two parameters differ at large counts."""
    norm = [math.sqrt(sum(r[a] * r[a] for r in rows)) or 1.0 for a in act]
    m = [[r[a] / v for a, v in zip(act, norm)] + [-q] for r, q in zip(rows, res)]
    k, root = len(act), math.sqrt(damping)
    m += [[root if b == a else 0.0 for b in range(k)] + [0.0] for a in range(k)]
    for c in range(k):
        size = math.sqrt(sum(r[c] * r[c] for r in m[c:]))
        if size == 0.0:
            return None, 0.0
        top = m[c][c]
        lead = top + math.copysign(size, top)
        v = [lead] + [r[c] for r in m[c + 1:]]
        beta = 1.0 / (size * abs(lead))
        for b in range(c + 1, k + 1):
            dot = beta * sum(p * r[b] for p, r in zip(v, m[c:]))
            if dot:
                for p, r in zip(v, m[c:]):
                    r[b] -= dot * p
        m[c][c] = -math.copysign(size, top)
    out = [0.0] * k
    for c in reversed(range(k)):
        out[c] = (m[c][k] - sum(m[c][b] * out[b] for b in range(c + 1, k))) / m[c][c]
    return [v / q for v, q in zip(out, norm)], 0.5 * sum(m[c][k] ** 2 for c in range(k))


def _distance(x, known, free, rows) -> float:
    d = [x[i] - known[i] for i in free]
    return sum(sum(a * b for a, b in zip(r, d)) ** 2 for r in rows)


def _moved(x, free, act, step, lower, upper) -> list:
    z = list(x)
    for a, s in zip(act, step):
        i, v = free[a], x[free[a]] + s
        v = lower[i] if lower[i] is not None and v < lower[i] else v
        z[i] = upper[i] if upper[i] is not None and v > upper[i] else v
    return z


def _length(rows, act, step) -> float:
    """The length of a step with each parameter in units of its own curvature, damping included."""
    return math.sqrt(sum(sum(r[a] * r[a] for r in rows) * v * v for a, v in zip(act, step)))


def carried(expand, x, held: dict, lower, upper) -> list:
    """The start at the held values that follows from the minimum x: the other free parameters (expand.free) take the step that
    minimizes the linearized residuals once the held ones have moved. Without a step x itself with the held values."""
    free = expand.free
    moves = {i: v - x[i] for i, v in held.items() if v != x[i]}
    plain = list(x)
    for i, v in held.items():
        plain[i] = v
    if not moves:
        return plain
    whole = Analytic(expand.expansion, [*free, *moves])
    fx, rows, res = whole(x)
    if rows is None:
        return plain
    k = len(free)
    shifted = [q + sum(r[k + a] * d for a, d in enumerate(moves.values())) for r, q in zip(rows, res)]
    act = [a for a in range(k) if not _held(x[free[a]], lower[free[a]], upper[free[a]], sum(r[a] * q for r, q in zip(rows, shifted)))]
    step = _step(rows, shifted, act, 1e-12)[0] if act else None
    return plain if step is None else _moved(plain, free, act, step, lower, upper)


def _held(v, low, up, slope) -> bool:
    return low is not None and v <= low and slope >= 0 or up is not None and v >= up and slope <= 0


def descend(expand, x, free, lower, upper, known=(), steps: int = MAX_STEPS):
    """(f, x, rows, converged) at the end of a descent from x, or None when it runs into one of the known ends, or starts outside
    the domain. After so many steps the last point is returned, as not converged."""
    x = list(x)
    fx, rows, res = expand(x)
    if rows is None:
        return None
    damping, bent = 1e-3, False
    for _ in range(steps):
        for f0, z, m, *_ in known:
            if fx < f0 + NEAR and _distance(x, z, free, m) < SAME:
                return None
        g = [sum(r[a] * q for r, q in zip(rows, res)) for a in range(len(free))]
        act = [a for a, i in enumerate(free) if not _held(x[i], lower[i], upper[i], g[a])]
        for _ in range(25 + len(free)) if act else ():
            step, expected = _step(rows, res, act, damping)
            if step is None:
                return fx, x, rows, False
            after = [q + sum(r[a] * v for a, v in zip(act, step)) for r, q in zip(rows, res)]
            freed = [a for a, i in enumerate(free) if a not in act and not _held(
                x[i], lower[i], upper[i], sum(r[a] * q for r, q in zip(rows, after)))]
            if freed:                                   # its derivative changes its sign once the others have moved
                act = sorted([*act, freed[0]])
                continue
            if expected < STEP_EDM:
                return fx, x, rows, True
            z = _moved(x, free, act, step, lower, upper)
            if bent and getattr(expand, "exact", False):    # a curved valley: add the second-order part of the path
                _, _, on = expand(_moved(x, free, act, [PART * v for v in step], lower, upper))
                if on is not None and len(on) == len(res):
                    bend = _step(rows, [2.0 / PART * ((p - q) / PART - sum(r[a] * v for a, v in zip(act, step)))
                                        for r, p, q in zip(rows, on, res)], act, damping)[0]
                    if bend is not None and _length(rows, act, bend) <= 0.75 * _length(rows, act, step):
                        z = _moved(x, free, act, [v + 0.5 * b for v, b in zip(step, bend)], lower, upper)
            fz, below, rest = expand(z)
            if fz < fx and below is not None:
                damping = max(damping * (0.1 if fx - fz > 0.5 * expected else 1.0), 1e-15)
                x, fx, rows, res = z, fz, below, rest
                break
            damping, bent = damping * 8.0, True
        else:
            return fx, x, rows, not act
    return fx, x, rows, False


def displaced(x, spread, reach: float = FAR) -> list:
    """The starts around x: spread maps the index of a constrained nuisance to (centre, width). One nuisance at a time is displaced by
    DISPLACE and FAR, from x and from the centres of all of them, and pairs by DISPLACE. A reach above FAR, the largest pull that a
    lower minimum can have, adds twice FAR, four times FAR and so on up to it."""
    def at(point, sizes, shifts):
        z = list(point)
        for i, s in shifts:
            z[i] = spread[i][0] + s * sizes * spread[i][1]
        return z
    sides = (1.0, -1.0)
    sizes = [FAR]
    while sizes[-1] < reach and len(sizes) < MAX_LADDER:
        sizes.append(2.0 * sizes[-1])
    near = [at(x, DISPLACE, [(i, s)]) for i in spread for s in sides]
    middle = [spread[i][0] if i in spread else v for i, v in enumerate(x)]
    far = [at(x, d, [(i, s)]) for d in sizes for i in spread for s in sides]
    centred = [at(middle, d, [(i, s)]) for d in (DISPLACE, *sizes) for i in spread for s in sides]
    pairs = [at(x, DISPLACE, [(i, s), (j, t)]) for i, j in list(combinations(spread, 2))[:MAX_PAIRS] for s in sides for t in sides]
    return near + far + centred + pairs


def beside(x, spread) -> list:
    """The starts one STEP from x itself, one constrained nuisance at a time."""
    return [[v + s * STEP * spread[i][1] if j == i else v for j, v in enumerate(x)] for i in spread for s in (1.0, -1.0)]


def search(expand, starts, free, lower, upper, known=(), steps: int = MAX_STEPS) -> list:
    """The ends (descend) that descents from the starts reach besides the known ones, lowest first."""
    found: list = []
    for start in starts:
        z = list(start)
        for i in free:
            z[i] = z[i] if lower[i] is None else max(z[i], lower[i])
            z[i] = z[i] if upper[i] is None else min(z[i], upper[i])
        if hasattr(expand, "restart"):
            expand.restart()
        end = descend(expand, z, free, lower, upper, [*known, *found], steps)
        if end is not None:
            found.append(end)
    return sorted(found, key=lambda q: q[0])


def explore(expand, ends, spread, free, lower, upper, pull=None) -> list:
    """ends (of `search`, lowest first) and what descents from the displaced nuisances add; again beside each new lowest point. pull(f)
    is the largest pull of a nuisance, in widths, at a point below the -ln L value f. The one search of every tool."""
    if not ends:
        return []
    ends = list(ends)
    for turn in range(MAX_ROUNDS):
        lowest, x = ends[0][:2]
        reach = pull(lowest) if pull else FAR
        looks = displaced(x, spread, reach) if turn == 0 or reach > FAR else []
        ends += search(expand, looks + beside(x, spread), free, lower, upper, ends, MAX_LOOKS)
        ends.sort(key=lambda q: q[0])
        if ends[0][0] >= lowest - DNLL_TOL:
            break
    return ends


def distinct(ends, free) -> list:
    """The converged ends that are minima of their own: at least DISTINCT from each lower one."""
    out: list = []
    for e in sorted(ends, key=lambda q: q[0]):
        if e[3] and all(max(_distance(e[1], q[1], free, q[2]), _distance(e[1], q[1], free, e[2])) > DISTINCT for q in out):
            out.append(e)
    return out
