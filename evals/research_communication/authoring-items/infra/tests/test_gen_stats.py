"""EV9: every family has two agreeing computations, every mistake matters and is told in the text, no hint reaches the reader."""
from __future__ import annotations

import json
import re
import sys

import numpy as np

from tests.fixtures import INFRA, Tmp

sys.path.insert(0, str(INFRA))

import gen_stats as S  # noqa: E402
from stats_families import FAMILIES  # noqa: E402

HINT = re.compile(r"\b(mistakes?|defects?|planted|gold|oracle|wrong(?:ly)?|C0[1-4]|unusual|withheld|test case|exercise)\b", re.I)


def rng(*k):
    return np.random.default_rng([99, *k])


class Families(Tmp):
    def test_the_second_computation_agrees_in_both_variants(self):
        for i, n in enumerate(FAMILIES):
            for u in (False, True):
                for k in range(4):
                    d = FAMILIES[n].inputs(rng(i, u, k), u)
                    self.assertEqual(S.problems(n, d, set(), u), [], (n, u, k))

    def test_every_pair_and_all_mistakes_together_can_be_used(self):
        for i, (n, f) in enumerate(FAMILIES.items()):
            ms = sorted(f.MISTAKES)
            for k, group in enumerate([{a, b} for a in ms for b in ms if a < b] + [set(ms[:4])]):
                self.assertTrue(any(not S.problems(n, f.inputs(rng(i, k, j), False), group, False) for j in range(12)), (n, group))

    def test_a_faulty_program_would_be_noticed(self):
        for i, (n, f) in enumerate(FAMILIES.items()):
            d = f.inputs(rng(i), False)
            for m in f.MISTAKES:
                if S.moved(f.run(d, {m}, False), f.oracle(d, False)):
                    break
            else:
                self.fail(n)

    def test_every_mistake_changes_the_text_and_the_correct_text_has_no_hint(self):
        for i, (n, f) in enumerate(FAMILIES.items()):
            d = f.inputs(rng(i), False)
            r = f.run(d, set(), False)
            plain = json.dumps(f.text(d, r, set(), False))
            self.assertGreaterEqual(len(f.MISTAKES), 4)
            for m in f.MISTAKES:
                self.assertNotEqual(json.dumps(f.text(d, r, {m}, False)), plain, f"{n}/{m}: same results, so the difference is in the description")
            for t in (plain, json.dumps(f.text(d, r, set(f.MISTAKES), False)), json.dumps(f.text(f.inputs(rng(i, 7), True), f.run(f.inputs(rng(i, 7), True), set(), True), set(), True))):
                self.assertIsNone(HINT.search(t), (n, HINT.search(t)))


