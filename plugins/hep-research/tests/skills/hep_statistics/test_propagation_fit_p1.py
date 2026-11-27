"""propagation_fit.py, cr-flux-fits plan r15 work package P1 step 4 (acceptance P1-3): a top-of-atmosphere pbar/p is
the ratio of the bin integrals of the separately modulated numerator and denominator, each isotope of the provider's
isotopic_lis block modulated fit-side with its own |Z|, A and the potential of its own charge sign, and a period across
polarity epochs is the weight-averaged flux of each term. The LIS are SYNTHETIC power laws; the reference is an
independent force field written out here and integrated with scipy."""
import math
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "propagation_fit.py"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(SCRIPT.parent))

try:
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from core.constants.physical import nuclear_mass_gev  # noqa: E402

M = nuclear_mass_gev(1, 1)
NODES = [0.05 * 10 ** (k / 40) for k in range(201)]  # 0.05-5e3 GeV/n, 40 per decade
EDGES_R = [2.0, 5.0, 10.0, 30.0]


def lis(norm, gamma):
    return lambda t: norm * (t + M) ** -gamma


def block(phi_pbar=(1.0, 2.8), phi_p=(1.0e4, 2.7)):
    fp, fb = lis(*phi_p), lis(*phi_pbar)
    return {"variable": "kinetic_energy_per_nucleon", "isotopes": {
        "1H-bar": {"charge": -1, "mass_number": 1, "ekn": NODES, "flux": [fb(t) for t in NODES]},
        "1H": {"charge": 1, "mass_number": 1, "ekn": NODES, "flux": [fp(t) for t in NODES]}}}


def reference(f_lis, phi, r_lo, r_hi):
    from scipy.integrate import quad

    def toa(t):
        tl = t + phi
        return f_lis(tl) * t * (t + 2 * M) / (tl * (tl + 2 * M))
    t_lo, t_hi = (math.sqrt(r * r + M * M) - M for r in (r_lo, r_hi))
    return quad(toa, t_lo, t_hi, epsrel=1e-10, limit=200)[0]


@unittest.skipUnless(HAVE, "scipy missing")
class PbarOverPFitSide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import propagation_fit as pf
        cls.pf = pf
        cls.tool = pf._force_field_tool()

    def run_ratio(self, epochs, **kw):
        return self.pf.pbar_over_p_fit_side(block(), EDGES_R, "rigidity", epochs, tool=self.tool, **kw)

    def test_terms_modulated_separately_with_their_own_sign(self):
        out = self.run_ratio([{"weight": 1.0, "phi_gv": {"pos": 0.5, "neg": 0.8}}])
        fb, fp = lis(1.0, 2.8), lis(1.0e4, 2.7)
        for i in range(len(EDGES_R) - 1):
            num = reference(fb, 0.8, EDGES_R[i], EDGES_R[i + 1])
            den = reference(fp, 0.5, EDGES_R[i], EDGES_R[i + 1])
            self.assertAlmostEqual(out["numerator"][i] / num, 1.0, delta=1e-3)  # log-log nodes, 40 per decade
            self.assertAlmostEqual(out["denominator"][i] / den, 1.0, delta=1e-3)
            self.assertAlmostEqual(out["values"][i] / (num / den), 1.0, delta=2e-3)
        same = self.run_ratio([{"weight": 1.0, "phi_gv": {"pos": 0.5, "neg": 0.5}}])
        self.assertTrue(all(abs(a / b - 1) > 1e-3 for a, b in zip(out["values"], same["values"])))
        swapped = self.run_ratio([{"weight": 1.0, "phi_gv": {"pos": 0.8, "neg": 0.5}}])
        self.assertTrue(all(abs(a / b - 1) > 1e-3 for a, b in zip(out["values"], swapped["values"])))
        self.assertIsNone(out["approximation"])

    def test_epochs_are_weight_averaged_per_term(self):
        e1, e2 = {"pos": 0.4, "neg": 0.9}, {"pos": 0.7, "neg": 0.5}
        out = self.run_ratio([{"weight": 3.0, "phi_gv": e1}, {"weight": 1.0, "phi_gv": e2}])
        a = self.run_ratio([{"weight": 1.0, "phi_gv": e1}])
        b = self.run_ratio([{"weight": 1.0, "phi_gv": e2}])
        for i in range(len(EDGES_R) - 1):
            num = 0.75 * a["numerator"][i] + 0.25 * b["numerator"][i]
            den = 0.75 * a["denominator"][i] + 0.25 * b["denominator"][i]
            self.assertAlmostEqual(out["values"][i], num / den, delta=1e-12 * num / den)
            # the ratio of averages, not the average of the ratios
            self.assertNotAlmostEqual(out["values"][i], 0.75 * a["values"][i] + 0.25 * b["values"][i],
                                      delta=1e-6 * out["values"][i])

    def test_one_era_without_weights_is_flagged(self):
        out = self.run_ratio([{"phi_gv": {"pos": 0.6, "neg": 0.6}}], weights_published=False)
        self.assertTrue(out["approximation"])

    def test_missing_isotope_is_refused(self):
        bad = block()
        del bad["isotopes"]["1H-bar"]
        with self.assertRaises(self.pf.FitRefused):
            self.pf.pbar_over_p_fit_side(bad, EDGES_R, "rigidity", [{"phi_gv": {"pos": 0.5, "neg": 0.5}}],
                                         tool=self.tool)


if __name__ == "__main__":
    unittest.main()
