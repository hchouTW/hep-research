"""propagation_fit.py, cr-flux-fits N2 step 4: the rigidity-scale nuisance (escalation 58).

One standardised shift nu (prior N(0, 1)) shared by every dataset it names; dataset d is read at
1/R_true = 1/R_meas + nu w_d with its own transcribed width w_d (TV^-1), and to first order a bin moves by
-(g + k) nu w_d R~ (g the local d ln mu / d ln R, k 2 for a flux and 0 for a ratio). Offline: no provider runs.
Checks: the configuration and its refusals; the linearised column against the exact derivative of shifted bin averages
of power laws (within 5%, declared with this test in VALIDATION.md CRFLUX-N2); the exact profiling of nu with its
prior; the Fisher column; the toy truth; and that the shift is not refused for a provider that is not decomposable.
"""
import math
import sys
import types
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

try:
    import numpy as np
    from scipy import integrate
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

DOMAIN = {"D0_cm2_s": {"min": 1e27, "max": 1e30}}
EDGES = [10.0 * (300.0 ** (i / 12)) for i in range(13)]   # 10 GV to 3 TV, 12 bins
WIDTH_PROTON_HELIUM, WIDTH_CARBON_OXYGEN = 0.034, 1.0 / 34.0                          # C64 and C171 (escalation 58)


def _ds(name, quantity, axis="rigidity", edges=EDGES, y=None):
    n = len(edges) - 1
    y = np.ones(n) if y is None else np.asarray(y, dtype=float)
    return types.SimpleNamespace(name=name, edges=list(edges), y=y, chol=np.eye(n), axis=axis, quantity=quantity)


def _bin_avg(f, a, b):
    return integrate.quad(f, a, b)[0] / (b - a)


