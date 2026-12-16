"""Round 3: per-case merge of quality and NR items in decide (item 1) and per-dimension power (item 5)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.fixtures import INFRA

sys.path.insert(0, str(INFRA))

import permutation as P  # noqa: E402
import simulate as S  # noqa: E402
from e0.common import InputError  # noqa: E402


def runs(rows):
    return {"baseline": [dict(r) for r in rows], "candidate": [dict(r) for r in rows]}


class MergePerCase(unittest.TestCase):
    def setUp(self):
        # three cases with W1 quality items; case c0 also has an NR item (W2) graded on the same outputs
        self.q_items = {f"c{k}": {"q1": "W1", "q2": "W1"} for k in range(3)}
        self.q_runs = {c: runs([{"q1": 1, "q2": 0}] * 3) for c in self.q_items}
        self.nr_items = {"c0": {"n1": "W2"}, "i1": {"x": "W0"}}
        self.nr_runs = {"c0": runs([{"n1": 1}] * 3), "i1": runs([{"x": 1}] * 3)}

    def test_case_with_both_keeps_its_quality_items(self):
        items, rr = P.merge_sets({"items": self.q_items, "runs": self.q_runs},
                                 {"items": self.nr_items, "runs": self.nr_runs})
        self.assertEqual(items["c0"], {"q1": "W1", "q2": "W1", "n1": "W2"})
        self.assertEqual(rr["c0"]["baseline"][0], {"q1": 1, "q2": 0, "n1": 1})
        self.assertEqual(len(rr["c0"]["candidate"]), 3)
        d = P.decide({"items": self.q_items, "runs": self.q_runs}, {"items": self.nr_items, "runs": self.nr_runs},
                     [], n_perm=50)
        self.assertIn("W1", d["max_t"]["family"])  # the old dict merge left W1 in 2 cases, outside the family
        self.assertEqual(d["max_t"]["descriptive"]["W2"]["cases"], 1)
        # one relabelling per case: max-T on the merged input equals max-T on hand-merged data
        hand_items = {**self.q_items, "c0": items["c0"], "i1": {"x": "W0"}}
        hand_runs = {**self.q_runs, "c0": rr["c0"], "i1": self.nr_runs["i1"]}
        self.assertEqual(P.max_t(hand_items, hand_runs, 50, 1), d["max_t"])
        # inputs are not modified by the merge
        self.assertEqual(self.q_runs["c0"]["baseline"][0], {"q1": 1, "q2": 0})

    def test_tied_scores_merge_without_split(self):
        q_runs = {c: runs([{"q1": 1, "q2": 1}] * 3) for c in self.q_items}
        nr_runs = {"c0": runs([{"n1": 0}] * 3), "i1": runs([{"x": 0}] * 3)}
        d = P.decide({"items": self.q_items, "runs": q_runs}, {"items": self.nr_items, "runs": nr_runs}, [],
                     n_perm=50)
        self.assertEqual(d["max_t"]["p_adjusted"]["W1"], 1.0)  # all relabellings tie: never significant
        self.assertTrue(d["rule2"])
        self.assertFalse(d["rule1"])

    def test_collisions_refused(self):
        bad_items = {"c0": {"q1": "W5"}}
        with self.assertRaises(InputError):
            P.merge_sets({"items": self.q_items, "runs": self.q_runs},
                         {"items": bad_items, "runs": {"c0": runs([{"q1": 1}] * 3)}})
        with self.assertRaises(InputError):  # same item, same dimension, different verdict
            P.merge_sets({"items": self.q_items, "runs": self.q_runs},
                         {"items": {"c0": {"q1": "W1"}}, "runs": {"c0": runs([{"q1": 0}] * 3)}})
        with self.assertRaises(InputError):  # run counts differ
            P.merge_sets({"items": self.q_items, "runs": self.q_runs},
                         {"items": {"c0": {"n1": "W2"}}, "runs": {"c0": runs([{"n1": 1}] * 2)}})
        same = P.merge_sets({"items": self.q_items, "runs": self.q_runs},
                            {"items": {"c0": {"q1": "W1"}}, "runs": {"c0": runs([{"q1": 1}] * 3)}})
        self.assertEqual(same[0]["c0"], {"q1": "W1", "q2": "W1"})


class SimulationSharedCases(unittest.TestCase):
    def test_nr_items_share_case_and_outputs(self):
        import numpy as np
        cfg = {"cases": [{"id": "a", "items": {"W1": 2}, "nr_items": {"W1": 1, "W0": 1}, "hold_rate": 0.5,
                          "nr_hold_rate": 1.0}], "nr": [{"id": "i1", "items": {"W0": 2}, "hold_rate": 1.0}],
               "runs": 3, "run_sd": 0.5}
        q, nr, crit = S.draw(np.random.default_rng(1), cfg, 0.2)
        self.assertEqual(set(q["items"]), {"qa"})
        self.assertEqual(set(nr["items"]), {"qa", "ni1"})
        self.assertFalse(set(q["items"]["qa"]) & set(nr["items"]["qa"]))  # distinct item ids
        self.assertEqual(len(nr["runs"]["qa"]["candidate"]), 3)
        self.assertTrue(all(all(v == 1 for v in r.values()) for r in nr["runs"]["qa"]["candidate"]))
        self.assertEqual(len(crit), 6)
        self.assertEqual(S.dimension_cases(cfg)["W1"], 1)
        self.assertEqual(S.dimension_cases(cfg)["W0"], 2)

    def test_rate_list_length_checked(self):
        import numpy as np
        cfg = {"cases": [{"id": "a", "items": {"W1": 2}, "item_rates": {"W1": [0.5]}, "hold_rate": 0.5}], "runs": 3}
        with self.assertRaises(InputError):
            S.draw(np.random.default_rng(1), cfg, 0.0)


class Power(unittest.TestCase):
    def test_power_per_dimension(self):
        cfg = {"cases": [{"id": f"c{i}", "items": {"W1": 3, "W4": 2}, "hold_rate": 0.8} for i in range(4)]
               + [{"id": "c9", "items": {"W9": 3}, "hold_rate": 0.8, "nr_items": {"W0": 1}}],
               "nr": [{"id": "i1", "items": {"W0": 4}, "hold_rate": 0.9}],
               "runs": 3, "n_sim": 2, "seed": 5, "n_perm_maxt": 30, "power_n_sim": 4, "power_delta": 0.6}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "c.json"
            f.write_text(json.dumps(cfg))
            p = subprocess.run([sys.executable, "-B", str(INFRA / "simulate.py"), "ew", "--config", str(f)],
                               capture_output=True, text=True)
        doc = json.loads(p.stdout)
        pw = doc["power"]
        self.assertEqual(doc["dimension_cases"], {"W0": 2, "W1": 4, "W4": 4, "W9": 1})
        self.assertEqual(pw["unable"], ["W0", "W9"])
        self.assertEqual(pw["dimensions"]["W9"]["power_max_t"], 0.0)
        self.assertIn("cannot reach significance", pw["dimensions"]["W9"]["note"])
        self.assertTrue(pw["dimensions"]["W1"]["in_family"])
        self.assertGreaterEqual(pw["dimensions"]["W1"]["power_max_t"], 0.5)  # a large regression is found
        self.assertEqual(pw["regression"], 0.6)
        self.assertEqual(set(pw["dimensions"]), {"W0", "W1", "W4", "W9"})

    def test_power_can_be_skipped_and_dimensions_checked(self):
        cfg = {"cases": [{"id": "a", "items": {"W11": 1}, "hold_rate": 0.5}]}
        with self.assertRaises(InputError):
            S.dimension_cases(cfg)


if __name__ == "__main__":
    unittest.main()
