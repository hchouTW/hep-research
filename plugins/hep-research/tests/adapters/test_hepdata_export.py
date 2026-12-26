"""adapters/hepdata/assets/hepdata_export.py (T21): a contract artifact written as a HEPData submission, read back by
hepdata_record.py with the same numbers, validated by hepdata-validator when installed, and its status kept."""
import contextlib
import copy
import io
import itertools
import json
import re
import shutil
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "adapters" / "hepdata" / "assets"
sys.path.insert(0, str(ASSETS))
import hepdata_export as hx  # noqa: E402
import hepdata_record as hr  # noqa: E402

EXAMPLE = ROOT / "examples" / "published-comparison"
RECORD = EXAMPLE / "synthetic-published-record.json"
FIXTURE = ROOT / "contracts" / "fixtures" / "artifacts" / "valid" / "dataset_record.json"
try:
    import yaml  # noqa: F401  # hepdata_record reads .yaml tables with PyYAML
    HAVE_YAML = True
except ImportError:
    HAVE_YAML = False
try:
    from hepdata_validator.full_submission_validator import FullSubmissionValidator
except ImportError:
    FullSubmissionValidator = None
try:
    import hepdata_lib  # noqa: F401
    HAVE_LIB = True
except ImportError:
    HAVE_LIB = False


