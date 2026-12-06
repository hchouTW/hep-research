"""theory:cr-secondary-ratio provider: ratios of bin integrals (r3 P2; cr-flux-fits plan r15 work package G3,
criterion G3-6, Appendix A item 5). The provider's B/C in each bin equals Int Phi_B / Int Phi_C of its own bin-integrated
fluxes within 1e-12; the fluxes are the model's (carbon from an R^-2.3 source per E_k/n, harmonized-v1), checked
against an independent adaptive quadrature; the channel components are the channels' integrals over the same
denominator; the prediction says so (bin_semantics bin-integrated, the P2 statement, no binning convention of its own),
so a fit reads it as the P2 quantity (propagation_fit.py's guard: tests/skills/hep_statistics). Inputs are ILLUSTRATIVE."""
import math
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT.parents[2]
for entry in (str(PLUGIN), str(ROOT / "scripts")):
    if entry not in sys.path:
        sys.path.insert(0, entry)
import predict  # noqa: E402
import provider  # noqa: E402

G3_6_TOLERANCE = 1e-12   # frozen G3-6: the ratios equal the ratios of the bin-integrated fluxes within 1e-12
POINTS = [{}, {"D0_cm2_s": 2e28, "delta": 0.45, "L_kpc": 6.0}, {"delta": 0.8, "R0_gv": 3.0, "disc_halfwidth_pc": 300.0},
          {"delta": 0.2, "L_kpc": 15.0}]


def setup(point):
    cfg = dict(predict.load_json(provider.CONFIG), model="diffusion-1d")
    return cfg, predict.model_parameters(cfg, provider.model_overrides(point)), predict.load_cross_sections(cfg)


def request(edges):
    return {"observables": [{"id": "B/C", "axis": "ekn", "unit": "GeV/n",
                             "bins": [[lo, hi] for lo, hi in zip(edges, edges[1:])]}]}


@unittest.skipUnless(find_spec("scipy") and find_spec("numpy"), "numpy and scipy are required (requirements-core.txt)")
class RatiosOfBinIntegrals(unittest.TestCase):
    EDGES = [1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0]
    NARROW = [2.0, 2.5, 3.1, 4.0]

    def test_g3_6_ratio_equals_the_ratio_of_bin_integrated_fluxes(self):
        for point in POINTS:
            for edges in (self.EDGES, self.NARROW):
                with self.subTest(point=point, edges=edges):
                    cfg, params, xs = setup(point)
                    out = provider.evaluate_point(request(edges), point, {"want": {"lis", "components"}})
                    values = out["predictions"][0]["values"]["values"]
                    fluxes = provider.bin_integrated_fluxes(params, edges, cfg, xs)
                    for v, b, c in zip(values, fluxes["secondary"], fluxes["reference"]):
                        self.assertLessEqual(abs(v / (b / c) - 1.0), G3_6_TOLERANCE, (v, b / c))
                    for comp in out["components"]:
                        want = [x / c for x, c in zip(fluxes["channels"][comp["id"]], fluxes["reference"])]
                        for a, b in zip(comp["values"], want):
                            self.assertLessEqual(abs(a / b - 1.0), G3_6_TOLERANCE)

    def test_fluxes_against_an_independent_quadrature(self):
        """The 8-node bin integrals against scipy's adaptive quad of the same integrands (relative 1e-9 on the ratio,
        far below the declared numerical_tolerance 1e-6)."""
        from scipy.integrate import quad
        cfg, params, xs = setup({})

        def ratio(e_n):
            rig, b = predict.kinematics(e_n, cfg["secondary"])
            return predict.thin_disc_ratio(params, rig, b, cfg, xs)
        got, _ = provider.bin_integral_ratios(params, self.EDGES, cfg, xs)
        for (lo, hi), value in zip(zip(self.EDGES, self.EDGES[1:]), got):
            num = quad(lambda e: ratio(e) * provider.reference_flux(params, e, cfg, xs), lo, hi, epsrel=1e-12)[0]
            den = quad(lambda e: provider.reference_flux(params, e, cfg, xs), lo, hi, epsrel=1e-12)[0]
            self.assertLess(abs(value / (num / den) - 1.0), 1e-9)

    def test_reference_flux_is_the_thin_disc_carbon_flux(self):
        """Phi_C = R_C^-2.3 / (sigma_C + D/(h n_H v L)): the source over destruction plus escape, at z = 0."""
        cfg, params, xs = setup({})
        carbon = next(p for p in cfg["parents"] if p["name"] == "C")
        for e_n in (1.0, 10.0, 1000.0):
            rig, b = predict.kinematics(e_n, carbon)
            gram = predict.grammage_1d(params, rig, b)
            sigma = predict._sigma(xs, "inelastic_mb", "C")
            want = rig ** -2.3 / (sigma + predict.M_H_G / gram)   # escape = m_H / lambda_esc in cm^2
            self.assertAlmostEqual(provider.reference_flux(params, e_n, cfg, xs) / want, 1.0, delta=1e-12)
        self.assertEqual(provider.INJECTION_GAMMA, 2.3)

    def test_not_the_uniform_ln_average(self):
        """The old bin values (the ratio averaged uniformly in ln(E/n), predict.bin_averaged) are another quantity."""
        cfg, params, xs = setup({})
        got, _ = provider.bin_integral_ratios(params, self.EDGES, cfg, xs)
        old = predict.bin_averaged(cfg, self.EDGES)
        self.assertTrue(all(abs(a / b - 1.0) > 1e-3 for a, b in zip(got, old)))

    def test_prediction_declares_the_p2_quantity(self):
        out = provider.evaluate_point(request(self.EDGES), {}, {"want": {"lis"}})
        obs = out["predictions"][0]["observable"]
        self.assertEqual((obs["quantity"], obs["bin_semantics"]), ("ratio", "bin-integrated"))
        self.assertNotIn("crsr:bin_average", obs["conventions"])
        self.assertFalse([k for k in obs["conventions"] if "bin" in k])
        self.assertIn("ratio of the bin-integrated", obs["conventions"]["energy_variable"])
        self.assertTrue(math.isfinite(sum(out["predictions"][0]["values"]["values"])))


if __name__ == "__main__":
    unittest.main()
