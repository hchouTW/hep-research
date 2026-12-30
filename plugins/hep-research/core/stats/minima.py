"""The several minima of one -ln L (internal helper of intervals.py; no CLI).

A systematic whose up and down templates lie on the same side of the nominal one gives -ln L two valleys, and several nuisances
that can take up the same excess do the same. A local fit sees one of them. `explore` looks for the others with many cheap descents. It
is the one search of every tool: a tool gives -ln L, the nuisances to displace and the largest pull that a lower minimum can have.

- Starts (`displaced`). Each constrained nuisance displaced to both sides by 1.5, 3, 6, 12 ... widths of its constraint, up to the
  largest pull, with the others at the lowest point or at their centres; and pairs of nuisances displaced by 1.5 widths. `beside`:
  0.75 widths from the lowest point itself, for minima close to each other. The search is repeated around a new lowest point.
- Descent. Damped Gauss-Newton steps (Levenberg-Marquardt) within the bounds, from the gradient and a positive curvature matrix.
  The built-in binned model computes both (`ModelSpec.expansion`); for any other -ln L the gradient comes from differences and the matrix from
  the known minimum's Hessian, corrected where the descent starts, with BFGS updates. There a descent also keeps to one side of 0 of each nuisance
  until it ends on 0 (`_within`): up and down variations are two different functions, and their valleys can differ in width by a factor of 10.
- A descent stops when it runs into a minimum that is known already.

The points are only starts: every number that a tool prints comes from a certified fit (intervals._bounded_fit) from the lowest of them.
A minimum that no start reaches is not found.
"""
from __future__ import annotations

import math
from itertools import combinations, product
from operator import mul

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
UNDETERMINED = 1e-6         # rest of a column of the residuals, relative to its size, below which the others make it up (undetermined)
LEVEL_STEP = 0.05           # first step along an undetermined combination, in units that raise -ln L by 1/2 with the others fixed (level)
LEVEL_FLAT = 0.1            # a level part longer than this part of the distance at which -ln L has risen by 1/2 is flat
LEVEL_REACH = 1e6           # and the step after which it has no end
LEVEL_HALVES = 12           # halvings between the last level point and the first higher one
LEVEL_ENDS, LEVEL_SHARP = 24, 1e-5   # at most so many halvings for the end of a level part, until it is known to this share of the part
LOCAL_STEP = 0.05           # step of the measured curvature, in units of the known minimum's (Differences._local)
LOCAL_LEAST = 0.1           # and its least value, in units of the known one: a flatter valley is found with short steps too
LOCAL_SAME = 1.5            # ratio of the two curvatures up to which the mixed elements of the known Hessian are kept
LOCAL_REST = 1e-6           # least part of a parameter's curvature that is left with the others free
OFF_BOUND = tuple(0.5 * 2.0 ** k for k in range(9))      # rises of -ln L at which a parameter on its bound is tried off it (off_bound)
MAX_OFF = 200               # halvings or doublings to find one, at most
MAX_SIDES = 8               # sides of 0 that one descent visits, at most (_within)
SAME = 1e-2                 # squared distance, in standard deviations, within which two ends are the same minimum


