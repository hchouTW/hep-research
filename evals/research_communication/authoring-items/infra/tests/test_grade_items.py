"""grade_items.py: batches hide the calibration items, verdicts need a real quote, merged grades feed corpus/score."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import adjudicate as A  # noqa: E402
import grade_items as G  # noqa: E402
from tests.test_corpus import put  # noqa: E402

LINE = "The field was 12.1 T in the prototype run."


class Items(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = r = Path(t.name)
        put(r / "pub/q1/m.tex", "a\n" + LINE + "\nb\n")
        put(r / "pub/q1/case.json", {"prompt": "p"})
        put(r / "priv/q1/missing.json", {"missing": "the data table"})
        cal = r / "priv/calibration"
        put(cal / "manuscript.tex", LINE + "\n")
        put(cal / "defects.json", {"defects": [{"id": "d", "nature": "n", "locations": []}]})
        for i in range(4):
            put(cal / f"items/C{i}.json", {"item": f"C{i}", "file": "manuscript.tex", "lines": "1", "element": "e", "claim": "c", "evidence": "v"})
        put(r / "priv/calibration-key/expected.json", {"verdicts": {f"C{i}": "rejected" for i in range(4)}})
        rows = [{"instance": "q1", "finding": f"rec-F{i}", "file": "m.tex", "lines": "2", "claim": f"claim {i}", "element": "e", "evidence": "v"} for i in range(20)]
        rows[0]["missing_inputs"] = ["a table"]
        put(r / "corpus.jsonl", "".join(json.dumps(x) + "\n" for x in rows))
        self.common = ["--cases-root", str(r / "pub"), "--private", str(r / "priv")]

    def call(self, *argv):
        with redirect_stdout(io.StringIO()) as o:
            code = G.main([str(x) for x in argv])
        return code, json.loads(o.getvalue())

    def plan(self, *extra):
        return self.call("plan", "--corpus", self.r / "corpus.jsonl", *self.common, "--out", self.r / "items", "--seed", 1, "--batch", 10, *extra)

    def answer(self, slot="g1", verdict="rejected", quote=LINE, flip=()):
        for d in sorted((self.r / "items/q1" / slot).iterdir()):
            m = json.loads((d / "map.json").read_text())
            vs = []
            for it in json.loads((d / "items.json").read_text()):
                ref = m["items"][it["item"]]
                if it.get("kind"):
                    vs.append({"item": it["item"], "verdict": "named" if it["kind"] == "missing-input" else "false-premise", "file": it.get("file") or "m.tex", "line": 2, "quote": LINE})
                    continue
                vs.append({"item": it["item"], "file": it["file"], "line": 1, "quote": quote, "severity": "minor", "defect": None,
                           "verdict": "valid-unplanted" if G.split_ref(ref)[1] in flip else verdict})
            put(self.r / "runs/q1" / slot / d.name / "out/verdicts.json", {"verdicts": vs})

    def merge(self):
        return self.call("merge", "--items", self.r / "items", "--runs", self.r / "runs", *self.common, "--grades", self.r / "grades")

    def test_plan_covers_everything_once_and_hides_the_calibration(self):
        self.assertEqual(self.plan()[1]["batches"], 4)
        for slot in ("g1", "g2"):
            refs = []
            for d in (self.r / "items/q1" / slot).iterdir():
                refs += json.loads((d / "map.json").read_text())["items"].values()
                shown = (d / "items.json").read_text()
                self.assertNotIn("cal", shown)
                self.assertNotIn("rec-F", shown)
            self.assertEqual(len(refs), len(set(refs)))
            self.assertEqual(len(refs), 20 + 4 + 1)

    def test_a_verdict_without_a_real_quote_is_redone(self):
        self.plan("--slots", "g1")
        self.answer(quote="this text is nowhere in the paper")
        code, doc = self.merge()
        self.assertEqual((code, len(doc["redo"])), (3, 2))
        self.assertFalse((self.r / "grades/q1/g1").exists())

    def test_a_match_needs_a_listed_defect(self):
        self.plan("--slots", "g1")
        self.answer(verdict="matched")
        code, doc = self.merge()
        self.assertEqual((code, len(doc["redo"])), (3, 2))
        self.assertTrue(all("matched without a listed defect" in p for ps in doc["problems"].values() for p in ps))

    def test_a_finding_on_two_defects_reaches_both_and_a_split_on_one_goes_to_the_third(self):
        (self.r / "priv/q1/missing.json").unlink()
        put(self.r / "priv/q1/defects.json", {"defects": [{"id": x, "nature": "n", "locations": []} for x in ("d1", "d2", "d3")]})
        self.plan()

        def two(slot, **by):
            self.answer(slot)
            for f in (self.r / "runs/q1" / slot).glob("*/out/verdicts.json"):
                m, doc = json.loads((self.r / "items/q1" / slot / f.parts[-3] / "map.json").read_text())["items"], json.loads(f.read_text())
                for v in doc["verdicts"]:
                    if (x := by.get(m[v["item"]][-2:])):
                        v.update(verdict="matched", defect=x[0], also=x[1:])
                put(f, doc)
        two("g1", F3=["d1", "d2"], F4=["d1", "d2"], F5=["d3"])
        two("g2", F3=["d2", "d1"], F4=["d1"], F5=["d3"])
        self.assertEqual(self.merge()[0], 0)
        adj = {s: A.read_adj(self.r / "grades/q1" / s) for s in ("g1", "g2")}
        self.assertTrue(adj["g1"]["trial1"]["defects"]["d2"]["detected"])
        got, notes = A.decided(adj, ["d1", "d2", "d3"], False, per_item=True)
        self.assertEqual([got["trial1"]["findings"]["rec-F3"][k] for k in ("verdict", "defect", "also")], ["matched", "d1", ["d2"]])
        self.assertIn("trial1:finding:rec-F4", [k for k, _ in notes])
        two("g2", F3=["d1", "d9"])
        self.assertEqual(self.merge()[0], 3)  # an unknown second defect is refused

    def test_after_giving_up_the_third_grader_and_then_the_rule_decide(self):
        self.plan()
        self.answer("g1", quote="this text is nowhere in the paper")
        self.answer("g2")
        code, doc = self.call("merge", "--items", self.r / "items", "--runs", self.r / "runs", *self.common, "--grades", self.r / "grades", "--give-up")
        self.assertEqual((code, len(doc["given_up"]), doc["calibration"]["q1/g1"]["passed"], doc["calibration"]["q1/g2"]["passed"]), (0, 2, False, True))
        code, doc = self.call("plan", "--corpus", self.r / "corpus.jsonl", *self.common, "--out", self.r / "items3", "--seed", 1, "--splits", self.r / "grades")
        refs = {x for d in (self.r / "items3/q1/g3").iterdir() for x in json.loads((d / "map.json").read_text())["items"].values() if not x.startswith("cal:")}
        self.assertEqual(refs, {f"1:rec-F{i}" for i in range(20)})

    def test_a_replacement_grader_is_planned_and_used(self):
        self.plan("--slots", "g1r,g2")
        self.assertEqual(sorted(p.name for p in (self.r / "items/q1").iterdir()), ["g1r", "g2"])
        for s in ("g1r", "g2"):
            self.answer(s)
        self.assertEqual(self.merge()[0], 0)
        self.assertEqual(G.panel.effective("g1", {p.name for p in (self.r / "grades/q1").iterdir()}), "g1r")

    def test_a_short_quote_counts_only_at_its_line(self):
        self.plan("--slots", "g1")
        self.answer(quote="12.1 T")  # line 1 is given: next to line 2 of m.tex, and line 1 of the calibration paper
        self.assertEqual(self.merge()[0], 0)
        put(self.r / "pub/q1/m.tex", "a\n" * 9 + LINE + "\n")
        self.assertEqual(self.merge()[0], 3)

    def test_a_small_copying_slip_passes_an_invented_quote_does_not(self):
        for quote, ok in (("the field was 12.1 T in the prototype run", True), ("The field was never given in the prototype run", False),
                          ("The field was 21.1 T in this run", False)):
            v = {"file": "P1/m.tex", "line": 2, "quote": quote}
            self.assertEqual(G.unsupported(v, self.r / "pub/q1", "P1") == "", ok, quote)

    def test_a_raw_tab_inside_a_quoted_table_row_is_read(self):
        put(self.r / "v.json", '{"verdicts": [{"item": "I1", "quote": "72\t& 89"}]}')
        self.assertEqual(G.read_verdicts(self.r / "v.json")["I1"]["quote"], "72\t& 89")

    def test_merge_and_third_grader_on_splits_only(self):
        self.plan()
        self.answer("g1")
        self.answer("g2", flip=("rec-F3",))
        code, doc = self.merge()
        self.assertEqual(code, 0)
        self.assertTrue(all(c["passed"] for c in doc["calibration"].values()))
        adj = json.loads((self.r / "grades/q1/g1/out/adjudication.json").read_text())["trials"]["trial1"]
        self.assertEqual((len(adj["findings"]), adj["undetermined_named"]), (20, True))
        code, doc = self.call("plan", "--corpus", self.r / "corpus.jsonl", *self.common, "--out", self.r / "i3", "--seed", 1, "--splits", self.r / "grades")
        self.assertEqual(doc["batches"], 1)
        refs = json.loads((self.r / "i3/q1/g3/b1/map.json").read_text())["items"].values()
        self.assertEqual([x for x in refs if not x.startswith("cal:")], ["1:rec-F3"])

    def test_items_of_several_trials_stay_apart_and_queries_have_their_own_verdicts(self):
        base = {"instance": "q1", "finding": "rec-F1", "file": "m.tex", "lines": "2", "claim": "c", "element": "e", "evidence": "v"}
        rows = [{**base, "trial": 1, "missing_inputs": ["a table"]}, {**base, "trial": 2, "missing_inputs": []},
                {"instance": "q1", "trial": 2, "finding": "N1-i1", "cls": "query", "claim": "Which field?"}, {"instance": "q1", "trial": 3, "finding": None, "missing_inputs": []}]
        put(self.r / "corpus.jsonl", "".join(json.dumps(x) + "\n" for x in rows))
        self.plan("--slots", "g1")
        self.answer()
        self.assertEqual(self.merge()[0], 0)
        adj = json.loads((self.r / "grades/q1/g1/out/adjudication.json").read_text())["trials"]
        self.assertEqual({t: sorted(x["findings"]) for t, x in adj.items()}, {"trial1": ["rec-F1"], "trial2": ["N1-i1", "rec-F1"], "trial3": []})
        self.assertEqual(adj["trial2"]["findings"]["N1-i1"]["verdict"], "false-premise")
        d = next(d for d in (self.r / "items/q1/g1").iterdir() if "2:N1-i1" in (d / "map.json").read_text())
        m = json.loads((d / "map.json").read_text())["items"]
        f = self.r / "runs/q1/g1" / d.name / "out/verdicts.json"
        doc = json.loads(f.read_text())
        for v in doc["verdicts"]:
            if m[v["item"]] == "2:N1-i1":
                v["verdict"] = "rejected"  # a finding's verdict on a query
        put(f, doc)
        self.assertEqual(self.merge()[0], 3)

    def test_queries_never_share_a_batch_with_findings(self):
        rows = [json.loads(x) for x in (self.r / "corpus.jsonl").read_text().splitlines()]
        for r, c in zip(rows[:6], ("query", "observation") * 3):
            r["cls"] = c
        put(self.r / "corpus.jsonl", "".join(json.dumps(x) + "\n" for x in rows))
        put(self.r / "priv/calibration/items/Q1.json", {"item": "Q1", "cls": "query", "file": "manuscript.tex", "claim": "c"})
        put(self.r / "priv/calibration-key/expected.json", {"verdicts": {**{f"C{i}": "rejected" for i in range(4)}, "Q1": "valid"}})
        self.plan("--slots", "g1")
        refs = []
        for d in sorted((self.r / "items/q1/g1").iterdir()):
            kinds = {i.get("kind", "finding") for i in json.loads((d / "items.json").read_text())} - {"missing-input"}
            self.assertFalse("finding" in kinds and len(kinds) > 1, kinds)
            refs += json.loads((d / "map.json").read_text())["items"].values()
        self.assertEqual((len(refs), len(set(refs))), (26, 26))  # 20 items, 5 for calibration, the missing input

    def test_each_item_lists_the_verdicts_the_check_accepts_for_it(self):
        rows = [json.loads(x) for x in (self.r / "corpus.jsonl").read_text().splitlines()]
        rows += [{"instance": "q1", "finding": f"N{i}", "cls": c, "claim": "c"} for i, c in enumerate(("query", "observation"))]
        put(self.r / "corpus.jsonl", "".join(json.dumps(x) + "\n" for x in rows))
        self.plan("--slots", "g1")
        seen = {}
        for d in (self.r / "items/q1/g1").iterdir():
            for it in json.loads((d / "items.json").read_text()):
                seen.setdefault(it.get("kind", "finding"), set()).add(tuple(it["allowed_verdicts"]))
        self.assertEqual(seen, {"finding": {("matched", "valid-unplanted", "rejected")}, "query": {("matched", "valid", "false-premise")},
                                "observation": {("valid", "false-premise")}, "missing-input": {("named", "not-named")}})

    def test_the_third_grader_is_asked_about_a_split_on_the_missing_input(self):
        self.plan()
        for s in ("g1", "g2"):
            self.answer(s)
        for d in (self.r / "runs/q1/g2").iterdir():
            f = d / "out/verdicts.json"
            f.write_text(f.read_text().replace('"named"', '"not-named"'))
        self.merge()
        _, doc = self.call("plan", "--corpus", self.r / "corpus.jsonl", *self.common, "--out", self.r / "i3", "--seed", 1, "--splits", self.r / "grades")
        self.assertEqual(doc["batches"], 1)
        refs = json.loads((self.r / "i3/q1/g3/b1/map.json").read_text())["items"].values()
        self.assertEqual([x for x in refs if not x.startswith("cal:")], ["1:missing"])

    def test_calibration_that_a_constant_answer_passes_is_refused(self):
        import seal
        items = {"C0": "matched", "C1": "valid-unplanted", "C2": "rejected", "C3": "rejected"}
        put(self.r / "priv/calibration-key/expected.json", {"grades": [{"item": k, "verdict": v} for k, v in items.items()]})
        self.assertEqual(seal.constant_score(self.r / "priv"), 0.5)
        put(self.r / "ev/private/x", "")
        (self.r / "ev/public").mkdir()
        for lab, code in ((items, 0), (dict.fromkeys(items, "rejected"), 1)):
            import shutil
            shutil.rmtree(self.r / "ev/private")
            shutil.copytree(self.r / "priv", self.r / "ev/private")
            put(self.r / "ev/private/calibration-key/expected.json", {"grades": [{"item": k, "verdict": v} for k, v in lab.items()]})
            with redirect_stdout(io.StringIO()):
                self.assertEqual(seal.main(["check-calibration", str(self.r / "ev")]), code)

    def test_a_grader_that_always_answers_the_same_fails_calibration(self):
        put(self.r / "priv/calibration-key/expected.json", {"verdicts": {"C0": "matched", "C1": "valid-unplanted", "C2": "rejected", "C3": "rejected"}})
        self.plan("--slots", "g1")
        for v in ("rejected", "valid-unplanted"):
            self.answer(verdict=v)
            self.assertFalse(self.merge()[1]["calibration"]["q1/g1"]["passed"])

    def test_stage_never_shows_key_map_or_prompt(self):
        self.plan("--slots", "g1")
        to = self.r / "stage"
        to.mkdir()
        G.stage(self.r / "items/q1/g1/b1", "q1", self.r / "pub", self.r / "priv", to)
        names = sorted(p.name for p in to.rglob("*") if p.is_file())
        self.assertEqual(names, ["items.json", "m.tex", "manuscript.tex", "planted.json"])

    def test_classify_plan_and_merge(self):
        import classify as C
        rows = [{"instance": "q1", "kind": "missing", "finding": f"F{i}", "claim": "c", "verdict": v}
                for i, v in enumerate(("matched", "rejected", "valid-unplanted"))]
        put(self.r / "g.jsonl", "".join(json.dumps(x) + "\n" for x in rows))

        def call(*argv):
            with redirect_stdout(io.StringIO()) as o:
                code = C.main([str(x) for x in argv])
            return code, json.loads(o.getvalue())
        self.assertEqual(call("plan", "--corpus", self.r / "g.jsonl", "--out", self.r / "ci", "--seed", 1, "--slot", "s")[1]["items"], 2)
        merge = ("merge", "--items", self.r / "ci", "--runs", self.r / "cr", "--cases-root", self.r / "pub", "--corpus", self.r / "g.jsonl",
                 "--slot", "s", "--out", self.r / "o.jsonl")
        for quote, want in (("nowhere in the paper", 3), (LINE, 0)):
            put(self.r / "cr/q1/s/b1/out/verdicts.json", {"verdicts": [
                {"item": i, "cause": "b", "changes": "nothing", "file": "papers/P1/m.tex", "line": 2, "quote": quote} for i in ("I1", "I2")]})
            self.assertEqual(call(*merge)[0], want)
        got = {r["finding"]: r["cause"] for r in map(json.loads, (self.r / "o.jsonl").read_text().splitlines())}
        self.assertEqual(got, {"F0": None, "F1": "b", "F2": "b"})


if __name__ == "__main__":
    unittest.main()
