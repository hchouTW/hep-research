"""hep-statistics DOM-5: the study scripts docs/dev/hep-statistics-plan/studies/DOM-5/yellin_coverage.py and the
follow-up yellin_coverage2.py (mechanics only: additive counts, chunk additivity and list concatenation, the
preregistered verdict rules on hand-made counts, the sampler, the reference construction against its exact empty-data
limit). Seeds 999 and 998, outside every study stream; no study outcome is computed here."""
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
_spec2 = importlib.util.spec_from_file_location("dom5_yellin_coverage2", STUDY / "yellin_coverage2.py")
Y2 = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(Y2)
PREREG2 = json.loads((STUDY / "yellin_coverage2.prereg.json").read_text(encoding="utf-8"))


def scratch2():
    p = copy.deepcopy(PREREG2)
    p["seed"], p["pl_seed"] = 999, 998
    p["configurations"] = [
        {"id": "A", "mu": 3.0, "b": 0.0, "items": 3, "tests": ["coverage:mg", "coverage:oi"]},
        {"id": "E", "mu": 0.0, "b": 10.0, "items": 2, "reference": True, "reference_toys": 200,
         "tests": ["median-not-below:mg", "median-not-below:oi"]},
        {"id": "F", "mu": 0.0, "b": 0.01, "items": 3, "reference": True, "reference_toys": 4000,
         "tests": ["agreement:mg", "agreement:oi"]}]
    p["items"], p["m"] = 8, 6
    p["merge_rules"] = {k: "concat" for cfg in p["configurations"] if cfg.get("reference") for k in Y2.list_keys(cfg)}
    return p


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
class ReferenceOracle(unittest.TestCase):
    def test_empty_data_reference_limit(self):
        """No events at b = 0.01: the exact limit of the reference construction is -ln(1 - cl) - b = 2.29259 (q_obs =
        2 mu; p(mu) = P(N >= 1 | mu + b) for toys). The toy-calibrated value scatters by sigma = sqrt(alpha (1 -
        alpha) / k) / |dp/dmu| = 3 / sqrt(k) at the crossing (dp/dmu = -alpha there): 4 sigma is allowed (k = 20000,
        seed 998, outside every study stream)."""
        import numpy as np
        p = scratch()
        p["pl_toys"] = 20000
        value = Y.Setup(p).reference_limit(np.array([]), 1, 0.01)
        exact = -math.log(1.0 - p["cl"]) - 0.01
        self.assertAlmostEqual(exact, 2.29259, places=5)
        self.assertLess(abs(value - exact), 4.0 * 3.0 / math.sqrt(p["pl_toys"]), value)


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


class FollowUpPrereg(unittest.TestCase):
    def test_committed_prereg_is_consistent_and_disjoint(self):
        Y2.check_prereg(PREREG2)
        self.assertEqual(PREREG2["chunks"] * PREREG2["chunk_size"], PREREG2["items"])
        self.assertEqual(PREREG2["m"], 12)
        old = {PREREG["seed"], PREREG["pl_seed"], Y.tool().CAL_SEED, 999, 998, 997, 996}
        self.assertFalse({PREREG2["seed"], PREREG2["pl_seed"]} & old)
        self.assertEqual([c["id"] for c in PREREG2["configurations"]], [c["id"] for c in PREREG["configurations"]])
        for follow_up, original in zip(PREREG2["configurations"], PREREG["configurations"]):   # the same 12 tests
            self.assertEqual({k: follow_up[k] for k in ("mu", "b", "items", "tests")},
                             {k: original[k] for k in ("mu", "b", "items", "tests")})

    def test_merge_rules_must_cover_the_lists(self):
        p = scratch2()
        p["merge_rules"].pop("F/pl/slopes")
        with self.assertRaises(SystemExit):
            Y2.check_prereg(p)


