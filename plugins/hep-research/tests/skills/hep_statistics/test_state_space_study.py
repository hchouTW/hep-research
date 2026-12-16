"""The DOM-3 calibration study script (docs/dev/hep-statistics-plan/studies/DOM-3/state_space_calibration.py,
development record; source repository only): fast-tier test of A9.6 tier 1.

- run at small N, with seeds OUTSIDE the study's streams (999, 998) and 9 inner toys, writes every count key and no key
  named seed, mean or median; two partial runs merged by addition equal the one-run result (partition independence of
  the toy_seed streams);
- verdict on synthetic merged counts, every tolerance read from a machine-readable key: pass; fail on a low coverage, a
  size off alpha or a pile-up at 1/2; inconclusive when runs are missing or too many runs failed; the reported rows
  never change the verdict; a preregistration that lacks a key stops before any computation;
- the committed preregistration: every required key, delta by the section 7.1 formula, a toy count that meets the
  section 7.1, binomial-error and power minima for its m, (inner_toys + 1) alpha an integer, and the seeds in the DOM-3
  block (202669001, 202669002).
No coverage, size or pile-up outcome of the study is computed here. All inputs SYNTHETIC. Skipped when the development
record is not shipped (thin upload).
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
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "DOM-3"
PREREG = STUDY / "state_space_calibration.prereg.json"


def load():
    spec = importlib.util.spec_from_file_location("dom3_state_space_calibration", STUDY / "state_space_calibration.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tiny(prereg, items=2):
    d = json.loads(json.dumps(prereg))
    d.update(seed=999, inner_seed=998, inner_toys=9, items=items, chunk_size=items, chunks=1)
    return d


@unittest.skipUnless(STUDY.is_dir() and PREREG.is_file(), "study record missing")
class StudyScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load()
        cls.prereg = json.loads(PREREG.read_text(encoding="utf-8"))
        cls.mod.check_prereg(cls.prereg)

    def test_partial_runs_merge_to_the_one_run_result(self):
        p = tiny(self.prereg)
        whole = self.mod.run(p, 0, 2)
        a, b = self.mod.run(p, 0, 1), self.mod.run(p, 1, 2)
        self.assertEqual(set(whole), set(self.mod.empty(p)))
        self.assertFalse(any(k in ("seed", "mean", "median") or k.endswith(("_mean", "_median")) for k in whole))
        for k in whole:
            self.assertEqual(whole[k], a[k] + b[k], k)
        for name in self.mod.rows(p):
            self.assertEqual(whole[f"{name}_runs"], 2, name)

    def passing(self):
        """Synthetic merged counts that pass every judged row."""
        p = self.prereg
        n = p["items"]
        m = {k: 0 for k in self.mod.empty(p)}
        for name in self.mod.rows(p):
            m[f"{name}_runs"] = n
        for t in p["coverage_tests"] + p["coverage_reported"]:
            m[f"{t['name']}_covered"] = round(t["cl"] * n)
        for t in p["size_tests"]:
            m[f"{t['name']}_rejected"] = round(t["alpha"] * n)
        m[f"{p['mixture_test']['name']}_at_zero"] = round(0.65 * n)
        return m

    def test_verdict_pass_fail_and_inconclusive(self):
        p = self.prereg
        n = p["items"]
        good = self.passing()
        self.assertEqual(self.mod.verdict(p, good)["verdict"], "pass")
        c1 = p["coverage_tests"][0]
        low = dict(good, **{f"{c1['name']}_covered": math.floor((c1["cl"] - c1["delta"]) * n) - 1})
        self.assertEqual(self.mod.verdict(p, low)["verdict"], "fail")
        s1 = next(t for t in p["size_tests"] if t["judged"])
        big = dict(good, **{f"{s1['name']}_rejected": round(2 * s1["alpha"] * n)})
        self.assertEqual(self.mod.verdict(p, big)["verdict"], "fail")
        half = dict(good, **{f"{p['mixture_test']['name']}_at_zero": n // 2})
        self.assertEqual(self.mod.verdict(p, half)["verdict"], "fail")
        missing = dict(good, **{f"{c1['name']}_runs": n - 1})
        self.assertEqual(self.mod.verdict(p, missing)["verdict"], "inconclusive")
        failed = dict(good, **{f"{s1['name']}_failed": int(p["max_failed_fraction"] * n) + 1})
        self.assertEqual(self.mod.verdict(p, failed)["verdict"], "inconclusive")
        # a reported row never changes the verdict
        rep = p["coverage_reported"][0]["name"]
        self.assertEqual(self.mod.verdict(p, dict(good, **{f"{rep}_covered": 0}))["verdict"], "pass")
        rep = next(t for t in p["size_tests"] if not t["judged"])["name"]
        self.assertEqual(self.mod.verdict(p, dict(good, **{f"{rep}_rejected": n}))["verdict"], "pass")

    def test_missing_key_stops(self):
        p = dict(self.prereg)
        del p["size_power_tolerance"]
        with self.assertRaises(SystemExit):
            self.mod.run(p, 0, 1)
        with self.assertRaises(SystemExit):
            self.mod.verdict(p, self.passing())

    def test_committed_preregistration(self):
        p = self.prereg
        a, n = p["family_alpha"], p["items"]
        self.assertEqual((p["seed"], p["inner_seed"]), (202669001, 202669002))
        self.assertEqual(p["chunks"] * p["chunk_size"], n)
        self.assertFalse("TBD" in json.dumps(p), "a placeholder is left in the preregistration")
        m = len(p["coverage_tests"])
        self.assertEqual(p["m"]["coverage"], m)
        z = NormalDist().inv_cdf(1 - a / m)
        for t in p["coverage_tests"] + p["coverage_reported"]:
            c = t["cl"]
            self.assertAlmostEqual(t["delta"], min(0.03, 0.3 * (1 - c)), places=12)
        for t in p["coverage_tests"]:
            c = t["cl"]
            self.assertGreaterEqual(n, z * z * c * (1 - c) / t["delta"] ** 2)
            self.assertLessEqual(math.sqrt(c * (1 - c) / n), p["binomial_error_max"])
        judged = [t for t in p["size_tests"] if t["judged"]]
        self.assertEqual(p["m"]["size"], len(judged))
        zs = NormalDist().inv_cdf(1 - a / (2 * len(judged)))
        zb = NormalDist().inv_cdf(1 - p["beta"])
        for t in p["size_tests"]:
            k = (p["inner_toys"] + 1) * t["alpha"]
            self.assertAlmostEqual(k, round(k), places=9)
        for t in judged:
            self.assertLessEqual((zs + zb) * math.sqrt(t["alpha"] * (1 - t["alpha"]) / n), p["size_power_tolerance"])
        self.assertLessEqual(p["size_power_tolerance"], 0.01)


if __name__ == "__main__":
    unittest.main()
