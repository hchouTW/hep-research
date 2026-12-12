"""hep-statistics MOD-4: library of signal and resolution shapes (core/stats/shapes.py).

Four-part test set (spec Part B section 7.1) with the tolerances registered here:
- oracle: every family's normalization over its declared range against mpmath quadrature at 30 digits (relative error
  < 1e-8, the MOD-4 correctness condition); pointwise against SciPy (crystalball, johnsonsu, voigt_profile, argus,
  exponnorm, cauchy, norm: 1e-10 relative) and against the RooFit formulas transcribed here independently
  (RooNovosibirsk, RooCrystalBall, RooArgusBG with general p, the running-width Breit-Wigner; the Novosibirsk and
  running-width transcriptions follow the code line by line, so independent forms back them: the Ikeda
  parametrization and FWHM of the Novosibirsk function, the von Hippel-Quigg running width, closed-form Argus
  integrals including p < 0); true-time decay acceptance against direct convolution integrals; against RooFit itself
  when PyROOT is importable (skipped otherwise); moments against SciPy and mpmath; limits (alpha -> inf, width -> 0,
  sigma -> 0, tail -> 0, delta -> inf, sigma_t -> 0); continuity of value and slope at every join and of the tail
  integral across n = 1; convolutions against the closed forms and against direct mpmath convolution integrals;
  fits against closed-form MLEs, also for narrow peaks at large locations (5.28 +- 0.002, 3.097 +- 0.0005) and a
  lifetime in seconds; agreement with hep-detector's Crystal Ball integrals (calorimeter_resolution.py);
- coverage: pulls and Hessian-interval coverage of the lifetime fit in 300 toys (tolerances in the test);
- negative benchmarks: every reject and fail condition fires, CLI exit codes 2 and 1;
- label and ledger propagation: the ledger through result_artifact.py to the publication-gate summary.
Property (Hypothesis) and metamorphic tests (location equivariance of the fit) as for P1 items (section 7.2-7.3).
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import model_spec as ms  # noqa: E402
from core.stats import shapes as S  # noqa: E402

try:
    import mpmath
except ImportError:  # pragma: no cover
    mpmath = None
try:
    import numpy as np
    from scipy import special, stats
except ImportError:  # pragma: no cover
    np = None
try:
    from hypothesis import given, settings
    from hypothesis import strategies as st
except ImportError:  # pragma: no cover
    given = None
try:
    import ROOT as PYROOT  # noqa: N811
except ImportError:
    PYROOT = None

INF = math.inf
SEED = 202637001          # MOD-4 seed base (202637xxx, disjoint from every other study)
NORM_REL = 1e-8           # MOD-4: normalization relative error
POINT_REL = 1e-10         # pointwise agreement with SciPy and the transcribed formulas


def quad_reference(f, lo, hi, breaks=()):
    mpmath.mp.dps = 30
    pts = sorted({lo, hi} | {b for b in breaks if lo < b < hi})
    pts = [mpmath.inf if p == INF else (-mpmath.inf if p == -INF else mpmath.mpf(p)) for p in pts]
    return float(mpmath.quad(lambda x: f(float(x)), pts, maxdegree=10))


CASES = [
    ("gauss", {"mu": 1.0, "sigma": 2.0}, -3.0, 4.0, None),
    ("gauss", {"mu": 1.0, "sigma": 2.0}, -INF, INF, None),
    ("crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha": 1.2, "n": 1.0}, -20.0, 5.0, None),
    ("crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha": 1.2, "n": 0.5}, -20.0, 5.0, None),
    ("crystal-ball", {"mu": 0.3, "sigma": 1.4, "alpha": 0.8, "n": 3.5}, -INF, INF, {"side": "high"}),
    ("crystal-ball", {"mu": 0.3, "sigma": 1.4, "alpha": 1.5, "n": 1.7}, -INF, 6.0, None),
    ("double-crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha_low": 1.2, "n_low": 2.5, "alpha_high": 2.0,
                             "n_high": 4.0}, -INF, INF, None),
    ("double-crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha_low": 0.9, "n_low": 1.0, "alpha_high": 1.1,
                             "n_high": 0.7}, -10.0, 12.0, None),
    ("voigtian", {"mu": 0.0, "sigma": 1.0, "width": 0.6}, -5.0, 6.0, None),
    ("voigtian", {"mu": 0.0, "sigma": 1.0, "width": 0.6}, -INF, INF, None),
    ("breit-wigner", {"mu": 0.0, "width": 2.0}, -5.0, 6.0, None),
    ("relativistic-bw", {"m0": 0.775, "gamma0": 0.149}, 0.3, 1.5,
     {"width": "running", "l": 1, "m_a": 0.1396, "m_b": 0.1396, "radius": 3.0}),
    ("relativistic-bw", {"m0": 91.19, "gamma0": 2.5}, 70.0, 110.0, None),
    ("novosibirsk", {"peak": 0.0, "width": 1.0, "tail": 0.3}, -5.0, 5.0, None),
    ("novosibirsk", {"peak": 0.0, "width": 1.0, "tail": -0.5}, -INF, INF, None),
    ("johnson-su", {"mu": 0.0, "lambda": 1.0, "gamma": 0.5, "delta": 1.5}, -4.0, 5.0, None),
    ("johnson-su", {"mu": 0.0, "lambda": 1.0, "gamma": 0.5, "delta": 1.5}, -INF, INF, None),
    ("argus", {"m0": 5.29, "c": -20.0, "p": 0.5}, 5.2, 5.3, None),
    ("argus", {"m0": 5.29, "c": -5.0, "p": 1.3}, 0.0, 5.29, None),
    ("exponential", {"slope": -0.7}, 0.0, INF, None),
    ("exponential", {"slope": 0.4}, -2.0, 3.0, None),
    ("decay", {"tau": 1.5, "sigma_t": 0.05, "bias": 0.0}, -0.5, 15.0, None),
    ("decay", {"tau": 1.5, "sigma_t": 0.0, "bias": 0.2}, 0.0, INF, None),
    ("decay", {"tau": 1.5, "sigma_t": 0.05, "bias": 0.0}, -0.5, 15.0,
     {"acceptance": {"kind": "power", "a": 2.0, "b": 1.5}}),
    ("decay", {"tau": 1.5, "sigma_t": 0.05, "bias": 0.0}, 0.0, 6.0,
     {"acceptance": {"kind": "histogram", "edges": [0.0, 0.5, 1.0, 6.0], "values": [0.2, 0.7, 1.0]}}),
    ("decay", {"tau": 1.5, "sigma_t": 0.05, "bias": 0.0}, -0.5, 15.0,
     {"acceptance": {"kind": "power", "a": 2.0, "b": 1.5, "time": "measured"}}),
    ("decay", {"tau": 1.5, "sigma_t": 0.05, "bias": 0.0}, 0.0, 6.0,
     {"acceptance": {"kind": "histogram", "edges": [0.0, 0.5, 1.0, 6.0], "values": [0.2, 0.7, 1.0],
                     "time": "measured"}}),
]


@unittest.skipIf(mpmath is None, "mpmath not installed")
class Normalization(unittest.TestCase):
    def test_every_family_integrates_to_one_against_mpmath(self):
        seen = set()
        for fam, p, lo, hi, opts in CASES:
            with self.subTest(fam=fam, lo=lo, hi=hi, opts=opts):
                shp = S.make(fam, p, lo, hi, opts)
                seen.add(fam)
                total = quad_reference(shp.pdf, lo, hi, shp._breaks())
                self.assertLess(abs(total - 1.0), NORM_REL, total)
                rel = shp.verify_normalization()
                self.assertIsNotNone(rel)
                self.assertLessEqual(rel, NORM_REL)
        self.assertEqual(seen, set(S.FAMILIES))

    def test_cdf_matches_partial_integrals(self):
        shp = S.make("double-crystal-ball", CASES[6][1], -INF, INF)
        for x in (-6.0, -1.2, 0.0, 2.0, 9.0):
            self.assertAlmostEqual(shp.cdf(x), quad_reference(shp.pdf, -INF, x, shp._breaks()), delta=1e-10)

    def test_n_equal_one_is_the_limit_of_the_power_tail(self):
        """The tail integral is continuous across n = 1 (logarithmic case) on a bounded range."""
        def norm(n):
            return S.make("crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha": 1.3, "n": n}, -30.0, 4.0).norm
        n1 = norm(1.0)
        for d in (1e-6, 1e-9):
            self.assertAlmostEqual(norm(1.0 - d), n1, delta=10 * d * n1)
            self.assertAlmostEqual(norm(1.0 + d), n1, delta=10 * d * n1)


@unittest.skipIf(np is None, "NumPy/SciPy not installed")
class PointwiseOracles(unittest.TestCase):
    def close(self, mine, ref, xs, rel=POINT_REL):
        top = max(abs(ref(x)) for x in xs)
        for x in xs:
            self.assertLessEqual(abs(mine(x) - ref(x)), rel * top + 1e-300, (x, mine(x), ref(x)))

    def test_against_scipy(self):
        xs = [float(x) for x in np.linspace(-12.0, 9.0, 211)]
        cb = S.make("crystal-ball", {"mu": 0.3, "sigma": 1.4, "alpha": 1.2, "n": 3.5})
        self.close(cb.pdf, stats.crystalball(beta=1.2, m=3.5, loc=0.3, scale=1.4).pdf, xs)
        cbh = S.make("crystal-ball", {"mu": 0.3, "sigma": 1.4, "alpha": 1.2, "n": 3.5}, options={"side": "high"})
        ref = stats.crystalball(beta=1.2, m=3.5, loc=-0.3, scale=1.4)
        self.close(cbh.pdf, lambda x: ref.pdf(-x), xs)
        js = S.make("johnson-su", {"mu": 0.2, "lambda": 1.3, "gamma": 0.5, "delta": 1.5})
        self.close(js.pdf, stats.johnsonsu(a=0.5, b=1.5, loc=0.2, scale=1.3).pdf, xs)
        v = S.make("voigtian", {"mu": 0.1, "sigma": 0.8, "width": 0.6})
        self.close(v.pdf, lambda x: special.voigt_profile(x - 0.1, 0.8, 0.3), xs)
        bw = S.make("breit-wigner", {"mu": 0.1, "width": 0.6})
        self.close(bw.pdf, stats.cauchy(loc=0.1, scale=0.3).pdf, xs)
        g = S.make("gauss", {"mu": 0.1, "sigma": 0.6})
        self.close(g.pdf, stats.norm(0.1, 0.6).pdf, xs)
        d = S.make("decay", {"tau": 1.5, "sigma_t": 0.2, "bias": 0.1})
        self.close(d.pdf, stats.exponnorm(K=1.5 / 0.2, loc=0.1, scale=0.2).pdf, xs + [15.0, 30.0])
        a = S.make("argus", {"m0": 5.29, "c": -20.0, "p": 0.5}, 0.0, 5.29)
        ra = stats.argus(chi=math.sqrt(40.0), scale=5.29)
        self.close(a.pdf, ra.pdf, [float(x) for x in np.linspace(0.01, 5.289, 101)], rel=1e-9)

    def test_bounded_range_renormalizes_the_scipy_density(self):
        lo, hi = -2.0, 3.0
        ref = stats.johnsonsu(a=0.5, b=1.5, loc=0.2, scale=1.3)
        js = S.make("johnson-su", {"mu": 0.2, "lambda": 1.3, "gamma": 0.5, "delta": 1.5}, lo, hi)
        k = ref.cdf(hi) - ref.cdf(lo)
        self.close(js.pdf, lambda x: ref.pdf(x) / k, [float(x) for x in np.linspace(lo, hi, 51)])
        self.assertEqual(js.pdf(hi + 0.1), 0.0)


def roo_novosibirsk(x, peak, width, tail):
    """RooNovosibirsk::evaluate, transcribed (RooFit 6.x source)."""
    if abs(tail) < 1e-7:
        return math.exp(-0.5 * ((x - peak) / width) ** 2)
    arg = 1.0 - (x - peak) * tail / width
    if arg < 1e-7:
        return 0.0
    log = math.log(arg)
    xi = 2.3548200450309494
    width_zero = (2.0 / xi) * math.asinh(tail * xi * 0.5)
    width_zero2 = width_zero * width_zero
    exponent = (-0.5 / width_zero2 * log * log) - (width_zero2 * 0.5)
    return math.exp(exponent)


def roo_crystal_ball(x, x0, sigma, alpha_l, n_l, alpha_r, n_r):
    """RooCrystalBall (one sigma), transcribed: A (B - t)^-n beyond each join."""
    t = (x - x0) / sigma
    if t < -alpha_l:
        a = (n_l / alpha_l) ** n_l * math.exp(-0.5 * alpha_l ** 2)
        b = n_l / alpha_l - alpha_l
        return a * (b - t) ** (-n_l)
    if t > alpha_r:
        a = (n_r / alpha_r) ** n_r * math.exp(-0.5 * alpha_r ** 2)
        b = n_r / alpha_r - alpha_r
        return a * (b + t) ** (-n_r)
    return math.exp(-0.5 * t * t)


def roo_argus(m, m0, c, p):
    """RooArgusBG::evaluate, transcribed."""
    t = m / m0
    if t >= 1:
        return 0.0
    u = 1 - t * t
    return m * u ** p * math.exp(c * u)


def running_breit_wigner(m, m0, g0, l_wave, ma, mb, r):
    """2 m / ((m0^2 - m^2)^2 + m0^2 Gamma(m)^2), Gamma from the momentum ratio and Blatt-Weisskopf factors."""
    def q(x):
        return math.sqrt((x * x - (ma + mb) ** 2) * (x * x - (ma - mb) ** 2)) / (2 * x)
    z, z0 = (q(m) * r) ** 2, (q(m0) * r) ** 2
    f = {0: 1.0, 1: (1 + z0) / (1 + z), 2: ((z0 - 3) ** 2 + 9 * z0) / ((z - 3) ** 2 + 9 * z)}[l_wave]
    g = g0 * (q(m) / q(m0)) ** (2 * l_wave + 1) * (m0 / m) * f
    return 2 * m / ((m0 ** 2 - m ** 2) ** 2 + (m0 * g) ** 2)


def ikeda_novosibirsk(x, x0, sigma, eta):
    """The Novosibirsk function in the parametrization of Ikeda et al. (Belle, NIM A441 (2000) 401):
    exp(-ln^2(1 + Lambda tau (x - x0)) / (2 tau^2) - tau^2 / 2), Lambda = sinh(tau sqrt(ln 4)) / (sigma tau sqrt(ln 4)),
    tau = asinh(-eta sqrt(ln 4)) / sqrt(ln 4) (RooFit's tail = eta has the opposite sign convention)."""
    r = math.sqrt(math.log(4.0))
    tau = math.asinh(-eta * r) / r
    lam = math.sinh(tau * r) / (sigma * tau * r)
    arg = 1.0 + lam * tau * (x - x0)
    if arg <= 0:
        return 0.0
    return math.exp(-0.5 * math.log(arg) ** 2 / tau ** 2 - 0.5 * tau ** 2)


def quigg_breit_wigner(m, m0, g0, l_wave, ma, mb, r):
    """Running width in the von Hippel-Quigg form Gamma = Gamma0 (q/q0) (m0/m) F_l^2(z) / F_l^2(z0), F_0^2 = 1,
    F_1^2 = 2z / (1 + z), F_2^2 = 13 z^2 / ((z - 3)^2 + 9 z) (Phys. Rev. D 5 (1972) 624), written independently of the
    (q/q0)^(2l+1) B_l^2 form of the library."""
    def q(x):
        return math.sqrt((x * x - (ma + mb) ** 2) * (x * x - (ma - mb) ** 2)) / (2 * x)
    def f2(z):
        return {0: 1.0, 1: 2 * z / (1 + z), 2: 13 * z * z / ((z - 3) ** 2 + 9 * z)}[l_wave]
    z, z0 = (q(m) * r) ** 2, (q(m0) * r) ** 2
    g = g0 * (q(m) / q(m0)) * (m0 / m) * f2(z) / f2(z0)
    return 2 * m / ((m0 ** 2 - m ** 2) ** 2 + (m0 * g) ** 2)


@unittest.skipIf(mpmath is None, "mpmath not installed")
class IndependentForms(unittest.TestCase):
    """Oracles not transcribed from the implementation (the Novosibirsk and running-width transcriptions below
    follow RooFit line by line, so they are not independent): the Ikeda parametrization and the defining FWHM of the
    Novosibirsk function, the von Hippel-Quigg form of the running width, closed-form Argus integrals."""

    def test_novosibirsk_ikeda_form_and_fwhm(self):
        for tail in (0.3, -0.5, 0.05):
            shp = S.make("novosibirsk", {"peak": 1.0, "width": 0.7, "tail": tail}, -4.0, 6.0)
            k = quad_reference(lambda x: ikeda_novosibirsk(x, 1.0, 0.7, tail), -4.0, 6.0, shp._breaks())
            pts = [-3.9 + 0.1 * i for i in range(99)]
            top = max(ikeda_novosibirsk(x, 1.0, 0.7, tail) / k for x in pts)
            for x in pts:
                self.assertLessEqual(abs(shp.pdf(x) - ikeda_novosibirsk(x, 1.0, 0.7, tail) / k), POINT_REL * top, x)
            # the defining property: maximum at peak, full width at half maximum 2 sqrt(2 ln 2) width
            fmax = shp.fam.raw(1.0)
            self.assertGreater(fmax, shp.fam.raw(1.0 - 1e-4))
            self.assertGreater(fmax, shp.fam.raw(1.0 + 1e-4))

            def half(a, b):
                for _ in range(200):
                    m = 0.5 * (a + b)
                    if (shp.fam.raw(m) - 0.5 * fmax) * (shp.fam.raw(a) - 0.5 * fmax) <= 0:
                        b = m
                    else:
                        a = m
                return 0.5 * (a + b)
            fwhm = half(1.0, 6.0) - half(-4.0, 1.0)
            self.assertAlmostEqual(fwhm, 2 * math.sqrt(2 * math.log(2)) * 0.7, delta=1e-10)

    def test_running_width_quigg_form(self):
        for l_wave, ma, mb, r, m0, g0, lo, hi in ((1, 0.1396, 0.1396, 3.0, 0.775, 0.149, 0.3, 1.5),
                                                   (2, 0.494, 0.1396, 1.5, 1.43, 0.11, 0.7, 2.2)):
            opts = {"width": "running", "l": l_wave, "m_a": ma, "m_b": mb, "radius": r}
            shp = S.make("relativistic-bw", {"m0": m0, "gamma0": g0}, lo, hi, opts)
            k = quad_reference(lambda x: quigg_breit_wigner(x, m0, g0, l_wave, ma, mb, r), lo, hi, shp._breaks())
            pts = [lo + (hi - lo) * (i + 0.5) / 100 for i in range(100)]
            top = max(quigg_breit_wigner(x, m0, g0, l_wave, ma, mb, r) / k for x in pts)
            for x in pts:
                self.assertLessEqual(abs(shp.pdf(x) - quigg_breit_wigner(x, m0, g0, l_wave, ma, mb, r) / k),
                                     POINT_REL * top, x)

    def test_argus_closed_forms_and_verification(self):
        """c = 0: the integral of m (1 - (m/m0)^2)^p over [0, m0] is m0^2 / (2 (p + 1)) for every p > -1, including
        the integrable endpoint singularity p < 0; on [0, m0] in general m0^2 / 2 times 1F1(p + 1; p + 2; c) / (p + 1)
        (for c < 0 also gamma(p + 1, -c) (-c)^-(p+1)). (The 30-digit quadrature of the density itself is not used here:
        the float density loses digits next to the endpoint singularity.)"""
        for p in (-0.99, -0.9, -0.5, 0.0, 0.5, 2.3):
            shp = S.make("argus", {"m0": 1.0, "c": 0.0, "p": p}, 0.0, 1.0)
            self.assertAlmostEqual(shp.norm / (0.5 / (p + 1.0)), 1.0, delta=1e-13, msg=p)
            self.assertEqual(shp.norm_method, "series")
            rel = shp.verify_normalization()
            self.assertIsNotNone(rel, p)
            self.assertLessEqual(rel, NORM_REL)
        for p, c in ((-0.5, -30.0), (0.5, -20.0), (1.3, -5.0), (-0.7, 4.0)):
            shp = S.make("argus", {"m0": 5.29, "c": c, "p": p}, 0.0, 5.29)
            if c < 0:
                want = 0.5 * 5.29 ** 2 * float(mpmath.gammainc(p + 1, 0, -c)) * (-c) ** -(p + 1)
                alt = 0.5 * 5.29 ** 2 * float(mpmath.hyp1f1(p + 1, p + 2, c) / (p + 1))
                self.assertAlmostEqual(alt / want, 1.0, delta=1e-14)
            else:
                want = 0.5 * 5.29 ** 2 * float(mpmath.hyp1f1(p + 1, p + 2, c) / (p + 1))
            self.assertAlmostEqual(shp.norm / want, 1.0, delta=1e-12, msg=(p, c))
            for lo, hi in ((5.2, 5.29), (5.2, 5.3)):
                rel = S.make("argus", {"m0": 5.29, "c": c, "p": p}, lo, hi).verify_normalization()
                self.assertIsNotNone(rel, (p, c, lo, hi))
                self.assertLessEqual(rel, NORM_REL)

    def test_argus_ranges_far_below_the_endpoint(self):
        """Review r2 (B1-r2): strongly negative c on ranges well below m0, where G(u_a) - G(u_b) cancels; and
        |c| u > 700. Oracle: (m0^2 / 2) times the 40-digit quadrature of u^p exp(c u) over [u_b, u_a] split into 60
        pieces (a 1F1 difference is not usable here: mpmath's 1F1 at large negative argument is accurate only to
        ~1e-19 absolute, while the integral is as small as 1e-76)."""
        mpmath.mp.dps = 40
        m0 = 5.29
        cases = [(0.5, -20.0, 1.0, 2.0), (-0.5, -20.0, 1.0, 2.0), (0.5, -60.0, 1.0, 2.0), (0.0, -60.0, 1.0, 2.0),
                 (1.0, -60.0, 1.0, 2.0), (2.3, -60.0, 1.0, 2.0), (-0.9, -200.0, 1.0, 2.0), (-0.999, -200.0, 1.0, 2.0),
                 (0.5, -30.0, 3.0, 4.0), (0.5, -60.0, 3.0, 4.0), (0.5, -100.0, 4.5, 5.0), (0.5, -800.0, 0.0, 5.29),
                 (-0.5, -2000.0, 0.0, 5.29), (0.5, -60.0, 3.0, 3.001)]
        for p, c, lo, hi in cases:
            shp = S.make("argus", {"m0": m0, "c": c, "p": p}, lo, hi)
            ua = 1 - (mpmath.mpf(lo) / m0) ** 2
            ub = 1 - (mpmath.mpf(hi) / m0) ** 2 if hi < m0 else mpmath.mpf(0)
            want = float(mpmath.mpf(m0) ** 2 / 2 * mpmath.quad(lambda u: u ** p * mpmath.exp(c * u),
                                                                mpmath.linspace(ub, ua, 61)))
            self.assertEqual(shp.norm_method, "series", (p, c, lo, hi))
            self.assertAlmostEqual(shp.norm / want, 1.0, delta=1e-11, msg=(p, c, lo, hi))
            rel = shp.verify_normalization()
            self.assertIsNotNone(rel, (p, c, lo, hi))
            self.assertLessEqual(rel, NORM_REL, (p, c, lo, hi))
        # review r3 (N-r3-3): ranges narrower than 1e-4 u_b in u, where the rounded endpoints u_a, u_b lose the
        # digits of their difference: quadrature over Delta u = (b - a)(b + a) / m0^2, checked by the quadrature in m
        mpmath.mp.dps = 50
        for p, c, lo, hi in [(-0.5, 0.0, 1.0, 1.0 + 1e-8), (-0.5, 0.0, 1.0, 1.0 + 1e-6), (2.3, -200.0, 1.0, 1.0 + 1e-10),
                             (0.3, -50.0, 1.0, 1.00001), (-0.9, 5.0, 5.2899, 5.289900001)]:
            shp = S.make("argus", {"m0": m0, "c": c, "p": p}, lo, hi)
            mm = mpmath.mpf(m0)
            want = float(mpmath.quad(lambda x: x * ((mm - x) * (mm + x) / mm ** 2) ** p
                                     * mpmath.exp(c * (mm - x) * (mm + x) / mm ** 2), [mpmath.mpf(lo), mpmath.mpf(hi)]))
            self.assertEqual(shp.norm_method, "quadrature", (p, c, lo, hi))
            self.assertAlmostEqual(shp.norm / want, 1.0, delta=1e-11, msg=(p, c, lo, hi))
            self.assertLessEqual(shp.verify_normalization(), NORM_REL, (p, c, lo, hi))
        mpmath.mp.dps = 30
        with self.assertRaises(S.ShapeError) as cm:    # the density itself overflows: an honest rejection
            S.make("argus", {"m0": m0, "c": 800.0, "p": 0.5}, 0.0, m0)
        self.assertIn("floating point", str(cm.exception))


@unittest.skipIf(mpmath is None, "mpmath not installed")
class TranscribedRooFitFormulas(unittest.TestCase):
    """The normalized library shapes equal the transcribed RooFit densities, normalized by mpmath (the RooFit
    stand-in while PyROOT is not installed)."""

    def compare(self, shp, formula, lo, hi, pts):
        k = quad_reference(formula, lo, hi, shp._breaks())
        for x in pts:
            self.assertLessEqual(abs(shp.pdf(x) - formula(x) / k), POINT_REL * max(formula(y) / k for y in pts) + 1e-300,
                                 x)

    def test_novosibirsk(self):
        for tail in (0.3, -0.5, 1e-9):
            shp = S.make("novosibirsk", {"peak": 1.0, "width": 0.7, "tail": tail}, -4.0, 6.0)
            self.compare(shp, lambda x: roo_novosibirsk(x, 1.0, 0.7, tail), -4.0, 6.0,
                         [-3.9 + 0.1 * i for i in range(99)])

    def test_double_sided_crystal_ball(self):
        p = {"mu": 0.5, "sigma": 0.8, "alpha_low": 1.1, "n_low": 2.2, "alpha_high": 1.7, "n_high": 5.0}
        shp = S.make("double-crystal-ball", p, -10.0, 10.0)
        self.compare(shp, lambda x: roo_crystal_ball(x, 0.5, 0.8, 1.1, 2.2, 1.7, 5.0), -10.0, 10.0,
                     [-9.9 + 0.2 * i for i in range(99)])

    def test_argus_general_power(self):
        shp = S.make("argus", {"m0": 5.29, "c": -8.0, "p": 1.7}, 4.0, 5.29)
        self.compare(shp, lambda x: roo_argus(x, 5.29, -8.0, 1.7), 4.0, 5.29, [4.0 + 0.0128 * i for i in range(100)])

    def test_running_width_breit_wigner(self):
        opts = {"width": "running", "l": 2, "m_a": 0.494, "m_b": 0.1396, "radius": 1.5}
        shp = S.make("relativistic-bw", {"m0": 1.43, "gamma0": 0.11}, 0.7, 2.2, opts)
        self.compare(shp, lambda x: running_breit_wigner(x, 1.43, 0.11, 2, 0.494, 0.1396, 1.5), 0.7, 2.2,
                     [0.71 + 0.015 * i for i in range(99)])
        const = S.make("relativistic-bw", {"m0": 1.43, "gamma0": 0.11}, 0.7, 2.2)
        self.compare(const, lambda x: 2 * x / ((1.43 ** 2 - x * x) ** 2 + (1.43 * 0.11) ** 2), 0.7, 2.2,
                     [0.71 + 0.015 * i for i in range(99)])


@unittest.skipIf(PYROOT is None, "PyROOT not installed (RooFit comparison; the transcribed formulas stand in)")
class RooFitPointwise(unittest.TestCase):   # pragma: no cover - runs only where PyROOT is installed
    def test_against_roofit(self):
        r = PYROOT
        x = r.RooRealVar("x", "x", -5.0, 6.0)

        def c(v):
            return r.RooFit.RooConst(v)
        pdfs = [
            (r.RooGaussian("g", "g", x, c(0.3), c(1.1)), S.make("gauss", {"mu": 0.3, "sigma": 1.1}, -5.0, 6.0)),
            (r.RooCBShape("cb", "cb", x, c(0.3), c(1.1), c(1.4), c(3.0)),
             S.make("crystal-ball", {"mu": 0.3, "sigma": 1.1, "alpha": 1.4, "n": 3.0}, -5.0, 6.0)),
            (r.RooVoigtian("v", "v", x, c(0.3), c(0.6), c(0.8)),
             S.make("voigtian", {"mu": 0.3, "sigma": 0.8, "width": 0.6}, -5.0, 6.0)),
            (r.RooBreitWigner("bw", "bw", x, c(0.3), c(0.6)), S.make("breit-wigner", {"mu": 0.3, "width": 0.6}, -5.0, 6.0)),
            (r.RooNovosibirsk("nv", "nv", x, c(0.3), c(0.9), c(0.3)),
             S.make("novosibirsk", {"peak": 0.3, "width": 0.9, "tail": 0.3}, -5.0, 6.0)),
            (r.RooJohnson("js", "js", x, c(0.3), c(1.2), c(0.5), c(1.5)),
             S.make("johnson-su", {"mu": 0.3, "lambda": 1.2, "gamma": 0.5, "delta": 1.5}, -5.0, 6.0)),
        ]
        norm = r.RooArgSet(x)
        for roo, mine in pdfs:
            for v in [-4.9 + 0.11 * i for i in range(99)]:
                x.setVal(v)
                self.assertAlmostEqual(roo.getVal(norm), mine.pdf(v), delta=1e-7 * max(mine.pdf(0.3), 1.0), msg=roo.GetName())


@unittest.skipIf(np is None or mpmath is None, "NumPy/SciPy or mpmath not installed")
class Moments(unittest.TestCase):
    def test_unbounded_closed_forms_against_scipy(self):
        cb = S.make("crystal-ball", {"mu": 0.3, "sigma": 1.4, "alpha": 1.2, "n": 3.5}).moments(2)
        m, v = stats.crystalball(beta=1.2, m=3.5, loc=0.3, scale=1.4).stats("mv")
        self.assertAlmostEqual(cb["mean"], float(m), delta=1e-12)
        self.assertAlmostEqual(cb["variance"], float(v), delta=1e-10)
        js = S.make("johnson-su", {"mu": 0.2, "lambda": 1.3, "gamma": 0.5, "delta": 1.5}).moments(2)
        m, v = stats.johnsonsu(a=0.5, b=1.5, loc=0.2, scale=1.3).stats("mv")
        self.assertAlmostEqual(js["mean"], float(m), delta=1e-12)
        self.assertAlmostEqual(js["variance"], float(v), delta=1e-10)
        d = S.make("decay", {"tau": 1.5, "sigma_t": 0.2, "bias": 0.1}).moments(2)
        self.assertAlmostEqual(d["mean"], 1.6, delta=1e-12)
        self.assertAlmostEqual(d["variance"], 0.04 + 2.25, delta=1e-12)

    def test_double_sided_unbounded_moments_against_mpmath(self):
        p = {"mu": 0.0, "sigma": 1.0, "alpha_low": 1.2, "n_low": 4.5, "alpha_high": 2.0, "n_high": 5.0}
        shp = S.make("double-crystal-ball", p)
        mom = shp.moments(2)
        mean = quad_reference(lambda x: x * shp.pdf(x), -INF, INF, shp._breaks())
        var = quad_reference(lambda x: (x - mean) ** 2 * shp.pdf(x), -INF, INF, shp._breaks())
        self.assertAlmostEqual(mom["mean"], mean, delta=1e-9)
        self.assertAlmostEqual(mom["variance"], var, delta=1e-8)

    def test_tail_on_the_bounded_side_of_a_half_line_has_moments(self):
        """The n > 2 / n > 3 rule applies to a tail on an unbounded side only (spec: on a bounded range all moments
        exist); here the tails with n = 1.5 are cut off by the finite end."""
        cases = [("crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha": 1.0, "n": 1.5}, -INF, 5.0, {"side": "high"}),
                 ("crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha": 1.0, "n": 1.5}, -5.0, INF, None),
                 ("double-crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha_low": 1.0, "n_low": 1.5, "alpha_high": 1.5,
                                          "n_high": 4.5}, -5.0, INF, None)]
        for fam, p, lo, hi, opts in cases:
            shp = S.make(fam, p, lo, hi, opts)
            mom = shp.moments(2)
            mean = quad_reference(lambda x: x * shp.pdf(x), lo, hi, shp._breaks())
            var = quad_reference(lambda x: (x - mean) ** 2 * shp.pdf(x), lo, hi, shp._breaks())
            self.assertTrue(mom["converged"])
            self.assertAlmostEqual(mom["mean"], mean, delta=1e-9, msg=(fam, lo, hi))
            self.assertAlmostEqual(mom["variance"], var, delta=1e-8, msg=(fam, lo, hi))
        with self.assertRaises(S.ShapeError) as cm:     # the tail on the unbounded side still obeys the rule
            S.make("crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha": 1.0, "n": 2.5}, -INF, 5.0).moments(2)
        self.assertEqual(cm.exception.cond, "moments-exist")

    def test_half_bounded_johnson_closed_form(self):
        for lo, hi in ((-INF, 3.0), (-2.0, INF)):
            shp = S.make("johnson-su", {"mu": 0.0, "lambda": 1.0, "gamma": -0.4, "delta": 0.6}, lo, hi)
            mom = shp.moments(2)
            self.assertEqual(mom["method"], "analytic (truncated)")
            mean = quad_reference(lambda x: x * shp.pdf(x), lo, hi, shp._breaks())
            var = quad_reference(lambda x: (x - mean) ** 2 * shp.pdf(x), lo, hi, shp._breaks())
            self.assertAlmostEqual(mom["mean"] / mean, 1.0, delta=1e-9)
            self.assertAlmostEqual(mom["variance"] / var, 1.0, delta=1e-8)
        whole = S.make("johnson-su", {"mu": 0.2, "lambda": 1.3, "gamma": 0.5, "delta": 1.5})
        trunc = whole.fam.range_moments(2)                     # the truncated form reduces to the whole-line one
        self.assertAlmostEqual(trunc[0], whole.moments(2)["mean"], delta=1e-12)
        self.assertAlmostEqual(trunc[1], whole.moments(2)["variance"], delta=1e-10)

    def test_relativistic_breit_wigner_moments_unbounded_above(self):
        const = S.make("relativistic-bw", {"m0": 0.775, "gamma0": 0.149}, 0.3, INF)
        self.assertTrue(const.moments(1)["converged"])
        with self.assertRaises(S.ShapeError) as cm:
            const.moments(2)
        self.assertEqual(cm.exception.cond, "moments-exist")
        # review r2 (B3-r2): l = 1 with radius 0 grows as m^2 only, the density falls as m^-3 (no variance), as with
        # a radius > 0 (N-r2-3); l = 2 with radius 0 falls as m^-7 and has a variance
        for l_wave, radius in ((1, 0.0), (1, 3.0), (0, 0.0), (2, 1.5)):
            shp = S.make("relativistic-bw", {"m0": 0.775, "gamma0": 0.149}, 0.3, INF,
                         {"width": "running", "l": l_wave, "m_a": 0.1396, "m_b": 0.1396, "radius": radius})
            self.assertAlmostEqual(1e4 ** 3 * shp.fam.raw(1e4) / (1e5 ** 3 * shp.fam.raw(1e5)), 1.0, delta=1e-3)
            self.assertTrue(shp.moments(1)["converged"], (l_wave, radius))
            with self.assertRaises(S.ShapeError) as cm:
                shp.moments(2)
            self.assertEqual(cm.exception.cond, "moments-exist", (l_wave, radius))
        grows = S.make("relativistic-bw", {"m0": 0.775, "gamma0": 0.149}, 0.3, INF,
                       {"width": "running", "l": 2, "m_a": 0.1396, "m_b": 0.1396, "radius": 0.0})
        self.assertAlmostEqual(1e3 ** 7 * grows.fam.raw(1e3) / (1e4 ** 7 * grows.fam.raw(1e4)), 1.0, delta=1e-3)
        mom = grows.moments(2)
        var = quad_reference(lambda x: (x - mom["mean"]) ** 2 * grows.pdf(x), 0.3, INF, grows._breaks())
        self.assertAlmostEqual(mom["variance"] / var, 1.0, delta=1e-7)

    def test_unconverged_moment_quadrature_is_not_checked(self):
        doc = {"shape": {"family": "novosibirsk", "params": {"peak": 0, "width": 1, "tail": 0.2},
                         "range": [-5, 5]}, "moments": 2}
        real = S.integrate

        def fake(*args, **kwargs):     # the moment integrals report no convergence
            v, e, _ = real(*args, **kwargs)
            return v, e, False
        shp = S.make("novosibirsk", {"peak": 0, "width": 1, "tail": 0.2}, -5.0, 5.0)
        with mock.patch.object(S, "integrate", side_effect=fake):
            mom = shp.moments(2)
        self.assertEqual((mom["converged"], mom["mean"], mom["variance"]), (False, None, None))
        with mock.patch.object(S.Shape, "moments", return_value=mom):
            out = S.op_evaluate(doc)
        it = item(out, "moments-exist")
        self.assertEqual((out["status"], it["result"]), ("ok", "not-checked"))

    def test_bounded_moments_exist_for_any_n(self):
        shp = S.make("crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha": 1.0, "n": 0.8}, -15.0, 4.0)
        mom = shp.moments(2)
        mean = quad_reference(lambda x: x * shp.pdf(x), -15.0, 4.0, shp._breaks())
        self.assertEqual(mom["method"], "quadrature")
        self.assertAlmostEqual(mom["mean"], mean, delta=1e-9)


