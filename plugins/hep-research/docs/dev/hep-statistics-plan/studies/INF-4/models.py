"""Plugin NLLs and toy generators of the INF-4 studies (model_comparison.py plugin form "models.py:<function>"):
nll(theta, blocks) -> -ln L with the theta-free terms dropped; gen(theta, rng) -> the main data blocks of one toy,
rng a random.Random. Development record (source repository only). All models SYNTHETIC.

  poisson_*   10 bins at x = 0.5 .. 9.5: mu_i = b 50 exp(-x_i / 8) + s 30 N(x_i; 5, 1) (s >= 0 the tested yield,
              b the background normalization); Poisson counts, ln n! dropped.
  bump_*      20 points at x = 0.5 .. 19.5 with unit Gaussian errors: y_i = c + a exp(-(x_i - m)^2 / 2) (a >= 0, m in
              [0, 20], not identified when a = 0); ln 2 pi dropped.
  expo_*      15 points at x = 1 .. 15 with Gaussian errors 0.3: y = c exp(-x / tau).
  power_*     the same points: y = c x^-gamma.
"""
import math

POISSON_X = [0.5 + i for i in range(10)]
BUMP_X = [0.5 + i for i in range(20)]
SHAPE_X = [1.0 + i for i in range(15)]
NSIG = 0.3


def _poisson(rng, mu):
    """Poisson draw by inversion (mu <= a few hundred)."""
    u, k, p = rng.random(), 0, math.exp(-mu)
    c = p
    while u > c:
        k += 1
        p *= mu / k
        c += p
        if k > 10 * mu + 100:
            break
    return k


def poisson_mu(th):
    s, b = th
    return [b * 50.0 * math.exp(-x / 8.0) + s * 30.0 * math.exp(-0.5 * (x - 5.0) ** 2) / math.sqrt(2 * math.pi)
            for x in POISSON_X]


def poisson_nll(th, blocks):
    mu = poisson_mu(th)
    if min(mu) <= 0:
        return math.inf
    return math.fsum(m - n * math.log(m) for m, n in zip(mu, blocks["n"]))


def poisson_gen(th, rng):
    return {"n": [_poisson(rng, m) for m in poisson_mu(th)]}


def bump_pred(th):
    a, c, m = th
    return [c + a * math.exp(-0.5 * (x - m) ** 2) for x in BUMP_X]


def bump_nll(th, blocks):
    return 0.5 * math.fsum((y - p) ** 2 for y, p in zip(blocks["y"], bump_pred(th)))


def bump_gen(th, rng):
    return {"y": [p + rng.gauss(0.0, 1.0) for p in bump_pred(th)]}


def expo_pred(th):
    c, tau = th
    return [c * math.exp(-x / tau) for x in SHAPE_X]


def power_pred(th):
    c, g = th
    return [c * x ** (-g) for x in SHAPE_X]


def _chi2(pred, blocks):
    return 0.5 * math.fsum(((y - p) / NSIG) ** 2 for y, p in zip(blocks["y"], pred))


def expo_nll(th, blocks):
    return _chi2(expo_pred(th), blocks) if th[1] > 0 else math.inf


def power_nll(th, blocks):
    return _chi2(power_pred(th), blocks)


def expo_gen(th, rng):
    return {"y": [p + rng.gauss(0.0, NSIG) for p in expo_pred(th)]}


def power_gen(th, rng):
    return {"y": [p + rng.gauss(0.0, NSIG) for p in power_pred(th)]}
