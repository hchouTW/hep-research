"""hep-statistics FUP4-DOM8: the study script docs/dev/hep-statistics-plan/studies/FUP4-DOM8/limit_coverage.py at
small N (A9.6 fast tier): runs on copies of the preregistration with seeds outside the study's streams (999xxx), the
grid independence the item relies on (the test at g_true alone equals the grid row of interference_interval),
partition independence, the verdict on synthetic counts and the committed preregistration's derivations. These tests
never claim the acceptance criterion (the study does, as Slurm jobs)."""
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

STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "FUP4-DOM8"
PREREG = json.loads((STUDY / "limit_coverage.prereg.json").read_text(encoding="utf-8"))
_spec = importlib.util.spec_from_file_location("fup4_dom8_limit_coverage", STUDY / "limit_coverage.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def smoke_prereg(names=("S_gp05", "I_gm2"), toys=2, inner=20):
    """A copy with two configurations, few toys and seeds 999101-999301 (outside every study stream)."""
    p = copy.deepcopy(PREREG)
    p["configurations"] = [c for c in p["configurations"] if c["name"] in names]
    p.update(toys_per_configuration=toys, items=toys * len(p["configurations"]), inner_toys=inner,
             seed_outer=999101, seed_fc=999201, seed_cls=999301)
    return p


def add(a, b):
    return {k: a[k] + b[k] for k in a}


@unittest.skipUnless(HAVE_NUMPY, "the tool's interval constructions need NumPy and SciPy")
class Runs(unittest.TestCase):
    def test_partition_independence_and_keys(self):
        p = smoke_prereg()
        whole = S.run(p, 0, 4)
        self.assertEqual(whole, add(S.run(p, 0, 1), S.run(p, 1, 4)))
        self.assertEqual(set(whole), set(S.empty(p)))
        self.assertFalse([k for k in whole if any(w in k for w in ("seed", "mean", "median"))])
        for c in p["configurations"]:
            self.assertEqual(whole[f"{c['name']}_toys"], 2)
            for meth in ("fc", "cls"):
                self.assertLessEqual(whole[f"{c['name']}_{meth}_covered"], 2)

    def test_toy_major_order(self):
        p = smoke_prereg()
        one = S.run(p, 0, 1)
        first = p["configurations"][0]["name"]
        self.assertEqual(one[f"{first}_toys"], 1)
        self.assertEqual(sum(v for k, v in one.items() if k.endswith("_toys")), 1)

    def test_test_at_g_true_is_the_grid_row(self):
        """neyman_grid and cls_scan seed every grid value alike: the row at g_true from [g_true] alone equals the
        row at g_true of a grid that holds other values (the call interference_interval makes)."""
        from core.stats import intervals as iv
        tool = S._tool()
        p = smoke_prereg()
        c = next(x for x in p["configurations"] if x["name"] == "S_gp05")
        case = p["cases"][c["case"]]
        observed = [int(round(v)) for v in S.expected(case, c["g_true"], 0.0)]
        spec = tool.load_interference(S.tool_input(case, observed), False)
        _m, _r, prob = tool._bind(spec, spec["points"][0], p["ensemble"])
        g = c["g_true"]
        alone = iv.neyman_grid(prob, "feldman-cousins", 0.95, [g], 30, 999401, p["ensemble"])["rows"][0]
        grid = iv.neyman_grid(prob, "feldman-cousins", 0.95, [0.0, g, 1.5], 30, 999401, p["ensemble"])["rows"][1]
        self.assertEqual(alone["tests"]["two-sided"]["k"], grid["tests"]["two-sided"]["k"])
        self.assertEqual(alone["accepted"], grid["accepted"])
        ca = iv.cls_scan(prob, tool._TwoSided(), 0.95, [g], 30, 999402, p["ensemble"])["rows"][0]
        cg = iv.cls_scan(prob, tool._TwoSided(), 0.95, [0.0, g, 1.5], 30, 999402, p["ensemble"])["rows"][1]
        self.assertEqual((ca["k_sb"], ca["k_b"], ca["cls"]), (cg["k_sb"], cg["k_b"], cg["cls"]))

    def test_positivity_exclusion_counts_not_covering(self):
        """g_true inside the toy's excluded g interval: counted on its own, not covering for both methods."""
        from unittest import mock
        p = smoke_prereg(names=("I_g0",), toys=1)
        p["configurations"][0]["g_true"] = 2.0          # inside case I's excluded (1.518, 3.482)
        with mock.patch.object(S, "expected", lambda case, g, theta: S.shapes(case)[0]):
            out = S.run(p, 0, 1)
        self.assertEqual((out["I_g0_excluded_by_positivity"], out["I_g0_fc_covered"], out["I_g0_cls_covered"]),
                         (1, 0, 0))

    def test_theta_true_must_be_zero(self):
        with self.assertRaises(ValueError):
            S.expected(PREREG["cases"]["A"], 0.0, 1.0)


def counts(p, cover):
    """Synthetic merged counts: cover[name] = (fc_covered, cls_covered) of toys_per_configuration."""
    out = S.empty(p)
    for c in p["configurations"]:
        nm = c["name"]
        out[f"{nm}_toys"] = p["toys_per_configuration"]
        out[f"{nm}_fc_covered"], out[f"{nm}_cls_covered"] = cover.get(nm, (None, None))
    return out


class Verdict(unittest.TestCase):
    def setUp(self):
        self.p = PREREG
        self.n = PREREG["toys_per_configuration"]
        self.names = [c["name"] for c in PREREG["configurations"]]

    def base(self, fc=0.95, cls=0.97):
        return {nm: (round(fc * self.n), round(cls * self.n)) for nm in self.names}

    def test_pass(self):
        self.assertEqual(S.verdict(self.p, counts(self.p, self.base()))["verdict"], "PASS")

    def test_cls_over_coverage_is_not_tested(self):
        self.assertEqual(S.verdict(self.p, counts(self.p, self.base(cls=1.0)))["verdict"], "PASS")

    def test_under_coverage_fails_either_method(self):
        thr = 0.95 - S.delta(0.95)
        for meth in (0, 1):
            cov = self.base()
            low = int(thr * self.n) - 1
            cov[self.names[3]] = (low, cov[self.names[3]][1]) if meth == 0 else (cov[self.names[3]][0], low)
            res = S.verdict(self.p, counts(self.p, cov))
            self.assertEqual(res["verdict"], "FAIL-coverage")
            self.assertEqual(res["under_coverage"], [f"{self.names[3]}/{('fc', 'cls')[meth]}"])

    def test_under_coverage_from_incomplete_runs(self):
        """Runs without an estimate count as not covering (ruling (a)); when the complete runs cover, the
        under-coverage is classed incompleteness (FAIL-incomplete), else coverage (FAIL-coverage)."""
        nm = self.names[3]
        c = counts(self.p, self.base())
        c[f"{nm}_fc_incomplete"] = 300
        c[f"{nm}_fc_covered"] = round(0.95 * (self.n - 300))
        res = S.verdict(self.p, c)
        self.assertEqual(res["verdict"], "FAIL-incomplete")
        self.assertEqual(res["under_by_incompleteness"], [f"{nm}/fc"])
        row = next(r for r in res["rows"] if r["configuration"] == nm)
        self.assertEqual(row["fc"]["complete_runs"], self.n - 300)
        c[f"{nm}_fc_covered"] = round(0.90 * (self.n - 300))
        self.assertEqual(S.verdict(self.p, c)["verdict"], "FAIL-coverage")
        c = counts(self.p, self.base())
        c[f"{nm}_cls_unresolved"] = 300
        c[f"{nm}_cls_covered"] = round(0.96 * (self.n - 300))
        self.assertEqual(S.verdict(self.p, c)["under_by_incompleteness"], [f"{nm}/cls"])

    def test_threshold_is_inclusive(self):
        cov = self.base()
        k = math.ceil((0.95 - S.delta(0.95)) * self.n - 1e-9)
        cov[self.names[0]] = (k, cov[self.names[0]][1])
        self.assertEqual(S.verdict(self.p, counts(self.p, cov))["verdict"], "PASS")

    def test_fc_over_coverage_is_reported(self):
        cov = self.base()
        cov[self.names[0]] = (int(0.99 * self.n), cov[self.names[0]][1])
        res = S.verdict(self.p, counts(self.p, cov))
        self.assertEqual(res["verdict"], "PASS-FC-over-covers")
        self.assertEqual(res["fc_over_coverage"], [f"{self.names[0]}/fc"])

    def test_incomplete_merge_is_inconclusive(self):
        c = counts(self.p, self.base())
        c[f"{self.names[0]}_toys"] -= 1
        self.assertEqual(S.verdict(self.p, c)["verdict"], "inconclusive")


@unittest.skipUnless(HAVE_NUMPY, "the regime derivation binds the tool's model (NumPy)")
class Preregistration(unittest.TestCase):
    def test_sizing_and_items(self):
        sz = S.sizing(PREREG)
        ref = PREREG["derived"]["sizing"]
        self.assertEqual(set(sz), set(ref))
        for key, value in ref.items():
            if isinstance(value, float):     # the last digit of the normal quantiles depends on the platform's libm
                self.assertAlmostEqual(sz[key], value, delta=1e-12 * abs(value), msg=key)
            else:
                self.assertEqual(sz[key], value, msg=key)
        self.assertGreaterEqual(PREREG["toys_per_configuration"], sz["n_min"])
        self.assertEqual(PREREG["items"], len(PREREG["configurations"]) * PREREG["toys_per_configuration"])
        self.assertEqual(PREREG["items"] % PREREG["chunk_size"], 0)

    def test_truths_follow_their_rules(self):
        vals = S.truth_rule_values(PREREG)
        for c in PREREG["configurations"]:
            self.assertAlmostEqual(c["g_true"], vals[c["name"]], delta=1e-9, msg=c["name"])
            self.assertEqual(c["theta_true"], 0.0)

    def test_derived_regimes(self):
        d = S.derive(PREREG)
        for name, case in d["cases"].items():
            ref = PREREG["derived"]["cases"][name]
            for key in ("sigma_g", "sigma_h", "kappa"):
                self.assertAlmostEqual(case[key], ref[key], delta=1e-9 * max(1.0, abs(ref[key])))
            self.assertEqual(case["interference_dominated"], ref["interference_dominated"])
        self.assertTrue(d["cases"]["I"]["interference_dominated"])
        self.assertFalse(d["cases"]["S"]["interference_dominated"])
        signs = {c["case"]: set() for c in PREREG["configurations"]}
        for c in PREREG["configurations"]:
            signs[c["case"]].add((c["g_true"] > 0) - (c["g_true"] < 0))
        self.assertEqual(signs["I"], {-1, 0, 1})
        self.assertEqual(signs["S"], {-1, 0, 1})

    def test_seed_bases(self):
        k = len(PREREG["configurations"])
        bases = [PREREG[x] + i for x in ("seed_outer", "seed_fc", "seed_cls") for i in range(k)]
        self.assertEqual(len(set(bases)), 3 * k)
        lo, hi = PREREG["seed_range"]
        self.assertTrue(all(lo <= b <= hi for b in bases))


if __name__ == "__main__":
    unittest.main()
