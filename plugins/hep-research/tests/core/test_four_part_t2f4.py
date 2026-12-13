"""hep-statistics T2-F4: default-tier tests of the look-elsewhere study code (docs/dev/hep-statistics-plan/studies/
T2-F4, development records; the studies themselves are preregistered Slurm studies, A9.6). Small N with seeds
202663901-202663999, never a study stream: determinism, two partial runs merging to one run, every key in every chunk,
the verdict rules on hand-made counts, and the study's Gross-Vitells formula equal to the tool's own output. These
tests never claim the acceptance criterion."""
import copy
import importlib
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "T2-F4"

try:
    import numpy  # noqa: F401
    HAVE_NP = True
except ImportError:
    HAVE_NP = False


def add(a, b):
    if isinstance(a, dict):
        return {k: add(a[k], b[k]) for k in a}
    if isinstance(a, list):
        return [add(x, y) for x, y in zip(a, b)]
    return a + b


@unittest.skipUnless(HAVE_NP and STUDY.is_dir(), "NumPy or the development records are absent")
class LookElsewhereStudyCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(STUDY))
        cls.common = importlib.import_module("lee_study_common")
        cls.brute_pre = json.loads((STUDY / "brute_size.prereg.json").read_text(encoding="utf-8"))
        cls.gv_pre = json.loads((STUDY / "gv_approx.prereg.json").read_text(encoding="utf-8"))

    def small_brute(self):
        pre = copy.deepcopy(self.brute_pre)
        pre.update(runs_per_configuration=3, items=9, inner_toys=200, seed=202663901)
        return pre

    def small_gv(self):
        pre = copy.deepcopy(self.gv_pre)
        pre.update(items=150, toys_per_configuration=150, seed=202663911)
        return pre

    def test_brute_partial_runs_merge_to_one_run(self):
        pre, c = self.small_brute(), self.common
        whole = c.brute_run(pre, 0, 9)
        self.assertEqual(whole, c.brute_run(pre, 0, 9))
        self.assertEqual(add(c.brute_run(pre, 0, 4), c.brute_run(pre, 4, 9)), whole)
        for conf in pre["configurations"]:
            cell = whole[conf["name"]]
            self.assertEqual(sorted(cell), sorted(c.brute_keys(pre)))
            self.assertEqual(cell["runs"], 3)
            self.assertEqual(cell["ok"], 3)
        self.assertEqual(whole["lowcount"]["low_count_warned"], 3)
        self.assertEqual(whole["narrow"]["low_count_warned"], 0)

    def test_gv_partial_runs_merge_to_one_run(self):
        pre, c = self.small_gv(), self.common
        whole = c.gv_run(pre, 0, 150, batch=40)
        self.assertEqual(add(c.gv_run(pre, 0, 70), c.gv_run(pre, 70, 150)), whole)
        for conf in pre["configurations"]:
            cell = whole[conf["name"]]
            self.assertEqual(cell["toys"], 150)
            self.assertEqual(cell["count_ge"][0], 150)          # qmax >= 0 always
            self.assertEqual(cell["nu_ge_sum"][0], cell["nu_sum"])
            self.assertEqual(len(cell["count_ge"]), pre["level_grid"]["count"])
            self.assertTrue(all(a >= b for a, b in zip(cell["count_ge"], cell["count_ge"][1:])))

    def test_brute_verdict_rule(self):
        pre, c = self.small_brute(), self.common
        merged = c.brute_empty(pre)
        for conf in pre["configurations"]:
            merged[conf["name"]].update(runs=3, ok=3)
        merged["narrow"]["local_rej_a01"] = 1          # 1/3 > 0.013: control rejected
        self.assertEqual(c.brute_verdict(pre, merged)["verdict"], "pass")
        merged["wide"]["global_rej_a01"] = 1           # 1/3 > 0.013
        self.assertEqual(c.brute_verdict(pre, merged)["verdict"], "fail")
        merged["wide"]["global_rej_a01"] = 0
        merged["narrow"]["local_rej_a01"] = 0
        self.assertEqual(c.brute_verdict(pre, merged)["verdict"], "fail")  # control not rejected
        merged["lowcount"]["runs"] = 2
        self.assertEqual(c.brute_verdict(pre, merged)["verdict"], "inconclusive")
        self.assertAlmostEqual(c.size_delta(0.01), 0.003)
        self.assertEqual(c.size_toy_count(0.01, 6), self.brute_pre["runs_per_configuration"])

    def test_brute_tally_counts_failures_as_rejections(self):
        pre, c = self.small_brute(), self.common
        cell = c.brute_empty(pre)["narrow"]
        c.brute_tally(cell, pre, 2, {})
        c.brute_tally(cell, pre, 0, {"global": {"global_p": None, "global_p_upper_95": 0.01}, "max": {"local_p": 0.3}})
        c.brute_tally(cell, pre, 0, {"global": {"global_p": 0.02}, "max": {"local_p": 0.004}})
        self.assertEqual((cell["runs"], cell["rejected"], cell["p_missing"], cell["no_exceedance"]), (3, 1, 1, 1))
        self.assertEqual((cell["global_rej_a05"], cell["global_rej_a01"]), (3, 2))
        self.assertEqual((cell["local_rej_a05"], cell["local_rej_a01"]), (2, 2))

    def test_gv_verdict_on_constructed_counts(self):
        """Counts built so that the brute p equals the formula's p at every grid level: every comparison has
        relative difference about 0 and the local-p control is rejected."""
        pre, c = copy.deepcopy(self.gv_pre), self.common
        levels, n = c.level_grid(pre), 10 ** 7
        merged = {}
        for conf, nu_avg in zip(pre["configurations"], (2.0, 0.8)):
            ge = [min(n, round(n * c.gv_p(nu_avg, float(g), 1.0))) for g in levels]
            merged[conf["name"]] = {"toys": n, "nu_sum": round(nu_avg * n), "nu2_sum": round((nu_avg + nu_avg ** 2) * n),
                                    "count_ge": ge, "nu_ge_sum": [round(nu_avg * k) for k in ge]}
        pre["toys_per_configuration"] = n
        res = c.gv_verdict(pre, merged)
        self.assertEqual(res["verdict"], "pass", res)
        for row in res["comparisons"]:
            self.assertLess(abs(row["relative_difference"]), 1e-3)
            self.assertLessEqual(row["p_gv"], row["target_p"])
        self.assertTrue(res["negative_control"]["rejected"])
        self.assertGreater(res["negative_control"]["trials_factor"], 3)
        merged["wide"]["count_ge"] = [round(k / 2) for k in merged["wide"]["count_ge"]]  # formula 2x too high
        self.assertEqual(c.gv_verdict(pre, merged)["verdict"], "fail")
        merged["wide"]["toys"] -= 1
        self.assertEqual(c.gv_verdict(pre, merged)["verdict"], "inconclusive")

    def test_study_formula_is_the_tools(self):
        c = self.common
        le = c.le
        conf = {"width": 3.0, "background": 50.0}
        obs = [50] * 50
        for i, extra in ((24, 9), (25, 12), (26, 8)):
            obs[i] += extra
        b, n, grid, t, param = le.load(c.scan_doc(conf, obs))
        res = le.gross_vitells(b, n, grid, t, param, 200, 202663921, 1.0)
        g = res["global"]
        self.assertNotIn("note", g)
        self.assertAlmostEqual(c.gv_p(g["mean_upcrossings"], res["max"]["q0"], 1.0), g["global_p"], places=12)
        self.assertAlmostEqual(c.phi_bar(math.sqrt(res["max"]["q0"])), g["local_p"], places=12)


if __name__ == "__main__":
    unittest.main()
