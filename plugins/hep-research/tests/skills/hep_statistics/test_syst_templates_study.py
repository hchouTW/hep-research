"""The MOD-2 study script docs/dev/hep-statistics-plan/studies/MOD-2/template_coverage.py (development record; source
repository only) at small N with seeds outside the study streams (999 and 998): schema of the counts, determinism,
two partial runs merging to the one-run result, the setup check and the verdict rule. Never claims the acceptance
criterion (the study runs as batch jobs). All inputs SYNTHETIC."""
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "MOD-2"


def load():
    spec = importlib.util.spec_from_file_location("mod2_template_coverage", STUDY / "template_coverage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


STUDY_SCRIPT = load()


def prereg(items=6):
    p = json.loads((STUDY / "template_coverage.prereg.json").read_text(encoding="utf-8"))
    p.update(seed_a=999, seed_b=998, items=items)
    return p


class Study(unittest.TestCase):
    def test_counts_are_additive_and_deterministic(self):
        p = prereg()
        whole = STUDY_SCRIPT.run(p, 0, 6)
        again = STUDY_SCRIPT.run(p, 0, 6)
        self.assertEqual(whole, again)
        a, b = STUDY_SCRIPT.run(p, 0, 2), STUDY_SCRIPT.run(p, 2, 6)
        self.assertEqual({k: a[k] + b[k] for k in whole}, whole)
        self.assertEqual(whole["toys"], 6)
        self.assertEqual(whole["setup_mismatch"], 0)
        for k in whole:
            self.assertNotRegex(k, "seed|mean|median")

    def test_setup_mismatch_fails_every_test(self):
        p = prereg(2)
        p["pruned_expected"] = []
        out = STUDY_SCRIPT.run(p, 0, 2)
        self.assertEqual(out["setup_mismatch"], 2)
        self.assertEqual(STUDY_SCRIPT.verdict(p, out)["verdict"], "inconclusive")

    def test_verdict_rule(self):
        p = prereg(2400)
        good = {"toys": 2400, "setup_mismatch": 0, **{f"{t}_covered": 1600 for t in STUDY_SCRIPT.TESTS},
                **{f"{t}_failed": 0 for t in STUDY_SCRIPT.TESTS}}
        self.assertEqual(STUDY_SCRIPT.verdict(p, good)["verdict"], "pass")
        bad = dict(good, raw_covered=1500)
        self.assertEqual(STUDY_SCRIPT.verdict(p, bad)["verdict"], "fail")
        many_failed = dict(good, pruned_failed=60)
        self.assertEqual(STUDY_SCRIPT.verdict(p, many_failed)["verdict"], "inconclusive")
        self.assertEqual(STUDY_SCRIPT.verdict(p, dict(good, toys=2399))["verdict"], "inconclusive")

    def test_preregistered_sets_are_the_tool_outputs(self):
        p = prereg()
        sets = STUDY_SCRIPT.build(copy.deepcopy(p))
        self.assertEqual(sets["pruned_names"], p["pruned_expected"])
        self.assertEqual(sets["smoothing_adopted"], "smoothed")
        self.assertEqual([d["name"] for d in sets["pruned"]["nuisances"]],
                         ["xs", "jes[e1]", "jes[e2]", "lumi[e1]", "lumi[e2]"])
        self.assertEqual(sets["declared"]["correlation"][1][2], 0.5)


if __name__ == "__main__":
    unittest.main()
