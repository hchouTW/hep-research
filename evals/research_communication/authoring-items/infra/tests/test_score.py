"""EV2, EV6, EV7: intervals near the ceiling, the E-R2 measures and decision rule, the pre-freeze simulation."""
from __future__ import annotations

import json
import sys
import unittest

import numpy as np

from tests.fixtures import INFRA, Tmp, write

sys.path.insert(0, str(INFRA))

import intervals as V  # noqa: E402
import permutation as P  # noqa: E402
import score as S  # noqa: E402
import simulate_er2 as M  # noqa: E402

BRIEF_A = [1.0] * 7 + [8 / 9]  # paper-quality per-brief values: the studentized interval gave [0.986, 1.005]


class Intervals(unittest.TestCase):
    def test_bounds_stay_in_range_and_cover_more_than_the_old_interval(self):
        r = V.mean_interval(BRIEF_A, seed=1)
        self.assertEqual((r["method"], r["degenerate"]), ("BCa bootstrap over instances", False))
        self.assertTrue(0 <= r["low"] < 8 / 9 + 0.1 and r["high"] <= 1.0, r)
        self.assertLess(r["low"], 0.986)

    def test_equal_values_are_degenerate_and_get_the_exact_interval(self):
        r = V.mean_interval([1.0] * 11, seed=1, exact=(25, 25))
        self.assertTrue(r["degenerate"])
        self.assertAlmostEqual(r["low"], 0.8628, 3)
        self.assertIn("Clopper-Pearson", r["method"])
        self.assertIsNone(V.mean_interval([1.0] * 11, seed=1)["low"])

    def test_the_old_function_is_clipped_and_flagged(self):
        import adjudicate as A
        from types import SimpleNamespace
        a = SimpleNamespace(boot=999, level=0.95)
        self.assertLessEqual(A.d_block(BRIEF_A, a, np.random.default_rng(1))["high"], 1.0)
        self.assertTrue(A.d_block([1.0] * 8, a, np.random.default_rng(1))["degenerate"])

    def test_sign_flips_over_papers(self):
        self.assertEqual(V.sign_flip([-1] * 5), 1 / 32)
        self.assertEqual(V.sign_flip([-1, 1]), 0.75)
        rng = np.random.default_rng(4)
        d = rng.integers(-5, 6, 8)
        signs = np.array(np.meshgrid(*[[-1, 1]] * 8)).reshape(8, -1)
        self.assertEqual(V.sign_flip([V.Fraction(int(x), 6) for x in d]), float((d @ signs <= d.sum()).mean()))
        self.assertIsNone(V.sign_flip([]))


def item(arm, inst, trial, verdict, n=1, **kw):
    base = {"arm": arm, "instance": inst, "trial": trial, "verdict": verdict, "severity": "minor", "cause": "r", "changes": "claim"}
    return [{**base, "finding": f"{verdict}{i}", **kw} for i in range(n)]


def trial(arm, inst, t, kind="control", **kw):
    return {"arm": arm, "instance": inst, "trial": t, "kind": kind, "status": "ok", "source": "SP1", **kw}


