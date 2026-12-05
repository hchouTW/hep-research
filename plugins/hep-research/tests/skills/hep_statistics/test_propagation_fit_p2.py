"""cr-flux-fits P2 (rule P2-R6 stage A): fit-side force-field modulation of an antinucleus in propagation_fit.py.

The provider's isotopic_lis gives the antiproton as 1H-bar with charge -1. FitSideModulation reads its mass and
force-field shift with |Z| (an antiproton has the proton's mass; the force field depends on |Z|), so a 1H-bar table
equal to the 1H table gives equal modulated fluxes and a p-bar/p ratio of exactly 1, in both node schemes. Before
the fix the charge -1 reached core.constants.nuclear_mass_gev and was refused (nuclide 1Og).
"""
import math
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-statistics" / "scripts"
for p in (PLUGIN, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    import numpy as np  # noqa: F401
    import scipy  # noqa: F401
    HAVE_DEPS = True
except ImportError:  # pragma: no cover
    HAVE_DEPS = False

if HAVE_DEPS:
    import propagation_fit as pf  # noqa: E402

EKN = [0.1 * 10 ** (k / 20) for k in range(81)]          # 0.1 .. 1000 GeV/n, 20 per decade
FLUX = [1e4 * (e + 1.0) ** -2.7 for e in EKN]           # a smooth positive LIS
EDGES = [1.0, 1.5, 2.2, 3.3, 5.0, 10.0, 30.0]            # rigidity bins in GV


class _DS:
    def __init__(self, name, observable):
        self.name, self.observable, self.axis, self.edges = name, observable, "rigidity", EDGES


def _block():
    iso = {"ekn": EKN, "flux": FLUX, "mass_number": 1}
    return {"variable": "kinetic_energy_per_nucleon", "unit": "GeV/n",
            "isotopes": {"1H": dict(iso, charge=1), "1H-bar": dict(iso, charge=-1)},
            "observables": [{"id": "pbar/p", "numerator": ["1H-bar"], "denominator": ["1H"]},
                            {"id": "pbar", "numerator": ["1H-bar"], "denominator": []},
                            {"id": "p", "numerator": ["1H"], "denominator": []}]}


RATIO = {"observable": {"quantity": "ratio", "bin_semantics": "bin-integrated"}}
FLUXP = {"observable": {"quantity": "flux", "bin_semantics": "bin-averaged"}}


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class AntiprotonFitSideModulation(unittest.TestCase):
    def _mod(self, nodes):
        m = pf.FitSideModulation({"r": "phi_x_gv", "pbar": "phi_x_gv", "p": "phi_x_gv"}, nodes=nodes, workers=1)
        self.addCleanup(m.close)
        return m

    def test_equal_tables_give_ratio_one(self):
        for nodes in ("lis", "moving"):
            with self.subTest(nodes=nodes):
                m = self._mod(nodes)
                vals = m.values(_DS("r", "pbar/p"), _block(), 0, RATIO, 0.6)
                self.assertEqual(len(vals), len(EDGES) - 1)
                for v in vals:
                    self.assertTrue(math.isfinite(v))
                    self.assertAlmostEqual(v, 1.0, places=12)

    def test_antiproton_flux_equals_proton_flux(self):
        for nodes in ("lis", "moving"):
            with self.subTest(nodes=nodes):
                m = self._mod(nodes)
                pbar = m.values(_DS("pbar", "pbar"), _block(), 1, FLUXP, 0.6)
                p = m.values(_DS("p", "p"), _block(), 2, FLUXP, 0.6)
                for a, b in zip(pbar, p):
                    self.assertGreater(b, 0.0)
                    self.assertAlmostEqual(a / b, 1.0, places=12)

    def test_modulation_lowers_the_flux(self):
        m = self._mod("moving")
        lis = m.values(_DS("pbar", "pbar"), _block(), 1, FLUXP, 0.0)
        toa = m.values(_DS("pbar", "pbar"), _block(), 1, FLUXP, 0.6)
        self.assertTrue(all(t < l for t, l in zip(toa, lis)))


if __name__ == "__main__":
    unittest.main()