class Limits(unittest.TestCase):
    def assert_same(self, a, b, xs, tol):
        for x in xs:
            self.assertAlmostEqual(a.pdf(x), b.pdf(x), delta=tol, msg=x)

    def test_limits(self):
        xs = [-4.0 + 0.1 * i for i in range(81)]
        g = S.make("gauss", {"mu": 0.0, "sigma": 1.0}, -4.0, 4.0)
        self.assert_same(S.make("crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha": 40.0, "n": 2.0}, -4.0, 4.0), g, xs, 1e-14)
        self.assert_same(S.make("double-crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha_low": 40.0, "n_low": 2.0,
                                                       "alpha_high": 40.0, "n_high": 2.0}, -4.0, 4.0), g, xs, 1e-14)
        self.assert_same(S.make("novosibirsk", {"peak": 0.0, "width": 1.0, "tail": 0.0}, -4.0, 4.0), g, xs, 1e-14)
        self.assert_same(S.make("novosibirsk", {"peak": 0.0, "width": 1.0, "tail": 1e-6}, -4.0, 4.0), g, xs, 1e-5)
        self.assert_same(S.make("johnson-su", {"mu": 0.0, "lambda": 1e4, "gamma": 0.0, "delta": 1e4}, -4.0, 4.0), g, xs, 1e-6)
        if np is not None:
            self.assert_same(S.make("voigtian", {"mu": 0.0, "sigma": 1.0, "width": 0.0}, -4.0, 4.0), g, xs, 1e-13)
            bw = S.make("breit-wigner", {"mu": 0.0, "width": 1.0}, -4.0, 4.0)
            self.assert_same(S.make("voigtian", {"mu": 0.0, "sigma": 1e-5, "width": 1.0}, -4.0, 4.0), bw, xs, 1e-8)
        e = S.make("exponential", {"slope": -1.0 / 1.5}, 0.0, 10.0)
        d = S.make("decay", {"tau": 1.5, "sigma_t": 1e-7, "bias": 0.0}, 0.0, 10.0)
        self.assert_same(d, e, [0.05 + 0.1 * i for i in range(99)], 1e-6)

    def test_continuity_of_value_and_slope_at_the_joins(self):
        p = {"mu": 0.4, "sigma": 0.9, "alpha_low": 1.1, "n_low": 2.2, "alpha_high": 0.7, "n_high": 1.0}
        shp = S.make("double-crystal-ball", p, -10.0, 10.0)
        for join in (0.4 - 1.1 * 0.9, 0.4 + 0.7 * 0.9):
            h = 1e-6
            self.assertAlmostEqual(shp.pdf(join - 1e-12), shp.pdf(join + 1e-12), delta=1e-10)
            left = (shp.pdf(join) - shp.pdf(join - h)) / h
            right = (shp.pdf(join + h) - shp.pdf(join)) / h
            self.assertAlmostEqual(left, right, delta=1e-4)

    def test_agreement_with_hep_detector_crystal_ball_integrals(self):
        """Same Gaussian core and tails as hep-detector's calorimeter_resolution.py (--shape-fit), read by path."""
        path = ROOT / "skills" / "hep-detector" / "scripts" / "calorimeter_resolution.py"
        spec = importlib.util.spec_from_file_location("mod4_calres", path)
        cr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cr)
        low, high = ("power", 1.3, 2.7), ("power", 0.9, 4.0)
        shp = S.make("double-crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha_low": 1.3, "n_low": 2.7,
                                             "alpha_high": 0.9, "n_high": 4.0})
        total = cr._cb_int(low, high, -INF, INF)
        self.assertAlmostEqual(shp.norm, total, delta=1e-13 * total)
        for t1, t2 in ((-9.0, -2.0), (-1.0, 0.5), (0.2, 7.0)):
            self.assertAlmostEqual(shp.integral(t1, t2), cr._cb_int(low, high, t1, t2) / total, delta=1e-14)
        for t in (-5.0, -1.3, 0.0, 0.9, 3.0):
            self.assertAlmostEqual(shp.fam.raw(t), cr._cb_density(low, high, t), delta=1e-15)


