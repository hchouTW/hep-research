"""INF-3 test components (SYNTHETIC): loaded only with --allow-plugin."""
import math
import random


def plain_metropolis(logp, x0, n, seed, params):
    """Random-walk Metropolis with a fixed unit step after 2000 burn-in steps (standard library only)."""
    rng = random.Random(seed)
    x = list(x0)
    lp = logp(x)
    out = []
    for i in range(2000 + n):
        y = [v + params.get("step", 1.0) * rng.gauss(0.0, 1.0) for v in x]
        ly = logp(y)
        if ly > -math.inf and math.log(rng.random() or 1e-300) < ly - lp:
            x, lp = y, ly
        if i >= 2000:
            out.append(list(x))
    return out


def triangle(params):
    """Triangular density on [lo, hi] peaked at hi."""
    lo, hi = float(params["lower"]), float(params["upper"])
    return {"logpdf": lambda x: math.log(2 * (x - lo) / (hi - lo) ** 2) if lo < x <= hi else -math.inf,
            "support": [lo, hi]}