class Differences:
    """(f, rows, residuals) of any f, as `descend` needs them: a gradient from differences, and a curvature matrix that takes BFGS updates.
    It starts as the Hessian hess of the known minimum x0, but with the curvature measured where the descent starts (_local): another
    valley can be many times steeper, and a step of the known valley's length leaves it. sides: the parameters whose effect on -ln L can
    differ on the two sides of 0; a descent keeps to one side of each (self.side, set by _within) and so do its differences."""

    def __init__(self, f, hess, free, x0=None, sides=()) -> None:
        def value(x):
            try:
                return f(x)
            except (OverflowError, ZeroDivisionError):  # out of the range of a double, far out along a descent: as outside the domain
                return math.inf
        self.f, self.free, self.first, self.x0, self.sides = value, list(free), [list(r) for r in hess], x0, tuple(sides)
        self.side: dict = {}
        self.restart()

    def restart(self) -> None:
        self.h, self.last = [list(r) for r in self.first], None

    def _steps(self, i, v, h) -> tuple:
        """h and -h, or only the one away from 0 where the other would leave the side of parameter i, now at v."""
        side = self.side.get(i, 0.0)
        return (side * h,) if side and abs(v) < h else (h, -h)

    def _local(self, x, fx) -> list:
        """The Hessian at x: the known one with the curvature of each parameter as measured at x, and, for a parameter whose curvature or
        whose side of 0 is another one there, the elements that it shares with the others."""
        def at(*moves):
            z = list(x)
            for i, t in moves:
                z[i] += t
            return self.f(z)
        out, k = [list(r) for r in self.first], len(self.free)
        moves, heights, other = [], [], []
        for a, i in enumerate(self.free):
            known = self.first[a][a]
            t = LOCAL_STEP / math.sqrt(known)
            steps = self._steps(i, x[i], t)
            near = at((i, steps[0]))
            far = at((i, steps[1])) if len(steps) > 1 else at((i, 2.0 * steps[0]))
            measured = (near + far - 2.0 * fx if len(steps) > 1 else far - 2.0 * near + fx) / t ** 2
            moves.append(steps[0])
            heights.append(near)
            if math.isfinite(measured) and measured > 0.0:
                out[a][a] = max(measured, LOCAL_LEAST * known)
            if not known <= LOCAL_SAME * out[a][a] or not out[a][a] <= LOCAL_SAME * known or i in self.side and self.x0 is not None and (
                    self.x0[i] * self.side[i] <= 0.0):
                other.append(a)
        ratio = [math.sqrt(out[a][a] / self.first[a][a]) for a in range(k)]
        for a in range(k):
            for b in range(k):
                if a != b:                              # the correlations of the known minimum
                    out[a][b] = ratio[a] * ratio[b] * self.first[a][b]
        if not other:
            return out
        for a in other:
            for b in range(k):
                if b != a and (b > a or b not in other):
                    both = (at((self.free[a], moves[a]), (self.free[b], moves[b])) - heights[a] - heights[b] + fx) / (moves[a] * moves[b])
                    out[a][b] = out[b][a] = both if math.isfinite(both) else 0.0
        for part in (1.0, 0.5):        # a curvature matrix is positive
            tried = [[v if a == b else part * v for b, v in enumerate(r)] for a, r in enumerate(out)]
            try:
                low, _ = cholesky(tried, "curvature", semidefinite=True)
            except (LinAlgError, OverflowError):
                continue
            if all(low[a][a] ** 2 > LOCAL_REST * tried[a][a] for a in range(k)):
                return tried
        return [[v if a == b else 0.0 for b, v in enumerate(r)] for a, r in enumerate(out)]

    def __call__(self, x):
        fx = self.f(x)
        if not math.isfinite(fx):
            return math.inf, None, None
        if self.last is None:
            self.h = self._local(x, fx)
        g = []
        for a, i in enumerate(self.free):
            for t in self._steps(i, x[i], 1e-3 / math.sqrt(self.first[a][a])):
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
        kept, self.h, self.last = (self.h, self.last), h, ([x[i] for i in self.free], g)
        try:
            low, _ = cholesky(self.h, "curvature", semidefinite=True)
        except LinAlgError:
            return fx, None, None
        if not all(low[a][a] > 0.0 for a in range(len(g))):
            return fx, None, None                       # singular within rounding
        k = len(g)
        res: list = []
        for a in range(k):
            terms = [low[a][b] * res[b] for b in range(a)]
            res.append((g[a] - math.fsum(terms)) / low[a][a] if all(map(math.isfinite, terms)) else math.inf)
            if not math.isfinite(res[a]):               # likewise; the matrix of the last good point stays
                self.h, self.last = kept
                return math.inf, None, None
        return fx, [[low[b][a] for b in range(k)] for a in range(k)], res