def _measured(f, nu, w_tv, a, b):
    """Bin average over measured rigidity [a, b] when 1/R_true = 1/R_meas + nu w."""
    w = w_tv / 1000.0
    return integrate.quad(f, a / (1 + nu * w * a), b / (1 + nu * w * b))[0] / (b - a)


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class RigidityScaleNuisance(unittest.TestCase):
    def model(self, datasets, widths, **extra):
        import propagation_fit as pf
        nu = dict({"name": "rigidity_scale", "kind": "rigidity-scale", "widths_tv": widths}, **extra)
        return pf.Model({"parameters": {"D0_cm2_s": {"start": 3e28}}, "nuisances": [nu]}, datasets, None, DOMAIN)

    def test_configuration_and_refusals(self):
        import propagation_fit as pf
        p, c = _ds("p", "flux"), _ds("C", "flux")
        m = self.model([p, c], {"p": WIDTH_PROTON_HELIUM, "C": WIDTH_CARBON_OXYGEN})
        n = m.nuisances[0]
        self.assertEqual((n["prior_sigma"], n["aux"]), (1.0, 0.0))
        self.assertEqual(n["widths_tv"], {"p": WIDTH_PROTON_HELIUM, "C": WIDTH_CARBON_OXYGEN})
        self.assertEqual(m.channel_nuisances(), [])
        lo, hi = m.nu_bounds()
        self.assertEqual((lo.tolist(), hi.tolist()), ([pf.RIGIDITY_SHIFT_BOUNDS[0]], [pf.RIGIDITY_SHIFT_BOUNDS[1]]))
        bad = {
            "unknown dataset": ([p], {"X": 0.03}, {}),
            "zero width": ([p], {"p": 0.0}, {}),
            "no widths": ([p], {}, {}),
            "ekn axis": ([_ds("p", "flux", axis="ekn")], {"p": 0.03}, {}),
            "one bin": ([_ds("p", "flux", edges=[10.0, 20.0])], {"p": 0.03}, {}),
            "fraction": ([_ds("p", "fraction")], {"p": 0.03}, {}),
            "prior not standardised": ([p], {"p": 0.03}, {"prior_sigma": 0.034}),
            "aux not zero": ([p], {"p": 0.03}, {"aux": 1.0}),
            "channel": ([p], {"p": 0.03}, {"channel": "C->B"}),
        }
        for label, (dss, widths, extra) in bad.items():
            with self.subTest(refused=label), self.assertRaises(pf.FitInputError):
                self.model(dss, widths, **extra)
        two = {"parameters": {"D0_cm2_s": {"start": 3e28}},
               "nuisances": [{"name": "a", "kind": "rigidity-scale", "widths_tv": {"p": 0.03}},
                             {"name": "b", "kind": "rigidity-scale", "widths_tv": {"C": 0.03}}]}
        with self.assertRaisesRegex(pf.FitInputError, "at most one"):
            pf.Model(two, [p, c], None, DOMAIN)
        stray = {"parameters": {"D0_cm2_s": {"start": 3e28}},
                 "nuisances": [{"name": "a", "kind": "production-norm", "channel": "C->B", "widths_tv": {"p": 0.03}}]}
        with self.assertRaisesRegex(pf.FitInputError, "widths_tv"):
            pf.Model(stray, [p], None, DOMAIN)

    def test_linearised_column_equals_the_shifted_bin_averages(self):
        flux_a = lambda r: r ** -2.7          # noqa: E731
        flux_b = lambda r: 0.3 * r ** -3.0    # noqa: E731
        f, rt = _ds("C", "flux"), _ds("B/C", "ratio")
        m = self.model([f, rt], {"C": WIDTH_CARBON_OXYGEN, "B/C": WIDTH_PROTON_HELIUM})
        bins = list(zip(EDGES, EDGES[1:]))
        mu = np.array([_bin_avg(flux_a, a, b) for a, b in bins])
        ratio = np.array([_bin_avg(flux_b, a, b) for a, b in bins]) / mu
        h = 1e-3
        w_co, w_phe = WIDTH_CARBON_OXYGEN, WIDTH_PROTON_HELIUM
        exact_f = [(_measured(flux_a, h, w_co, a, b) - _measured(flux_a, -h, w_co, a, b)) / (2 * h) for a, b in bins]
        exact_r = [(_measured(flux_b, h, w_phe, a, b) / _measured(flux_a, h, w_phe, a, b)
                    - _measured(flux_b, -h, w_phe, a, b) / _measured(flux_a, -h, w_phe, a, b)) / (2 * h)
                   for a, b in bins]
        for label, col, exact in (("flux", m.rigidity_shift(f, mu[None, :]), exact_f),
                                  ("ratio", m.rigidity_shift(rt, ratio[None, :]), exact_r)):
            with self.subTest(quantity=label):
                self.assertTrue(np.all(np.sign(col) == np.sign(exact)))
                self.assertLess(float(np.max(np.abs(col / np.array(exact) - 1.0))), 0.05)
        # a flux falling as R^-2 (g + 2 = 0) does not move; a dataset outside widths_tv is never shifted
        flat = np.array([_bin_avg(lambda r: r ** -2.0, a, b) for a, b in bins])
        self.assertLess(float(np.max(np.abs(m.rigidity_shift(f, flat[None, :]) / flat))), 1e-3)
        self.assertEqual(m.rigidity_shift(_ds("O", "flux"), mu[None, :]).tolist(), [0.0] * len(mu))

    def test_profiled_shift_recovers_the_truth_with_the_prior(self):
        mu_p = np.array([_bin_avg(lambda r: r ** -2.8, a, b) for a, b in zip(EDGES, EDGES[1:])])
        mu_c = np.array([_bin_avg(lambda r: 0.03 * r ** -2.7, a, b) for a, b in zip(EDGES, EDGES[1:])])
        p, c = _ds("p", "flux", y=mu_p), _ds("C", "flux", y=mu_c)
        m = self.model([p, c], {"p": WIDTH_PROTON_HELIUM, "C": WIDTH_CARBON_OXYGEN})
        m.bind_channels(["total"])
        comps = {"p": mu_p[None, :], "C": mu_c[None, :]}
        truth = 0.7
        ys = {ds.name: comps[ds.name][0] + truth * m.rigidity_shift(ds, comps[ds.name]) for ds in (p, c)}
        sig = 1e-3   # relative data errors, small against the shift
        for ds in (p, c):
            ds.chol = np.diag(sig * comps[ds.name][0])
        resid, nu = m.profiled(comps, ys=ys)
        cols = [np.linalg.solve(ds.chol, m.rigidity_shift(ds, comps[ds.name])) for ds in (p, c)]
        info = float(sum(col @ col for col in cols))
        self.assertAlmostEqual(float(nu[0]), truth * info / (info + 1.0), places=10)   # the N(0, 1) prior row
        self.assertAlmostEqual(float(resid[-1]), -float(nu[0]), places=12)
        # the same Fisher information enters _fisher_full's nuisance column, plus the prior's 1
        import propagation_fit as pf
        m.ev = types.SimpleNamespace(components=lambda values: comps)
        F = pf._fisher_full(m, [], [], [], {}, nu)
        self.assertAlmostEqual(float(F[0, 0]), info + 1.0, delta=1e-9 * info)
        mu_true = pf._mu_exact(m, [], [], [], {}, np.array([truth]))
        for ds in (p, c):
            self.assertTrue(np.allclose(mu_true[ds.name], ys[ds.name], rtol=1e-12))

    def test_shift_is_bounded_and_not_a_multiplier(self):
        import propagation_fit as pf
        mu = np.array([_bin_avg(lambda r: r ** -2.7, a, b) for a, b in zip(EDGES, EDGES[1:])])
        p = _ds("p", "flux", y=mu)
        cfg = {"parameters": {"D0_cm2_s": {"start": 3e28}},
               "nuisances": [{"name": "rigidity_scale", "kind": "rigidity-scale",
                              "widths_tv": {"p": WIDTH_PROTON_HELIUM}},
                             {"name": "norm", "kind": "production-norm", "channel": "C->B", "prior_sigma": 0.1}]}
        m = pf.Model(cfg, [p], None, DOMAIN)
        self.assertEqual([n["name"] for n in m.channel_nuisances()], ["norm"])
        m.bind_channels(["C->B", "other"])
        self.assertEqual(m.assign[:, 0].tolist(), [0.0, 0.0])   # the shift owns no channel
        self.assertEqual(m.assign[:, 1].tolist(), [1.0, 0.0])
        lo, hi = m.nu_bounds()
        self.assertEqual(lo.tolist(), [pf.RIGIDITY_SHIFT_BOUNDS[0], pf.NU_BOUNDS[0]])
        self.assertEqual(hi.tolist(), [pf.RIGIDITY_SHIFT_BOUNDS[1], pf.NU_BOUNDS[1]])
        self.assertTrue(math.isfinite(float(m.rigidity_shift(p, np.vstack([0.5 * mu, 0.5 * mu])).sum())))
        with self.assertRaises(pf.FitRefused):
            m.rigidity_shift(p, np.vstack([0.0 * mu, 0.0 * mu]))


if __name__ == "__main__":
    unittest.main()
