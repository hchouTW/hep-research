"""User-defined test components of the R8 extension-point registry, one per point plus deliberately broken ones.
Standard library only; loaded by tests/core/test_extension_points.py through components.json (--allow-plugin)."""
import math
import random


def line_nll(theta, blocks):
    """-ln L of points y at x with unit Gaussian errors about a + b x (constants dropped)."""
    a, b = theta
    return 0.5 * sum((y - a - b * x) ** 2 for x, y in zip(blocks["x"], blocks["y"]))


def half_normal(params):
    s = float(params.get("scale", 1.0))
    return {"logpdf": lambda x: math.log(2.0) - 0.5 * math.log(2 * math.pi) - math.log(s) - 0.5 * (x / s) ** 2
            if x >= 0 else -math.inf, "support": [0.0, math.inf]}


def unnormalized(params):
    del params
    return {"logpdf": lambda x: 0.0, "support": [0.0, 5.0]}   # integrates to 5


def squared_exponential(points, params):
    s, ell = float(params["sigma"]), float(params["length"])
    return [[s * s * math.exp(-0.5 * ((a - b) / ell) ** 2) for b in points] for a in points]


def anti_correlated(points, params):
    del params   # rho = -0.9 between every pair: not PSD for three or more points
    return [[1.0 if i == j else -0.9 for j in range(len(points))] for i in range(len(points))]


def two_sided(mu, fit, params):
    del params
    return max(0.0, 2.0 * (fit["profile"](mu) - fit["nll_hat"]))


def probability_rank(x, mu, params):
    """Order by the probability itself (the shortest-region ordering)."""
    lam = mu + float(params.get("background", 0.0))
    return math.exp(x * math.log(lam) - lam - math.lgamma(x + 1)) if lam > 0 else float(x == 0)


def least_squares(response, observed, strength, params):
    """Ridge regression: (R^T R + tau I) x = R^T y, by Gauss-Jordan."""
    del params
    m, n = len(response), len(response[0])
    a = [[sum(response[k][i] * response[k][j] for k in range(m)) + (strength if i == j else 0.0) for j in range(n)]
         + [sum(response[k][i] * observed[k] for k in range(m))] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(a[r][c]))
        a[c], a[p] = a[p], a[c]
        for r in range(n):
            if r != c:
                f = a[r][c] / a[c][c]
                a[r] = [u - f * v for u, v in zip(a[r], a[c])]
    return [a[i][n] / a[i][i] for i in range(n)]


def wrong_length(response, observed, strength, params):
    del response, observed, strength, params
    return [1.0]


def nelder_mead(f, x0, params):
    """A plain Nelder-Mead simplex (independent of the core oracle)."""
    n = len(x0)
    simplex = [list(x0)] + [[v + (0.5 if i == j else 0.0) for j, v in enumerate(x0)] for i in range(n)]
    vals = [f(p) for p in simplex]
    for _ in range(int(params.get("max_iter", 20000))):
        order = sorted(range(n + 1), key=lambda i: vals[i])
        simplex, vals = [simplex[i] for i in order], [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) < 1e-16 and max(abs(a - b) for p in simplex for a, b in zip(p, simplex[0])) < 1e-10:
            break
        cen = [sum(p[j] for p in simplex[:-1]) / n for j in range(n)]
        refl = [c + (c - w) for c, w in zip(cen, simplex[-1])]
        fr = f(refl)
        if fr < vals[0]:
            exp_ = [c + 2 * (c - w) for c, w in zip(cen, simplex[-1])]
            fe = f(exp_)
            simplex[-1], vals[-1] = (exp_, fe) if fe < fr else (refl, fr)
        elif fr < vals[-2]:
            simplex[-1], vals[-1] = refl, fr
        else:
            con = [c + 0.5 * (w - c) for c, w in zip(cen, simplex[-1])]
            fc = f(con)
            if fc < vals[-1]:
                simplex[-1], vals[-1] = con, fc
            else:
                simplex = [simplex[0]] + [[b + 0.5 * (v - b) for b, v in zip(simplex[0], p)] for p in simplex[1:]]
                vals = [vals[0]] + [f(p) for p in simplex[1:]]
    i = min(range(n + 1), key=lambda k: vals[k])
    return {"x": simplex[i], "fun": vals[i]}


def stays_put(f, x0, params):
    del params
    return {"x": list(x0), "fun": f(list(x0))}


def metropolis(logp, x0, n, seed, params):
    rng = random.Random(seed)
    step = float(params.get("step", 2.4))
    x, lp, out = list(x0), logp(list(x0)), []
    for _ in range(n * 5):
        y = [v + rng.gauss(0.0, step) for v in x]
        ly = logp(y)
        if math.log(rng.random() or 1e-300) < ly - lp:
            x, lp = y, ly
        out.append(list(x))
    return out[::5]


def raises(*args):
    raise RuntimeError("deliberate failure")
