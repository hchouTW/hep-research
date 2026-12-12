"""The MOD-7 bias and coverage study script (docs/dev/hep-statistics-plan/studies/MOD-7/abcd_bias_coverage.py,
development record; source repository only): fast-tier test of A9.6 tier 1.

- run at small N, with a seed OUTSIDE the study's stream (999), writes every count key; two partial runs merged by
  addition equal the one-run result (determinism and partition independence of the toy_seed streams);
- verdict runs on synthetic merged counts with every tolerance read from a machine-readable key (pass, the control
  rejected; inconclusive when the control's error is below its requirement or below the run count; fail on a low
  coverage), and a preregistration that lacks a key stops before any computation;
- the committed preregistration has every required key, its delta follows the section 7.1 formula, its toy count meets
  the section 7.1 and binomial-error minima for its m, and its seed lies in the MOD-7 range 202653000-202653999.
No coverage or bias outcome of the study is computed here. All inputs SYNTHETIC. Skipped when the development record
is not shipped (thin upload) or NumPy is missing.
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
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "MOD-7"
PREREG = STUDY / "abcd_bias_coverage.prereg.json"

try:
    import numpy  # noqa: F401
    HAVE_NP = True
except ImportError:
    HAVE_NP = False


def load():
    spec = importlib.util.spec_from_file_location("mod7_abcd_bias_coverage", STUDY / "abcd_bias_coverage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tiny(prereg, items=2):
    d = json.loads(json.dumps(prereg))
    d.update(seed=999, items=items, chunk_size=items, chunks=1)
    return d


@unittest.skipUnless(STUDY.is_dir() and PREREG.is_file() and HAVE_NP, "study record or NumPy missing")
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

    def synthetic(self, control_error=-0.35, runs=None):
        p = self.prereg
        n = runs or p["items"]
        m = {}
        for t in p["coverage_tests"]:
            m.update({f"{t['name']}_runs": n, f"{t['name']}_failed": 0, f"{t['name']}_covered": int(0.68 * n)})
        for t, e in [(t, -0.02) for t in p["bias_tests"]] + [(p["bias_control"], control_error)]:
            m.update({f"{t['name']}_n": n, f"{t['name']}_failed": 0, f"{t['name']}_sum": e * n,
                      f"{t['name']}_sumsq": n * e * e + 0.4 * (n - 1)})
        return m

    def test_verdict(self):
        res = self.mod.verdict(self.prereg, self.synthetic())
        self.assertEqual(res["verdict"], "pass")
        self.assertTrue(res["joint_bias_smaller_than_subtraction_A1"])
        self.assertEqual(self.mod.verdict(self.prereg, self.synthetic(control_error=-0.12))["verdict"], "inconclusive")
        self.assertEqual(self.mod.verdict(self.prereg, self.synthetic(runs=100))["verdict"], "inconclusive")
        low = self.synthetic()
        low["cov_A1_mu_covered"] = int(0.6 * self.prereg["items"])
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
        self.assertEqual((m, len(p["bias_tests"])), (p["m_coverage"], p["m_bias"]))
        self.assertTrue(202653000 <= p["seed"] <= 202653999, p["seed"])


STUDY2 = STUDY / "abcd_bias_coverage2.prereg.json"


def load2():
    spec = importlib.util.spec_from_file_location("mod7_abcd_bias_coverage2", STUDY / "abcd_bias_coverage2.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(STUDY.is_dir() and STUDY2.is_file() and HAVE_NP, "study record or NumPy missing")
class StudyScript2(StudyScript):
    """The same checks for abcd_bias_coverage2 (the preregistration after review r1), plus its families and pulls."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load2()
        cls.prereg = json.loads(STUDY2.read_text(encoding="utf-8"))

    def synthetic(self, control_error=-0.35, runs=None):
        m = super().synthetic(control_error, runs)
        n = runs or self.prereg["items"]
        for t in self.prereg["coverage_tests"]:
            m.update({f"{t['name']}_pull_n": n, f"{t['name']}_pull_sum": 0.0, f"{t['name']}_pull_sumsq": 1.0 * n})
        return m

    def test_verdict(self):
        super().test_verdict()
        res = self.mod.verdict(self.prereg, self.synthetic())
        self.assertEqual(res["m_coverage_families"], {"main": 6, "low-count": 2})
        low = self.synthetic()
        low["cov_Q_s_covered"] = int(0.6 * self.prereg["items"])
        self.assertEqual(self.mod.verdict(self.prereg, low)["verdict"], "fail")
        row = next(r for r in res["rows"]["coverage"] if r["test"] == "cov_L_mu")
        self.assertAlmostEqual(row["pull_sd"], 1.0, places=2)

    def test_committed_preregistration(self):
        p = self.prereg
        C, d = p["coverage_level"], p["coverage_delta"]
        self.assertAlmostEqual(d, min(0.03, 0.3 * (1 - C)), places=12)
        for fam in ("main", "low-count"):
            m = sum(1 for t in p["coverage_tests"] if t["family"] == fam)
            z = NormalDist().inv_cdf(1 - p["family_alpha"] / m)
            self.assertGreaterEqual(p["items"], z * z * C * (1 - C) / d ** 2)
        self.assertLessEqual(math.sqrt(C * (1 - C) / p["items"]), p["binomial_error_max"])
        self.assertEqual(p["chunks"], math.ceil(p["items"] / p["chunk_size"]))
        self.assertTrue(202653100 <= p["seed"] <= 202653999, p["seed"])
        old = json.loads(PREREG.read_text(encoding="utf-8"))
        self.assertNotEqual(p["seed"], old["seed"])


STUDY3 = STUDY / "abcd_bias_coverage3.prereg.json"


@unittest.skipUnless(STUDY.is_dir() and STUDY3.is_file() and HAVE_NP, "study record or NumPy missing")
class StudyScript3(StudyScript2):
    """abcd_bias_coverage3 (after review r2): the abcd_bias_coverage2 script and design, a new seed stream."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load2()
        cls.prereg = json.loads(STUDY3.read_text(encoding="utf-8"))

    def test_committed_preregistration(self):
        super().test_committed_preregistration()
        v2 = json.loads(STUDY2.read_text(encoding="utf-8"))
        self.assertNotIn(self.prereg["seed"], (v2["seed"], json.loads(PREREG.read_text(encoding="utf-8"))["seed"]))
        for key in ("configurations", "coverage_tests", "bias_tests", "bias_control", "items", "chunk_size",
                    "bias_tau_approx", "coverage_delta", "family_alpha", "max_failed_fraction"):
            self.assertEqual(self.prereg[key], v2[key], key)  # the same design


if __name__ == "__main__":
    unittest.main()
