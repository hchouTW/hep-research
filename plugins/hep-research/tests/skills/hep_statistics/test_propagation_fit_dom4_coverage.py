"""hep-statistics DOM-4: coverage of propagation_fit.py's own toys and profile intervals with and without the emulator
error, and the emulator error in every covariance alternative (Part B section 6.8, review findings 1 and 5).

The closed-form provider stands in for an emulator whose error is bounded by accuracy-bound fraction 1.0 (an added
uncorrelated error equal to the data sigma). The truth includes that error: each toy draws the data noise and a fresh
emulator deviation (data covariance x (1 + fraction^2)); the toy generator of propagation_fit.py (_toy_data) is
replaced by that draw, and everything else (the response model, the toy fits, the profile delta chi2 and the coverage
count) is propagation_fit.py's run_toys. With the error in the covariance the profile interval of delta covers at the
nominal rate; with the emulator treated as exact it undercovers.

Section 7.1 (CMB-2 pattern), m = 2 pre-registered tests (with the error: point estimate >= C - delta and <= C + delta;
without it: point estimate < C - delta), C = 0.6827, delta = 0.03, alpha = 0.05: N >= z^2_{1-alpha/m} C (1 - C) /
delta^2 = 925 and the binomial error <= 0.01 needs N >= 2167; the acceptance test uses N = 2200 per arm (about 100 s:
slow tier, HEP_SLOW_TESTS=1). The fast tier runs the same path at N = 200 per arm and checks only the mechanics and a
gross separation (it never claims the acceptance criterion).
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-statistics" / "scripts"
for p in (PLUGIN, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    np = None
    HAVE = False

if HAVE:
    import propagation_fit as pf  # noqa: E402

from tests.skills.hep_statistics.test_propagation_fit_dom4 import CLOSED_FORM, _record  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
C_NOM = 0.6827
DELTA = min(0.03, 0.3 * (1 - C_NOM))
FRACTION = 1.0
TRUTH = {"D0_cm2_s": 3.0e28, "delta": 0.5}
SEED = 20261216


def _truth_draw(model, mu_true, aux_true, rng):
    """Data noise plus a fresh emulator deviation per toy: the data covariance (without the emulator error) x
    (1 + FRACTION^2), since accuracy-bound adds diag((FRACTION sigma_data)^2) to a diagonal data covariance."""
    ys = {}
    for ds in model.datasets:
        base = getattr(ds, "cov_without_emulator", None)
        base = ds.cov if base is None else base
        chol = np.linalg.cholesky(base * (1 + FRACTION ** 2))
        ys[ds.name] = mu_true[ds.name] + chol @ rng.normal(size=len(ds.y))
    return ys, list(aux_true)


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class EmulatorErrorCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from core.provider.runner import ProviderRunner
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.tmp.name)
        cls.registry = cls.work / "registry.json"
        proc = subprocess.run([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--write",
                               str(cls.registry)], capture_output=True, text=True, timeout=300)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        edges = [float(f"{v:.12g}") for v in np.logspace(0.5, 2.5, 9)]
        point = dict(TRUTH, L_kpc=4.0, R0_gv=1.0, disc_halfwidth_pc=100.0)
        with ProviderRunner(str(cls.registry), cache_dir=cls.work / "probe") as runner:
            req = {"protocol": "cr-provider/1", "provider": CLOSED_FORM, "provider_version": "0.2.0",
                   "points": [point], "want": ["lis"], "seed": None,
                   "observables": [{"id": "B/C", "axis": "ekn", "unit": "GeV/n",
                                    "bins": [[a, b] for a, b in zip(edges, edges[1:])]}]}
            cls.record = _record(runner.evaluate(req)["results"][0]["predictions"][0], 0.05)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def config(self, **extra) -> dict:
        cfg = {"provider": {"id": CLOSED_FORM, "version": "0.2.0"},
               "datasets": [{"name": "set-b", "measurement": self.record, "observable": "B/C"}],
               "parameters": {"D0_cm2_s": {"start": 2.5e28, "scale": "log"}, "delta": {"start": 0.45}},
               "fixed": {"R0_gv": 1.0, "disc_halfwidth_pc": 100.0, "L_kpc": 4.0},
               "gate_plan": {"measurement_conditions": {"cross_section_set": "models/xs-illustrative-A.json"}}}
        cfg.update(extra)
        return cfg

    def run_fit(self, cfg):
        return pf.run(cfg, self.work, str(self.registry), cache_dir=self.work / "cache")

    def arms(self, n: int) -> tuple:
        """(coverage with the error, coverage without), each from propagation_fit.py's run_toys at n toys."""
        toys = {"n": n, "seed": SEED, "truth": dict(TRUTH), "test": ["delta"]}
        rm = {"nodes": 5, "validation_points": 4}
        out = []
        for ee in ({"from": "accuracy-bound", "fraction": FRACTION}, None):
            cfg = self.config(toys=toys, response_model=rm, **({"emulator_error": ee} if ee else {}))
            with mock.patch.object(pf, "_toy_data", _truth_draw):
                res = self.run_fit(cfg)
            t = res["toys"]
            self.assertEqual((t["status"], t["generated"], t["failed"]), ("ok", n, 0))
            out.append(t["tests"]["delta"]["coverage_wilks"]["headline"])
        return out[0], out[1]

    def test_fast_tier_mechanics_and_gross_separation(self):
        with_err, exact = self.arms(200)
        self.assertEqual((with_err["n"], exact["n"]), (200, 200))
        # expected about 0.683 and 0.52 (|z| <= 1/sqrt(2)): 0.16 apart, about 4.5 binomial errors at n = 200
        self.assertGreater(with_err["value"] - exact["value"], 0.08)
        self.assertLess(exact["value"], C_NOM - DELTA)

    @unittest.skipUnless(SLOW, "slow (2 x 2200 toys of propagation_fit.py, about 100 s): set HEP_SLOW_TESTS=1")
    def test_section_7_1_coverage_with_and_without_the_error(self):
        from scipy.stats import norm
        m, n = 2, 2200
        need = norm.ppf(1 - 0.05 / m) ** 2 * C_NOM * (1 - C_NOM) / DELTA ** 2
        self.assertGreaterEqual(n, need)                                  # 925
        self.assertLessEqual((C_NOM * (1 - C_NOM) / n) ** 0.5, 0.01)       # binomial error 0.0099
        with_err, exact = self.arms(n)
        # the two coverages are the evidence: printed, so that the job record holds them (hep-statistics R7c)
        values = (f"section 7.1 coverage at N = {n} per arm, seed {SEED}: with the error {with_err['value']!r} "
                  f"(n {with_err['n']}), without {exact['value']!r} (n {exact['n']}); band [{C_NOM - DELTA:.4f}, "
                  f"{C_NOM + DELTA:.4f}]")
        print(values, file=sys.stderr)
        self.assertGreaterEqual(with_err["value"], C_NOM - DELTA, values)
        self.assertLessEqual(with_err["value"], C_NOM + DELTA, values)
        self.assertLess(exact["value"], C_NOM - DELTA, values)

    def test_every_covariance_alternative_keeps_the_emulator_error(self):
        """Review finding 1: covariance_alternatives replaced the covariance that apply_emulator_error built. Each
        alternative's data covariance (a negligible correlated source on the 5% statistical one) must carry the
        emulator error, so its sigma of delta matches the nominal fit with the error (sqrt(1 + 0.5^2) wider than
        without it), not the fit without it."""
        n_bins = len(self.record["extension"]["data"]["values"])
        alt = {"dataset": "set-b", "source": "corr", "lengths": [0.3, 1.0],
               "model": {"sources": [{"name": "stat", "model": "none", "relative": [0.05] * n_bins},
                                     {"name": "corr", "model": "length", "relative": [1e-6] * n_bins,
                                      "length": 0.3}]}}
        ee = {"from": "accuracy-bound", "fraction": 0.5}
        res = self.run_fit(self.config(emulator_error=ee, covariance_alternatives=alt))
        plain = self.run_fit(self.config())

        def sig(fit):
            return next(p for p in fit["parameters"] if p["name"] == "delta")["sigma_coordinate"]
        self.assertAlmostEqual(sig(res["fits"][0]) / sig(plain["fits"][0]), (1 + 0.5 ** 2) ** 0.5, places=4)
        rows = res["covariance_alternatives"]["alternatives"]
        self.assertEqual(len(rows), 2)
        self.assertIs(res["covariance_alternatives"]["emulator_error_added"], True)
        for row in rows:
            with self.subTest(length=row["length"]):
                self.assertEqual(row["status"], "converged")
                self.assertAlmostEqual(row["parameters"]["delta"]["sigma_coordinate"] / sig(res["fits"][0]), 1.0,
                                       places=4)
        self.assertNotIn("emulator_error_added", self.run_fit(self.config(covariance_alternatives=alt))
                         ["covariance_alternatives"])


if __name__ == "__main__":
    unittest.main()
