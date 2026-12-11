"""Fast tier of the MOD-3 acceptance study script (docs/dev/hep-statistics-plan/studies/MOD-3/acceptance.py,
development record; source repository only): the preregistration's schema and rules, additive chunk outputs (two
partial runs merge to the one-run result), the verdict's structure and its refusal of a preregistration without a
required key. Runs on a reduced copy of the preregistration at seed 998000, outside the study's seed stream
(202651001-202651016); it never claims the acceptance criterion. All inputs SYNTHETIC."""
import copy
import importlib.util
import json
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "MOD-3"

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
except ImportError:  # pragma: no cover
    numpy = None


def load():
    spec = importlib.util.spec_from_file_location("mod3_acceptance", STUDY / "acceptance.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Prereg(unittest.TestCase):
    def test_committed_preregistration(self):
        p = json.loads((STUDY / "acceptance.prereg.json").read_text())
        mod = load()
        mod.check_prereg(p)
        confs = mod.configurations(p)
        self.assertEqual(len(confs), 16)
        self.assertEqual(p["seed"], 202651001)
        self.assertTrue(all(202651000 <= p["seed"] + c < 202652000 for c in range(len(confs))))
        self.assertAlmostEqual(p["coverage_delta"], min(0.03, 0.3 * (1 - p["coverage_level"])), places=12)
        self.assertLessEqual(math.sqrt(p["coverage_level"] * (1 - p["coverage_level"]) / p["items"]),
                             p["binomial_error_max"])
        self.assertEqual(p["chunks"], math.ceil(p["items"] / p["chunk_size"]))
        for c in confs:
            sp = p["spectra"][c["spectrum"]]
            masses = mod.scan_masses(sp)
            self.assertIn(sp["signal"]["mass"], masses)


@unittest.skipIf(numpy is None, "NumPy and SciPy are needed")
class Script(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        p = json.loads((STUDY / "acceptance.prereg.json").read_text())
        p = copy.deepcopy(p)
        p.update(seed=998000, items=4, chunk_size=2, chunks=2)
        p["part_a"]["configurations"] = p["part_a"]["configurations"][:2]
        p["part_b"]["configurations"] = p["part_b"]["configurations"][:1]
        self.p = p

    def test_chunks_are_additive_and_verdict_structured(self):
        mod, p = self.mod, self.p
        a, b, whole = mod.run(p, 0, 2), mod.run(p, 2, 4), mod.run(p, 0, 4)
        self.assertEqual(set(a), set(b))
        self.assertEqual(set(a), set(whole))
        for k in a:
            self.assertFalse(any(w in k for w in ("seed", "mean", "median")), k)
            if k.endswith(("_function_accepted", "_retained_candidates")):
                continue                     # per-chunk indicators: summed over chunks by the merge
            self.assertAlmostEqual(a[k] + b[k], whole[k], delta=1e-9 * max(1.0, abs(whole[k])), msg=k)
        merged = {k: a[k] + b[k] for k in a}
        res = mod.verdict(p, merged)
        self.assertEqual(len(res["rows"]), 3)
        self.assertEqual(res["verdict"], "inconclusive")          # 4 runs: the binomial-error requirement fails
        self.assertTrue(any("binomial error" in r for r in res["inconclusive_reasons"]))
        self.assertEqual({r["family"] for r in res["rows"]}, {"A-coverage", "B-envelope"})

    def test_missing_key_stops(self):
        p = dict(self.p)
        p.pop("power_tolerance_relative")
        with self.assertRaises(SystemExit):
            self.mod.check_prereg(p)


if __name__ == "__main__":
    unittest.main()