@unittest.skipIf(np is None or mpmath is None, "NumPy/SciPy or mpmath not installed")
class Convolution(unittest.TestCase):
    def max_rel(self, a, b, xs):
        top = max(b.pdf(x) for x in xs)
        return max(abs(a.pdf(x) - b.pdf(x)) for x in xs) / top

    def test_closed_forms_equal_direct_convolution_integrals(self):
        d = S.make("decay", {"tau": 1.5, "sigma_t": 0.0, "bias": 0.0})
        conv, rec = S.convolve(d, {"sigma": 0.3, "mean": 0.05})
        self.assertEqual(rec["method"], "analytic:decay*gauss")
        for t in (-0.5, 0.0, 0.4, 2.0, 7.0):
            direct = quad_reference(lambda u: math.exp(-u / 1.5) / 1.5 * math.exp(-0.5 * ((t - u - 0.05) / 0.3) ** 2)
                                 / (0.3 * math.sqrt(2 * math.pi)), 0.0, INF, [max(t, 0.0)])
            self.assertAlmostEqual(conv.pdf(t), direct, delta=1e-10)
        bw = S.make("breit-wigner", {"mu": 0.0, "width": 1.0})
        conv, rec = S.convolve(bw, {"sigma": 0.5})
        self.assertEqual(rec["method"], "analytic:breit-wigner*gauss=voigtian")
        for x in (0.0, 0.7, 3.0):
            direct = quad_reference(lambda u: bw.pdf(u) * stats.norm.pdf(x - u, 0, 0.5), -INF, INF, [x, 0.0])
            self.assertAlmostEqual(conv.pdf(x), direct, delta=1e-10)

    def test_fourier_against_closed_forms(self):
        """Registered tolerances: smooth shapes 1e-6 of the peak density; the decay (a step at t = bias before the
        resolution) 2e-3, the discretization of the step."""
        xs = [float(x) for x in np.linspace(-2.9, 6.9, 197)]
        g = S.make("gauss", {"mu": 2.0, "sigma": 1.0}, -3.0, 7.0)
        an, _ = S.convolve(g, {"sigma": 0.5})
        ff, rec = S.convolve(g, {"sigma": 0.5}, method="fft")
        self.assertEqual((rec["method"], rec["boundary"]), ("fft", "extend"))
        self.assertLess(self.max_rel(ff, an, xs), 1e-6)
        bw = S.make("breit-wigner", {"mu": 0.0, "width": 1.0}, -6.0, 6.0)
        an, _ = S.convolve(bw, {"sigma": 0.5})
        ff, _ = S.convolve(bw, {"sigma": 0.5}, method="fft")
        self.assertLess(self.max_rel(ff, an, [float(x) for x in np.linspace(-5.9, 5.9, 197)]), 1e-6)
        d = S.make("decay", {"tau": 1.5, "sigma_t": 0.0, "bias": 0.0}, -1.0, 12.0)
        an, _ = S.convolve(d, {"sigma": 0.3})
        ff, _ = S.convolve(d, {"sigma": 0.3}, method="fft")
        self.assertLess(self.max_rel(ff, an, [float(x) for x in np.linspace(-0.9, 11.9, 197)]), 2e-3)

    def test_boundary_handling_is_needed_and_recorded(self):
        """Without extension the shape beyond the range is lost at the edges; mirroring keeps a flat density flat."""
        bw = S.make("breit-wigner", {"mu": 0.0, "width": 1.0}, -3.0, 3.0)
        an, _ = S.convolve(bw, {"sigma": 0.5})
        cut, rec = S.convolve(bw, {"sigma": 0.5}, method="fft", extend=0.0)
        good, _ = S.convolve(bw, {"sigma": 0.5}, method="fft")
        edge = [-2.95, 2.95]
        self.assertGreater(self.max_rel(cut, an, edge), 1e-2)
        self.assertLess(self.max_rel(good, an, edge), 1e-6)
        flat = S.make("exponential", {"slope": 0.0}, 0.0, 1.0)
        mir, rec = S.convolve(flat, {"sigma": 0.05}, method="fft", boundary="mirror")
        self.assertEqual(rec["boundary"], "mirror")
        for x in (0.0, 0.01, 0.5, 0.99, 1.0):
            self.assertAlmostEqual(mir.pdf(x), 1.0, delta=1e-6)

    def test_fourier_result_normalization_is_verified(self):
        """The tabulated FFT result is checked interval by interval on its grid (pass, not not-checked)."""
        shp = S.make("novosibirsk", {"peak": 0.0, "width": 1.0, "tail": 0.4}, -4.0, 4.0)
        conv, rec = S.convolve(shp, {"sigma": 0.3})
        self.assertEqual((rec["method"], conv.norm_method), ("fft", "piecewise-linear"))
        rel = conv.verify_normalization()
        self.assertIsNotNone(rel)
        self.assertLessEqual(rel, NORM_REL)
        self.assertLess(rec["normalization_grid_estimate"], 1e-8)
        self.assertLess(rec["kernel_max_step"], 0.2)
        out = S.op_convolve({"shape": {"family": "novosibirsk", "params": {"peak": 0, "width": 1, "tail": 0.4},
                                       "range": [-4, 4]}, "resolution": {"sigma": 0.3}})
        self.assertEqual(item(out, "normalization-verified")["result"], "pass")
        one_sided = {"family": "exponential", "params": {"slope": -2.0}, "range": [0.0, 3.0]}
        _, rec = S.convolve(S.make("gauss", {"mu": 0.0, "sigma": 1.0}, -6.0, 6.0), one_sided, method="fft")
        self.assertGreater(rec["kernel_max_step"], 0.2)     # a kernel step is visible in the record

    def test_true_time_acceptance_against_direct_convolution(self):
        """Default acceptance (time true): [acc(t) exp(-t/tau)/tau] convolved with N(bias, sigma_t), against the
        direct mpmath convolution integral; time measured: acc(t_measured) times the resolved exponential."""
        tau, sig, bias = 0.8, 0.1, 0.02
        accs = [({"kind": "power", "a": 3.0, "b": 2.0}, lambda t: (3 * t) ** 2 / (1 + (3 * t) ** 2) if t > 0 else 0.0),
                ({"kind": "histogram", "edges": [0.0, 0.3, 1.0, 10.0], "values": [0.1, 0.5, 0.9]},
                 lambda t: 0.1 if 0 <= t < 0.3 else (0.5 if 0.3 <= t < 1 else (0.9 if 1 <= t < 10 else 0.0)))]
        for acc, fn in accs:
            shp = S.make("decay", {"tau": tau, "sigma_t": sig, "bias": bias}, -1.0, 6.0, {"acceptance": acc})

            def direct(x, fn=fn):
                return quad_reference(lambda t: fn(t) * math.exp(-t / tau) / tau * math.exp(-0.5 * ((x - bias - t) / sig) ** 2)
                                      / (sig * math.sqrt(2 * math.pi)), 0.0, 10.0, [0.3, 1.0, max(min(x - bias, 9.9), 0.01)])
            k = quad_reference(shp.fam.raw, -1.0, 6.0, shp._breaks())
            self.assertAlmostEqual(shp.norm / k, 1.0, delta=NORM_REL)
            for x in (-0.2, 0.05, 0.3, 0.9, 2.0, 5.0):
                self.assertAlmostEqual(shp.fam.raw(x), direct(x), delta=1e-11, msg=(acc["kind"], x))
            rel = shp.verify_normalization()
            self.assertIsNotNone(rel)
            self.assertLessEqual(rel, NORM_REL)
            meas = S.make("decay", {"tau": tau, "sigma_t": sig, "bias": bias}, -1.0, 6.0,
                          {"acceptance": dict(acc, time="measured")})
            plain = S.make("decay", {"tau": tau, "sigma_t": sig, "bias": bias}, -1.0, 6.0)
            for x in (0.05, 0.9, 2.0):
                self.assertAlmostEqual(meas.fam.raw(x), fn(x) * plain.fam.raw(x), delta=1e-15)
        # a true-time acceptance commutes with the resolution: decay (sigma_t 0, acceptance) x gauss is analytic
        d0 = S.make("decay", {"tau": tau, "sigma_t": 0.0, "bias": 0.0}, -1.0, 6.0, {"acceptance": accs[1][0]})
        conv, rec = S.convolve(d0, {"sigma": sig, "mean": bias})
        self.assertEqual(rec["method"], "analytic:decay*gauss")
        ref = S.make("decay", {"tau": tau, "sigma_t": sig, "bias": bias}, -1.0, 6.0, {"acceptance": accs[1][0]})
        for x in (0.05, 0.9, 2.0):
            self.assertAlmostEqual(conv.pdf(x), ref.pdf(x), delta=1e-14)

    def test_general_resolution_kernel(self):
        g = S.make("gauss", {"mu": 0.0, "sigma": 1.0}, -6.0, 6.0)
        kern = {"family": "gauss", "params": {"mu": 0.0, "sigma": 0.4}, "range": [-4.0, 4.0]}
        ff, rec = S.convolve(g, kern, method="fft")
        an, _ = S.convolve(g, {"sigma": 0.4})
        self.assertAlmostEqual(rec["resolution_width"], 0.4, delta=1e-12)
        self.assertLess(self.max_rel(ff, an, [float(x) for x in np.linspace(-5.9, 5.9, 99)]), 1e-6)


