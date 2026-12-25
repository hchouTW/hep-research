"""classify.py: two readers decide materiality, a third only what they split on."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import classify as C  # noqa: E402


class Combine(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)

    def rows(self, name, *causes):
        base = [{"instance": "q", "trial": t, "finding": f"F{i}", "kind": "control", "verdict": "valid-unplanted"} for i, t in enumerate((1, 1, 2))]
        base.append({"instance": "q", "trial": 2, "finding": "M", "kind": "control", "verdict": "matched"})
        base.append({"instance": "q", "trial": 3, "finding": None, "kind": "control", "verdict": None})
        out = [{**b, "cause": c and c[0], "changes": c and c[1]} for b, c in zip(base, [*causes, None, None])]
        (self.r / name).write_text("".join(json.dumps(x) + "\n" for x in out))
        return str(self.r / name)

    def call(self, *argv):
        with redirect_stdout(io.StringIO()) as o:
            code = C.main([str(x) for x in argv])
        return code, json.loads(o.getvalue())

    def test_a_kind_that_was_not_read_passes_through(self):
        a = self.rows("a", ("r", "claim"), ("r", "claim"), ("b", "nothing"))
        for n in ("a", "b"):
            (self.r / n).write_text(Path(a).read_text() + json.dumps({"instance": "d", "trial": 1, "finding": "F", "kind": "defect", "verdict": "valid-unplanted", "cause": None, "changes": None}) + "\n")
        arg = ("combine", "--readers", f"{self.r / 'a'},{self.r / 'b'}", "--out", self.r / "o")
        self.assertEqual(self.call(*arg)[0], 3)
        code, doc = self.call(*arg, "--kinds", "control")
        self.assertEqual((code, doc["undecided"], json.loads((self.r / "o").read_text().splitlines()[-1])["cause"]), (0, 0, None))

    def test_majority_and_third_reader(self):
        a = self.rows("a", ("r", "claim"), ("r", "claim"), ("b", "nothing"))
        b = self.rows("b", ("r", "number"), ("r", "nothing"), ("a", "nothing"))
        code, doc = self.call("combine", "--readers", f"{a},{b}", "--out", self.r / "o")
        self.assertEqual((code, doc["split"], doc["undecided"]), (3, 1, 1))
        _, doc = self.call("plan", "--corpus", a, "--out", self.r / "i", "--slot", "x", "--seed", 1, "--splits", f"{a},{b}")
        self.assertEqual(doc["items"], 1)
        none = self.rows("n", None, None, None)
        code, doc = self.call("combine", "--readers", f"{none},{none}", "--out", self.r / "o")
        self.assertEqual((code, doc["agree"], doc["too_few_readers"], doc["undecided"]), (3, 0, 3, 3))
        c = self.rows("c", None, ("c", "nothing"), None)
        code, doc = self.call("combine", "--readers", f"{a},{b},{c}", "--out", self.r / "o")
        got = [json.loads(x) for x in (self.r / "o").read_text().splitlines()]
        self.assertEqual((code, [(r["cause"], r["changes"]) for r in got[:3]]), (0, [("r", "claim"), ("r", "nothing"), ("b", "nothing")]))
        self.assertEqual(self.call("combine", "--readers", a, "--out", self.r / "o")[0], 2)


if __name__ == "__main__":
    unittest.main()