class Score(Tmp):
    def score(self, items, trials, *extra):
        write(self.tmp / "i.jsonl", "".join(json.dumps(x) + "\n" for x in items))
        write(self.tmp / "t.jsonl", "".join(json.dumps(x) + "\n" for x in trials))
        code, doc, _ = self.run_cli("score.py", "--items", self.tmp / "i.jsonl", "--trials", self.tmp / "t.jsonl", "--out", self.tmp / "r.json", *extra)
        return code, doc, json.loads((self.tmp / "r.json").read_text()) if (self.tmp / "r.json").exists() else None

    def test_burden_counts_rejected_and_immaterial_findings_only(self):
        items = (item("B", "c1", 1, "rejected", 2, severity="major") + item("B", "c1", 1, "valid-unplanted", 3)
                 + item("B", "c1", 1, "valid-unplanted", 4, changes="nothing", finding="x") + item("B", "c1", 1, "valid-unplanted", 1, cause="e", changes="nothing")
                 + item("B", "c1", 1, "rejected", 1, adoption="not-adopted")
                 + item("B", "c1", 1, "false-premise", 1, cls="query", material_flag="material")
                 + item("B", "c1", 1, "false-premise", 1, cls="query", material_flag="minor") + item("B", "c1", 1, "valid", 5, cls="observation"))
        code, _, r = self.score(items, [trial("B", "c1", 1)])
        self.assertEqual(code, 0)
        c = r["arms"]["B"]["controls"]
        self.assertEqual((c["burden_per_trial"], c["sensitivity_burden_per_trial"], c["submitted_burden_per_trial"]), (7, 9, 8))
        self.assertEqual(c["all_empty_per_trial"], 9)
        self.assertEqual((c["rejected_per_trial"], c["immaterial_per_trial"], c["material_per_trial"], c["rejected_majors_per_trial"]), (2, 5, 3, 2))
        self.assertEqual((c["any_rejected"]["k"], c["any_rejected"]["n"]), (1, 1))
        self.assertEqual(r["arms"]["B"]["per_trial"], {"findings": 10, "not_adopted": 1, "observations": 5, "queries_material": 1, "queries_minor": 1,
                                                                 "raised_outside_the_plan_not_graded": 0, "marks_not_placed": 0, "words_per_finding": 0})

    def test_detection_needs_a_presented_finding(self):
        d = {"kind": "defect", "defects": {"d1": "number-changed", "d2": "cl-changed"}, "defect_rows": {"d2": "ms-stat"}, "triage": {"ms-stat": "not-applicable"}}
        items = (item("B", "k1", 1, "matched", 1, defect="d1") + item("B", "k1", 1, "matched", 1, defect="d2", adoption="not-adopted")
                 + item("B", "k1", 2, "matched", 1, defect="d2", cls="query"))
        _, _, r = self.score(items, [trial("B", "k1", 1, **d), trial("B", "k1", 2, **{**d, "status": "failed"})])
        x = r["arms"]["B"]["detection"]
        self.assertEqual(x["MC"]["D"], 0.25)  # d1 in one of two trials; the failed trial detects nothing
        self.assertEqual([(y["defect"], y["trial"]) for y in x["lost_after_verification"]], [("d2", 1)])
        self.assertEqual(x["query_matches"], 0)  # a failed trial does not count
        self.assertEqual([y["defect"] for y in x["triaged_away"]], ["d2", "d2"])

    def test_one_finding_is_credited_with_every_defect_it_names(self):
        d = {"kind": "defect", "defects": {"d1": "number-changed", "d2": "systematic-removed"}}
        _, _, r = self.score(item("B", "k1", 1, "matched", 1, defect="d1", also=["d2"]), [trial("B", "k1", 1, **d)])
        self.assertEqual(r["arms"]["B"]["detection"]["MC"]["D"], 1.0)
        self.assertEqual(r["arms"]["B"]["precision_on_defect_instances"]["strict"], 1.0)  # still one finding
        code, *_ = self.score(item("B", "k1", 1, "matched", 1, defect="d1", also=["d9"]), [trial("B", "k1", 1, **d)])
        self.assertEqual(code, 2)

    def two_arms(self, a, b, **kw):
        items, trials = [], []
        for i in range(14):
            for arm, n, ts in (("A", a, 2), ("B", b, 3)):
                for t in range(1, ts + 1):
                    trials.append(trial(arm, f"c{i}", t))
                    items += item(arm, f"c{i}", t, "valid-unplanted", n + (i + t) % 3, changes="nothing")
                    items += item(arm, f"c{i}", t, "valid-unplanted", 4, finding=f"m{t}")
        for i in range(11):
            for t in (1, 2, 3):
                trials.append(trial("B", f"k{i}", t, kind="defect", defects={"d1": "number-changed", "d2": "cl-changed"}))
                items += item("B", f"k{i}", t, "matched", 1, defect="d1") + item("B", f"k{i}", t, "matched", 1, defect="d2")
        return self.score(items, trials, *kw.get("extra", ()))

    def test_decision_rule(self):
        _, doc, r = self.two_arms(16, 8)
        self.assertEqual([r["decision"][f"rule{k}"] for k in (1, 2, 3, 4, 6)], [True] * 5)
        self.assertLess(r["decision"]["burden"]["p_b_lower"], 0.001)
        _, _, same = self.two_arms(12, 12)
        self.assertFalse(same["decision"]["rule1"])
        _, _, worse = self.two_arms(8, 16)
        self.assertEqual((worse["decision"]["rule1"], worse["decision"]["rule2"]), (False, False))

    def test_renaming_empty_findings_as_queries_does_not_pass(self):
        def items(arm, i, t, n, renamed):
            k = n // 2 if renamed else 0
            return item(arm, i, t, "valid-unplanted", n - k, changes="nothing") + item(arm, i, t, "false-premise", k - k // 2, cls="query", material_flag="minor") \
                + item(arm, i, t, "valid", k // 2, cls="query", material_flag="minor", changes="nothing") + item(arm, i, t, "valid-unplanted", 4, finding="m")
        its, trials = [], []
        for i in range(14):
            for arm, ts in (("A", 2), ("B", 3)):
                for t in range(1, ts + 1):
                    trials.append(trial(arm, f"c{i}", t))
                    its += items(arm, f"c{i}", t, 16 + (i + t) % 3, arm == "B")
        _, _, r = self.score(its, trials)
        self.assertEqual((r["decision"]["rule1"], r["decision"]["rule2"]), (True, False))

    def test_a_failed_trial_of_arm_b_counts_against_it(self):
        import score as SC
        ts = [trial("A", "c1", 1), trial("A", "c1", 2), trial("B", "c1", 1), trial("B", "c1", 2, status="failed"),
              trial("B", "d1", 1, kind="mc", status="failed"), trial("A", "c1", 3, status="failed")]
        by = {("A", "c1", 1): item("A", "c1", 1, "rejected", 3), ("A", "c1", 2): item("A", "c1", 2, "rejected", 5), ("B", "c1", 1): []}
        by = {k: [{"cls": "finding", "adoption": "unverified", **i} for i in v] for k, v in by.items()}
        got, items, lost = SC.with_failures(ts, by)
        self.assertEqual(lost, 2)
        by2 = {**by, ("B", "c1", 1): [{"cls": "finding", "adoption": "unverified", **i} for i in item("B", "c1", 1, "rejected", 7, severity="major")]}
        worst = SC.counts(SC.with_failures(ts, by2)[1]["B", "c1", 2])
        self.assertEqual((worst["burden"], worst["rejected_majors"]), (7, 7))  # its own worst review, where that is worse than arm A's
        self.assertEqual(SC.counts(items["B", "c1", 2])["burden"], 5)  # arm A's highest on that paper
        self.assertEqual(items["B", "d1", 1], [])  # nothing detected
        self.assertEqual([t["status"] for t in got if t["arm"] == "B"], ["ok"] * 3)
        self.assertEqual([t["status"] for t in got if t["arm"] == "A"], ["ok", "ok", "failed"])
        self.assertNotIn(("B", "c1", 2), by)

    def test_losing_real_problems_fails(self):
        its, trials = [], []
        for i in range(14):
            for arm, n in (("A", 20), ("B", 5)):
                trials.append(trial(arm, f"c{i}", 1))
                its += item(arm, f"c{i}", 1, "valid-unplanted", n) + item(arm, f"c{i}", 1, "rejected", n)
        _, _, r = self.score(its, trials)
        self.assertEqual((r["decision"]["rule6"], r["decision"]["material_on_controls"]["ratio"]), (False, 0.25))

    def test_shared_defects_isolation_and_language(self):
        d = {"kind": "defect", "defects": {"d1": "number-changed", "d2": "cl-changed"}}
        its = item("A", "k1", 1, "matched", 1, defect="d1") + item("A", "k1", 1, "matched", 1, defect="d2") + item("B", "k1", 2, "matched", 1, defect="d2") \
            + item("A", "k2", 1, "matched", 1, defect="d1") + item("B", "k2", 2, "matched", 1, defect="d1") + item("B", "k2", 2, "valid-unplanted", 1, cause=None, changes=None) \
            + [x for a in "AB" for d in ("d1", "d2") for x in item(a, "k3", 1 if a == "A" else 2, "matched", 1, defect=d)]
        trials = [trial("A", "k3", 1, **d), trial("B", "k3", 2, **d), trial("A", "k1", 1, **d), trial("B", "k1", 2, **d, isolated=False), trial("A", "k2", 1, **d, language="zh"), trial("B", "k2", 2, **d, language="zh")]
        code, _, r = self.score(its, trials)
        s = r["decision"]["shared_defect_instances"]
        self.assertEqual((code, s["instances"], s["d_b_minus_a"], s["always_in_a_never_in_b"]), (0, 3, -0.5 / 3, ["k1:d1"]))
        self.assertTrue(-1 <= s["low"] <= -0.5 / 3 <= s["high"] <= 1)
        self.assertEqual(r["arms"]["B"]["trials"]["not_isolated"], ["k1#2"])
        self.assertIsNone(r["arms"]["B"]["precision_on_defect_instances"]["material_or_matched"])  # not read there
        self.assertEqual((r["arms"]["A"]["detection"]["MC"]["N"], r["english"]["A"]["detection"]["MC"]["N"]), (3, 2))

    def test_unclassified_finding_is_incomplete_never_counted_as_good(self):
        code, doc, _ = self.score(item("A", "c1", 1, "valid-unplanted", 1, cause=None, changes=None), [trial("A", "c1", 1)])
        self.assertEqual((code, doc["status"], doc["unclassified"]), (3, "incomplete", 1))
        self.assertEqual(self.score(item("A", "c1", 9, "rejected"), [trial("A", "c1", 1)])[0], 2)  # an item of no trial


class Matched(Tmp):
    def test_a_match_on_a_control_or_to_an_unknown_defect_is_refused(self):
        for kind, extra in (("control", {}), ("defect", {"defects": {"d1": "number-changed"}})):
            t = {"arm": "B", "instance": "q", "trial": 1, "kind": kind, "status": "ok", **extra}
            write(self.tmp / "t.jsonl", json.dumps(t) + "\n")
            write(self.tmp / "i.jsonl", json.dumps({"instance": "q", "trial": 1, "finding": "F", "cls": "finding", "verdict": "matched", "defect": "d9", "severity": "minor"}) + "\n")
            self.assertEqual(self.run_cli("score.py", "--items", self.tmp / "i.jsonl", "--trials", self.tmp / "t.jsonl", "--out", self.tmp / "o.json", "--boot", 99)[0], 2)


class Simulation(unittest.TestCase):
    def test_fast_permutation_equals_the_exact_tool(self):
        rng = np.random.default_rng(3)
        for _ in range(5):
            a, b = rng.integers(0, 12, (6, 2)), rng.integers(0, 9, (6, 3))
            ref = P.analyse({str(i): {"baseline": [P.frac(-int(x)) for x in a[i]], "candidate": [P.frac(-int(x)) for x in b[i]]} for i in range(6)})
            lower, higher = M.exact_p(a, b)
            self.assertAlmostEqual(lower, ref["p_candidate_better_float"], 12)
            self.assertAlmostEqual(higher, ref["p_baseline_better_float"], 12)

    def test_type_one_error_and_power(self):
        base = {"controls": 14, "burden": [20, 18, 17, 21, 18, 16, 21, 9], "cv": 0.2, "n_sim": 300, "seed": 1}
        self.assertLessEqual(M.rule1_rate({**base, "ratio": 1.0}), 0.09)
        self.assertGreaterEqual(M.rule1_rate({**base, "ratio": 0.5}), 0.95)

    def test_a_ratio_that_differs_between_papers_costs_power(self):
        base = {"controls": 6, "burden": [6, 5, 7], "cv": 0.0, "n_sim": 400, "seed": 2, "ratio": 0.7}
        self.assertEqual(M.rule1_rate(base), M.rule1_rate({**base, "ratio_sd": 0.0}))
        self.assertLess(M.rule1_rate({**base, "ratio_sd": 1.0}), M.rule1_rate(base))

    def test_queries_material_findings_and_failures_enter_the_decision(self):
        base = {"controls": 14, "burden": [18, 15, 11, 23, 22, 14, 21, 7], "cv": 0.0, "n_sim": 60, "seed": 5, "ratio": 0.45, "d_b": 0.98, "spread": 20.0}
        free = M.simulate(base)
        self.assertGreater(free["rule2"], 0.9)
        self.assertLess(M.simulate({**base, "empty_queries": [9, 10]})["rule2"], 0.2)
        self.assertEqual(M.simulate({**base, "material": [24], "material_ratio": 0.4})["rule6"], 0)
        self.assertLess(M.simulate({**base, "trial_failure": 0.02})["all"], free["all"])

    def test_papers_that_change_both_ways_are_no_improvement(self):
        r = M.simulate({"controls": 14, "burden": [18, 15, 11, 23, 22, 14, 21, 7], "cv": 0.0, "n_sim": 400, "seed": 3, "ratio": 1.0, "ratio_sd": 0.56})
        self.assertGreater(r["rule1_within"], 0.12)  # the test within papers alone
        self.assertLessEqual(r["rule1"], 0.09)


if __name__ == "__main__":
    unittest.main()
