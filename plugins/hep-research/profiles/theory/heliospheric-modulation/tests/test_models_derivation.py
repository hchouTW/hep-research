"""theory:heliospheric-modulation, modulation model library (cr-flux-fits M1): every SymPy check of
scripts/derive_models.py passes, the stored record is current, its forms equal the library's numbers
(skills/hep-measurement/scripts/solar_modulation_models.py), and wrong variants are caught."""
import json
import math
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-measurement" / "scripts"))
import solar_modulation_models as smm  # noqa: E402

HAVE_SYMPY = find_spec("sympy") is not None
if HAVE_SYMPY:
    import sympy as sp

    import derive_models


@unittest.skipUnless(HAVE_SYMPY, "sympy is required (requirements-core.txt)")
class ModelDerivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = derive_models.derive()

    def test_all_checks_pass(self):
        self.assertEqual(self.out["status"], "analytic-derivation")
        self.assertTrue(all(self.out["checks"].values()), self.out["checks"])

    def test_stored_record_is_current(self):
        stored = json.loads((ROOT / "derivations" / "models-derivation.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["checks"], self.out["checks"])
        self.assertEqual(stored["results"], self.out["results"])

    def test_library_equals_the_symbolic_forms(self):
        d = derive_models
        corti = d.corti_transition()
        for t_kin in (0.3, 1.0, 2.5, 4.0):
            sym = float(corti.subs({d.T: t_kin, d.t_low: d.CORTI_T_LOW, d.t_high: d.CORTI_T_HIGH, d.phi_low: 0.6, d.phi_high: 0.45}))
            self.assertAlmostEqual(smm.corti_phi(t_kin, 0.6, 0.45), sym, delta=1e-14)
        phi = d.cholis_phi()
        for (rig, z, mass, h) in ((1.0, 1, 0.938272, 1), (3.0, 2, 3.727379, 1), (2.0, 1, 0.938272, 0)):
            sym = float(phi.subs({d.R: rig, d.Z: z, d.m: mass, d.H: h, d.B: 5.3, d.alpha: math.radians(67.3),
                                  d.phi0: 0.35, d.phi1: 3.9, d.R0: 0.5}))
            p = rig * z
            ek = math.sqrt(p * p + mass * mass) - mass
            num = smm.effective_phi("cholis2016", {"phi0_gv": 0.35, "phi1_gv": 3.9, "R0_mod_gv": 0.5}, ek, mass, z,
                                    {"b_tot_nt": 5.3, "tilt_deg": 67.3, "polarity": "pos",
                                     "charge_sign": "neg" if h else "pos"})
            self.assertAlmostEqual(num, sym, delta=1e-12 * sym)

    def test_wrong_variants_are_caught(self):
        d = derive_models
        t = (d.T - d.t_low) / (d.t_high - d.t_low)
        linear = d.phi_low + (d.phi_high - d.phi_low) * t   # a linear ramp has a kink at T_L
        self.assertNotEqual(sp.simplify(sp.diff(linear, d.T).subs(d.T, d.t_low)), 0)
        wrong = d.phi0 * d.B / 4 + d.phi1 * d.H * d.B / 4 * d.drift_shape(d.R, d.R0, 1) * (d.alpha / (sp.pi / 2)) ** 4
        self.assertNotEqual(sp.simplify(wrong - d.cholis_phi()), 0)   # beta dropped


if __name__ == "__main__":
    unittest.main()
