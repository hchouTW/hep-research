"""theory:cr-secondary-antiprotons, cr-flux-fits P1-1/P1-4: the second Korsmeier 2018 Param. II-B benchmark entry,
against the authors' own Supplemental Material table. The table is not shipped: the reader is tested on a synthetic
table, and the full comparison runs when HEP_K18_AUTHORS_TABLE names the local copy."""
import json
import os
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
HAS_NUMPY = find_spec("numpy") is not None
HEADER = "# This corresponds to Param. II-B in the paper.\n# dsigma/dT in units of m^2/GeV\n"


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def synthetic(rows):
    fh = tempfile.NamedTemporaryFile("w", suffix=".dat", delete=False, encoding="utf-8")
    fh.write(HEADER + "".join(" ".join(str(x) for x in r) + "\n" for r in rows))
    fh.close()
    return Path(fh.name)


@unittest.skipUnless(HAS_NUMPY, "numpy missing")
class K18AuthorsBenchmarkTests(unittest.TestCase):
    def test_entry_commits_tolerance_points_and_attribution(self):
        bench = load("benchmarks/published-xs-korsmeier2018-IIB-authors.json")
        self.assertIn("0.05", bench["tolerance"]["rule"])
        self.assertIn("80%", bench["tolerance"]["pass"])
        self.assertIn("unattributed", bench["tolerance"]["attribution"])
        self.assertEqual(len(bench["reference"]["sha256"]), 64)
        # the earlier entry against USINE's tabulation is kept as it stands
        self.assertIn("Boudaud19", load("benchmarks/published-xs-korsmeier2018-IIB.json")["reference"]["file"])

    def test_reader_grid_order_and_refusals(self):
        import published_sets as ps
        rows = [[tp, t] + [k + 10 * i + j for k in range(22)] for i, tp in enumerate((10.0, 20.0))
                for j, t in enumerate((0.1, 1.0, 5.0))]
        path = synthetic(rows)
        try:
            tab = ps.read_k18_authors_table(path)
            self.assertEqual(tab["values"].shape, (2, 3, 22))
            self.assertEqual(tab["values"][1, 2, ps.AUTHORS_COLUMNS["Hep"]], 8 + 10 + 2)
            with self.assertRaises(ps.SetError):
                ps.read_k18_authors_table(path, "0" * 64)
        finally:
            path.unlink()
        path = synthetic(rows[1:] + rows[:1])  # projectile energy not outermost
        try:
            with self.assertRaises(ps.SetError):
                ps.read_k18_authors_table(path)
        finally:
            path.unlink()

    def test_r_reading_matters_only_below_sqrt_s_10_gev(self):
        import published_sets as ps
        xs = load(ps.SETS["korsmeier2018-IIB"])
        a = ps.dsigma_dt(ps.invariant_k18(xs, "pp"), [20.0, 200.0], 2.0)
        b = ps.dsigma_dt(ps.invariant_k18(xs, "pp", {"R_linear": True}), [20.0, 200.0], 2.0)
        self.assertNotAlmostEqual(float(a[0] / b[0]), 1.0, places=3)  # sqrt(s) = 6.3 GeV
        self.assertAlmostEqual(float(a[1] / b[1]), 1.0, places=12)  # sqrt(s) = 19.5 GeV

    @unittest.skipUnless(os.environ.get("HEP_K18_AUTHORS_TABLE"), "HEP_K18_AUTHORS_TABLE not set")
    def test_benchmark_reproduces_the_recorded_result(self):
        import published_sets as ps
        out = ps.benchmark_k18_authors(Path(os.environ["HEP_K18_AUTHORS_TABLE"]))
        res = load("benchmarks/published-xs-results.json")["korsmeier2018-IIB-authors"]
        self.assertEqual((out["points"], out["passed"], out["counts_for_p1_1"]),
                         (res["points"], res["passed"], res["counts_for_p1_1"]))


if __name__ == "__main__":
    unittest.main()
