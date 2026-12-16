"""hep-statistics UNC-2: the study script docs/dev/hep-statistics-plan/studies/UNC-2/overlap_correlation.py at small N
(A9.6 fast tier: schema, determinism, two partial runs merging to the one-run result, keys the batch merge accepts).

It never claims the study's criterion: the toys here use seed 7 and the namespace "unit-test", outside the study's seed
stream (bases 202641000-202641003) and namespace, and 6 toys per configuration. The verdict function only has to run
on the merged sums. All inputs SYNTHETIC.
"""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "UNC-2"

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def load_study():
    spec = importlib.util.spec_from_file_location("unc2_overlap_correlation", STUDY / "overlap_correlation.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def small_prereg():
    pre = json.loads((STUDY / "overlap_correlation.prereg.json").read_text(encoding="utf-8"))
    pre = dict(pre, seed=7, namespace="unit-test", batch_size=3, items=24, replicas_per_toy=50,
               verdict_bootstrap_resamples=20)
    pre["configurations"] = [dict(c, toys=6) for c in pre["configurations"]]
    return pre


class Prereg(unittest.TestCase):
    def test_schema_and_counts(self):
        pre = json.loads((STUDY / "overlap_correlation.prereg.json").read_text(encoding="utf-8"))
        self.assertEqual(pre["items"], sum(c["toys"] for c in pre["configurations"]))
        for c in pre["configurations"]:
            self.assertEqual(c["toys"] % pre["batch_size"], 0)
            self.assertEqual(c["toys"] % pre["chunk_size"], 0)
        self.assertEqual({t["config"] for t in pre["tests"]}, {c["name"] for c in pre["configurations"]})
        self.assertEqual(pre["m"], sum(1 for t in pre["tests"] if t["kind"] == "agreement"))
        self.assertTrue(202641000 <= pre["seed"] and pre["seed"] + len(pre["configurations"]) - 1 <= 202641999)


@unittest.skipIf(not HAVE_NUMPY, "NumPy not installed")
class SmallRun(unittest.TestCase):
    def test_partial_runs_merge_to_the_whole_and_keys_are_additive(self):
        from core.partition.engine import _non_additive
        oc = load_study()
        pre = small_prereg()
        whole = oc.run(pre, 0, 24)
        parts = [oc.run(pre, 0, 10), oc.run(pre, 10, 24)]
        self.assertEqual(set(parts[0]), set(whole))
        self.assertEqual(set(parts[1]), set(whole))
        for k, v in whole.items():
            self.assertAlmostEqual(parts[0][k] + parts[1][k], v, delta=1e-9 * max(1.0, abs(v)), msg=k)
        self.assertEqual([k for k in whole if _non_additive(k)], [])
        self.assertEqual(oc.run(pre, 0, 24), whole)  # deterministic
        res = oc.verdict(pre, whole)
        self.assertIn(res["verdict"], ("pass", "fail"))
        self.assertEqual([t["id"] for t in res["tests"]], ["T1", "T2", "T3", "T4", "T5"])
        self.assertEqual(sum(c["toys"] + c["failed"] for c in res["cells"]), 24)


if __name__ == "__main__":
    unittest.main()