class Analytic:
    """The same from the model's own function (ModelSpec.expansion), restricted to the free parameters: f = |residuals|^2 / 2."""
    exact = True

    def __init__(self, expansion, free) -> None:
        self.expansion, self.free = expansion, list(free)

    def __call__(self, x):
        try:
            fx, rows, res = self.expansion(x)
        except (OverflowError, ZeroDivisionError):      # as in Numeric
            return math.inf, None, None
        return fx, rows and [[r[i] for i in self.free] for r in rows], res


def _step(rows, res, act, damping):
    """(step s of the parameters act, expected decrease) that minimizes |rows s + res|^2 / 2 with the damping, by Householder
    reflections: the squared matrix would lose the direction in which two parameters differ at large counts."""
    k, root = len(act), math.sqrt(damping)
    columns = [[r[a] for r in rows] for a in act]
    norm = [math.sqrt(sum(map(mul, c, c))) or 1.0 for c in columns]
    m = [[v / q for v in c] + [root if b == a else 0.0 for b in range(k)] for a, (c, q) in enumerate(zip(columns, norm))]
    m.append([-q for q in res] + [0.0] * k)              # m holds columns; the last one is the right-hand side
    for c in range(k):
        v = m[c][c:]
        size = math.sqrt(sum(map(mul, v, v)))
        if size == 0.0:
            return None, 0.0
        top = v[0]
        v[0] = lead = top + math.copysign(size, top)
        beta = 1.0 / (size * abs(lead))
        for b in range(c + 1, k + 1):
            low = m[b][c:]
            dot = beta * sum(map(mul, v, low))
            if dot:
                m[b][c:] = [p - dot * q for p, q in zip(low, v)]
        m[c][c] = -math.copysign(size, top)
    out = [0.0] * k
    for c in reversed(range(k)):
        out[c] = (m[k][c] - sum([m[b][c] * out[b] for b in range(c + 1, k)])) / m[c][c]
    return [v / q for v, q in zip(out, norm)], 0.5 * sum([v * v for v in m[k][:k]])


def least_squares(rows, res, act) -> list:
    """The changes s of the parameters act that minimize |rows s + res|^2."""
    return (_step(rows, res, act, 1e-30)[0] or [0.0] * len(act)) if act else []


def _distance(x, known, free, rows) -> float:
    d = [x[i] - known[i] for i in free]
    return sum([v * v for v in [sum(map(mul, r, d)) for r in rows]])     # v * v is inf where v ** 2 raises an error


