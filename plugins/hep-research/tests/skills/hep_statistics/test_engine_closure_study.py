"""The R3b engine-closure study script (docs/dev/hep-statistics-plan/studies/R3b/engine_closure.py, development
record; source repository only): fast-tier test of A9.6 tier 1.

- run at small N (level standard, N_c 93 per point instead of the preregistered full level), with a seed OUTSIDE the
  study's stream (31), writes every count key, all additive by name (core/partition merge rules);
- verdict on synthetic merged counts: not judged without a decision (refused, incomplete), a failed all-run check
  (not a crash) when fewer than 2 interior sets converged, the reason counts of non-converged sets kept;
- the committed preregistration names the study seed 202671801 and level full.
No outcome of the study is computed here. All inputs SYNTHETIC. Skipped when the development record is not shipped
(thin upload) or NumPy/SciPy is missing.
"""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "R3b"
PREREG = STUDY / "engine_closure.prereg.json"

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False


def load():
    spec = importlib.util.spec_from_file_location("r3b_engine_closure", STUDY / "engine_closure.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(STUDY.is_dir() and PREREG.is_file() and HAVE, "study record, NumPy or SciPy missing")
class StudyScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load()
        cls.prereg = json.loads(PREREG.read_text(encoding="utf-8"))
        small = json.loads(json.dumps(cls.prereg))
        small["seed"] = 31
        small["design"]["level"] = "standard"
        cls.small = small
        cls.counts = cls.mod.run(small, 0, 1)

    def test_committed_preregistration(self):
        self.assertEqual(self.prereg["seed"], 202671801)
        self.assertEqual(self.prereg["design"]["level"], "full")

    def test_small_run_writes_every_count_key(self):
        from core.partition.engine import _non_additive
        c = self.counts
        self.assertEqual((c["items"], c["refused"]), (1, 0))
        self.assertEqual(c["passed"] + c["failed"] + c["incomplete"], 1)
        names = self.prereg["design"]["names"]
        for pt in self.mod.POINTS:
            for k in ("completed", "converged", "not_converged", "draws"):
                self.assertIn(f"{pt}.{k}", c)
            self.assertEqual(c[f"{pt}.converged"], 93)
            self.assertEqual(c[f"{pt}.completed"], c[f"{pt}.converged"] + c[f"{pt}.not_converged"])
            self.assertEqual(sum(v for k, v in c.items() if k.startswith(f"{pt}.not_converged_count.")),
                             c[f"{pt}.not_converged"])
            for n in names:
                for k in ("cover68", "cover95", "error_sum", "error_sum_sq"):
                    self.assertIn(f"{pt}.{k}.{n}", c)
        self.assertEqual([k for k in c if _non_additive(k)], [])
        self.assertIn(self.mod.verdict(self.small, c)["verdict"], ("pass", "fail"))

    def test_verdict_edge_cases(self):
        names = self.prereg["design"]["names"]
        for bad in ({"refused": 1}, {"incomplete": 1}, {"items": 2}):
            m = dict(self.counts, **bad)
            self.assertEqual(self.mod.verdict(self.prereg, m)["verdict"], "not judged")
        m = dict(self.counts, **{"interior.converged": 1, "boundary.not_converged_count.fit:restart-cap": 1})
        arc = self.mod.all_run_check(m, names)
        self.assertEqual((arc["passed"], arc["fails"]), (False, ["interior.converged<2"]))
        self.assertEqual(self.mod.verdict(self.prereg, m)["verdict"], "fail")


if __name__ == "__main__":
    unittest.main()
