"""hep-statistics R5b: the Asimov discovery statistic of a counting experiment, one implementation
(core/stats/_poisson.py asimov_q0_counting) for the three tools that had their own copy: sensitivity_and_gof.py
asimov-z (z_asimov, also used by cutflow_optimize.py and rare_event_limits.py), expected_bands.py (z_asimov and
z_asimov_poisson_auxiliary of the significance bands, and the Asimov signal of the discovery potential) and
project_uncertainty.py (asimov_z).

Golden tests: each reference below is that tool's function as it was before the merge (FORK b73d9d431, copied
verbatim). The merged functions must return the same float bit for bit (repr equality), or raise the same exception
type, on a grid that includes s = 0, tiny and huge s/b and sigma_b; never a tolerance. Standard library only.
"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
sys.path.insert(0, str(SCRIPTS))


# ----------------------------------------------------------------- the functions before the merge (FORK b73d9d431)
def old_sensitivity_z_asimov(s, b, sigma_b=None):
    if not (s >= 0 and b > 0) or (sigma_b is not None and not sigma_b > 0):
        raise ValueError("need s >= 0, b > 0 and sigma_b > 0")
    if sigma_b is None:
        return math.sqrt(2 * ((s + b) * math.log1p(s / b) - s))
    v = sigma_b ** 2
    t1 = (s + b) * math.log((s + b) * (b + v) / (b * b + (s + b) * v))
    t2 = (b * b / v) * math.log1p(v * s / (b * (b + v)))
    return math.sqrt(max(2 * (t1 - t2), 0.0))


def old_bands_known(s, b):
    return math.sqrt(2.0 * ((s + b) * math.log1p(s / b) - s))


def old_bands_poisson_aux(s, b, sigma_b):
    v = sigma_b ** 2
    t1 = (s + b) * math.log((s + b) * (b + v) / (b * b + (s + b) * v))
    t2 = (b * b / v) * math.log1p(v * s / (b * (b + v)))
    return math.sqrt(max(2.0 * (t1 - t2), 0.0))


def old_discovery_potential(eb, b, z, power):
    """expected_bands.py _discovery_potential at FORK (its helpers taken from the module, which R5b left unchanged)."""
    nc = eb._n_critical(b, z)
    log_target = math.log(power)
    f = lambda s: eb._poisson.log_sf(nc, s + b) - log_target  # noqa: E731  increasing in s
    top = nc + 40.0 * math.sqrt(nc + 1.0) + 60.0
    s_exact = 0.0 if f(0.0) >= 0 else eb.bisect(f, 0.0, top, 200, increasing=True, error=eb.BandsFailed,
                                                 what="the discovery potential")
    za = lambda s: math.sqrt(2.0 * ((s + b) * math.log1p(s / b) - s)) - z  # noqa: E731
    s_asimov = eb.bisect(za, 0.0, 10.0 * (z * math.sqrt(b) + z * z) + 10.0, 200, increasing=True,
                         error=eb.BandsFailed, what="the Asimov discovery signal")
    return {"z": z, "power": power, "n_critical": nc, "signal_exact": s_exact, "signal_asimov_median": s_asimov,
            "definition": ("smallest s with P(N >= n_crit | s + b) >= power, n_crit the exact Poisson threshold at z "
                           "(signal_exact); the Asimov signal_asimov_median solves Z_A(s, b) = z (power about 0.5)")}


def old_project_asimov_z(s, b, sigma_b=0.0):
    if sigma_b <= 0.0:
        return math.sqrt(max(2.0 * ((s + b) * math.log1p(s / b) - s), 0.0))
    v = sigma_b * sigma_b
    t1 = (s + b) * math.log((s + b) * (b + v) / (b * b + (s + b) * v))
    t2 = (b * b / v) * math.log1p(v * s / (b * (b + v)))
    return math.sqrt(max(2.0 * (t1 - t2), 0.0))


S_VALUES = [0, 0.0, 1e-300, 1e-12, 1e-7, 0.3, 1, 3.0, 10.0, 47.5, 1e3, 1e6, 7]
B_VALUES = [1e-9, 0.01, 0.5, 1, 2.0, 100.0, 1e5, 3]
SIGMA_VALUES = [1e-9, 1e-3, 0.2, 1.0, 5, 30.0, 1e4]


def outcome(f, *args):
    try:
        return ("value", repr(f(*args)))
    except Exception as exc:  # noqa: BLE001 - the exception type is part of the compared behaviour
        return ("raises", type(exc).__name__)


class Golden(unittest.TestCase):
    def test_sensitivity_and_gof(self):
        import sensitivity_and_gof as sg
        for s in S_VALUES:
            for b in B_VALUES:
                self.assertEqual(outcome(sg.z_asimov, s, b), outcome(old_sensitivity_z_asimov, s, b), (s, b))
                for sb in SIGMA_VALUES:
                    self.assertEqual(outcome(sg.z_asimov, s, b, sb), outcome(old_sensitivity_z_asimov, s, b, sb),
                                     (s, b, sb))

    def test_expected_bands(self):
        import expected_bands as eb
        from core.stats import _poisson
        for s in S_VALUES:
            for b in B_VALUES:
                self.assertEqual(outcome(lambda x, y: math.sqrt(_poisson.asimov_q0_counting(x, y)), s, b),
                                 outcome(old_bands_known, s, b), (s, b))
                for sb in SIGMA_VALUES:
                    self.assertEqual(outcome(eb._z_asimov_poisson_aux, s, b, sb),
                                     outcome(old_bands_poisson_aux, s, b, sb), (s, b, sb))

    def test_significance_bands_z_asimov(self):
        """The known-background z_asimov as significance_bands prints it (step-8 review SF3)."""
        import expected_bands as eb
        for s in [1e-7, 0.3, 1, 3.0, 10.0, 47.5]:
            for b in [1e-9, 0.01, 0.5, 2.0, 30.0]:
                with self.subTest(s=s, b=b):
                    got = eb.significance_bands(s, b, 0.0, 100, 7)["z_asimov"]
                    self.assertEqual(repr(got), repr(old_bands_known(s, b)))

    def test_discovery_potential(self):
        """The Asimov discovery signal of expected_bands.py sensitivity (step-8 review SF4 (a))."""
        import expected_bands as eb
        for b in [1e-3, 0.05, 0.5, 3, 20.0, 1e3, 1e5]:
            for z in [1.0, 3.0, 5.0, 7.5]:
                for power in [0.5, 0.9, 0.1]:
                    with self.subTest(b=b, z=z, power=power):
                        self.assertEqual(outcome(eb._discovery_potential, b, z, power),
                                         outcome(old_discovery_potential, eb, b, z, power))

    def test_project_uncertainty(self):
        import project_uncertainty as pu
        for s in S_VALUES:
            for b in B_VALUES:
                for sb in [0.0, -1.0] + SIGMA_VALUES:
                    self.assertEqual(outcome(pu.asimov_z, s, b, sb), outcome(old_project_asimov_z, s, b, sb),
                                     (s, b, sb))

    def test_reference_value(self):
        from core.stats._poisson import asimov_q0_counting
        self.assertEqual(asimov_q0_counting(10.0, 100.0), 2.0 * (110.0 * math.log1p(0.1) - 10.0))
        self.assertAlmostEqual(math.sqrt(asimov_q0_counting(10.0, 100.0)), 0.98399, places=4)   # s = 10, b = 100


if __name__ == "__main__":
    unittest.main()