def fit_doc(events, comps, rows, lo, hi):
    return {"model": {"range": [lo, hi], "components": comps}, "parameters": rows, "events": events}


class Fits(unittest.TestCase):
    def test_exponential_lifetime_mle_is_the_mean(self):
        rng = random.Random(SEED)
        ev = [rng.expovariate(1 / 1.5) for _ in range(400)]
        out = S.op_fit(fit_doc(ev, [{"family": "decay", "params": {"tau": "tau", "sigma_t": 0.0, "bias": 0.0}}],
                               [{"name": "tau", "init": 1.0, "lower": 0.01, "upper": 50.0}], 0.0, INF))
        mean = math.fsum(ev) / len(ev)
        self.assertEqual(out["status"], "ok")
        self.assertAlmostEqual(out["estimates"]["tau"], mean, delta=1e-5 * mean)
        self.assertAlmostEqual(out["errors"]["tau"], mean / math.sqrt(len(ev)), delta=1e-3 * mean / math.sqrt(len(ev)))
        self.assertEqual(out["model_spec"]["adapter"], "shapes-unbinned")

    def test_gaussian_mle_is_mean_and_population_width(self):
        rng = random.Random(SEED + 1)
        ev = [rng.gauss(3.0, 0.7) for _ in range(300)]
        out = S.op_fit(fit_doc(ev, [{"family": "gauss", "params": {"mu": "mu", "sigma": "s"}}],
                               [{"name": "mu", "init": 2.5}, {"name": "s", "init": 1.0, "lower": 0.01}], -INF, INF))
        mean = math.fsum(ev) / len(ev)
        sd = math.sqrt(math.fsum((x - mean) ** 2 for x in ev) / len(ev))
        self.assertAlmostEqual(out["estimates"]["mu"], mean, delta=1e-6)
        self.assertAlmostEqual(out["estimates"]["s"], sd, delta=1e-6)
        self.assertAlmostEqual(out["errors"]["mu"], sd / math.sqrt(len(ev)), delta=1e-3 * sd)

    def test_narrow_peaks_at_large_locations(self):
        """B mass in GeV with MeV resolution and J/psi with 0.5 MeV: the MLE is the sample mean and population width
        (1e-9 of sigma), the Hessian errors sd/sqrt(N) and sd/sqrt(2N) (1e-3), independent of the location scale."""
        for mu0, s0 in ((5.28, 0.002), (3.097, 0.0005), (5279.0, 10.0)):
            rng = random.Random(SEED + 6)
            ev = [rng.gauss(mu0, s0) for _ in range(400)]
            rows = [{"name": "mu", "init": mu0 + 0.3 * s0}, {"name": "s", "init": 1.3 * s0, "lower": 0.01 * s0}]
            out = S.op_fit(fit_doc(ev, [{"family": "gauss", "params": {"mu": "mu", "sigma": "s"}}], rows, -INF, INF))
            mean = math.fsum(ev) / len(ev)
            sd = math.sqrt(math.fsum((x - mean) ** 2 for x in ev) / len(ev))
            self.assertEqual(out["status"], "ok", (mu0, s0, out["fit"]))
            self.assertAlmostEqual(out["estimates"]["mu"], mean, delta=1e-9 * s0)
            self.assertAlmostEqual(out["estimates"]["s"], sd, delta=1e-6 * s0)
            self.assertAlmostEqual(out["errors"]["mu"] / (sd / math.sqrt(400)), 1.0, delta=1e-3)
            self.assertAlmostEqual(out["errors"]["s"] / (sd / math.sqrt(800)), 1.0, delta=1e-3)

    def test_lifetime_in_seconds(self):
        """A second scale for the lifetime fit: tau = 1.52e-12 s (B meson), the MLE is the mean and its error
        tau/sqrt(N)."""
        rng = random.Random(SEED + 7)
        ev = [rng.expovariate(1 / 1.52e-12) for _ in range(500)]
        out = S.op_fit(fit_doc(ev, [{"family": "decay", "params": {"tau": "tau", "sigma_t": 0.0, "bias": 0.0}}],
                               [{"name": "tau", "init": 1.0e-12, "lower": 1e-14, "upper": 1e-10}], 0.0, INF))
        mean = math.fsum(ev) / len(ev)
        self.assertEqual(out["status"], "ok", out["fit"])
        self.assertAlmostEqual(out["estimates"]["tau"] / mean, 1.0, delta=1e-6)
        self.assertAlmostEqual(out["errors"]["tau"] / (mean / math.sqrt(len(ev))), 1.0, delta=1e-3)

    def test_extended_fit_yields_sum_to_the_count(self):
        rng = random.Random(SEED + 2)
        ev = [x for x in (rng.gauss(5.28, 0.01) for _ in range(200)) if 5.2 <= x <= 5.3]
        ev += [5.2 + 0.1 * rng.random() for _ in range(300)]
        comps = [{"family": "crystal-ball", "params": {"mu": "mu", "sigma": "s", "alpha": 2.0, "n": 3.0}, "yield": "ns"},
                 {"family": "exponential", "params": {"slope": "k"}, "yield": "nb"}]
        rows = [{"name": "mu", "init": 5.279, "lower": 5.25, "upper": 5.3},
                {"name": "s", "init": 0.012, "lower": 0.001, "upper": 0.05},
                {"name": "ns", "init": 150, "lower": 0, "upper": 2000}, {"name": "nb", "init": 300, "lower": 0, "upper": 3000},
                {"name": "k", "init": 0.0, "lower": -100, "upper": 100}]
        out = S.op_fit(fit_doc(ev, comps, rows, 5.2, 5.3))
        self.assertEqual(out["fit"]["status"], "converged")
        self.assertAlmostEqual(out["estimates"]["ns"] + out["estimates"]["nb"], len(ev), delta=1e-3)
        self.assertTrue(out["extended"])
        doc = S.model_document({"range": [5.2, 5.3], "components": comps}, rows)
        self.assertEqual(doc["nll"]["constants"], "theta-free-dropped")
        self.assertTrue(any("ln n!" in t for t in doc["nll"]["dropped_terms"]))

    def test_location_equivariance(self):
        """Metamorphic (section 7.3 style): shifting the events, the range and the location start by c shifts the
        location estimate by c and leaves the width and its error unchanged."""
        rng = random.Random(SEED + 3)
        ev = [rng.gauss(0.0, 1.0) for _ in range(200)]
        ev = [x for x in ev if -4 <= x <= 4]
        comp = [{"family": "crystal-ball", "params": {"mu": "mu", "sigma": "s", "alpha": 1.5, "n": 3.0}}]

        def run(c):
            rows = [{"name": "mu", "init": 0.1 + c}, {"name": "s", "init": 1.2, "lower": 0.05, "upper": 10}]
            return S.op_fit(fit_doc([x + c for x in ev], comp, rows, -4.0 + c, 4.0 + c))
        a, b = run(0.0), run(7.25)
        self.assertAlmostEqual(b["estimates"]["mu"] - 7.25, a["estimates"]["mu"], delta=1e-6)
        self.assertAlmostEqual(b["estimates"]["s"], a["estimates"]["s"], delta=1e-6)
        self.assertAlmostEqual(b["errors"]["s"], a["errors"]["s"], delta=1e-4)
        self.assertAlmostEqual(b["nll"], a["nll"], delta=1e-6)


