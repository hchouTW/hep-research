"""The DOM-2 bias and coverage study script (docs/dev/hep-statistics-plan/studies/DOM-2/era_coverage.py, development
record; source repository only): fast-tier test of A9.6 tier 1.

- run at small N, with a seed OUTSIDE the study's stream (999), writes every count key and no key named seed, mean or
  median; two partial runs merged by addition equal the one-run result (partition independence of the toy_seed
  streams);
- verdict on synthetic merged counts, every tolerance read from a machine-readable key: pass; inconclusive when a
  control's error is below its requirement, when the coverage control does not undercover or when runs are missing;
  fail on a low coverage; a preregistration that lacks a key stops before any computation;
- the committed preregistration: every required key, delta by the section 7.1 formula, a toy count that meets the
  section 7.1 and binomial-error minima for its m, the shrinkage configuration's w2 <= 0.5 (the R1 DOM-2 control
  setting), the power conditions at sigma_comb = sigma_ref / sqrt(N), and the seed in the DOM-2 block (202666301).
No coverage or bias outcome of the study is computed here. All inputs SYNTHETIC. Skipped when the development record
is not shipped (thin upload).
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
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "DOM-2"
PREREG = STUDY / "era_coverage2.prereg.json"


def load():
    spec = importlib.util.spec_from_file_location("dom2_era_coverage", STUDY / "era_coverage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tiny(prereg, items=2):
    d = json.loads(json.dumps(prereg))
    d.update(seed=999, items=items, chunk_size=items, chunks=1)
    return d


@unittest.skipUnless(STUDY.is_dir() and PREREG.is_file(), "study record missing")
class StudyScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load()
        cls.prereg = json.loads(PREREG.read_text(encoding="utf-8"))
        cls.mod.check_prereg(cls.prereg)
        cls.cls = list(cls.prereg["cl"])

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

    def synthetic(self, coverage=None, naive=0.45, shift_bias=None, unshrunk_far=True, runs=None):
        p = self.prereg
        n = runs or p["items"]
        m = {}
        for t in p["coverage_tests"]:
            c = coverage if coverage is not None else t["cl"]
            m.update({f"{t['name']}_runs": n, f"{t['name']}_failed": 0, f"{t['name']}_covered": int(c * n)})
        t = p["coverage_control"]
        m.update({f"{t['name']}_runs": n, f"{t['name']}_failed": 0, f"{t['name']}_covered": int(naive * n)})
        for row in self.mod.bias_rows(p):
            c = {x["name"]: x for x in p["configurations"]}[row["configuration"]]
            if "shift" in c.get("generation", {}):
                w2, delta = self.mod.shrinkage_weight(c)
                e, sd = (w2 * delta if shift_bias is None else shift_bias), 0.0073
                if not unshrunk_far and row is p["bias_families"]["shrinkage"]["control"]:
                    e = 0.99 * delta
            else:
                e, sd = 0.0, self.mod.sigma_ref(c, self.cls)
            m.update({f"{row['name']}_n": n, f"{row['name']}_failed": 0, f"{row['name']}_sum": e * n,
                      f"{row['name']}_sumsq": n * e * e + sd * sd * (n - 1)})
        return m

    def test_verdict(self):
        res = self.mod.verdict(self.prereg, self.synthetic())
        self.assertEqual(res["verdict"], "pass", res["inconclusive_reasons"])
        self.assertTrue(all(r["rejected"] for r in res["rows"]["bias"] if r["control"]))
        self.assertEqual(self.mod.verdict(self.prereg, self.synthetic(coverage=0.60))["verdict"], "fail")
        self.assertEqual(self.mod.verdict(self.prereg, self.synthetic(naive=0.68))["verdict"], "inconclusive")
        self.assertEqual(self.mod.verdict(self.prereg, self.synthetic(runs=100))["verdict"], "inconclusive")
        # an unshrunk bias: the shrinkage test fails (and the unshrunk control is then not rejected)
        c = {x["name"]: x for x in self.prereg["configurations"]}["S"]
        w2, delta = self.mod.shrinkage_weight(c)
        res = self.mod.verdict(self.prereg, self.synthetic(shift_bias=delta))
        self.assertNotEqual(res["verdict"], "pass")
        self.assertFalse(next(r for r in res["rows"]["bias"] if r["test"] == "shrink-S")["pass"])

    def test_a_missing_key_stops_before_any_computation(self):
        for key in self.mod.REQUIRED_KEYS:
            d = dict(self.prereg)
            d.pop(key)
            with self.assertRaises(SystemExit, msg=key):
                self.mod.check_prereg(d)

    def test_committed_preregistration(self):
        p = self.prereg
        self.assertEqual(p["seed"], 202666301)
        self.assertEqual(p["chunks"], math.ceil(p["items"] / p["chunk_size"]))
        a, beta, n = p["family_alpha"], p["beta"], p["items"]
        z = NormalDist().inv_cdf(1 - a / len(p["coverage_tests"]))
        for t in p["coverage_tests"]:
            C = t["cl"]
            self.assertAlmostEqual(t["delta"], min(0.03, 0.3 * (1 - C)), places=12)
            self.assertGreaterEqual(n, z * z * C * (1 - C) / t["delta"] ** 2)
            self.assertLessEqual(math.sqrt(C * (1 - C) / n), p["binomial_error_max"])
        zb = NormalDist().inv_cdf(1 - a / (2 * len(p["bias_families"]["unbiased"]["tests"])))
        self.assertLessEqual((zb + NormalDist().inv_cdf(1 - beta)) / math.sqrt(n), p["bias_tau_ref"])
        c = {x["name"]: x for x in p["configurations"]}["S"]
        w2, _ = self.mod.shrinkage_weight(c)
        self.assertLessEqual(w2, 0.5)


if __name__ == "__main__":
    unittest.main()
