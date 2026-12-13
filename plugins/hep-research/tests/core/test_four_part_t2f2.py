"""Fast-tier checks of the T2-F2 toy-CLs coverage studies (hep-statistics T2-F2; Part B section 7.1, A9.6 fast tier).
These tests never claim the coverage criterion: it is judged by the preregistered Slurm studies
docs/dev/hep-statistics-plan/studies/T2-F2/{profile_cls,shape_limit}_coverage (development records).
- The recentering of a shape-limit card on its auxiliary measurements is exact: the tool's likelihood of the original
  card with the auxiliary measurements at a, at theta = theta' + a, equals the recentered card's likelihood with them
  at 0, at theta' (relative 1e-9, 20 random points per card, random.Random(202660911)).
- The study scripts at small N with a smoke seed outside both study streams (202660901, not 202660001-202660005 or
  202660101-202660103): every key in every chunk, only additive counts, two partial runs merge to the one-run counts,
  the same seed gives the same counts, and an incomplete merge gives the verdict inconclusive.
- Label and ledger propagation of profile-cls (Part B section 7.1 item 4): a warned gaussian-constraint-width item
  (sigma_b / b = 0.75) reaches the artifact unchanged and the publication gate's ledger summary; an incomplete run
  (cls-undetermined, n = 0 against b = 10) keeps its status in the artifact, and the gate holds it (gate.fit_warnings, absent for the ok run).
"""
import copy
import importlib.util
import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import likelihood_limits as ll  # noqa: E402
from tests.core.test_four_part_t2f1 import artifact_and_gate, warned  # noqa: E402
from tests.core.test_applicability_step0 import run  # noqa: E402

STUDIES = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "T2-F2"
SMOKE_SEED = 202660901


def load(name):
    spec = importlib.util.spec_from_file_location(f"t2f2_{name}", STUDIES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prereg(name):
    return json.loads((STUDIES / f"{name}.prereg.json").read_text(encoding="utf-8"))


def model_of(doc):
    bins, nuis, chol = ll._load_shape(doc)
    return ll._ShapeModel(bins, nuis, chol)


@unittest.skipUnless(STUDIES.is_dir(), "development records are absent (installed package)")
class Recentering(unittest.TestCase):
    def test_recentered_card_has_the_same_likelihood(self):
        common = load("toy_cls_coverage_common")
        rng = random.Random(202660911)
        for card in prereg("shape_limit_coverage")["models"]:
            doc = card["doc"]
            k = len(doc["nuisances"])
            for _ in range(20):
                counts = [rng.randint(0, 15) for _ in doc["bins"]]
                aux = [rng.gauss(0.0, 1.0) for _ in range(k)]
                theta = [rng.gauss(0.0, 0.7) for _ in range(k)]
                mu = rng.uniform(0.0, 4.0)
                original = model_of(copy.deepcopy(doc))
                moved = model_of(common.recentered(doc, counts, aux))
                want = original.nll(mu, [t + a for t, a in zip(theta, aux)], counts, aux)
                got = moved.nll(mu, theta, counts, [0.0] * k)
                with self.subTest(model=card["name"], mu=mu):
                    self.assertAlmostEqual(got, want, delta=1e-9 * max(1.0, abs(want)))

    def test_cards_outside_the_exact_kinds_are_refused(self):
        common = load("toy_cls_coverage_common")
        doc = {"bins": [{"n": 1, "b": 2.0, "s": 1.0}],
               "nuisances": [{"name": "x", "kind": "background_shape", "up": [2.5], "down": [1.8]}]}
        with self.assertRaises(ValueError):
            common.recentered(doc, [1], [0.3])
        doc["nuisances"] = [{"name": "g", "kind": "background_norm", "constraint": "gamma", "sigma": 0.2}]
        with self.assertRaises(ValueError):
            common.recentered(doc, [1], [0.3])


@unittest.skipUnless(STUDIES.is_dir(), "development records are absent (installed package)")
class StudyScripts(unittest.TestCase):
    def small(self, name, per, **extra):
        p = prereg(name)
        p.update(seed=SMOKE_SEED, toys_per_configuration=per, items=per * len(p["configurations"]), **extra)
        return p

    def check(self, name, p):
        study = load(name)
        whole = study.run(p, 0, p["items"])
        cut = p["items"] // 2
        parts = [study.run(p, 0, cut), study.run(p, cut, p["items"])]
        self.assertEqual(set(parts[0]), set(whole))
        self.assertEqual(set(parts[1]), set(whole))
        self.assertEqual({k: parts[0][k] + parts[1][k] for k in whole}, whole)
        self.assertEqual(study.run(p, 0, cut), parts[0])
        for key in whole:
            self.assertFalse(any(w in key for w in ("seed", "mean", "median")), key)
            self.assertIsInstance(whole[key], int)
        self.assertEqual(sum(whole[f"{c['name']}_toys"] for c in p["configurations"]), p["items"])
        self.assertEqual(study.verdict(p, parts[0])["verdict"], "inconclusive")

    def test_profile_cls_script(self):
        self.check("profile_cls_coverage", self.small("profile_cls_coverage", 2))

    def test_shape_limit_script(self):
        p = self.small("shape_limit_coverage", 2, tool_arguments=["--cls-toys", "100", "--cls-points", "8"])
        p["configurations"] = [c for c in p["configurations"] if c["model"] == "P"]
        p["items"] = 2
        self.check("shape_limit_coverage", p)


class ProfileClsLedger(unittest.TestCase):
    def test_warned_constraint_width_reaches_the_artifact_and_the_gate(self):
        code, out = run(ll.main, ["profile-cls", "--n", "3", "--b", "2", "--sigma-b", "1.5", "--toys", "1000",
                                  "--expected-toys", "0", "--seed", "202660921"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertIn("gaussian-constraint-width", warned(out))
        art, report, gate = artifact_and_gate(out, "profile-cls", "s")
        self.assertTrue(report.ok, report.as_dict())
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        self.assertIn("gaussian-constraint-width", {i["name"] for i in gate["ledger_summary"]})
        self.assertNotIn("gate.fit_warnings", {r["code"] for r in gate["reasons"]})

    def test_undetermined_limit_is_not_an_ok_result(self):
        code, out = run(ll.main, ["profile-cls", "--n", "0", "--b", "10", "--sigma-b", "1", "--toys", "400",
                                  "--expected-toys", "0", "--seed", "202660922"])
        self.assertEqual((code, out["status"]), (3, "incomplete"), out)
        self.assertIn("cls-undetermined", out["incomplete_reasons"])
        art, _, gate = artifact_and_gate(out, "profile-cls", "s")
        self.assertEqual(art["extension"]["results"]["cli_status"], "incomplete")
        self.assertNotEqual(gate["status"], "pass", gate)
        self.assertIn("gate.fit_warnings", {r["code"] for r in gate["reasons"]})


if __name__ == "__main__":
    unittest.main()
