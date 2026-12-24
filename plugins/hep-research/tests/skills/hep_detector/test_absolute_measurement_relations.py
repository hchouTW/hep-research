"""Relations D2, D3, D5, D6 and D7 of detector-inputs-to-absolute-measurements.md against direct counting, integrals and the printed examples.

D1 and D4 are tested with efficiency_correction_factors.py."""
import math
import unittest
from pathlib import Path

import numpy as np
from scipy import integrate

PAGE = Path(__file__).resolve().parents[3] / "skills" / "hep-detector" / "references" / "detector-inputs-to-absolute-measurements.md"
AVOGADRO = 6.02214076e23


class Relations(unittest.TestCase):
    def printed(self, text):
        self.assertIn(text, " ".join(PAGE.read_text(encoding="utf-8").split()))

    def test_bias_of_a_reference_sample(self):
        """D2: count particles that pass the reference, and those that also pass the element"""
        rng = np.random.default_rng(3)
        share, e, r = rng.dirichlet(np.ones(6)), rng.uniform(0.5, 1, 6), rng.uniform(0.1, 1, 6)
        eff, eff_ref = share @ e, (share * r) @ e / (share @ r)
        self.assertAlmostEqual(eff_ref - eff, share @ ((e - eff) * (r - share @ r)) / (share @ r), places=14)
        e, r = np.array([0.99, 0.89]), np.array([0.9, 0.6])
        self.assertAlmostEqual(e.mean(), 0.94, places=14)
        self.assertAlmostEqual((e * r).sum() / r.sum(), 0.95, places=14)
        self.assertAlmostEqual(np.mean((e - e.mean()) * (r - r.mean())) / r.mean(), 0.01, places=14)
        self.printed("true efficiency is 0.94, the reference sample gives 0.95")

    def test_contaminated_reference_sample(self):
        """D3: 900 of the wanted species of which 855 pass, 100 others of which 40 pass"""
        self.assertAlmostEqual((855 + 40) / 1000, (1 - 0.1) * 0.95 + 0.1 * 0.4, places=14)

    def test_survival_in_a_wide_bin(self):
        """D5: arriving flux below the material divided by P_bin gives the flux above it"""
        def flux(x):
            return x ** -3.0

        def survival(x):
            return 0.9 - 0.1 * (x - 1)
        above = integrate.quad(flux, 1, 3)[0]
        below = integrate.quad(lambda x: flux(x) * survival(x), 1, 3)[0]
        self.assertAlmostEqual(below / above, 0.85, places=12)
        self.assertAlmostEqual(survival(2), 0.80, places=14)
        inverse = integrate.quad(lambda x: 1 / survival(x), 1, 3)[0] / 2
        self.assertGreater(abs(below * inverse / above - 1), 0.05)
        self.printed("`P_bin = 0.85`, while `P` in the middle is 0.80")

    def test_average_correction_for_a_period(self):
        """D6: equal true rate, data/MC factors 1.1 and 0.9, both periods divided by their mean"""
        true, eff_mc, corrections = 1000.0, 0.8, np.array([1.1, 0.9])
        found = true * eff_mc * corrections  # the efficiency in data is eff_mc c, as in D1
        used = corrections.mean()
        np.testing.assert_allclose(found / (eff_mc * used) / true, corrections / used, rtol=1e-14)
        self.printed("the result of the period is wrong by the factor `c_t/c_avg`")

    def test_secondaries_from_thin_material(self):
        """D7: exact production in a layer, for equal x and folded with a parent spectrum"""
        mass, sigma, abundance = 12.0, 1e-27, 1e-4
        for grammage in (0.1, 1.0):
            exact = -math.expm1(-grammage * AVOGADRO * sigma / mass) / abundance
            first = grammage * AVOGADRO * sigma / (mass * abundance)
            self.assertLess(abs(first / exact - 1), grammage * AVOGADRO * sigma / mass)
        x = 3.0
        folded = integrate.quad(lambda parent: parent ** -2.7 / parent, x, np.inf)[0] / x ** -2.7
        self.assertAlmostEqual(folded, 1 / 2.7, places=9)
        energies = 3.0 * np.random.default_rng(4).random(2_000_000) ** (-1 / 1.7)  # parents above 3 as E^-2.7
        made = energies * np.random.default_rng(5).random(energies.size)
        window = (made > 3) & (made < 3.3)
        self.assertAlmostEqual(window.sum() / ((energies > 3) & (energies < 3.3)).sum(), folded, delta=0.01)
        self.printed("give 0.37 of the value for equal `x`")


if __name__ == "__main__":
    unittest.main()
