"""corpus.py on a synthetic trial: rows, card rows, images opened, graders' decision joined by finding id."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import corpus  # noqa: E402


def put(p, doc):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")


class Corpus(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)
        d = self.r / "out" / "q1__trial1"
        finding = {"id": "F1", "obligation_id": "ms-syst", "severity": "major", "claim": "c", "locator": {"material_id": "m.tex", "lines": "3"}}
        put(d / "store-export.json", {"commits": [{"objects": [{"id": "plan"}, {"id": "rec", "findings": [finding], "answers": [
            {"verdict": "violated", "finding_ids": ["F1"]}, {"verdict": "supported", "finding_ids": []}]}]}]})
        put(d / "record.json", {"status": "ok", "store_export": {"verify": "ok"}})
        put(d / "out" / "review-report.md", "x")
        put(d / "out" / "packets" / "a.json", {"figures": "fig.png"})
        lines = []
        for i, (path, shown) in enumerate((("/out/v/fig.png", "image"), ("/store/blobs/ab12", "image"), ("/case/no.png", "text"))):
            lines.append({"message": {"content": [{"type": "tool_use", "id": str(i), "name": "Read", "input": {"file_path": path}}]}})
            lines.append({"message": {"content": [{"type": "tool_result", "tool_use_id": str(i), "content": [{"type": shown}]}]}})
        put(d / "stream.jsonl", "".join(json.dumps(x) + "\n" for x in lines))
        put(self.r / "priv" / "q1" / "control.json", {})
        put(self.r / "priv" / "calibration-key" / "expected.json", {"verdicts": {"F1": "rejected"}})

    def grader(self, slot, verdict, calibration="rejected"):
        g = self.r / "grades" / "q1" / slot
        put(g / "record.json", {"status": "ok"})
        put(g / "out" / "calibration.json", {"verdicts": {"F1": calibration}})
        put(g / "out" / "adjudication.json", {"trials": {"trial1": {"defects": {}, "undetermined_named": False,
                                                                    "findings": {"F1": {"verdict": verdict, "severity": "minor", "defect": None}}}}})

    def run_it(self, *extra):
        with redirect_stdout(io.StringIO()) as o:
            code = corpus.main(["--outputs", str(self.r / "out"), "--private", str(self.r / "priv"), "--out", str(self.r / "c.jsonl"), *extra])
        return code, json.loads(o.getvalue()), [json.loads(x) for x in (self.r / "c.jsonl").read_text().splitlines()]

    def test_rows_and_facts(self):
        code, doc, rows = self.run_it()
        self.assertEqual((code, len(rows), rows[0]["card_row"], rows[0]["answer"], rows[0]["kind"]), (0, 1, "ms-syst", "violated", "control"))
        t = doc["trials"][0]
        self.assertEqual((t["images_opened"], t["packets_with_image_path"], t["answers"]), (["ab12", "fig.png"], 0, {"violated": 1, "supported": 1}))

    def test_verdict_needs_two_calibrated_graders(self):
        g = ("--grades", str(self.r / "grades"))
        self.grader("g1", "rejected")
        self.grader("g2", "rejected", calibration="matched")
        self.assertEqual(self.run_it(*g)[0], 3)
        self.grader("g2", "rejected")
        code, _, rows = self.run_it(*g)
        self.assertEqual((code, rows[0]["verdict"], rows[0]["how"]), (0, "rejected", "agree"))
        self.grader("g2", "valid-unplanted")
        self.assertEqual(self.run_it(*g)[0], 3)

    def test_card_rows(self):
        self.assertEqual([corpus.card_row(x) for x in ("ms-stat", "cit-Foo2020", "inf-x", "ms-statement")], ["ms-stat", "citation", "inf", "ms"])


if __name__ == "__main__":
    unittest.main()
