"""The range of the asymptotic CLs search in core/stats/intervals.py: a CLs+b limit that was not found is named in a warning,
a CLs limit beyond the POI's upper bound is named in the refusal, and the search does not pass that bound. All inputs are
SYNTHETIC.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import intervals as iv  # noqa: E402


def run(tool, command, doc, *args, flag="--model"):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "m.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = tool.main([command, flag, str(path), *args])
    return code, json.loads(text.getvalue())


def count_model(n, b, upper=None):
    poi = {"name": "m", "role": "poi", "init": 1.0, "lower": 0.0}
    if upper is not None:
        poi["upper"] = upper
    return {"schema_version": "1.0", "name": "x", "poi": "m",
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "b", "channel": "c", "yields": [b], "modifiers": []},
                        {"name": "s", "channel": "c", "yields": [1.0], "modifiers": [{"type": "poi", "parameter": "m"}]}],
            "constraints": [], "parameters": [poi]}


class TestRange(unittest.TestCase):
    def test_missing_secondary_limit_is_a_warning(self):
        code, out = run(iv, "cls", count_model(30, 25.0), "--poi-range", "0", "0.01")
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertAlmostEqual(out["upper_limit"], 15.583273, places=5)
        self.assertIsNone(out["clsb_upper_limit"])
        warned = [w for w in out.get("warnings", []) if w.startswith("limit-beyond-grid: clsb, clsb_-1sigma")]
        self.assertEqual(len(warned), 1)
        self.assertNotIn("clsb_-2sigma", warned[0])

    def test_no_warning_when_every_limit_is_found(self):
        for extra in ((), ("--poi-range", "0", "5")):
            code, out = run(iv, "cls", count_model(30, 25.0), *extra)
            self.assertEqual((code, out.get("warnings")), (0, None))

    def test_pcl_stays_incomplete(self):
        code, out = run(iv, "pcl", count_model(30, 25.0), "--poi-range", "0", "0.01")
        self.assertEqual((code, out["incomplete_reasons"]), (3, ["limit-beyond-grid"]))

    def test_limit_beyond_the_upper_bound_is_named(self):
        for upper, first in ((15.0, "observed, expected +1sigma, expected +2sigma"), (20.0, "expected +2sigma")):
            code, out = run(iv, "cls", count_model(30, 25.0, upper))
            self.assertEqual(code, 2)
            self.assertIn(f"beyond the POI's upper bound {upper:g}: {first};", out["error"])

    def test_search_that_passes_the_upper_bound(self):
        # the search starts at 13 and doubles to 26; every limit lies below the bound 25
        _, free = run(iv, "cls", count_model(30, 25.0))
        code, out = run(iv, "cls", count_model(30, 25.0, 25.0), "--poi-range", "0", "13")
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["upper_limit"], free["upper_limit"], places=5)
        for band, value in free["expected"].items():
            self.assertAlmostEqual(out["expected"][band], value, places=5)

if __name__ == "__main__":
    unittest.main()