@unittest.skipUnless(HAVE_NUMPY, "NumPy")
class FollowUpMechanics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = scratch2()
        cls.setup = Y2.Setup(cls.p)
        cls.whole = Y2.run(cls.p, 0, 8, cls.setup)
        cls.parts = [Y2.run(cls.p, a, b, cls.setup) for a, b in ((0, 4), (4, 8))]

    def test_numbers_add_and_lists_concatenate_in_item_order(self):
        keys = set(Y2.empty(self.p))
        self.assertEqual(set(self.whole), keys)
        for k in keys:
            for part in self.parts:
                self.assertIn(k, part)
            if isinstance(self.whole[k], list):
                self.assertIn(k, self.p["merge_rules"])
                self.assertEqual(self.whole[k], self.parts[0][k] + self.parts[1][k], k)
            else:
                self.assertEqual(self.whole[k], sum(part[k] for part in self.parts), k)
        self.assertEqual(len(self.whole["F/pl/values"]), len(self.whole["F/pl/slopes"]))

    def test_reference_toys_per_configuration(self):
        self.assertEqual(len(self.setup.reference_point(1, 3, 10.0)), 200)
        self.assertEqual(len(self.setup.reference_point(2, 3, 0.01)), 4000)

    def test_empty_data_slope_is_alpha(self):
        """No events: p(mu) = P(N = 0 | mu + b) = e^-(mu + b), so the secant over [0.9 L, 1.1 L] is about alpha = 0.1
        (k = 4000: its noise is about sqrt(2 x 0.09 / 4000) / 0.46 = 0.015)."""
        limit, slope = self.setup.reference_limit_and_slope(self.setup.np.array([]), 2, 0.01)
        self.assertLess(abs(limit - 2.29259), 4 * 3 / math.sqrt(4000))
        self.assertLess(abs(slope - 0.1), 0.06)


class FollowUpVerdict(unittest.TestCase):
    def counts(self, pl_value=2.29, slopes=True):
        p = scratch2()
        for cfg in p["configurations"]:
            cfg["items"] = 1000
        p["items"] = 3000
        c = Y2.empty(p)
        for cid in ("A", "E", "F"):
            c[f"{cid}/items"] = 1000
        for meth in ("mg", "oi"):
            c[f"A/{meth}/covered"] = 905
        for meth, v in (("mg", 5.0), ("oi", 5.4), ("pl", 4.0)):
            c[f"E/{meth}/values"] = [v] * 1000
        c["E/pl/slopes"] = [0.2] * 1000 if slopes else []
        for meth, v in (("mg", 2.302585), ("oi", 2.35), ("pl", pl_value)):
            c[f"F/{meth}/values"] = [v] * 1000
        c["F/pl/slopes"] = [0.1] * 1000 if slopes else []
        return p, c

    def test_atom_uses_the_reference_calibration_error(self):
        """All F values equal (an atom): the order-statistic sigmas are 0 and sigma_comb is sigma_cal_ref =
        sqrt(alpha (1 - alpha) / k) / slope; with k = 400 it is 0.15 and the power condition fails
        ((2.865 + 1.2816) 0.15 = 0.62 > 0.1 x 2.29)."""
        p, c = self.counts()
        p["configurations"][2]["reference_toys"] = 400
        out = Y2.verdict(p, c)
        rows = {(r["configuration"], r["test"]): r for r in out["tests"]}
        f = rows[("F", "agreement:mg")]
        self.assertAlmostEqual(f["sigma_cal_ref"], 0.15, places=12)
        self.assertAlmostEqual(f["bounds"][0]["sigma_comb"], 0.15, places=12)
        self.assertEqual(f["yellin"]["sigma"], 0.0)
        self.assertFalse(f["power_condition_met"])
        self.assertEqual(f["outcome"], "underpowered")
        self.assertEqual(out["verdict"], "inconclusive")

    def test_large_difference_fails_and_no_slope_is_undecided(self):
        p, c = self.counts(pl_value=1.6)
        rows = {(r["configuration"], r["test"]): r for r in Y2.verdict(p, c)["tests"]}
        self.assertEqual(rows[("F", "agreement:mg")]["outcome"], "fail")
        p, c = self.counts(slopes=False)
        out = Y2.verdict(p, c)
        self.assertTrue(all(r["outcome"] == "undecided" for r in out["tests"] if r["configuration"] != "A"))

    def test_powered_pass_with_the_registered_toy_count(self):
        p, c = self.counts()
        p["configurations"][2]["reference_toys"] = 20000
        rows = {(r["configuration"], r["test"]): r for r in Y2.verdict(p, c)["tests"]}
        self.assertEqual(rows[("F", "agreement:mg")]["outcome"], "pass")
        self.assertEqual(rows[("F", "agreement:oi")]["outcome"], "pass")
        self.assertEqual(rows[("E", "median-not-below:mg")]["outcome"], "pass")


if __name__ == "__main__":
    unittest.main()