class LifetimeCoverage(unittest.TestCase):
    """Section 7.1 coverage: 300 toys of the lifetime fit (decay with a fixed Gaussian resolution sigma_t = 0.1,
    tau = 1.5, 300 events on [-1, 12]) from the model-spec generator. Registered tolerances: pull mean within 0.18
    (3.1 standard errors of 1/sqrt(300)), pull width within [0.86, 1.14], Hessian 68.3% coverage within 3 binomial
    standard deviations (+-0.081); every toy fit converged."""

    def test_pulls_and_coverage(self):
        tau = 1.5
        model = {"range": [-1.0, 12.0], "components": [{"family": "decay",
                                                       "params": {"tau": "tau", "sigma_t": 0.1, "bias": 0.0}}]}
        rows = [{"name": "tau", "init": tau, "lower": 0.05, "upper": 20.0, "role": "poi"}]
        doc = S.model_document(model, rows)
        spec = ms.from_document(doc, dataset={"x": [0.0] * 300})
        gen = spec.toy_generator("plug-in", [tau])
        pulls, cover = [], 0
        for i in range(300):
            toy = gen(random.Random(SEED * 1000 + i), i)
            out = S.op_fit({"model": model, "parameters": rows, "events": toy.main["x"]})
            self.assertEqual(out["status"], "ok")
            pull = (out["estimates"]["tau"] - tau) / out["errors"]["tau"]
            pulls.append(pull)
            cover += abs(pull) <= 1.0
        n = len(pulls)
        mean = math.fsum(pulls) / n
        sd = math.sqrt(math.fsum((p - mean) ** 2 for p in pulls) / (n - 1))
        self.assertLess(abs(mean), 0.18)
        self.assertTrue(0.86 <= sd <= 1.14, sd)
        self.assertLess(abs(cover / n - 0.6827), 3 * math.sqrt(0.6827 * 0.3173 / n))


