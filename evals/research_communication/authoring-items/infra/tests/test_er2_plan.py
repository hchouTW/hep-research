"""er2_plan.py: counts, alternation, the idle round; a held-out plan never runs with an open network."""
from __future__ import annotations

import json
import sys
from collections import Counter

from tests.fixtures import INFRA, Tmp, write

sys.path.insert(0, str(INFRA))

import run_trials as T  # noqa: E402
from e0.common import InputError  # noqa: E402

SUITE = [{"id": f"r{i:08x}", "kind": k, "source": s} for i, (k, s) in enumerate(
    [("defect", "SP1")] * 9 + [("defect", "SP2")] * 3 + [("defect", "SP3")] * 2 + [("control", "SP1")] * 14 + [("missing", "SP1")] * 2)]


class Plan(Tmp):
    def build(self, seed="5" * 64, suite=SUITE, name="o"):
        sec, priv = write(self.tmp / "s.json", json.dumps({"seed": seed})), self.tmp / f"priv-{name}"
        for e in suite:
            f, d = {"defect": ("defects.json", {"defects": [{"id": "d1"}]}), "control": ("control.json", {}), "missing": ("missing.json", {"missing": "x"})}[e["kind"]]
            write(priv / e["id"] / f, json.dumps(d))
            write(priv / e["id"] / "build.json", json.dumps({"source": e["source"]}))
        code, doc, _ = self.run_cli("er2_plan.py", "--private", priv, "--secret", sec, "--out", self.tmp / name)
        return code, doc

    def test_the_planned_suite(self):
        code, doc = self.build()
        self.assertEqual((code, doc["trials"]), (0, {"A": 48, "B": 90}))
        order = json.loads((self.tmp / "o/order.json").read_text())["order"]
        kind = {e["id"]: (e["kind"], e["source"]) for e in SUITE}
        b, a = (Counter(e["case"] for e in order if e["arm"] == x) for x in "BA")
        self.assertEqual((set(b.values()), len(b), set(a.values())), ({3}, 30, {2}))
        self.assertEqual(Counter(kind[i][0] for i in a), {"control": 14, "missing": 2, "defect": 8})
        self.assertEqual({kind[i][1] for i in a}, {"SP1"})
        rounds = Counter(e["round"] for e in order if e["arm"] == "A")
        self.assertEqual(set(rounds.values()), {16})
        self.assertEqual([e["round"] for e in order], sorted(e["round"] for e in order))
        for k, e in enumerate(order):  # the two reviews of a paper in one round are neighbours
            if e["arm"] == "A":
                self.assertTrue(any(o["case"] == e["case"] and o["arm"] == "B" and o["round"] == e["round"] for o in order[max(k - 1, 0):k + 2]))
        self.assertEqual(sorted(T.load_plan(self.tmp / "o/plan-A.json"), key=str), sorted(({"case": e["case"], "trial": e["trial"]} for e in order if e["arm"] == "A"), key=str))
        self.assertEqual(self.build(name="p")[1]["sha256"], doc["sha256"])
        self.assertNotEqual(self.build(seed="6" * 64, name="q")[1]["sha256"], doc["sha256"])

    def test_refusals(self):
        self.assertEqual(self.build(seed="short")[0], 2)
        self.assertEqual(self.build(suite=SUITE[5:], name="few")[0], 2)

    def test_a_held_out_plan_needs_the_closed_network(self):
        self.build()
        T.check_network(self.tmp / "o/plan-B.json", "api-only")
        with self.assertRaises(InputError):
            T.check_network(self.tmp / "o/plan-B.json", "host")
        self.assertEqual(self.run_cli("run_trials.py", "plan", "--cases", "c1", "--trials", 1, "--seed", 1, "--out", self.tmp / "d.json")[0], 0)
        T.check_network(self.tmp / "d.json", "host")
        self.assertEqual(self.run_cli("run_trials.py", "plan", "--held-out", "--cases", "c1", "--trials", 1, "--seed", 1, "--out", self.tmp / "h.json")[0], 0)
        with self.assertRaises(InputError):
            T.check_network(self.tmp / "h.json", "host")
