"""examples/modulation-series-fit/closure.py (cr-flux-fits T1): the committed closure design (period grid from the H1
records, masks, fixed LIS convention, tau sets, start away from the truth), a chunk on a few periods, the chunking
invariance of toys, and the T1-1 summary rules."""
import importlib.util
import math
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
DRIVER = PLUGIN / "examples" / "modulation-series-fit" / "closure.py"

try:
    import numpy  # noqa: F401
    spec = importlib.util.spec_from_file_location("t1_closure", DRIVER)
    closure = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(closure)
except ImportError:  # pragma: no cover
    closure = None

FEW = {"br2470", "br2471", "br2474", "br2526", "br2577"}


@unittest.skipIf(closure is None, "needs NumPy and SciPy")
class ClosureDesign(unittest.TestCase):
    def test_grid_masks_and_sets(self):
        rot = closure.rotations(PLUGIN)
        self.assertEqual(len(rot), 149)                         # >= 100 periods (T1-1)
        cfg = closure.config(PLUGIN, 675.0, n=1)
        self.assertEqual(len(cfg["closure"]["truth"]) - 16, 149)  # 2 x 8 knots + one phi per period
        self.assertEqual(closure.TAUS, (675.0, 135.0, 27.0, 0.0))
        self.assertGreaterEqual(len(closure.TAUS), 3)            # T1-3
        self.assertEqual(sorted(cfg["fixed"]), ["lis_he_knot_0", "lis_he_knot_1", "lis_he_knot_2", "lis_he_knot_3",
                                                "lis_p_knot_0", "lis_p_knot_1", "lis_p_knot_2"])
        start, truth = cfg["closure"]["start"], cfg["closure"]["truth"]
        self.assertEqual(start["phi_gv"], 0.6)
        self.assertTrue(all(start[k] == truth[k] + 0.05 for k in start if k.startswith("lis_") and k not in cfg["fixed"]))
        self.assertTrue(all(0.05 < closure.phi_truth(br) < 2.0 for br in rot.values()))

    def test_chunk_on_few_periods_masks_and_is_chunking_invariant(self):
        res = closure.run_chunk(1, 3, 7, periods=FEW)
        by_name = {s["name"]: s for s in res["series"]}
        self.assertEqual(by_name["p"]["missing_periods"], ["br2577"])
        self.assertEqual(by_name["he"]["missing_periods"], ["br2526"])
        toys = res["closure"]["toys"]
        self.assertEqual([t["index"] for t in toys], [1, 2])
        self.assertTrue(all(t["converged"] for t in toys))
        self.assertFalse(res["closure"]["start_equals_truth"])
        one = closure.run_chunk(2, 3, 9, periods=FEW)["closure"]["toys"][0]
        self.assertEqual(one["x"], toys[1]["x"])

    def test_a_chunk_never_spans_two_sets(self):
        with self.assertRaises(SystemExit):
            closure.run_chunk(closure.N_PER_SET - 1, closure.N_PER_SET + 1, 0, periods=FEW)

    def test_summary_rules(self):
        names = ["phi_br2426_gv", "phi_br2427_gv"]
        toys = []
        for i in range(40):
            z = [math.sin(1.7 * i), math.cos(2.3 * i)]
            toys.append({"index": i, "converged": True, "x": [1.0 + 0.1 * z[0], 2.0 + 0.1 * z[1]], "sigma": [0.1, 0.1]})
        toys.append({"index": 40, "converged": False, "reason": "sweep-cap"})
        doc = {"set": "tau0d", "closure": {"parameters": names, "truth": {names[0]: 1.0, names[1]: 2.0},
                                           "toys": toys, "start_equals_truth": False}}
        out = closure.summarize([doc])["sets"]["tau0d"]
        self.assertEqual((out["n_toys"], out["n_converged"], out["n_failed"]), (41, 40, 1))
        self.assertEqual(out["failed_reasons"], ["sweep-cap"])
        self.assertFalse(out["T1-1"]["n_at_least_500"])
        self.assertFalse(out["T1-1"]["periods_at_least_100"])
        with self.assertRaises(SystemExit):
            closure.summarize([doc, doc])                     # duplicate toys


if __name__ == "__main__":
    unittest.main()
