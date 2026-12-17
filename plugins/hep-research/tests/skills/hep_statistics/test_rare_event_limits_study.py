"""hep-statistics DOM-5: the study script docs/dev/hep-statistics-plan/studies/DOM-5/yellin_coverage.py (mechanics
only: additive counts, chunk additivity, the preregistered verdict rules on hand-made counts, the sampler). Seeds 999
and 998, outside every study stream; no study outcome is computed here."""
import copy
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "DOM-5"

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def load():
    spec = importlib.util.spec_from_file_location("dom5_yellin_coverage", STUDY / "yellin_coverage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


Y = load()
PREREG = json.loads((STUDY / "yellin_coverage.prereg.json").read_text(encoding="utf-8"))


def scratch():
    p = copy.deepcopy(PREREG)
    p["seed"], p["pl_seed"], p["pl_toys"] = 999, 998, 200
    p["configurations"] = [
        {"id": "A", "mu": 3.0, "b": 0.0, "items": 3, "tests": ["coverage:mg", "coverage:oi"]},
        {"id": "E", "mu": 0.0, "b": 10.0, "items": 2, "reference": True,
         "tests": ["median-not-below:mg", "median-not-below:oi"]}]
    p["items"], p["m"] = 5, 4
    return p


class Prereg(unittest.TestCase):
    def test_committed_prereg_is_consistent(self):
        Y.check_prereg(PREREG)
        self.assertEqual(PREREG["chunks"] * PREREG["chunk_size"], PREREG["items"])
        self.assertNotIn(999, (PREREG["seed"], PREREG["pl_seed"]))
        R = Y.tool()
        self.assertNotIn(R.CAL_SEED, (PREREG["seed"], PREREG["pl_seed"]))

    def test_bad_prereg_refused(self):
        p = scratch()
        p["m"] = 7
        with self.assertRaises(SystemExit):
            Y.check_prereg(p)
        p = scratch()
        del p["criteria"]
        with self.assertRaises(SystemExit):
            Y.check_prereg(p)


@unittest.skipUnless(HAVE_NUMPY, "NumPy")
class RunMechanics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = scratch()
        cls.setup = Y.Setup(cls.p)
        cls.whole = Y.run(cls.p, 0, 5, cls.setup)
        cls.parts = [Y.run(cls.p, a, b, cls.setup) for a, b in ((0, 2), (2, 5))]

    def test_every_key_in_every_chunk_and_additive(self):
        keys = set(Y.empty(self.p))
        self.assertEqual(set(self.whole), keys)
        for part in self.parts:
            self.assertEqual(set(part), keys)
        for k in keys:
            self.assertEqual(self.whole[k], sum(part[k] for part in self.parts), k)
            self.assertIsInstance(self.whole[k], int)
            self.assertFalse(any(w in k for w in ("seed", "median", "mean")), k)

    def test_counts_are_complete(self):
        w = self.whole
        self.assertEqual(w["A/items"], 3)
        self.assertEqual(w["E/items"], 2)
        for meth in ("mg", "oi", "pl"):
            binned = sum(v for k, v in w.items() if k.startswith(f"E/{meth}/bin_"))
            self.assertEqual(binned + w[f"E/{meth}/noest"] + w.get(f"E/{meth}/below", 0), 2, meth)
        self.assertFalse(any(k.startswith("A/") and "/bin_" in k for k in w))

    def test_sampler_follows_the_spectrum(self):
        rng = self.setup.np.random.default_rng(999)
        x = self.setup.sample_signal(rng, 40000)
        self.assertTrue(((x >= 0) & (x <= 10)).all())
        for e in (1.0, 3.0, 6.0):
            p = float((x < e).mean())
            self.assertLess(abs(p - self.setup.spec.cdf(e)), 0.01, e)

    def test_reference_q_is_zero_above_the_best_fit(self):
        np = self.setup.np
        w = np.array([[5.0, 5.0, 5.0, 0.0]])
        self.assertEqual(float(self.setup._q_many(w, 0.5)[0]), 0.0)
        self.assertGreater(float(self.setup._q_many(w, 20.0)[0]), 0.0)


class VerdictRules(unittest.TestCase):
    def counts(self, covered, noest=0):
        p = scratch()
        c = Y.empty(p)
        c["A/items"] = c["E/items"] = 1000
        p["configurations"][0]["items"], p["configurations"][1]["items"] = 1000, 1000
        p["items"] = 2000
        for meth in ("mg", "oi"):
            c[f"A/{meth}/covered"] = covered
            c[f"A/{meth}/noest"] = noest
        for meth, centre in (("mg", 5.0), ("oi", 5.4), ("pl", 4.0)):
            c[f"E/{meth}/bin_{int(centre / p['bin_width']):04d}"] = 1000
        return p, c

    def test_pass(self):
        p, c = self.counts(905)
        self.assertEqual(Y.verdict(p, c)["verdict"], "pass")

    def test_undercoverage_fails_and_noest_does_not_cover(self):
        p, c = self.counts(850)
        self.assertEqual(Y.verdict(p, c)["verdict"], "fail")
        p, c = self.counts(895, noest=0)
        rows = {r["test"]: r for r in Y.verdict(p, c)["tests"]}
        self.assertAlmostEqual(rows["coverage:mg"]["coverage"], 0.895)
        p, c = self.counts(895, noest=5)
        self.assertEqual(Y.verdict(p, c)["tests"][0]["n"], 1000)

    def test_too_many_failures_is_inconclusive(self):
        p, c = self.counts(905, noest=20)
        self.assertEqual(Y.verdict(p, c)["verdict"], "inconclusive")

    def test_median_below_reference_fails(self):
        p, c = self.counts(905)
        w = p["bin_width"]
        c[f"E/mg/bin_{int(5.0 / w):04d}"] = 0
        c[f"E/mg/bin_{int(2.0 / w):04d}"] = 1000
        out = Y.verdict(p, c)
        self.assertEqual(out["verdict"], "fail")
        self.assertTrue(math.isfinite(out["tests"][-2]["yellin"]["value"]))


if __name__ == "__main__":
    unittest.main()