def export(artifact, out, *extra):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = hx.main(["--artifact", str(artifact), "--out", str(out), "--table-name", "Table 5", *extra])
    return code, json.loads(buf.getvalue())


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "sub"

    def tearDown(self):
        self.tmp.cleanup()

    def test_files_and_status(self):
        code, rep = export(RECORD, self.out)
        self.assertEqual((code, rep["files"]), (0, ["submission.yaml", "Table_5.yaml", "Table_5-covariance.yaml"]))
        docs = [json.loads(d) for d in (self.out / "submission.yaml").read_text().split("---\n")]
        self.assertTrue(docs[0]["comment"].startswith("SYNTHETIC values, not a measurement."))
        self.assertEqual(docs[1]["keywords"][1], {"name": "phrases", "values": ["status: synthetic"]})
        table = json.loads((self.out / "Table_5.yaml").read_text())
        dep = table["dependent_variables"][0]
        self.assertEqual(dep["header"], {"name": "differential-cross-section", "units": "pb"})
        self.assertIn({"name": "Level", "value": "particle-fiducial"}, dep["qualifiers"])
        self.assertEqual(len(table["independent_variables"][0]["values"]), 10)

    @unittest.skipUnless(HAVE_YAML, "PyYAML not installed: hepdata_record.py cannot read the YAML back")
    def test_round_trip_through_the_importer(self):
        self.assertEqual(export(RECORD, self.out)[0], 0)
        original = json.loads(RECORD.read_text())
        cov = json.loads((EXAMPLE / "synthetic-published-covariance.json").read_text())["matrix"]
        label = original["extension"]["data"]["uncertainties"][0]["name"] + ", from the covariance diagonal"
        opts = Namespace(table=self.out / "Table_5.yaml", observable=None, dependent=0, status="synthetic",
                         evidence_id=None, record="ins0", table_name="Table 5", dataset_id=None, created="2026-10-08",
                         covariance=self.out / "Table_5-covariance.yaml", covariance_of=[label])
        obs_file = Path(self.tmp.name) / "obs.json"
        obs = dict(original["extension"]["observable"])
        obs_file.write_text(json.dumps(obs))
        opts.observable = obs_file
        doc, cov_doc = hr.build(opts)
        self.assertEqual(doc["extension"]["data"]["values"], original["extension"]["data"]["values"])
        self.assertEqual(doc["extension"]["data"]["edges"], original["extension"]["data"]["edges"])
        for row_a, row_b in zip(cov_doc["matrix"], cov):
            for a, b in zip(row_a, row_b):
                self.assertAlmostEqual(a, b, delta=1e-12 * max(1.0, abs(b)))

    def test_per_bin_and_asymmetric_errors(self):
        doc = json.loads(FIXTURE.read_text())
        doc["extension"]["data"]["uncertainties"] += [
            {"name": "jes (+)", "kind": "systematic", "values": [0.2] * 4, "correlation": "fully-correlated", "gaussian": False},
            {"name": "jes (-)", "kind": "systematic", "values": [0.3] * 4, "correlation": "fully-correlated", "gaussian": False}]
        art = Path(self.tmp.name) / "a.json"
        art.write_text(json.dumps(doc))
        self.assertEqual(export(art, self.out)[0], 0)
        errs = json.loads((self.out / "Table_5.yaml").read_text())["dependent_variables"][0]["values"][0]["errors"]
        self.assertEqual(errs, [{"symerror": 0.1, "label": "stat"},
                                {"asymerror": {"plus": 0.2, "minus": -0.3}, "label": "jes"}])
        self.assertFalse((self.out / "Table_5-covariance.yaml").exists())  # covariance absent: no table invented

    def test_refusals(self):
        bad = json.loads(FIXTURE.read_text())
        cases = {"invalid": dict(bad, artifact_type=["x"]),
                 "two axes": copy.deepcopy(bad), "missing cov": json.loads(RECORD.read_text())}
        cases["two axes"]["extension"]["observable"]["variables"].append({"name": "y", "unit": "1", "edges": [0, 1]})
        for name, doc in cases.items():
            art = Path(self.tmp.name) / f"{name}.json"
            art.write_text(json.dumps(doc))  # the covariance file is not next to this copy
            code, rep = export(art, self.out / name)
            self.assertEqual((code, rep["status"]), (1, "failed"), name)

    def _with(self, *components):
        doc = json.loads(FIXTURE.read_text())
        doc["extension"]["data"]["uncertainties"] += list(components)
        art = Path(self.tmp.name) / "a.json"
        art.write_text(json.dumps(doc))
        return art

    def test_lone_non_gaussian_side_is_refused(self):
        # FIX-HEPDATA-EXPORT-LONE (R9 Q-R9-2 F2): one side of an asymmetric error without its other side was dropped
        # from the table without a message; it is refused (exit 1) and named, and nothing is written
        for side in ("+", "-"):
            with self.subTest(side=side):
                out = self.out / side
                art = self._with({"name": f"jes ({side})", "kind": "systematic", "values": [0.2] * 4,
                                  "correlation": "fully-correlated", "gaussian": False})
                code, rep = export(art, out)
                self.assertEqual((code, rep["status"]), (1, "failed"))
                self.assertTrue(rep["reason"].startswith("Refused: "), rep["reason"])
                self.assertIn(f"'jes ({side})'", rep["reason"])
                self.assertTrue(rep["reason"].endswith(": give both sides"), rep["reason"])
                self.assertFalse(out.exists())
                with self.assertRaisesRegex(hx.Refused, rf"'jes \({re.escape(side)}\)'"):
                    hx.build_tables(json.loads(art.read_text()), art.parent, "t", "d")

    def test_mixed_flag_pair_is_refused(self):
        # user decision 2026-12-13 (record O1): a pair with exactly one side marked gaussian false was dropped without
        # a message ("(+)" flagged) or crashed with KeyError '+' ("(-)" flagged); both orders are refused, named
        for flagged, plain in (("+", "-"), ("-", "+")):
            with self.subTest(flagged=flagged):
                out = self.out / f"mixed{flagged}"
                art = self._with({"name": f"jes ({flagged})", "kind": "systematic", "values": [0.2] * 4,
                                  "correlation": "fully-correlated", "gaussian": False},
                                 {"name": f"jes ({plain})", "kind": "systematic", "values": [0.3] * 4,
                                  "correlation": "fully-correlated"})
                code, rep = export(art, out)
                self.assertEqual((code, rep["status"]), (1, "failed"))
                self.assertTrue(rep["reason"].startswith("Refused: "), rep["reason"])
                self.assertIn(f"'jes ({flagged})' (gaussian false) and 'jes ({plain})' (not marked gaussian false)",
                              rep["reason"])
                self.assertTrue(rep["reason"].endswith(": give both sides gaussian false with per-bin values"))
                self.assertFalse(out.exists())

    def test_pair_with_covariance_only_side_is_refused(self):
        # FIX-HEPDATA-EXPORT-O3O4 (record O3 of FIX-HEPDATA-EXPORT-LONE): a gaussian false pair whose other side has no
        # per-bin values (a covariance only) lost both sides with exit 0 (values on "(+)") or failed with KeyError '+'
        # (values on "(-)"); both orders are refused, naming both sides and the remedy, and nothing is written; the
        # same for an other side with neither per-bin values nor a covariance (review r1 N1)
        (Path(self.tmp.name) / "cov.json").write_text(json.dumps({"matrix": [[0.04 if i == j else 0.0 for j in range(4)]
                                                                          for i in range(4)]}))
        ref = {"covariance_ref": "cov.json"}
        for valued, cov, form in (("+", "-", ref), ("-", "+", ref), ("+", "-", {}), ("-", "+", {})):
            with self.subTest(values_on=valued, other="covariance" if form else "nothing"):
                out = self.out / f"cov{valued}{len(form)}"
                art = self._with({"name": f"jes ({valued})", "kind": "systematic", "values": [0.2] * 4,
                                  "correlation": "fully-correlated", "gaussian": False},
                                 dict({"name": f"jes ({cov})", "kind": "systematic",
                                       "correlation": "fully-correlated", "gaussian": False}, **form))
                code, rep = export(art, out)
                self.assertEqual((code, rep["status"]), (1, "failed"))
                self.assertTrue(rep["reason"].startswith("Refused: "), rep["reason"])
                self.assertIn(f"'jes ({valued})' (gaussian false, per-bin values) and 'jes ({cov})' (gaussian false, "
                              "no per-bin values)", rep["reason"])
                self.assertTrue(rep["reason"].endswith(": give both sides gaussian false with per-bin values"),
                                rep["reason"])
                self.assertFalse(out.exists())
                with self.assertRaisesRegex(hx.Refused, r"'jes \(\+\)'.*'jes \(-\)'|'jes \(-\)'.*'jes \(\+\)'"):
                    hx.build_tables(json.loads(art.read_text()), art.parent, "t", "d")

    def test_side_given_twice_is_refused(self):
        # FIX-HEPDATA-EXPORT-O3O4 (record O4 of FIX-HEPDATA-EXPORT-LONE): with a gaussian false pair, a doubled "(+)"
        # wrote two asymerror entries and a doubled "(-)" kept only the last values, both with exit 0; refused, named
        # (hep_statistics.formats.asymmetric_pairs refuses a side given twice too); the copy may have another form: no
        # flag, gaussian true, or a covariance only (review r1 N2)
        (Path(self.tmp.name) / "cov.json").write_text(json.dumps({"matrix": [[0.04 if i == j else 0.0 for j in range(4)]
                                                                          for i in range(4)]}))
        def side(name, v):
            return {"name": name, "kind": "systematic", "values": [v] * 4, "correlation": "fully-correlated",
                    "gaussian": False}
        def noflag(name, v):
            c = side(name, v)
            del c["gaussian"]
            return c
        def covonly(name, v):
            c = side(name, v)
            del c["values"]
            return dict(c, covariance_ref="cov.json")
        copies = (("same form", side), ("no flag", noflag),
                  ("gaussian true", lambda n, v: dict(side(n, v), gaussian=True)), ("covariance only", covonly))
        for twice, once in (("+", "-"), ("-", "+")):
            for form, copy_of in copies:
                with self.subTest(twice=twice, copy=form):
                    out = self.out / f"dup{twice}{form.replace(' ', '_')}"
                    art = self._with(side(f"jes ({twice})", 0.2), copy_of(f"jes ({twice})", 0.25),
                                     side(f"jes ({once})", 0.3))
                    code, rep = export(art, out)
                    self.assertEqual((code, rep["status"]), (1, "failed"))
                    self.assertTrue(rep["reason"].startswith("Refused: "), rep["reason"])
                    self.assertIn(f"'jes ({twice})' is given 2 times", rep["reason"])
                    self.assertTrue(rep["reason"].endswith(": give each side once"), rep["reason"])
                    self.assertFalse(out.exists())
                    with self.assertRaisesRegex(hx.Refused, rf"'jes \({re.escape(twice)}\)' is given 2 times"):
                        hx.build_tables(json.loads(art.read_text()), art.parent, "t", "d")

    def _matrix(self, name, diagonal, other):
        m = [[diagonal * (i + 1) if i == j else other for j in range(4)] for i in range(4)]
        (Path(self.tmp.name) / name).write_text(json.dumps({"matrix": m}))
        return m

    def _table(self, name):
        dep = json.loads((self.out / name).read_text())["dependent_variables"][0]
        return dep["header"]["name"], [v["value"] for v in dep["values"]]

    def _labels(self):
        rows = json.loads((self.out / "Table_5.yaml").read_text())["dependent_variables"][0]["values"]
        return [[(e["label"], e.get("symerror")) for e in r["errors"][1:]] for r in rows]  # [0] is the fixture's stat

    def test_every_covariance_is_written(self):
        # FIX-HEPDATA-EXPORT-COVARIANCES (O5 of FIX-HEPDATA-EXPORT-O3O4): with several covariance-only components only
        # the last matrix reached the submission, with exit 0 and no message
        a, b = self._matrix("cov-a.json", 0.04, 0.03), self._matrix("cov-b.json", 0.09, -0.02)
        art = self._with({"name": "jes", "kind": "systematic", "correlation": "covariance", "covariance_ref": "cov-a.json"},
                         {"name": "bkg", "kind": "systematic", "correlation": "covariance", "covariance_ref": "cov-b.json"})
        code, rep = export(art, self.out)
        self.assertEqual((code, rep["files"]), (0, ["submission.yaml", "Table_5.yaml", "Table_5-covariance-1.yaml",
                                                    "Table_5-covariance-2.yaml"]))
        self.assertEqual(self._table("Table_5-covariance-1.yaml"), ("Covariance of jes", sum(a, [])))
        self.assertEqual(self._table("Table_5-covariance-2.yaml"), ("Covariance of bkg", sum(b, [])))
        names = [json.loads(d)["name"] for d in (self.out / "submission.yaml").read_text().split("---\n")[1:]]
        self.assertEqual(names, ["Table 5", "Table 5 covariance 1", "Table 5 covariance 2"])
        self.assertEqual(self._labels(), [[("jes, from the covariance diagonal", a[i][i] ** 0.5),
                                           ("bkg, from the covariance diagonal", b[i][i] ** 0.5)] for i in range(4)])

    def test_covariance_beside_per_bin_values_is_written(self):
        # hepdata_record.py writes per-bin values and the covariance_ref on the same component, one reference for all
        # components the matrix describes; the matrix was left out without a message
        a = self._matrix("cov-a.json", 0.04, 0.03)
        comps = [{"name": n, "kind": "systematic", "correlation": "covariance", "values": [v] * 4,
                  "covariance_ref": "cov-a.json"} for n, v in (("jes", 0.1), ("bkg", 0.2))]
        code, rep = export(self._with(*comps), self.out)
        self.assertEqual((code, rep["files"]), (0, ["submission.yaml", "Table_5.yaml", "Table_5-covariance.yaml"]))
        self.assertEqual(self._table("Table_5-covariance.yaml"), ("Covariance of jes; bkg", sum(a, [])))
        self.assertEqual(self._labels(), [[("jes", 0.1), ("bkg", 0.2)]] * 4)

    def test_import_and_export_keep_the_covariance(self):
        comps = [{"name": n, "kind": "systematic", "correlation": "unknown", "values": [v] * 4}
                 for n, v in (("jes", 0.1), ("bkg", 0.2))]
        m = self._matrix("cov-a.json", 0.05, 0.03)
        art = self._with(*comps)
        self.assertEqual(export(art, self.out)[0], 0)
        cells = [(i, j) for i in range(4) for j in range(4)]
        table = Path(self.tmp.name) / "table.json"
        shutil.copy(self.out / "Table_5.yaml", table)  # the plain writer's YAML is JSON
        cov = Path(self.tmp.name) / "cov-table.json"
        cov.write_text(json.dumps({"independent_variables": [{"header": {"name": k}, "values": [{"value": c[k_i]} for c in cells]}
                                                             for k_i, k in enumerate(("row", "column"))],
                                   "dependent_variables": [{"header": {"name": "Covariance"},
                                                            "values": [{"value": m[i][j]} for i, j in cells]}]}))
        obs = Path(self.tmp.name) / "obs.json"
        obs.write_text(json.dumps(json.loads(art.read_text())["extension"]["observable"]))
        doc, cov_doc = hr.build(Namespace(table=table, observable=obs, dependent=0, status="synthetic", evidence_id=None,
                                          record="ins0", table_name="Table 5", dataset_id=None, created="2026-12-26",
                                          covariance=cov, covariance_of=["jes", "bkg"]))
        back = Path(self.tmp.name) / "back.json"
        back.write_text(json.dumps(doc))
        (Path(self.tmp.name) / doc["extension"]["covariance"]["ref"]).write_text(json.dumps(cov_doc))
        shutil.rmtree(self.out)
        code, rep = export(back, self.out)
        self.assertEqual((code, rep.get("not_written")), (0, None))
        self.assertIn("Table_5-covariance.yaml", rep["files"])
        self.assertEqual(self._table("Table_5-covariance.yaml"), ("Covariance of jes; bkg", sum(m, [])))

    def test_shared_covariance_is_counted_once(self):
        # one file named by two components describes both together (covariance_fit.py adds each file once); each of them
        # got the whole diagonal, so the errors of the table counted it twice
        a = self._matrix("cov-a.json", 0.04, 0.03)
        comps = [{"name": n, "kind": "systematic", "correlation": "covariance", "covariance_ref": "cov-a.json"}
                 for n in ("jes", "bkg")]
        self.assertEqual(export(self._with(*comps), self.out)[0], 0)
        self.assertEqual(self._labels(), [[("jes; bkg, from the covariance diagonal", a[i][i] ** 0.5)] for i in range(4)])
        self.assertEqual(self._table("Table_5-covariance.yaml"), ("Covariance of jes; bkg", sum(a, [])))
        # with per-bin values on one of them only, the share of the other is unknown: refused, never counted twice
        for valued in (0, 1):
            with self.subTest(valued=valued):
                mixed = copy.deepcopy(comps)
                mixed[valued]["values"] = [0.1] * 4
                code, rep = export(self._with(*mixed), self.out / f"mixed{valued}")
                self.assertEqual((code, rep["status"]), (1, "failed"))
                self.assertIn(f"covariance cov-a.json describes 'jes; bkg' together, but '{comps[1 - valued]['name']}' has no "
                              "per-bin values", rep["reason"])
                self.assertFalse((self.out / f"mixed{valued}").exists())

    def test_covariance_of_an_asymmetric_pair_is_written(self):
        a = self._matrix("cov-a.json", 0.04, 0.03)
        pair = [{"name": f"jes ({s})", "kind": "systematic", "correlation": "covariance", "values": [0.2] * 4,
                 "gaussian": False, "covariance_ref": "cov-a.json"} for s in "+-"]
        code, rep = export(self._with(*pair), self.out)
        self.assertEqual((code, rep["files"]), (0, ["submission.yaml", "Table_5.yaml", "Table_5-covariance.yaml"]))
        self.assertEqual(self._table("Table_5-covariance.yaml"), ("Covariance of jes (+); jes (-)", sum(a, [])))

    def test_missing_covariance_beside_values_is_refused(self):
        art = self._with({"name": "jes", "kind": "systematic", "correlation": "covariance", "values": [0.1] * 4,
                          "covariance_ref": "gone.json"})
        code, rep = export(art, self.out)
        self.assertEqual((code, rep["status"]), (1, "failed"))
        self.assertIn("covariance file gone.json not found next to the artifact", rep["reason"])
        self.assertFalse(self.out.exists())

    def test_covariance_outside_the_folder_is_refused(self):
        # the numbers of the file are published: only a file of the artifact's own folder is read
        self._matrix("cov-a.json", 0.04, 0.03)
        inner = Path(self.tmp.name) / "inner"
        inner.mkdir()
        (inner / "link.json").symlink_to(Path(self.tmp.name) / "cov-a.json")
        for ref in ("../cov-a.json", str(Path(self.tmp.name) / "cov-a.json"), "link.json"):
            with self.subTest(ref=ref):
                art = inner / "record.json"
                art.write_text(self._with({"name": "jes", "kind": "systematic", "correlation": "covariance",
                                           "covariance_ref": ref}).read_text())
                code, rep = export(art, self.out)
                self.assertEqual((code, self.out.exists()), (1, False))
                self.assertIn("resolves outside the artifact folder", rep["reason"])

    def test_covariance_that_no_component_names_is_reported(self):
        self._matrix("cov-a.json", 0.04, 0.03)
        self._matrix("cov-b.json", 0.09, 0.03)
        comp = {"name": "jes", "kind": "systematic", "correlation": "covariance", "covariance_ref": "cov-a.json"}
        for ref, comps, reported in (("cov-b.json", [], True), ("cov-b.json", [comp], True), ("cov-a.json", [comp], False)):
            with self.subTest(ref=ref, components=len(comps)):
                art = self._with(*comps)
                doc = json.loads(art.read_text())
                doc["extension"]["covariance"] = {"status": "present", "ref": ref}
                art.write_text(json.dumps(doc))
                code, rep = export(art, self.out)
                self.assertEqual(code, 0)
                self.assertEqual("not_written" in rep, reported)
                if reported:
                    self.assertIn("cov-b.json", rep["not_written"][0])

    def test_every_combination_of_three_components(self):
        # all 216 ways to give three components each one of six forms; the expected tables, errors and refusals are
        # counted from the forms alone: each named file is one table, and without per-bin values its diagonal enters once
        files = {f"cov-{k}.json": self._matrix(f"cov-{k}.json", d, 0.01) for k, d in (("a", 0.04), ("b", 0.09))}
        forms = [(v, ref) for v in (False, True) for ref in (None, *files) if v or ref] + [(True, "cov-c.json")]
        files["cov-c.json"] = self._matrix("cov-c.json", 0.16, 0.01)
        written = refused = 0
        for combo in itertools.product(forms, repeat=3):
            comps = [dict({"name": f"c{i}", "kind": "systematic", "correlation": "covariance"},
                          **({"values": [0.5] * 4} if v else {}), **({"covariance_ref": ref} if ref else {}))
                     for i, (v, ref) in enumerate(combo)]
            named = {ref for _, ref in combo if ref}
            bare = {ref for v, ref in combo if not v}
            out = self.out / str(written + refused)
            with self.subTest(combo=combo):
                code, rep = export(self._with(*comps), out)
                if bare & {ref for v, ref in combo if v}:
                    refused += 1
                    self.assertEqual((code, out.exists()), (1, False))
                    self.assertIn("per-bin values", rep["reason"])
                    continue
                written += 1
                self.assertEqual(code, 0)
                tables = [json.loads(p.read_text())["dependent_variables"][0]["values"] for p in out.glob("*covariance*")]
                self.assertCountEqual([[v["value"] for v in t] for t in tables], [sum(files[r], []) for r in named])
                rows = json.loads((out / "Table_5.yaml").read_text())["dependent_variables"][0]["values"]
                for i, row in enumerate(rows):  # [1:]: without the fixture's own stat component
                    want = 0.25 * sum(v for v, _ in combo) + sum(files[r][i][i] for r in bare)
                    self.assertAlmostEqual(sum(e["symerror"] ** 2 for e in row["errors"][1:]), want, delta=1e-12)
        self.assertEqual((written + refused, bool(written), bool(refused)), (216, True, True))

    def test_pair_and_flagless_lone_side_unchanged(self):
        # a full pair is still one asymerror; a lone side without gaussian false is not an asymmetric error by the
        # record contract (hep_statistics.formats.asymmetric_pairs) and is still written as a symerror
        pair = [{"name": "jes (+)", "kind": "systematic", "values": [0.2] * 4, "correlation": "fully-correlated",
                 "gaussian": False},
                {"name": "jes (-)", "kind": "systematic", "values": [0.3] * 4, "correlation": "fully-correlated",
                 "gaussian": False}]
        lone = {"name": "pdf (+)", "kind": "systematic", "values": [0.4] * 4, "correlation": "fully-correlated"}
        for name, comps, want in (
                ("pair", pair, [{"asymerror": {"plus": 0.2, "minus": -0.3}, "label": "jes"}]),
                ("lone, no flag", [lone], [{"symerror": 0.4, "label": "pdf (+)"}]),
                ("lone, gaussian true", [dict(lone, gaussian=True)], [{"symerror": 0.4, "label": "pdf (+)"}])):
            with self.subTest(name):
                out = self.out / name.replace(" ", "_").replace(",", "")
                self.assertEqual(export(self._with(*comps), out)[0], 0)
                table = json.loads((out / "Table_5.yaml").read_text())
                for row in table["dependent_variables"][0]["values"]:
                    self.assertEqual(row["errors"], [{"symerror": 0.1, "label": "stat"}] + want)

    @unittest.skipUnless(FullSubmissionValidator, "hepdata-validator not installed: the submission format is unverified")
    def test_hepdata_validator_accepts_both_engines(self):
        engines = ["plain"] + (["hepdata_lib"] if HAVE_LIB else [])
        for engine in engines:
            out = self.out / engine
            self.assertEqual(export(RECORD, out, "--engine", engine)[0], 0, engine)
            v = FullSubmissionValidator()
            ok = v.validate(directory=str(out))
            self.assertTrue(ok, {k: [m.message for m in ms] for k, ms in v.get_messages().items()})
        for ref in ("cov-a.json", "cov-b.json"):  # several covariance tables in one submission
            self._matrix(ref, 0.04, 0.01)
        art = self._with(*({"name": n, "kind": "systematic", "correlation": "covariance", "covariance_ref": f"cov-{n}.json"}
                           for n in "ab"))
        for engine in engines:
            out = self.out / f"{engine}-two"
            code, rep = export(art, out, "--engine", engine)
            self.assertEqual((code, sum("covariance" in f for f in rep["files"])), (0, 2), engine)
            v = FullSubmissionValidator()
            ok = v.validate(directory=str(out))
            self.assertTrue(ok, {k: [m.message for m in ms] for k, ms in v.get_messages().items()})


if __name__ == "__main__":
    unittest.main()
