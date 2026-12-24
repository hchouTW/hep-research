"""control_audit.py: controls of both kinds, quotes checked, the sheets read its file."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import control_audit as C  # noqa: E402
from tests.test_corpus import put  # noqa: E402

LINE = "The field was 12.1 T in the prototype run."


class Audit(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = r = Path(t.name)
        for i in ("c1", "c2", "c3"):
            put(r / f"ev/public/{i}/m.tex", LINE + "\n")
            put(r / f"ev/private/{i}/{'defects' if i == 'c3' else 'control'}.json", {})
        for i, k in (("g1", "C02"), ("g2", "C01")):
            put(r / f"ev/public/instances/{i}/material/analysis.md", LINE + "\n")
            put(r / f"ev/private/gold/{i}.json", {"type": k})

    def collect(self):
        with redirect_stdout(io.StringIO()) as o:
            code = C.main(["collect", "--author", str(self.r / "ev"), "--runs", str(self.r / "runs"), "--out", str(self.r / "a.json")])
        return code, json.loads(o.getvalue())

    def test_collect(self):
        self.assertEqual(sorted(C.controls(self.r / "ev")), ["c1", "c2", "g1"])
        ok = {"severity": "major", "claim": "c", "file": "paper/m.tex", "line": 1, "quote": LINE, "why": "w"}
        put(self.r / "runs/c1/out/candidates.json", {"candidates": [ok, ok, {**ok, "severity": "minor"}, {**ok, "quote": "nothing like this stands there"}, {**ok, "file": "../../private/c1/control.json"}]})
        put(self.r / "runs/c2/out/candidates.json", {"candidates": []})
        self.assertEqual(self.collect()[0], 3)
        put(self.r / "runs/g1/out/candidates.json", {"candidates": [{**ok, "file": "analysis.md"}]})
        code, doc = self.collect()
        self.assertEqual((code, doc["major"], doc["minor"], doc["unsupported"], doc["clean"]), (0, 3, 1, 2, 1))
        a = json.loads((self.r / "a.json").read_text())
        self.assertEqual([m["id"] for m in a["major"]], ["g1-a1", "c1-a1", "c1-a2"])
        self.assertEqual({k for m in a["major"] for k in m}, {"case", "id", "claim", "file", "line", "quote", "why"})


if __name__ == "__main__":
    unittest.main()
