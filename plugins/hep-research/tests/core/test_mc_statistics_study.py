"""hep-statistics MOD-1: fast tier of the study mc_statistics (development record; source repository only). Schema
and determinism only, never the acceptance criterion: the preregistration has every key the script reads, chunk
outputs are additive counts without seed, mean or median keys, and two partial runs add up to one run. The seed is
replaced by 999 (outside the study stream 202654001) and only 4 items are run; no coverage or verdict is read."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "MOD-1"


def load():
    spec = importlib.util.spec_from_file_location("mod1_mc_statistics", STUDY / "mc_statistics.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless((STUDY / "mc_statistics.py").is_file(), "study files are a development record")
class StudySchema(unittest.TestCase):
    def setUp(self):
        self.m = load()
        self.pre = json.loads((STUDY / "mc_statistics.prereg.json").read_text(encoding="utf-8"))

    def test_prereg_keys_and_seed(self):
        self.m.check_prereg(self.pre)
        self.assertEqual(self.pre["seed"], 202654001)
        self.assertEqual(self.pre["items"], self.pre["chunk_size"] * self.pre["chunks"])

    def test_partial_runs_add_up(self):
        pre = dict(self.pre, seed=999)
        whole = self.m.run(pre, 0, 4)
        a, b = self.m.run(pre, 0, 2), self.m.run(pre, 2, 4)
        self.assertEqual(set(whole), set(a))
        for k in whole:
            self.assertAlmostEqual(whole[k], a[k] + b[k], delta=1e-9 * max(1.0, abs(whole[k])), msg=k)
        self.assertFalse([k for k in whole if any(w in k.split("_") for w in ("seed", "mean", "median"))])
        self.assertEqual(whole, self.m.run(pre, 0, 4))


if __name__ == "__main__":
    sys.exit(unittest.main())
