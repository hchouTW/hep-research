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
        a = ps.dsigma_dt(ps.invariant_k18(xs, "pp", ps.R_PRINTED), [20.0, 200.0], 2.0)
        b = ps.dsigma_dt(ps.invariant_k18(xs, "pp", {"R_linear": True}), [20.0, 200.0], 2.0)
        self.assertNotAlmostEqual(float(a[0] / b[0]), 1.0, places=3)  # sqrt(s) = 6.3 GeV
        self.assertAlmostEqual(float(a[1] / b[1]), 1.0, places=12)  # sqrt(s) = 19.5 GeV

    def test_model_takes_the_authors_linear_r_exponent(self):
        import published_sets as ps
        xs = load(ps.SETS["korsmeier2018-IIB"])
        self.assertEqual(xs["pp"]["R_exponent"], 1)
        self.assertIn("xs_definitions.cxx line 51", xs["pp"]["R_exponent_source"])
        self.assertIn("crpb:C20", xs["claims"])
        shipped = ps.dsigma_dt(ps.invariant_k18(xs, "pp"), [20.0], 2.0)
        linear = ps.dsigma_dt(ps.invariant_k18(xs, "pp", {"R_linear": True}), [20.0], 2.0)
        self.assertEqual(float(shipped[0]), float(linear[0]))
        broken = dict(xs, pp=dict(xs["pp"], R_exponent=3))
        with self.assertRaises(ps.SetError):
            ps.invariant_k18(broken, "pp")

    def test_header_columns_entry_keeps_the_committed_rule(self):
        import published_sets as ps
        header_entry = load("benchmarks/published-xs-korsmeier2018-IIB-authors-header-columns.json")
        index_entry = load("benchmarks/published-xs-korsmeier2018-IIB-authors.json")
        for key in ("rule", "pass"):
            self.assertEqual(header_entry["tolerance"][key], index_entry["tolerance"][key])
        self.assertEqual(header_entry["points"], index_entry["points"])
        self.assertEqual(header_entry["reference"]["sha256"], index_entry["reference"]["sha256"])
        self.assertEqual(header_entry["column_rule"]["channels"], ps.AUTHORS_COLUMN_LABELS)
        self.assertIn("crpb:C19", header_entry["column_rule"]["source"])

    def test_header_labels_select_the_columns(self):
        import published_sets as ps
        isotopes = [(1, 1), (1, 2), (2, 3), (2, 4), (6, 12), (6, 13), (7, 14), (7, 15), (8, 16), (8, 17), (8, 18)]
        labels = "".join(f"      Z={z:2d}, A={a:2d} (ISM {ism:<2})" for z, a in isotopes for ism in ("p", "He"))
        head = HEADER + "#  T_{proj}/n [GeV]      T_{pbar} [GeV]" + labels + "\n"
        rows = [[tp, t] + [k for k in range(22)] for tp in (10.0, 20.0) for t in (0.1, 1.0, 5.0)]
        fh = tempfile.NamedTemporaryFile("w", suffix=".dat", delete=False, encoding="utf-8")
        fh.write(head + "".join(" ".join(str(x) for x in r) + "\n" for r in rows))
        fh.close()
        path = Path(fh.name)
        try:
            tab = ps.read_k18_authors_table(path)
            cols = ps.authors_columns_by_label(tab)
            self.assertEqual(cols, {"pp": 0, "pHe": 1, "Hep": 6, "HeHe": 7})
            self.assertEqual(tab["labels"][ps.AUTHORS_COLUMNS["pp"]], "Z= 1, A= 2 (ISM p )")  # the earlier entry's
            self.assertEqual(tab["labels"][ps.AUTHORS_COLUMNS["Hep"]], "Z= 6, A=12 (ISM p )")  # column reading
        finally:
            path.unlink()
        path = synthetic(rows)  # no label line
        try:
            with self.assertRaises(ps.SetError):
                ps.authors_columns_by_label(ps.read_k18_authors_table(path))
        finally:
            path.unlink()

    def test_linear_r_entry_copies_the_committed_rule_and_discloses(self):
        import published_sets as ps
        linear_entry = load(ps.BENCHMARKS[ps.AUTHORS_LINEAR_R])
        header_entry = load("benchmarks/published-xs-korsmeier2018-IIB-authors-header-columns.json")
        for key in ("reference", "column_rule", "points", "tolerance", "channels", "unit_conversion"):
            self.assertEqual(linear_entry[key], header_entry[key], key)
        self.assertIn("not blind", linear_entry["disclosure"])
        self.assertIn("0.26%", linear_entry["disclosure"])
        self.assertIn("physics reviewer", linear_entry["disclosure"])
        self.assertIn(ps.AUTHORS_LINEAR_R, ps.AUTHORS_ENTRIES)

    @unittest.skipUnless(os.environ.get("HEP_K18_AUTHORS_TABLE"), "HEP_K18_AUTHORS_TABLE not set")
    def test_header_columns_benchmark_reproduces_the_recorded_result(self):
        import published_sets as ps
        key = "korsmeier2018-IIB-authors-header-columns"
        out = ps.benchmark_k18_authors(Path(os.environ["HEP_K18_AUTHORS_TABLE"]), key)
        res = load("benchmarks/published-xs-results.json")[key]
        self.assertEqual((out["points"], out["passed"], out["counts_for_p1_1"]),
                         (res["points"], res["passed"], res["counts_for_p1_1"]))

    def test_verdict_reads_the_committed_tolerance(self):
        import published_sets as ps
        for key, rel in ps.BENCHMARKS.items():
            self.assertEqual(ps.committed_tolerance(load(rel)), 0.05, key)
        with self.assertRaises(ps.SetError):
            ps.committed_tolerance({"tolerance": {"rule": "within 5%"}})

    @unittest.skipUnless(os.environ.get("HEP_K18_AUTHORS_TABLE"), "HEP_K18_AUTHORS_TABLE not set")
    def test_linear_r_benchmark_reproduces_the_recorded_result(self):
        import published_sets as ps
        out = ps.benchmark_k18_authors(Path(os.environ["HEP_K18_AUTHORS_TABLE"]), ps.AUTHORS_LINEAR_R)
        res = load("benchmarks/published-xs-results.json")[ps.AUTHORS_LINEAR_R]
        self.assertEqual((out["points"], out["passed"], out["counts_for_p1_1"]),
                         (res["points"], res["passed"], res["counts_for_p1_1"]))
        self.assertAlmostEqual(out["max_abs_rel_dev"], res["max_abs_rel_dev"], places=12)

    @unittest.skipUnless(os.environ.get("HEP_K18_AUTHORS_TABLE"), "HEP_K18_AUTHORS_TABLE not set")
    def test_benchmark_reproduces_the_recorded_result(self):
        import published_sets as ps
        out = ps.benchmark_k18_authors(Path(os.environ["HEP_K18_AUTHORS_TABLE"]))
        res = load("benchmarks/published-xs-results.json")["korsmeier2018-IIB-authors"]
        self.assertEqual((out["points"], out["passed"], out["counts_for_p1_1"]),
                         (res["points"], res["passed"], res["counts_for_p1_1"]))


if __name__ == "__main__":
    unittest.main()
