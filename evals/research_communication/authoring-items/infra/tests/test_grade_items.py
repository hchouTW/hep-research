"""grade_items.py: batches hide the calibration items, verdicts need a real quote, merged grades feed corpus/score."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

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
                    vs.append({"item": it["item"], "verdict": "named"})
                    continue
                vs.append({"item": it["item"], "file": it["file"], "line": 1, "quote": quote, "severity": "minor", "defect": None,
                           "verdict": "valid-unplanted" if ref in flip else verdict})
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

    def test_a_short_quote_counts_only_at_its_line(self):
        self.plan("--slots", "g1")
        self.answer(quote="12.1 T")  # line 1 is given: next to line 2 of m.tex, and line 1 of the calibration paper
        self.assertEqual(self.merge()[0], 0)
        put(self.r / "pub/q1/m.tex", "a\n" * 9 + LINE + "\n")
        self.assertEqual(self.merge()[0], 3)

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
        self.assertEqual([x for x in refs if not x.startswith("cal:")], ["rec-F3"])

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


if __name__ == "__main__":
    unittest.main()
