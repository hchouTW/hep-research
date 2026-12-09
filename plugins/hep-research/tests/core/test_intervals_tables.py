"""Feldman and Cousins (1998) Tables IV (90% CL) and VI (95% CL), n0 = 0..10, b = 0..5, against the general engine
core/stats/intervals.py (exact single-count Neyman construction, R8 feldman-cousins ordering, POI step 0.001, upper
ends made non-increasing in b as in the paper's Sec. IV.A): every end within 0.01 (hep-statistics INF-1 acceptance;
the same fixture as tests/core/test_published_tables.py, tests/core/fixtures/fc1998_tables.json). A few entries are
checked in the fast tier; the full tables are the slow tier (HEP_SLOW_TESTS=1).
"""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core.stats import extension_points as xp  # noqa: E402
from core.stats import intervals as iv  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
FC = json.loads((Path(__file__).parent / "fixtures" / "fc1998_tables.json").read_text())["tables"]
TOL = 0.01


def interval(n, b, cl):
    sel = xp.select(xp.registry(), "ordering", "feldman-cousins", params={"background": b}, options={},
                    error=ValueError)
    return iv.exact_count_interval(sel, n, 1.0, b, cl, 0.001, True)


class FeldmanCousinsTablesGeneralEngine(unittest.TestCase):
    def check(self, table, n, b):
        tab = next(t for t in FC if t["table"] == table)
        lo, hi, _ = tab["rows"][str(n)][tab["b"].index(b)]
        r = interval(n, b, tab["cl"])
        self.assertAlmostEqual(r["lower"], lo, delta=TOL, msg=(table, n, b))
        self.assertAlmostEqual(r["upper"], hi, delta=TOL, msg=(table, n, b))

    def test_monotone_entries(self):
        # entries the monotone-in-b construction lengthens (the plain construction misses them by more than 0.01)
        for table, n, b in (("IV", 0, 2.0), ("VI", 0, 4.0)):
            with self.subTest(table=table, n=n, b=b):
                self.check(table, n, b)

    @unittest.skipUnless(SLOW, "slow: set HEP_SLOW_TESTS=1")
    def test_full_tables(self):
        for tab in FC:
            for n in tab["rows"]:
                for b in tab["b"]:
                    with self.subTest(table=tab["table"], n=n, b=b):
                        self.check(tab["table"], int(n), b)


if __name__ == "__main__":
    unittest.main()
