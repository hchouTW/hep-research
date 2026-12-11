"""The MOD-6 calibration study script (docs/dev/hep-statistics-plan/studies/MOD-6/robust_calibration.py, development
record; source repository only): fast-tier test of A9.6 tier 1.

- run at small N, with a seed OUTSIDE the study's stream (999) and 20 calibration toys, writes every count key; two
  partial runs merged by addition equal the one-run result (determinism and partition independence of the toy_seed
  streams);
- verdict runs on synthetic merged counts with every tolerance read from a machine-readable key (pass, the control
  rejected; fail when the control is not rejected; inconclusive below the run count), and a preregistration that
  lacks a key stops before any computation;
- the committed preregistration has every required key, its delta follows the section 7.1 formula, its toy count meets
  the section 7.1 and binomial-error minima for its m, and its seed bases lie in the MOD-6 range 202642000-202642999.
No coverage, agreement or bias outcome of the study is computed here. All inputs SYNTHETIC. Skipped when the
development record is not shipped (thin upload) or NumPy/SciPy are missing.
"""
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "MOD-6"
PREREG = STUDY / "robust_calibration.prereg.json"

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAVE_NP = True
except ImportError:
    HAVE_NP = False


def load():
    spec = importlib.util.spec_from_file_location("mod6_robust_calibration", STUDY / "robust_calibration.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tiny(prereg, items=2):
    d = json.loads(json.dumps(prereg))
    d.update(seed=999, items=items, chunk_size=items, chunks=1, calibration_toys=20)
    return d


@unittest.skipUnless(STUDY.is_dir() and PREREG.is_file() and HAVE_NP, "study record or NumPy/SciPy missing")
class StudyScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load()
        cls.prereg = json.loads(PREREG.read_text(encoding="utf-8"))

    def test_partial_runs_merge_to_the_one_run_result(self):
        p = tiny(self.prereg, items=2)
        whole = self.mod.run(p, 0, 2)
        a, b = self.mod.run(p, 0, 1), self.mod.run(p, 1, 2)
        self.assertEqual(set(whole), set(self.mod.empty(p)))
        self.assertFalse(any(k in ("seed", "mean", "median") or k.endswith(("_mean", "_median")) for k in whole))
        for k in whole:
            self.assertAlmostEqual(whole[k], a[k] + b[k], places=9, msg=k)
        for t in p["coverage_tests"]:
            self.assertEqual(whole[f"{t['name']}_runs"], 2)

    def synthetic(self, control_error=0.8, runs=None):
        p = self.prereg
        n = runs or p["items"]
        m = {}
        for t in p["coverage_tests"]:
            m.update({f"{t['name']}_runs": n, f"{t['name']}_failed": 0, f"{t['name']}_covered": int(0.68 * n)})
        for t in p["agreement_tests"]:
            m.update({f"{t['name']}_n": n, f"{t['name']}_failed": 0, f"{t['name']}_sum": 0.0,
                      f"{t['name']}_sumsq": 0.02 * (n - 1)})
        for t, e in [(t, 0.15) for t in p["bias_tests"]] + [(p["bias_control"], control_error)]:
            m.update({f"{t['name']}_n": n, f"{t['name']}_failed": 0, f"{t['name']}_sum": e * n,
                      f"{t['name']}_sumsq": n * e * e + 0.04 * (n - 1)})
        return m

    def test_verdict(self):
        self.assertEqual(self.mod.verdict(self.prereg, self.synthetic())["verdict"], "pass")
        self.assertEqual(self.mod.verdict(self.prereg, self.synthetic(control_error=0.1))["verdict"], "inconclusive")
        res = self.mod.verdict(self.prereg, self.synthetic(runs=100))
        self.assertEqual(res["verdict"], "inconclusive")
        low = self.synthetic()
        low["cov_E_c0_covered"] = int(0.6 * self.prereg["items"])
        self.assertEqual(self.mod.verdict(self.prereg, low)["verdict"], "fail")

    def test_missing_key_stops(self):
        for key in self.mod.REQUIRED_KEYS:
            p = dict(self.prereg)
            del p[key]
            with self.assertRaises(SystemExit):
                self.mod.check_prereg(p)

    def test_committed_preregistration(self):
        p = self.prereg
        C, d, m = p["coverage_level"], p["coverage_delta"], len(p["coverage_tests"])
        self.assertAlmostEqual(d, min(0.03, 0.3 * (1 - C)), places=12)
        z = NormalDist().inv_cdf(1 - p["family_alpha"] / m)
        self.assertGreaterEqual(p["items"], z * z * C * (1 - C) / d ** 2)
        self.assertLessEqual(math.sqrt(C * (1 - C) / p["items"]), p["binomial_error_max"])
        self.assertEqual(p["chunks"], math.ceil(p["items"] / p["chunk_size"]))
        self.assertEqual((m, len(p["agreement_tests"]), len(p["bias_tests"])),
                         (p["m_coverage"], p["m_agreement"], p["m_bias"]))
        for base in (p["seed"], p["seed"] + 1):
            self.assertTrue(202642000 <= base <= 202642999, base)


if __name__ == "__main__":
    unittest.main()