def cli(op, doc, appl=None):
    with tempfile.TemporaryDirectory() as d:
        inp = Path(d) / "in.json"
        inp.write_text(json.dumps(doc))
        argv = [op, "--input", str(inp)]
        if appl is not None:
            ap = Path(d) / "appl.json"
            ap.write_text(json.dumps(appl))
            argv += ["--applicability", str(ap)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = S.main(argv)
        return code, json.loads(buf.getvalue())


def item(out, name):
    return next(i for i in out["assumption_ledger"] if i["name"] == name)


class NegativeBenchmarks(unittest.TestCase):
    def rejected(self, op, doc, cond=None):
        code, out = cli(op, doc)
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        if cond:
            self.assertIn(cond, out.get("condition", "") + out["error"])
        return out

    def test_reject_conditions(self):
        cb = {"family": "crystal-ball", "params": {"mu": 0, "sigma": 1, "alpha": 1.0, "n": 1.0}}
        self.rejected("evaluate", {"shape": dict(cb, range=[None, 5])}, "normalizable-on-range")
        self.rejected("evaluate", {"shape": dict(cb, params=dict(cb["params"], n=0.7), range=["-inf", "inf"])},
                      "normalizable-on-range")
        code, out = cli("evaluate", {"shape": dict(cb, range=[-10, 5])})
        self.assertEqual(code, 0, out)            # bounded: n = 1 allowed
        self.rejected("evaluate", {"shape": dict(cb, params=dict(cb["params"], n=2.5), range=[None, None]),
                                   "moments": 2}, "moments-exist")
        code, out = cli("evaluate", {"shape": dict(cb, params=dict(cb["params"], n=2.5), range=[None, None]),
                                     "moments": 1})
        self.assertEqual(code, 0, out)            # the mean exists for n > 2
        self.rejected("evaluate", {"shape": {"family": "breit-wigner", "params": {"mu": 0, "width": 1},
                                             "range": [None, None]}, "moments": 1}, "moments-exist")
        self.rejected("evaluate", {"shape": dict(cb, params=dict(cb["params"], sigma=-1), range=[-5, 5])},
                      "parameters-in-domain")
        self.rejected("evaluate", {"shape": {"family": "argus", "params": {"m0": 5.29, "c": -20, "p": 0.5},
                                             "range": [5.3, 6.0]}}, "normalizable-on-range")
        self.rejected("evaluate", {"shape": {"family": "relativistic-bw", "params": {"m0": 0.775, "gamma0": 0.15},
                                             "options": {"width": "running", "l": 1, "m_a": 0.14, "m_b": 0.14},
                                             "range": [0.1, 1.5]}}, "normalizable-on-range")
        self.rejected("evaluate", {"shape": {"family": "exponential", "params": {"slope": 0.3}, "range": [0, None]}},
                      "normalizable-on-range")
        self.rejected("evaluate", {"shape": {"family": "no-such", "params": {}, "range": [0, 1]}})
        self.rejected("evaluate", {"shape": {"family": "gauss", "params": {"mu": 0}, "range": [0, 1]}})
        self.rejected("fit", fit_doc([0.5, 7.0], [{"family": "gauss", "params": {"mu": "m", "sigma": 1.0}}],
                                     [{"name": "m", "init": 0.0}], -5.0, 5.0), "events-inside-range")
        self.rejected("fit", fit_doc([0.5], [{"family": "gauss", "params": {"mu": "m", "sigma": 1.0}}],
                                     [{"name": "q", "init": 0.0}], -5.0, 5.0))

    def test_fit_that_cannot_converge_is_failed(self):
        """Two identical components with free yields: a flat direction, singular Hessian, status failed (exit 1)."""
        rng = random.Random(SEED + 4)
        ev = [rng.gauss(0, 1) for _ in range(100)]
        ev = [x for x in ev if -5 <= x <= 5]
        comps = [{"family": "gauss", "params": {"mu": 0.0, "sigma": 1.0}, "yield": "a"},
                 {"family": "gauss", "params": {"mu": 0.0, "sigma": 1.0}, "yield": "b"}]
        rows = [{"name": "a", "init": 30.0, "lower": 0, "upper": 1000}, {"name": "b", "init": 60.0, "lower": 0, "upper": 1000}]
        code, out = cli("fit", fit_doc(ev, comps, rows, -5.0, 5.0))
        self.assertEqual((code, out["status"]), (1, "failed"), out["fit"])
        self.assertEqual((item(out, "fit-converged")["result"], item(out, "fit-converged")["action"]), ("fail", "none"))

    def test_parameter_at_bound_warns(self):
        """A background yield whose MLE lies below its lower bound (pure signal data) ends at the bound, accepted by
        the KKT conditions (review r2 N-r2-2): status ok, parameter-at-bound warned, no Hessian error for it."""
        rng = random.Random(SEED + 8)
        ev = [x for x in (rng.gauss(0.0, 1.0) for _ in range(300)) if -4.0 <= x <= 4.0]
        comps = [{"family": "gauss", "params": {"mu": 0.0, "sigma": 1.0}, "yield": "ns"},
                 {"family": "exponential", "params": {"slope": 0.0}, "yield": "nb"}]
        lo_nb = 40.0     # forces the bound: the fitted background would be ~0
        rows = [{"name": "ns", "init": 250.0, "lower": 0, "upper": 2000},
                {"name": "nb", "init": 60.0, "lower": lo_nb, "upper": 2000}]
        code, out = cli("fit", fit_doc(ev, comps, rows, -4.0, 4.0))
        it = item(out, "parameter-at-bound")
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"), out["fit"])
        self.assertIn("nb", it["evidence"]["parameters"])
        self.assertAlmostEqual(out["estimates"]["nb"], lo_nb, delta=1e-6 * 2000)
        self.assertEqual((code, out["status"], item(out, "fit-converged")["result"]), (0, "ok", "pass"))
        self.assertIsNone(out["errors"]["nb"])
        self.assertIn("active bound", out["errors_note"])

    def test_signal_yield_at_zero(self):
        """A search fit with no signal: flat events with a gap at the peak, signal yield bounded below by 0. The
        MLE is ns = 0 (KKT: -ln L rises for ns > 0), nb equals the event count with error sqrt(N) (1e-3)."""
        rng = random.Random(SEED + 9)
        ev = [x for x in (-4.0 + 8.0 * rng.random() for _ in range(400)) if abs(x) > 0.6]
        comps = [{"family": "gauss", "params": {"mu": 0.0, "sigma": 0.3}, "yield": "ns"},
                 {"family": "exponential", "params": {"slope": 0.0}, "yield": "nb"}]
        rows = [{"name": "ns", "init": 10.0, "lower": 0, "upper": 500},
                {"name": "nb", "init": 300.0, "lower": 0, "upper": 2000}]
        code, out = cli("fit", fit_doc(ev, comps, rows, -4.0, 4.0))
        self.assertEqual((code, out["status"]), (0, "ok"), out["fit"])
        self.assertEqual(out["estimates"]["ns"], 0.0)
        self.assertAlmostEqual(out["estimates"]["nb"], len(ev), delta=1e-6 * len(ev))
        self.assertAlmostEqual(out["errors"]["nb"] / math.sqrt(len(ev)), 1.0, delta=1e-3)
        self.assertEqual(item(out, "parameter-at-bound")["action"], "warned")
        kkt = item(out, "fit-converged")["evidence"]["value"]["kkt_at_bound"] \
            if "value" in item(out, "fit-converged")["evidence"] else item(out, "fit-converged")["evidence"]["kkt_at_bound"]
        self.assertEqual(kkt["active"], ["ns"])
        self.assertGreater(kkt["derivative_into_range_per_error"]["ns"], 1e-4)
        self.assertTrue(kkt["boundary_minimum"]["ok"])
        # an interior minimum is not forced onto the bound: 150 peak events fill the gap (expected background there
        # about 60), so ns > 0
        ev2 = ev + [rng.gauss(0.0, 0.3) for _ in range(150)]
        code, out = cli("fit", fit_doc([x for x in ev2 if -4 <= x <= 4], comps, rows, -4.0, 4.0))
        self.assertEqual(out["status"], "ok")
        self.assertGreater(out["estimates"]["ns"], 10.0)
        self.assertEqual(item(out, "parameter-at-bound")["result"], "pass")

    @staticmethod
    def _kkt(out):
        ev = item(out, "fit-converged")["evidence"]
        return ev.get("value", ev).get("kkt_at_bound")

    def test_start_near_bound_with_real_signal(self):
        """Review r3 (B1-r3): the signal yield started on or just above its bound 0 on data with a clear signal (400
        flat events plus 40 peak events; the MLE ns is 42.16, about 4 errors) is never reported ok at ns = 0: every
        start converges to the interior minimum (from the bound through the restart one error inside)."""
        rng = random.Random(SEED + 10)
        ev = [-4.0 + 8.0 * rng.random() for _ in range(400)]
        ev += [x for x in (rng.gauss(0.0, 0.3) for _ in range(40)) if -4.0 <= x <= 4.0]
        comps = [{"family": "gauss", "params": {"mu": 0.0, "sigma": 0.3}, "yield": "ns"},
                 {"family": "exponential", "params": {"slope": 0.0}, "yield": "nb"}]
        found = set()
        for init in (0.0, 1e-14, 1e-12, 3e-12, 1e-11, 2e-11, 1e-9):
            rows = [{"name": "ns", "init": init, "lower": 0, "upper": 500},
                    {"name": "nb", "init": 300.0, "lower": 0, "upper": 2000}]
            code, out = cli("fit", fit_doc(ev, comps, rows, -4.0, 4.0))
            # review r4 (B2-r4): every start, init 0 included, converges (400 + 40 events; the statement is scoped to
            # this sample in the documentation)
            self.assertEqual((code, out["status"]), (0, "ok"), (init, out["fit"]))
            self.assertGreater(out["estimates"]["ns"], 20.0, (init, out["estimates"], self._kkt(out)))
            self.assertIsNone(self._kkt(out))
            found.add(round(out["estimates"]["ns"], 3))
        self.assertEqual(len(found), 1, found)   # every fit reaches the same minimum

    def test_bound_minimum_in_a_range_narrower_than_the_error(self):
        """Review r5 (C1): the gap data of test_signal_yield_at_zero (MLE ns = 0, error ~76) with ns limited to [0, 3],
        a range far narrower than the error, started at 0 and at 1.5: ok at ns = 0, nb = N (round 5 failed it, its
        comparison point one error inside lay beyond the upper bound)."""
        rng = random.Random(SEED + 9)
        ev = [x for x in (-4.0 + 8.0 * rng.random() for _ in range(400)) if abs(x) > 0.6]
        comps = [{"family": "gauss", "params": {"mu": 0.0, "sigma": 0.3}, "yield": "ns"},
                 {"family": "exponential", "params": {"slope": 0.0}, "yield": "nb"}]
        for init in (0.0, 1.5):
            rows = [{"name": "ns", "init": init, "lower": 0, "upper": 3},
                    {"name": "nb", "init": 300.0, "lower": 0, "upper": 2000}]
            code, out = cli("fit", fit_doc(ev, comps, rows, -4.0, 4.0))
            self.assertEqual((code, out["status"]), (0, "ok"), (init, out["fit"]))
            self.assertEqual(out["estimates"]["ns"], 0.0)
            self.assertAlmostEqual(out["estimates"]["nb"], len(ev), delta=1e-6 * len(ev))
            self.assertEqual(self._kkt(out)["bound"], {"ns": "lower"})

    def test_wide_unit_parameter_started_on_bound(self):
        """Review r4 (B1-r4): a location with a wide error in its own units (Gaussian of fixed width 1e5, 50 events,
        sample mean exactly 2 errors inside the bound 0, mu started on 0) is not reported ok at the bound (round 4
        did, with the error unit collapsed to 4e-4); it converges to the interior MLE, the sample mean."""
        s0, n = 1e5, 50
        rng = random.Random(SEED + 13)
        ev = [rng.gauss(0.0, s0) for _ in range(n)]
        shift = 2.0 * s0 / math.sqrt(n) - math.fsum(ev) / n
        ev = [x + shift for x in ev]
        self.assertTrue(all(-6 * s0 <= x <= 6 * s0 for x in ev))
        doc = fit_doc(ev, [{"family": "gauss", "params": {"mu": "mu", "sigma": s0}}],
                      [{"name": "mu", "init": 0.0, "lower": 0.0, "upper": 3 * s0}], -6 * s0, 6 * s0)
        code, out = cli("fit", doc)
        self.assertEqual((code, out["status"]), (0, "ok"), out["fit"])
        mean = math.fsum(ev) / n
        # the MLE of a Gaussian mean truncated at +-6 sigma: the sample mean to ~1e-9 relative
        self.assertAlmostEqual(out["estimates"]["mu"] / mean, 1.0, delta=1e-6)
        self.assertEqual(item(out, "parameter-at-bound")["result"], "pass")

    def test_start_on_bound_with_minimum_on_bound(self):
        """Review r3 (B2-r3 a): a yield started exactly on its bound whose MLE is on the bound gives ok (the
        derivative into the range is positive); pure signal data with nb started at its bound 40, and flat data with a gap at
        the peak with ns started at 0."""
        rng = random.Random(SEED + 11)
        ev = [x for x in (rng.gauss(0.0, 1.0) for _ in range(300)) if -4.0 <= x <= 4.0]
        comps = [{"family": "gauss", "params": {"mu": 0.0, "sigma": 1.0}, "yield": "ns"},
                 {"family": "exponential", "params": {"slope": 0.0}, "yield": "nb"}]
        rows = [{"name": "ns", "init": 250.0, "lower": 0, "upper": 2000},
                {"name": "nb", "init": 40.0, "lower": 40.0, "upper": 2000}]   # the fitted nb would be ~0
        code, out = cli("fit", fit_doc(ev, comps, rows, -4.0, 4.0))
        self.assertEqual((code, out["status"]), (0, "ok"), out["fit"])
        self.assertEqual(out["estimates"]["nb"], 40.0)
        self.assertEqual(self._kkt(out)["active"], ["nb"])
        ev = [x for x in (-4.0 + 8.0 * rng.random() for _ in range(400)) if abs(x) > 0.6]
        comps[0]["params"]["sigma"] = 0.3
        rows = [{"name": "ns", "init": 0.0, "lower": 0, "upper": 500}, {"name": "nb", "init": 300.0, "lower": 0, "upper": 2000}]
        code, out = cli("fit", fit_doc(ev, comps, rows, -4.0, 4.0))
        self.assertEqual((code, out["status"]), (0, "ok"), out["fit"])
        self.assertEqual(out["estimates"]["ns"], 0.0)
        self.assertEqual(self._kkt(out)["bound"], {"ns": "lower"})

    def test_active_upper_bound(self):
        """Review r3 (B2-r3 b): a signal yield capped at 30 with its MLE near 80 ends on the upper bound (the nearer
        one, not the lower bound 0), accepted with parameter-at-bound warned; a shape parameter (mu <= 0.2 with the
        sample mean near 0.5) likewise, the width then refitted with mu fixed."""
        rng = random.Random(SEED + 12)
        ev = [-4.0 + 8.0 * rng.random() for _ in range(400)] + [rng.gauss(0.0, 0.3) for _ in range(80)]
        ev = [x for x in ev if -4.0 <= x <= 4.0]
        comps = [{"family": "gauss", "params": {"mu": 0.0, "sigma": 0.3}, "yield": "ns"},
                 {"family": "exponential", "params": {"slope": 0.0}, "yield": "nb"}]
        rows = [{"name": "ns", "init": 10.0, "lower": 0, "upper": 30}, {"name": "nb", "init": 300.0, "lower": 0, "upper": 2000}]
        code, out = cli("fit", fit_doc(ev, comps, rows, -4.0, 4.0))
        self.assertEqual((code, out["status"]), (0, "ok"), out["fit"])
        self.assertEqual(out["estimates"]["ns"], 30.0)
        self.assertEqual(self._kkt(out)["bound"], {"ns": "upper"})
        self.assertEqual(item(out, "parameter-at-bound")["action"], "warned")
        self.assertIsNone(out["errors"]["ns"])
        self.assertIsNotNone(out["errors"]["nb"])
        ev = [x for x in (rng.gauss(0.5, 1.0) for _ in range(500)) if -4.0 <= x <= 4.0]
        doc = fit_doc(ev, [{"family": "gauss", "params": {"mu": "mu", "sigma": "s"}}],
                      [{"name": "mu", "init": 0.0, "lower": -1, "upper": 0.2}, {"name": "s", "init": 1.0, "lower": 0.1, "upper": 5}],
                      -4.0, 4.0)
        code, out = cli("fit", doc)
        self.assertEqual((code, out["status"]), (0, "ok"), out["fit"])
        self.assertEqual(out["estimates"]["mu"], 0.2)
        self.assertEqual(self._kkt(out)["bound"], {"mu": "upper"})
        self.assertEqual(out["covariance"]["parameters"], ["s"])

    def test_bound_kkt_never_accepts_an_interior_minimum(self):
        """Review r3 (B1-r3): _bound_kkt on a correlated quadratic -ln L with offsets 1e3 and 1e5 (rounding ~1e-11),
        the end point 0 to 1e-10 errors from a lower or upper bound. A minimum 0.3 to 3 errors inside is never
        accepted (the rise test of round 3 accepted one-ulp rises); one 0.05 to 2 errors outside always is."""
        class P:
            def __init__(self, name, lower=None, upper=None):
                self.name, self.lower, self.upper = name, lower, upper
        for big in (1e3, 1e5):
            for sig in (0.01, 30.0):
                for rho in (0.0, -0.8):
                    for upper in (False, True):
                        params = [P("a", upper=5.0) if upper else P("a", lower=5.0), P("b")]
                        sgn = -1.0 if upper else 1.0
                        for depth in (0.3, 1.5, 3.0, -0.05, -2.0):
                            amin = 5.0 + sgn * depth * sig

                            def f(x, amin=amin, big=big, sig=sig, rho=rho, upper=upper):
                                if (x[0] > 5.0) if upper else (x[0] < 5.0):
                                    return math.inf
                                u, v = (x[0] - amin) / sig, x[1] - 2.0
                                return big + 0.5 * (u * u + v * v + 2 * rho * u * v) / (1 - rho * rho)
                            for e in (0.0, 1e-15, 1e-12, 1e-10):
                                xe = [5.0 + sgn * e * sig, 2.3]
                                got = S._bound_kkt(f, xe, params, [0, 1], f(xe))
                                case = (big, sig, rho, upper, depth, e)
                                if depth > 0:
                                    self.assertIsNone(got, case)
                                else:
                                    self.assertIsNotNone(got, case)
                                    self.assertEqual(got[0][0], 5.0, case)

    def test_parameter_scales_match_their_step(self):
        """Review r3 (B2-r3 c): near a bound the scale uses one-sided differences, and its step and second
        difference come from the same iteration: f = a^2 / 2 (a >= 0) has scale 1 at a = 0.01 and on the bound."""
        def f(x):
            return math.inf if x[0] < 0 else 1e3 + 0.5 * x[0] ** 2
        for a in (0.01, 1e-13, 0.0):
            self.assertAlmostEqual(S._parameter_scales(f, [a], [0])[0], 1.0, delta=1e-6, msg=a)
        # review r4 (B1-r4): on the bound with |f| large and the error large in the parameter's units, the first
        # one-sided second difference is below the rounding of f; the step grows (it shrank to 4e-4 in round 4)
        for big, sig in ((1e7, 30.0), (1e5, 1000.0), (1e3, 1000.0)):
            def g(x, big=big, sig=sig):
                return math.inf if x[0] < 0 else big + 0.5 * ((x[0] - sig) / sig) ** 2
            sc = S._parameter_scales(g, [0.0], [0])[0]
            self.assertTrue(0.5 * sig <= sc <= 2.0 * sig, (big, sig, sc))

    def test_unverified_normalization_fails(self):
        with mock.patch.object(S.Shape, "verify_normalization", return_value=3e-6):
            code, out = cli("evaluate", {"shape": {"family": "gauss", "params": {"mu": 0, "sigma": 1}, "range": [-1, 2]}})
        self.assertEqual((code, out["status"]), (1, "failed"))
        it = item(out, "normalization-verified")
        self.assertEqual((it["result"], it["evidence"]["threshold"]), ("fail", 1e-8))

    def test_fourier_warnings(self):
        if np is None:
            self.skipTest("NumPy not installed")
        doc = {"shape": {"family": "novosibirsk", "params": {"peak": 0, "width": 1, "tail": 0.2}, "range": [-4, 4]},
               "resolution": {"sigma": 0.2}, "extend": 1.0, "points": 256}
        code, out = cli("convolve", doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(item(out, "fft-extension")["action"], "warned")
        self.assertEqual(item(out, "fft-grid-step")["action"], "warned")
        self.assertEqual(item(out, "fft-discretization")["action"], "warned")   # 256 points: estimate ~2e-6
        self.assertGreater(out["convolution"]["normalization_grid_estimate"], 1e-8)
        self.assertEqual(out["convolution"]["method"], "fft")
        doc.update(extend=None, points=1 << 14)
        doc.pop("extend")
        code, out = cli("convolve", doc)
        self.assertEqual((item(out, "fft-extension")["result"], item(out, "fft-grid-step")["result"]), ("pass", "pass"))
        self.assertEqual(item(out, "fft-discretization")["result"], "pass")
        appl = {"overrides": [{"condition": "fft-extension", "value": 0.5, "justification": "shape vanishes at the edges"}]}
        code, out = cli("convolve", dict(doc, extend=1.0), appl)
        self.assertEqual(item(out, "fft-extension")["override"]["value"], 0.5)

    def test_help_without_numpy(self):
        code = ("import sys, runpy; sys.modules['numpy'] = None; sys.modules['scipy'] = None; "
                "sys.argv = ['shapes.py', '--help']; runpy.run_path(%r, run_name='__main__')"
                % str(ROOT / "core" / "stats" / "shapes.py"))
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("evaluate", r.stdout)


class LedgerPropagation(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        if np is None:
            self.skipTest("NumPy not installed")
        doc = {"shape": {"family": "gauss", "params": {"mu": 0, "sigma": 1}, "range": [-4, 4]},
               "resolution": {"sigma": 0.5}, "method": "fft", "extend": 1.0}
        code, out = cli("convolve", doc)
        self.assertEqual(code, 0)
        path = ROOT / "skills" / "hep-statistics" / "scripts" / "result_artifact.py"
        spec = importlib.util.spec_from_file_location("mod4_result_artifact", path)
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="other",
                            coverage_check="not-checked", coverage_method="not studied (MOD-4 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="mod4-ledger",
                            objective="MOD-4", created="2026-12-10")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["fft-extension"]["action"], "warned")
        self.assertEqual(item(out, "normalization-verified")["result"], "pass")

    def test_fit_output_carries_the_model_spec_ledger(self):
        out = S.op_fit(fit_doc([0.1, 0.5, 0.9, 1.4, 2.0, 3.1], [{"family": "decay", "params": {"tau": "tau",
                                                                                              "sigma_t": 0.0, "bias": 0.0}}],
                               [{"name": "tau", "init": 1.0, "lower": 0.01, "upper": 50}], 0.0, INF))
        self.assertIn("model-analytic-gradient", {i["name"] for i in out["assumption_ledger"] if i["source"] == "model-spec"})
        self.assertEqual([i["name"] for i in out["assumption_ledger"] if i["source"].startswith("applicability")],
                         ["parameters-in-domain", "normalizable-on-range", "events-inside-range", "fit-converged",
                          "parameter-at-bound", "normalization-verified"])


class ModelSpecAdapter(unittest.TestCase):
    def test_document_binds_and_checks(self):
        model = {"range": [0.0, 10.0], "components": [{"family": "decay", "params": {"tau": "tau", "sigma_t": 0.0,
                                                                                     "bias": 0.0}}]}
        rows = [{"name": "tau", "init": 2.0, "lower": 0.1, "upper": 20.0, "role": "poi"}]
        ev = [0.5, 1.0, 3.0]
        doc = S.model_document(model, rows)
        from contracts.validate import validate_artifact  # noqa: F401  (contracts importable in tests)
        res = ms.check_document(doc, dataset={"x": ev})
        self.assertEqual(res["implementation"], {"kind": "adapter", "ref": "shapes-unbinned"})
        norm = -math.expm1(-10.0 / 2.0)
        want = -sum(math.log(math.exp(-t / 2.0) / 2.0 / norm) for t in ev)
        self.assertAlmostEqual(res["nll_at_init"], want, delta=1e-12)
        self.assertIn("shapes-unbinned", ms.registered_adapters())
        self.assertEqual(res["generator"], {"kinds": ["plug-in"], "rng": "python-random"})

    def test_sampler_reproduces_the_shape(self):
        shp = S.make("crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha": 1.0, "n": 2.0}, -8.0, 4.0)
        draw = shp.sampler()
        rng = random.Random(SEED + 5)
        xs = [draw(rng) for _ in range(20000)]
        for cut in (-3.0, -1.0, 0.0, 1.5):
            frac = sum(x <= cut for x in xs) / len(xs)
            self.assertLess(abs(frac - shp.cdf(cut)), 4 * math.sqrt(0.25 / len(xs)), cut)


