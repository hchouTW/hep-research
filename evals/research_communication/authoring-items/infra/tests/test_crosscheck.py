"""crosscheck.py: one judgement per problem, and the user's blind sheets."""
from __future__ import annotations

import json

from tests.fixtures import Tmp, make_fake_claude, needs_bwrap, write  # noqa: F401


def f(t, name, verdict="valid-unplanted", changes="claim", **kw):
    return {"instance": "c1", "trial": t, "finding": name, "kind": "control", "cls": "finding", "adoption": "unverified", "severity": "minor", "verdict": verdict,
            "cause": "r", "changes": changes, "file": "m.tex", "lines": "3", "element": "e", "claim": f"claim {name}", "evidence": "because", **kw}


class Cross(Tmp):
    def setUp(self):
        super().setUp()
        self.rows = [f(1, "a1"), f(1, "a2", changes="nothing"), f(1, "a3", changes="nothing"), f(1, "a4", "rejected"), f(2, "b1"), f(2, "b2"), f(2, "b3", "rejected"),
                     f(2, "b4", adoption="not-adopted"), f(2, "b5", "false-premise", cls="query")]
        self.items = write(self.tmp / "i.jsonl", "".join(json.dumps(r) + "\n" for r in self.rows))
        self.trials = write(self.tmp / "t.jsonl", "".join(json.dumps({"arm": a, "instance": "c1", "trial": t, "kind": "control", "status": "ok"}) + "\n" for a, t in (("A", 1), ("B", 2))))
        write(self.tmp / "pub/c1/m.tex", "x\n")

    def score(self):
        return self.run_cli("crosscheck.py", "groups-score", "--items", self.items, "--trials", self.trials, "--groups", self.tmp / "g", "--out", self.tmp / "o.json")

    def test_one_judgement_per_problem(self):
        code, doc, _ = self.run_cli("crosscheck.py", "groups-plan", "--items", self.items, "--out", self.tmp / "g", "--seed", 1)
        self.assertEqual((code, doc["items"]), (0, 5))
        shown = (self.tmp / "g/c1/items.json").read_text()
        self.assertFalse(any(x in shown for x in ("verdict", "arm", "changes", "adoption", "trial")))
        self.assertEqual(self.score()[0], 3)
        back = {v.split(":")[1]: k for k, v in json.loads((self.tmp / "g/c1/map.json").read_text()).items()}
        out = self.tmp / "g/c1/run/out/groups.json"
        write(out, json.dumps({"groups": [[back["a1"]]]}))
        self.assertEqual(self.score()[0], 3)  # an item is in no group
        write(out, json.dumps({"groups": [[back[x] for x in ("a2", "a3", "b1")], [back["a1"]], [back["b2"]]]}))
        code, doc, _ = self.score()
        self.assertEqual((code, doc["burden_as_judged"]["A"], doc["burden_as_judged"]["B"]), (0, 3, 1))
        self.assertEqual((doc["burden_per_problem"]["A"], doc["burden_per_problem"]["B"]), (3, 2))
        self.assertEqual(doc["problems_of_both_arms_judged_material"], {"both": 0, "only_a": 0, "only_b": 1, "neither": 0})

    def test_sheets_hide_the_outcome_and_agreement_is_weighted(self):
        code, doc, _ = self.run_cli("crosscheck.py", "sheets", "--items", self.items, "--trials", self.trials, "--cases-root", self.tmp / "pub", "--out", self.tmp / "s", "--seed", 1, "--per-cell", 1)
        self.assertEqual((code, doc["sheets"]), (0, 5))
        key = json.loads((self.tmp / "s/key.json").read_text())
        self.assertEqual(key["cells"], {"A/immaterial": 2, "A/material": 1, "A/rejected": 1, "B/material": 2, "B/rejected": 1})
        self.assertEqual(self.run_cli("crosscheck.py", "collect", "--sheets", self.tmp / "s", "--out", self.tmp / "c.json")[0], 3)
        for k, cell in key["sheets"].items():
            p = self.tmp / f"s/{k}.txt"
            self.assertNotIn("arm", p.read_text().lower())
            p.write_text(p.read_text().replace("ANSWER: ", "ANSWER: " + ("matters" if cell != "A/rejected" else "false")))
        code, doc, _ = self.run_cli("crosscheck.py", "collect", "--sheets", self.tmp / "s", "--out", self.tmp / "c.json")
        self.assertEqual(code, 0)
        self.assertAlmostEqual(doc["agreement"], 4 / 7)  # wrong on the immaterial cell (2) and B's rejected one (1)
        self.assertAlmostEqual(doc["by_arm"]["B"], 2 / 3)