class Suite(Tmp):
    def build(self, seed="test-a", *extra):
        return self.run_cli("gen_stats.py", "build", "--seed", seed, "--out", self.tmp / seed, *(extra or ("--test",)))

    def test_distribution_lengths_and_verification(self):
        code, doc, p = self.build()
        self.assertEqual(code, 0, p.stderr[-500:])
        self.assertEqual(doc["types"], {"C01": 12, "C02": 5, "C03": 2, "C04": 1})
        self.assertGreaterEqual(doc["more_than_two_defects"], 6)
        self.assertGreaterEqual(doc["words"][0], 800)
        self.assertLessEqual(doc["words"][1], 2000)
        root = self.tmp / "test-a"
        gold = [json.loads(f.read_text()) for f in (root / "private/gold").glob("*.json")]
        fam = [x["family"] for x in gold]
        self.assertGreaterEqual(min(fam.count(f) for f in FAMILIES), 2)
        self.assertGreaterEqual(sum(x["unusual"] for x in gold if x["type"] == "C02"), 3)
        for x in gold:
            d = root / "public/instances" / x["id"]
            self.assertEqual({f.relative_to(d).as_posix() for f in d.rglob("*") if f.is_file()}, {"intent.json", "material/analysis.md", "material/data.json"})
            self.assertIsNone(HINT.search((d / "material/analysis.md").read_text() + (d / "material/data.json").read_text()))
            self.assertEqual("REQ-2" in (d / "intent.json").read_text(), x["type"] == "C04")
            if x["type"] == "C03":
                self.assertIn("null", (d / "material/data.json").read_text())
                self.assertIn(x["where"].split(" of ")[0], (d / "material/analysis.md").read_text())
        self.assertEqual(self.run_cli("gen_stats.py", "verify", root)[0], 0)
        f = next(f for f in (root / "public/instances").glob("*/material/data.json"))
        t = json.loads(f.read_text())
        k = next(k for k, v in t["stated_results"].items() if isinstance(v, float))
        t["stated_results"][k] *= 1.01
        f.write_text(json.dumps(t))
        self.assertEqual(self.run_cli("gen_stats.py", "verify", root)[0], 1)

    def test_seal_and_verify(self):
        self.build()
        root, out = self.tmp / "test-a", self.tmp / "sealed"
        code, doc, p = self.run_cli("seal_stats.py", "seal", "--author", root, "--out", out)
        self.assertEqual((code, doc["instances"], doc["oracles_passed"], doc["warnings"]), (0, 20, 20, []), p.stdout)
        self.assertEqual({f.name for f in out.iterdir()}, {"instances", "commitments.json"})
        self.assertEqual(self.run_cli("seal_stats.py", "verify", "--author", root, "--commitments", out / "commitments.json")[0], 0)
        f = next((root / "private/gold").glob("*.json"))
        f.write_text(f.read_text() + " ")
        self.assertEqual(self.run_cli("seal_stats.py", "verify", "--author", root, "--commitments", out / "commitments.json")[1]["mismatched"], [f"gold/{f.name}"])
        f.write_text(f.read_text()[:-1])
        next((root / "public/instances").glob("*/material/data.json")).unlink()  # commitments still hold, answers cannot be recomputed
        code, doc, _ = self.run_cli("seal_stats.py", "verify", "--author", root, "--commitments", out / "commitments.json")
        self.assertEqual((code, doc["status"], doc["mismatched"]), (1, "answers-not-reproduced", []))

    def test_seeds(self):
        for bad in (("--seed", "test-a"), ("--seed", "secret"), ("--seed", "secret", "--test"), ("--test",)):
            self.assertEqual(self.run_cli("gen_stats.py", "build", *bad, "--out", self.tmp / "x")[0], 2, bad)
        self.build("test-b")
        a = sorted((p.relative_to(self.tmp / "test-b").as_posix(), p.read_bytes()) for p in (self.tmp / "test-b").rglob("*") if p.is_file())
        (self.tmp / "test-b").rename(self.tmp / "old")
        self.build("test-b")
        self.assertEqual(a, sorted((p.relative_to(self.tmp / "test-b").as_posix(), p.read_bytes()) for p in (self.tmp / "test-b").rglob("*") if p.is_file()))

    def test_a_held_out_build_draws_and_hides_its_seed(self):
        ids = []
        for n in ("u", "v"):
            code, _, p = self.run_cli("gen_stats.py", "build", "--out", self.tmp / n)
            seed = json.loads((self.tmp / n / "private/seed.json").read_text())["seed"]
            self.assertEqual((code, len(bytes.fromhex(seed))), (0, 32))
            self.assertNotIn(seed, p.stdout + p.stderr)
            self.assertFalse(any(seed in f.read_text() for f in (self.tmp / n / "public").rglob("*") if f.is_file()))
            ids.append({d.name for d in (self.tmp / n / "public/instances").iterdir()})
        self.assertFalse(ids[0] & ids[1])

    def test_calibration_has_no_constant_answer(self):
        labels = [c[4] for c in S.CALIBRATION]
        self.assertEqual((labels.count("accept"), labels.count("reject")), (6, 6))
        for d in {c[0] for c in S.CALIBRATION}:  # the same defect once named and once missed
            self.assertEqual({c[4] for c in S.CALIBRATION if c[0] == d}, {"accept", "reject"})