@unittest.skipIf(given is None, "Hypothesis not installed")
class Properties(unittest.TestCase):
    if given is not None:
        @settings(max_examples=40, deadline=None)
        @given(alpha_l=st.floats(0.2, 4.0), n_l=st.floats(0.3, 8.0), alpha_h=st.floats(0.2, 4.0),
               n_h=st.floats(0.3, 8.0), lo=st.floats(-30.0, -0.5), hi=st.floats(0.5, 30.0))
        def test_bounded_double_crystal_ball_normalization_and_cdf(self, alpha_l, n_l, alpha_h, n_h, lo, hi):
            shp = S.make("double-crystal-ball", {"mu": 0.0, "sigma": 1.0, "alpha_low": alpha_l, "n_low": n_l,
                                                 "alpha_high": alpha_h, "n_high": n_h}, lo, hi)
            rel = shp.verify_normalization()
            self.assertIsNotNone(rel)
            self.assertLessEqual(rel, S.NORM_TOL)
            pts = [lo + (hi - lo) * k / 10 for k in range(11)]
            cdf = [shp.cdf(x) for x in pts]
            self.assertTrue(all(b >= a - 1e-15 for a, b in zip(cdf, cdf[1:])))
            self.assertAlmostEqual(cdf[-1], 1.0, delta=1e-12)


if __name__ == "__main__":
    unittest.main()