def _beside(x, known, free, rows) -> bool:
    """_distance below SAME; most points are far away, which the first rows tell."""
    d, left = [x[i] - known[i] for i in free], SAME
    for r in rows:
        v = sum(map(mul, r, d))
        left -= v * v
        if left <= 0.0:
            return False
    return True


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
    the domain. A point below a known end is not part of it, however near: two minima can lie 0.2 widths apart. After so many steps the last point is returned, as not converged."""
    x = list(x)
    fx, rows, res = expand(x)
    if rows is None:
        return None
    damping, bent = 1e-3, False
    for _ in range(steps):
        for f0, z, m, *_ in known:
            if f0 - DNLL_TOL <= fx < f0 + NEAR and _beside(x, z, free, m):
                return None
        g = [sum(map(mul, column, res)) for column in zip(*rows)]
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


def followed(expand, x, spread, lower, upper) -> list:
    """The starts one DISPLACE from x, one constrained nuisance at a time, with the other parameters at their best values for it. From a start
    that leaves them where they are, a descent takes the nuisance back before a parameter on its bound, or two that compensate each
    other, can follow. The same for a parameter without a constraint that is on its bound, at the distances of off_bound: a normalization
    of 0 hides what the nuisances of its factor can do. Only for an expansion that can be restricted to some parameters (Analytic)."""
    if not getattr(expand, "exact", False):
        return []
    starts = []

    def follow(i, z):
        others = [j for j in expand.free if j != i]
        end = descend(Analytic(expand.expansion, others), z, others, lower, upper, (), MAX_LOOKS)
        starts.extend([end[1]] if end is not None else [])
    for i in expand.free if len(expand.free) > 1 else ():
        if i not in spread and x[i] in (lower[i], upper[i]):
            for z in off_bound(expand, x, i, lower, upper):
                follow(i, z)
                for j, side in list(product(spread, (1.0, -1.0)))[:MAX_PAIRS]:
                    follow(i, [spread[j][0] + side * FAR * spread[j][1] if n == j else v for n, v in enumerate(z)])
    for i in spread:
        for side in (1.0, -1.0) if len(expand.free) > 1 else ():
            z = list(x)
            z[i] += side * DISPLACE * spread[i][1]
            if (lower[i] is None or z[i] > lower[i]) and (upper[i] is None or z[i] < upper[i]):
                follow(i, z)
    return starts


def off_bound(expand, x, at: int, lower, upper) -> list:
    """Points with the parameter `at` of x moved off its bound, by the distances that raise -ln L by each of OFF_BOUND (within a
    factor of 2) with the others where they are."""
    side, points, step = 1.0 if x[at] == lower[at] else -1.0, [], abs(x[at]) or 1.0
    base = expand(x)[0]

    def moved(d):
        return [v + side * d if j == at else v for j, v in enumerate(x)]
    for rise in OFF_BOUND:
        for _ in range(MAX_OFF):
            if not expand(moved(step))[0] - base > rise:        # also where -ln L is not defined
                break
            step *= 0.5
        for _ in range(MAX_OFF):
            if not expand(moved(2.0 * step))[0] - base <= rise:
                break
            step *= 2.0
        z = moved(step)
        if z != x and (lower[at] is None or z[at] >= lower[at]) and (upper[at] is None or z[at] <= upper[at]):
            points.append(z)
    return points


def _within(expand, x, free, lower, upper, known, steps):
    """descend, for an expand with sides: the parameters of expand.sides stay on their side of 0, as at a bound, until the descent on it
    ends. When -ln L still falls beyond 0, it goes on there. The slope or the curvature changes at 0, so a step that was computed on one
    side says nothing about the other, and could jump over a minimum."""
    def probe(z, i, side):
        a = free.index(i)
        return expand.f([v + side * 1e-3 / math.sqrt(expand.first[a][a]) if j == i else v for j, v in enumerate(z)])
    sides = [i for i in expand.sides if i in free and (lower[i] is None or lower[i] < 0.0) and (upper[i] is None or upper[i] > 0.0)]
    side = {i: math.copysign(1.0, x[i]) if x[i] else 1.0 if probe(x, i, 1.0) <= probe(x, i, -1.0) else -1.0 for i in sides}
    end = None
    for _ in range(MAX_SIDES):
        low, up = list(lower), list(upper)
        for i, s in side.items():
            low[i], up[i] = (0.0, up[i]) if s > 0 else (low[i], 0.0)
        expand.restart()
        expand.side = dict(side)
        end = descend(expand, x if end is None else end[1], free, low, up, known, steps)
        if end is None or not end[3]:
            break
        beyond = [i for i, s in side.items() if end[1][i] == 0.0 and probe(end[1], i, -s) < end[0]]
        if not beyond:
            break
        side[beyond[0]] *= -1.0
    expand.side = {}
    return end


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
        end = (_within if getattr(expand, "sides", ()) else descend)(expand, z, free, lower, upper, [*known, *found], steps)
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
        ends += search(expand, looks + beside(x, spread) + followed(expand, x, spread, lower, upper), free, lower, upper, ends, MAX_LOOKS)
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


def undetermined(rows) -> int:
    """How many combinations of the parameters the residuals do not depend on: columns of rows that the others make up to UNDETERMINED
    of their size (Gram-Schmidt, the largest rest first)."""
    left = []
    for column in zip(*rows):
        size = math.hypot(*column)
        left.append([v / size for v in column] if size > 0.0 else [0.0] * len(column))
    while left:
        left.sort(key=lambda c: math.hypot(*c))
        lead = left.pop()
        size = math.hypot(*lead)
        if not size > UNDETERMINED:
            return 1 + len(left)
        lead = [v / size for v in lead]
        left = [[v - dot * w for v, w in zip(c, lead)] for c in left for dot in [math.fsum(map(mul, c, lead))]]
    return 0


def level(conditional, f, at: int, x, height: float, lower, upper, ends: bool = True):
    """Is height the certified minimum value of -ln L = f although x is not a unique point? The parameter `at` is held at a series of
    values, and conditional(value, start) fits the others: (accepted, -ln L, point). The value stands when the fit at x[at] is accepted
    and no fit on either side ends below it, up to where -ln L rises or a bound stops the parameter. The result is (from, to, point at
    `from`, flat); an end is None where -ln L stays level without a bound, and flat is False when the level part is no longer than
    that of any narrow minimum. A string says in plain words why the value does not stand (empty: not known)."""
    falls = "-ln L still falls along a combination of parameters that the data hardly determine"
    ok, here, point = conditional(x[at], x)
    if not ok:
        return ""                                       # the cause is not known here: undetermined() counts
    if abs(here - height) > DNLL_TOL:
        return falls if here < height else "the fits disagree on the minimum"
    base = f(point)

    def rises(d) -> bool:
        inside = [z for z in (point[at] + d, point[at] - d) if (lower[at] is None or z >= lower[at]) and (upper[at] is None or z <= upper[at])]
        heights = [f([z if i == at else v for i, v in enumerate(point)]) for z in inside]
        return not heights or any(not math.isfinite(v) or v - base >= 0.5 for v in heights)
    unit = abs(point[at]) or 1.0
    while not rises(unit) and unit < 1e150:
        unit *= 8.0
    while unit > 1e-150 and rises(0.5 * unit):
        unit *= 0.5
    reached: list = []
    far = 0.0                                           # distance at which -ln L has risen by 1/2
    for side, bound in ((-1.0, lower[at]), (1.0, upper[at])):
        last, step, end, start = point[at], LEVEL_STEP * unit, None, point
        while step <= LEVEL_REACH * unit:               # beyond it: level without an end
            v = last + side * step
            stop = bound is not None and side * (v - bound) >= 0
            v = bound if stop else v
            if v == last:
                end = last
                break
            ok, h, z = conditional(v, start)
            for _ in range(LEVEL_HALVES):               # a refused fit that lies higher: a nearer one tells where -ln L begins to rise
                if ok or not h > height + DNLL_TOL:
                    break
                v, stop = 0.5 * (last + v), False
                ok, h, z = conditional(v, start)
            if not ok:
                return f"a fit along the combination of parameters that the data do not determine fails (one of them held at {v:.6g})"
            if h < height - DNLL_TOL:
                return falls
            if h > height + DNLL_TOL:
                high = v
                while ends and far == 0.0 and h < height + 0.5 and step <= LEVEL_REACH * unit and not stop:
                    step *= 4.0
                    v = point[at] + side * step
                    stop = bound is not None and side * (v - bound) >= 0
                    ok, h, _ = conditional(bound if stop else v, z)
                    if not ok:
                        break
                if h >= height + 0.5:
                    far = abs(v - point[at])
                for _ in range(LEVEL_ENDS if ends else 0):
                    if abs(high - last) <= LEVEL_SHARP * abs(high - point[at]):
                        break
                    middle = 0.5 * (last + high)
                    ok, h, z = conditional(middle, start)
                    if ok and h <= height + DNLL_TOL:
                        last, start = middle, z
                    else:
                        high = middle
                end = last
                break
            last, start = v, z
            if stop:
                end = v
                break
            step *= 4.0
        reached.append((end, start))
    low, high = reached[0][0], reached[1][0]
    flat = low != high and (None in (low, high) or far == 0.0 or high - low > LEVEL_FLAT * far)
    return low, high, reached[0][1] if low is not None else point, flat
