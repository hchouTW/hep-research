"""hep-statistics R9: one front end to the format readers (hep_statistics.formats, root_objects); round trips on real
files; asymmetric errors are never turned into symmetric ones.

Real files: the committed dataset-record tables (examples/**/ *.dataset-record.json) and, where the AMS-02 profile is
present, its dataset records and the committed third-party published covariance matrices
(skills/hep-statistics/assets/crflux-covariance/third-party). For formats with no committed file (HEPData tables,
CSV, published text matrices) the round trip starts from a real committed record or matrix, writes the format with the
plugin's own writer (hepdata_export.py) or as the format is published, and reads it back with the plugin's reader
(hepdata_record.py, import_published_table.py, build_covariance.py import-matrix). YAML (PyYAML), FITS (astropy) and
ROOT files (PyROOT or uproot) are skipped when those packages are missing; the ROOT readers are then checked on
stand-in objects that expose the same members (recorded in the R9 record).
"""
import ast
import csv
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))
from hep_statistics import formats, root_objects  # noqa: E402
from hep_statistics.formats import ReaderError  # noqa: E402

EXAMPLE_RECORDS = sorted(PLUGIN.glob("examples/**/*.dataset-record.json"))
AMS = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets"
THIRD_PARTY = PLUGIN / "skills" / "hep-statistics" / "assets" / "crflux-covariance" / "third-party"
HEPDATA_RECORD = PLUGIN / "adapters" / "hepdata" / "assets" / "hepdata_record.py"
HEPDATA_EXPORT = PLUGIN / "adapters" / "hepdata" / "assets" / "hepdata_export.py"
IMPORT_TABLE = PLUGIN / "skills" / "hep-theory" / "scripts" / "import_published_table.py"


def have(module: str) -> bool:
    try:
        __import__(module)
        return True
    except ImportError:
        return False


def ams_records() -> list[Path]:
    return sorted(AMS.glob("*.json")) if AMS.is_dir() else []


def asymmetric_record(td: Path) -> Path:
    """A real committed record with its uncertainties replaced by an asymmetric '(+)'/'(-)' pair made from its own
    numbers (plus = the first stored component's values, minus = half of them) and a symmetric component."""
    doc = json.loads(EXAMPLE_RECORDS[0].read_text(encoding="utf-8"))
    for var in doc["extension"]["observable"].get("variables", []):
        var.pop("points", None)     # the readers of binned tables add the edges; a variable gives edges or points
    payload = doc["extension"]["data"]
    v = payload["uncertainties"][0]["values"]
    payload["uncertainties"] = [{"name": "stat (+)", "kind": "statistical", "gaussian": False, "values": list(v),
                              "correlation": "unknown"},
                             {"name": "stat (-)", "kind": "statistical", "gaussian": False,
                              "values": [x / 2 for x in v], "correlation": "unknown"},
                             {"name": "scale", "kind": "systematic", "values": [x / 4 for x in v],
                              "correlation": "unknown"}]
    p = td / "asym.dataset-record.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


class Registry(unittest.TestCase):
    """Every reader the registry lists exists where it says (links, not copies)."""

    def test_entries_exist(self):
        self.assertGreaterEqual(len(formats.READERS), 12)
        for r in formats.READERS:
            with self.subTest(fmt=r["format"]):
                path, _, func = r["entry"].partition(":")
                self.assertTrue((PLUGIN / path).is_file(), path)
                if func:
                    tree = ast.parse((PLUGIN / path).read_text(encoding="utf-8"))
                    names = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
                    for n in tree.body:
                        if isinstance(n, ast.Assign):
                            for t in n.targets:
                                names |= {e.id for e in (t.elts if isinstance(t, ast.Tuple) else [t])
                                          if isinstance(e, ast.Name)}
                    self.assertIn(func, names, r["entry"])
                for key in ("owner", "output", "units", "asymmetric", "needs"):
                    self.assertTrue(r[key], (r["format"], key))
                api = (r["api"] or "").split(" ")[0]
                if api:
                    import hep_statistics
                    self.assertTrue(hasattr(formats, api) or hasattr(hep_statistics, api), api)

    def test_required_formats_are_listed(self):
        text = " ".join(r["format"] for r in formats.READERS)
        for fmt in ("HEPData", "CSV", "FITS", "text matrix", "TH1", "TH1-TH3", "RooFitResult", "TGraphAsymmErrors",
                    "TMatrixDSym", "dataset-record"):
            self.assertIn(fmt, text)


class DatasetRecordRoundTrip(unittest.TestCase):
    def test_committed_example_records(self):
        self.assertTrue(EXAMPLE_RECORDS)
        for path in EXAMPLE_RECORDS:
            with self.subTest(record=path.relative_to(PLUGIN).as_posix()):
                doc = json.loads(path.read_text(encoding="utf-8"))
                table = formats.read_dataset_record(path)
                self.assertEqual(formats.dataset_payload(table), doc["extension"]["data"])
                self.assertEqual(table["status"], doc["status"])
                self.assertEqual(table["unit"], doc["extension"]["data"].get("unit"))
                # the Geant4 tables' coverage-0.90 interval is one asymmetric pair (FIX-GEANT4-ASYM): listed, kept
                # as stored, refused for symmetric use
                base = "statistical and replica spread (coverage 0.90)"
                self.assertEqual(table["asymmetric"], [{"name": base, "plus": f"{base} (+)", "minus": f"{base} (-)"}])
                self.assertEqual(table["one_sided"], [])
                with self.assertRaises(formats.AsymmetricErrors):
                    formats.require_symmetric(table)

    @unittest.skipUnless(have("numpy"), "build_covariance.py dataset needs NumPy")
    def test_geant4_pair_is_refused_in_c_and_excludable_from_the_cli(self):
        # FIX-GEANT4-ASYM r1 C1: the Geant4 table pair is refused in C (R9 F3), and the remedy the refusal names
        # (--exclude both sides, comma-separated) can be carried out: the base name holds no comma. The committed
        # record carries no time class, so the test adds one (a namespaced key) to each side, and a symmetric
        # component (an excluded pair leaves C to the other components; with none left C is zero and fails).
        script = PLUGIN / "skills" / "hep-statistics" / "scripts" / "build_covariance.py"
        base = "statistical and replica spread (coverage 0.90)"
        src = next(p for p in EXAMPLE_RECORDS if p.parent.name == "N6-CC500" and "recorded" in p.parts)
        doc = json.loads(src.read_text(encoding="utf-8"))
        comps = doc["extension"]["data"]["uncertainties"]
        self.assertEqual([c["name"] for c in comps], [f"{base} (+)", f"{base} (-)"])   # the committed pair
        comps.append({"name": "scale", "kind": "systematic", "values": [0.001], "correlation": "fully-correlated"})
        for c in comps:
            c["probe:time_class"] = "statistical"
        with tempfile.TemporaryDirectory() as td:
            rec, lengths = Path(td) / "rec.json", Path(td) / "lengths.json"
            rec.write_text(json.dumps(doc), encoding="utf-8")
            lengths.write_text(json.dumps({"kernel": "log10-gauss", "assumptions": ["test"], "components": {
                c["name"]: {"length": 0, "basis": "test"} for c in comps}}), encoding="utf-8")

            def build(*extra):
                cp = subprocess.run([sys.executable, "-B", str(script), "dataset", "--record", str(rec), "--lengths",
                                     str(lengths), *extra], capture_output=True, text=True, timeout=300)
                return cp.returncode, json.loads(cp.stdout)
            code, out = build()
            self.assertEqual(code, 2, out)
            self.assertIn("two sides of one asymmetric", json.dumps(out))
            code, out = build("--exclude", f"{base} (+)")
            self.assertEqual(code, 2, out)
            code, out = build("--exclude", f"{base} (+),{base} (-)")
            self.assertEqual(code, 0, out)
            self.assertEqual({c["name"]: c["in_matrix"] for c in out["components"]},
                             {f"{base} (+)": False, f"{base} (-)": False, "scale": True})
            self.assertEqual(out["status"], "ok")

    def test_profile_records(self):
        records = [p for p in ams_records()
                   if json.loads(p.read_text(encoding="utf-8")).get("extension", {}).get("data", {}).get("values")]
        if not records:
            self.skipTest("the AMS-02 dataset records are absent (no-AMS run)")
        for path in records:
            with self.subTest(record=path.name):
                doc = json.loads(path.read_text(encoding="utf-8"))
                table = formats.read_dataset_record(path)
                self.assertEqual(formats.dataset_payload(table), doc["extension"]["data"])

    def test_asymmetric_pair_kept(self):
        with tempfile.TemporaryDirectory() as td:
            table = formats.read_dataset_record(asymmetric_record(Path(td)))
        self.assertEqual(table["asymmetric"], [{"name": "stat", "plus": "stat (+)", "minus": "stat (-)"}])
        plus, minus = (next(c for c in table["components"] if c["name"] == n) for n in ("stat (+)", "stat (-)"))
        self.assertNotEqual(plus["values"], minus["values"])
        with self.assertRaises(formats.AsymmetricErrors):
            formats.require_symmetric(table)

    def test_pair_detection_matches_build_covariance(self):
        # a pair is a pair whatever its gaussian flag (the F3 rule); a lone side counts only when gaussian false
        comps = [{"name": "e (+)"}, {"name": "e (-)", "gaussian": True}, {"name": "f (+)"},
                 {"name": "g (-)", "gaussian": False}, {"name": "h (+) spread", "gaussian": False}]
        pairs, one_sided = formats.asymmetric_pairs(comps)
        self.assertEqual(pairs, [{"name": "e", "plus": "e (+)", "minus": "e (-)"}])
        self.assertEqual(sorted(one_sided), ["g (-)", "h (+) spread"])

    def test_refusals(self):
        with tempfile.TemporaryDirectory() as td:
            base = json.loads(asymmetric_record(Path(td)).read_text(encoding="utf-8"))
            short = json.loads(json.dumps(base))
            short["extension"]["data"]["uncertainties"][2]["values"] = []
            cases = {"not a record": dict(base, artifact_type="prediction"), "short column": short}
            dup = json.loads(json.dumps(base))
            dup["extension"]["data"]["uncertainties"].append(dict(dup["extension"]["data"]["uncertainties"][0]))
            cases["side twice"] = dup
            neg = json.loads(json.dumps(base))
            neg["extension"]["data"]["uncertainties"][2]["values"] = [-1.0]
            cases["negative magnitude"] = neg
            for what, doc in cases.items():
                with self.subTest(case=what):
                    p = Path(td) / "bad.json"
                    p.write_text(json.dumps(doc), encoding="utf-8")
                    with self.assertRaises(ReaderError):
                        formats.read_dataset_record(p)
            with self.assertRaises(ReaderError):
                formats.read_dataset_record(Path(td) / "absent.json")


class HepdataRoundTrip(unittest.TestCase):
    """dataset-record -> hepdata_export.py (plain engine) -> HEPData table -> hepdata_record.py -> dataset-record."""

    def round_trip(self, record: Path, td: Path, suffix: str):
        sub = td / "sub"
        cp = subprocess.run([sys.executable, "-B", str(HEPDATA_EXPORT), "--artifact", str(record), "--out", str(sub),
                             "--table-name", "Table 1"], capture_output=True, text=True, timeout=300)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        table = td / f"table{suffix}"
        shutil.copy(sub / "Table_1.yaml", table)   # the plain engine writes JSON documents, which YAML also reads
        doc = json.loads(record.read_text(encoding="utf-8"))
        obs = td / "observable.json"
        obs.write_text(json.dumps(doc["extension"]["observable"]), encoding="utf-8")
        out = td / "back"
        cp = subprocess.run([sys.executable, "-B", str(HEPDATA_RECORD), "--table", str(table), "--observable", str(obs),
                             "--record", "ins0", "--table-name", "Table 1", "--status", "synthetic",
                             "--created", "2026-12-10", "--out", str(out)], capture_output=True, text=True, timeout=300)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        back = next(out.glob("*.json"))
        return formats.read_dataset_record(record), formats.read_dataset_record(back)

    def compare(self, a, b):
        self.assertEqual(a["values"], b["values"])
        self.assertEqual(a["edges"], b["edges"])
        self.assertEqual(a["unit"], b["unit"])
        self.assertEqual(a["asymmetric"], b["asymmetric"])
        self.assertEqual({c["name"]: c["values"] for c in a["components"]},
                         {c["name"]: c["values"] for c in b["components"]})
        self.assertEqual({c["name"]: c.get("gaussian", True) for c in a["components"]},
                         {c["name"]: c.get("gaussian", True) for c in b["components"]})

    def test_json_table_from_a_real_record_with_an_asymmetric_pair(self):
        with tempfile.TemporaryDirectory() as td:
            a, b = self.round_trip(asymmetric_record(Path(td)), Path(td), ".json")
        self.compare(a, b)
        self.assertEqual(len(b["asymmetric"]), 1)

    def test_yaml_table(self):
        if not have("yaml"):
            self.skipTest("PyYAML is not installed (hepdata_record.py reads YAML only with it)")
        with tempfile.TemporaryDirectory() as td:
            a, b = self.round_trip(asymmetric_record(Path(td)), Path(td), ".yaml")
        self.compare(a, b)


class CsvAndFitsRoundTrip(unittest.TestCase):
    """dataset-record (real numbers) -> a published-style CSV or FITS table -> import_published_table.py -> record."""

    def spec(self, doc, fmt):
        return {"dataset_id": "user:r9-round-trip", "observable": doc["extension"]["observable"], "format": fmt,
                "columns": {"low": "low", "high": "high", "value": "value"},
                "uncertainties": [{"name": "stat", "kind": "statistical", "plus": "stat_up", "minus": "stat_down"},
                                  {"name": "scale", "kind": "systematic", "column": "scale"}],
                "source": {"url": "https://www.example.org/r9-round-trip", "downloaded": "2026-12-10",
                           "citation": "R9 round trip of a committed record"}}

    def columns(self, table):
        c = {x["name"]: x["values"] for x in table["components"]}
        return {"low": table["edges"][:-1], "high": table["edges"][1:], "value": table["values"],
                "stat_up": c["stat (+)"], "stat_down": c["stat (-)"], "scale": c["scale"]}

    def run_import(self, td, path, sp):
        sp_path = td / "spec.json"
        sp_path.write_text(json.dumps(sp), encoding="utf-8")
        out = td / "out"
        cp = subprocess.run([sys.executable, "-B", str(IMPORT_TABLE), "--table", str(path), "--spec", str(sp_path),
                             "--created", "2026-12-10", "--out", str(out)], capture_output=True, text=True, timeout=300)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        return formats.read_dataset_record(next(p for p in out.glob("*.json") if "provenance" not in p.name
                                                and json.loads(p.read_text()).get("artifact_type") == "dataset-record"))

    def check(self, a, b):
        self.assertEqual(a["values"], b["values"])
        self.assertEqual(a["edges"], b["edges"])
        self.assertEqual(a["asymmetric"], b["asymmetric"])
        self.assertEqual({c["name"]: c["values"] for c in a["components"]},
                         {c["name"]: c["values"] for c in b["components"]})

    def test_csv(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            rec = asymmetric_record(td)
            a = formats.read_dataset_record(rec)
            cols = self.columns(a)
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(list(cols))
            for row in zip(*cols.values()):
                w.writerow([repr(x) for x in row])
            path = td / "table.csv"
            path.write_text(buf.getvalue(), encoding="utf-8")
            b = self.run_import(td, path, self.spec(json.loads(rec.read_text()), "csv"))
        self.check(a, b)

    def test_fits(self):
        if not have("astropy"):
            self.skipTest("astropy is not installed (import_published_table.py reads FITS only with it)")
        import numpy as np
        from astropy.io import fits
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            rec = asymmetric_record(td)
            a = formats.read_dataset_record(rec)
            cols = [fits.Column(name=k, format="D", array=np.array(v)) for k, v in self.columns(a).items()]
            path = td / "t.fits"
            fits.BinTableHDU.from_columns(cols).writeto(path)
            sp = dict(self.spec(json.loads(rec.read_text()), "fits"), hdu=1)
            b = self.run_import(td, path, sp)
        self.check(a, b)


@unittest.skipUnless(have("numpy"), "build_covariance.py import-matrix needs NumPy")
class PublishedMatrixRoundTrip(unittest.TestCase):
    """A committed published covariance (its validator document) written back as the published text form and read
    with build_covariance.py import-matrix through formats.read_matrix: the same matrix, labels and units."""

    def test_third_party_matrices(self):
        docs = sorted(THIRD_PARTY.glob("*.json"))
        self.assertTrue(docs)
        ran = 0
        for path in docs:
            doc = json.loads(path.read_text(encoding="utf-8"))
            record = AMS / f"{doc['dataset_record']}.json"
            if not record.is_file():
                continue
            with self.subTest(matrix=path.name), tempfile.TemporaryDirectory() as td:
                txt = Path(td) / doc["source"]["file"]
                txt.write_text("# written back by the R9 round-trip test\n" +
                               "\n".join(" ".join(repr(float(v)) for v in row) for row in doc["matrix"]) + "\n",
                               encoding="utf-8")
                got = formats.read_matrix(txt, record, doc["source"]["url"], doc["source"]["citation"])
                for key in ("labels", "matrix", "kind", "units", "covariance_label", "dataset_record", "use",
                            "conversion"):
                    self.assertEqual(got[key], doc[key], key)
                self.assertEqual({k: v for k, v in got["source"].items() if k != "sha256"},
                                 {k: v for k, v in doc["source"].items() if k != "sha256"})
                ran += 1
        if not ran:
            self.skipTest("the AMS-02 dataset records the matrices belong to are absent (no-AMS run)")

    def test_refusals(self):
        with tempfile.TemporaryDirectory() as td:
            rec = EXAMPLE_RECORDS[0]                 # one bin
            bad = Path(td) / "m.txt"
            bad.write_text("1 2\n3\n", encoding="utf-8")
            with self.assertRaises(ReaderError):
                formats.read_matrix(bad, rec)
            two = Path(td) / "two.txt"
            two.write_text("1 0\n0 1\n", encoding="utf-8")
            with self.assertRaises(ReaderError):     # 2 x 2 for a one-bin record
                formats.read_matrix(two, rec)
            one = Path(td) / "one.txt"
            one.write_text("# c\n2.5\n", encoding="utf-8")
            self.assertEqual(formats.read_matrix(one, rec)["matrix"], [[2.5]])


class StandInUproot:
    """An object as uproot gives it: classname and member(name)."""

    def __init__(self, classname, **members):
        self.classname, self.members = classname, members

    def member(self, name):
        if name not in self.members:
            raise KeyError(name)
        return self.members[name]


class StandInPyRoot:
    def __init__(self, classname, **kw):
        self._c, self.kw = classname, kw

    def ClassName(self):  # noqa: N802 - the PyROOT name
        return self._c

    def __getattr__(self, name):
        kw = self.__dict__["kw"]
        if name in kw:
            return lambda *a: kw[name]
        raise AttributeError(name)

    def __call__(self, i, j):
        return self.kw["elements"][i][j]


GRAPH = {"fNpoints": 3, "fTitle": "eff", "fX": [1.0, 2.0, 3.0], "fY": [0.5, 0.6, 0.9],
         "fEXlow": [0.5, 0.5, 0.5], "fEXhigh": [0.5, 0.5, 0.5], "fEYlow": [0.05, 0.04, 0.08],
         "fEYhigh": [0.04, 0.04, 0.02],
         "fHistogram": StandInUproot("TH1F", fXaxis=StandInUproot("TAxis", fTitle="E [GeV]"),
                                     fYaxis=StandInUproot("TAxis", fTitle="efficiency"))}
PY_HIST = StandInPyRoot("TH1F", GetXaxis=StandInPyRoot("TAxis", GetTitle="E [GeV]"),
                        GetYaxis=StandInPyRoot("TAxis", GetTitle="efficiency"))
MATRIX = [[4.0, 1.0, 0.0], [1.0, 9.0, -2.0], [0.0, -2.0, 16.0]]


class RootObjectReaders(unittest.TestCase):
    def test_graph_stand_ins_both_backends_agree(self):
        u = root_objects.from_uproot_object(StandInUproot("TGraphAsymmErrors", **GRAPH), "g")
        p = root_objects.from_pyroot_object(StandInPyRoot(
            "TGraphAsymmErrors", GetN=3, GetTitle="eff", GetX=GRAPH["fX"], GetY=GRAPH["fY"], GetEXlow=GRAPH["fEXlow"],
            GetEXhigh=GRAPH["fEXhigh"], GetEYlow=GRAPH["fEYlow"], GetEYhigh=GRAPH["fEYhigh"], GetHistogram=PY_HIST), "g")
        self.assertEqual({k: v for k, v in u.items() if k != "backend"}, {k: v for k, v in p.items() if k != "backend"})
        self.assertEqual((u["x_title"], u["y_title"]), ("E [GeV]", "efficiency"))   # the units a TGraph carries
        self.assertEqual(u["eyl"], GRAPH["fEYlow"])
        self.assertEqual(u["eyh"], GRAPH["fEYhigh"])        # low and high kept apart
        self.assertEqual(u["symmetric_y_points"], 1)

    def test_graph_without_histogram_has_no_axis_titles(self):
        bare = {k: v for k, v in GRAPH.items() if k != "fHistogram"}
        for stored in (StandInUproot("TGraphAsymmErrors", **bare), StandInUproot("TGraphAsymmErrors", **dict(
                bare, fHistogram=None))):
            got = root_objects.from_uproot_object(stored, "g")
            self.assertEqual((got["x_title"], got["y_title"]), (None, None))
        empty = StandInPyRoot("TH1F", GetXaxis=StandInPyRoot("TAxis", GetTitle=""),
                              GetYaxis=StandInPyRoot("TAxis", GetTitle=""))   # PyROOT creates an empty histogram
        p = root_objects.from_pyroot_object(StandInPyRoot(
            "TGraphAsymmErrors", GetN=3, GetTitle="eff", GetX=GRAPH["fX"], GetY=GRAPH["fY"], GetEXlow=GRAPH["fEXlow"],
            GetEXhigh=GRAPH["fEXhigh"], GetEYlow=GRAPH["fEYlow"], GetEYhigh=GRAPH["fEYhigh"], GetHistogram=empty), "g")
        self.assertEqual((p["x_title"], p["y_title"]), (None, None))

    def test_packed_upper_triangle_is_expanded(self):
        # the TMatrixTSym streamer layout, as uproot reads fElements (fNrows * (fNcols + 1) // 2, row-major upper)
        packed = [MATRIX[i][j] for i in range(3) for j in range(i, 3)]
        self.assertEqual(len(packed), 6)
        got = root_objects.from_uproot_object(StandInUproot("TMatrixTSym<double>", fNrows=3, fNcols=3, fRowLwb=0,
                                                            fElements=packed), "cov")
        self.assertEqual(got["matrix"], MATRIX)
        one = root_objects.from_uproot_object(StandInUproot("TMatrixTSym<double>", fNrows=1, fNcols=1, fRowLwb=0,
                                                            fElements=[2.5]), "one")
        self.assertEqual(one["matrix"], [[2.5]])

    def test_matrix_stand_ins_both_backends_agree(self):
        flat = [v for row in MATRIX for v in row]
        u = root_objects.from_uproot_object(StandInUproot("TMatrixTSym<double>", fNrows=3, fNcols=3, fRowLwb=0,
                                                          fElements=flat), "cov")
        p = root_objects.from_pyroot_object(StandInPyRoot("TMatrixTSym<double>", GetNrows=3, GetNcols=3, GetRowLwb=0,
                                                          GetColLwb=0, elements=MATRIX), "cov")
        self.assertEqual(u["matrix"], MATRIX)
        self.assertEqual(p["matrix"], MATRIX)

    def test_refusals(self):
        flat = [v for row in MATRIX for v in row]
        bad = dict(GRAPH, fEYlow=[0.05, -0.04, 0.08])
        cases = {
            "a TGraphErrors": StandInUproot("TGraphErrors", **GRAPH),
            "negative error": StandInUproot("TGraphAsymmErrors", **bad),
            "short arrays": StandInUproot("TGraphAsymmErrors", **dict(GRAPH, fEXhigh=[0.5])),
            "not symmetric": StandInUproot("TMatrixTSym<double>", fNrows=3, fNcols=3, fRowLwb=0,
                                           fElements=flat[:1] + [1.5] + flat[2:]),
            "wrong length": StandInUproot("TMatrixTSym<double>", fNrows=3, fNcols=3, fRowLwb=0, fElements=flat[:5]),
            "float matrix": StandInUproot("TMatrixTSym<float>", fNrows=3, fNcols=3, fRowLwb=0, fElements=flat),
            "general matrix": StandInUproot("TMatrixT<double>", fNrows=3, fNcols=3, fRowLwb=0, fElements=flat),
        }
        for what, stored in cases.items():
            with self.subTest(case=what), self.assertRaises(ReaderError):
                root_objects.from_uproot_object(stored, "x")

    def test_file_level_errors(self):
        with self.assertRaises(ReaderError):
            formats.read_root_object("absent.root", "g", "TGraphAsymmErrors")
        with self.assertRaises(ReaderError):
            formats.read_root_object(__file__, "g", "TH1D")
        if not have("uproot") and not have("ROOT"):
            with self.assertRaises(root_objects.MissingBackend):
                formats.read_root_object(__file__, "g", "TGraphAsymmErrors")

    @unittest.skipUnless(have("ROOT"), "PyROOT is not importable: no ROOT file can be written here")
    def test_root_file_round_trip(self):
        import ROOT  # noqa: N811
        from array import array
        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td) / "objects.root")
            f = ROOT.TFile(path, "RECREATE")
            g = ROOT.TGraphAsymmErrors(3, *(array("d", GRAPH[k]) for k in
                                             ("fX", "fY", "fEXlow", "fEXhigh", "fEYlow", "fEYhigh")))
            g.SetTitle("eff;E [GeV];efficiency")
            g.Write("g")
            m = ROOT.TMatrixDSym(3)
            for i in range(3):
                for j in range(3):
                    m[i][j] = MATRIX[i][j]
            m.Write("cov")
            f.Close()
            for backend in ("pyroot", "uproot"):
                if backend == "uproot" and not have("uproot"):
                    continue
                with self.subTest(backend=backend):
                    got = formats.read_root_object(path, "g", "TGraphAsymmErrors", backend=backend)
                    for key, member in (("x", "fX"), ("y", "fY"), ("exl", "fEXlow"), ("exh", "fEXhigh"),
                                        ("eyl", "fEYlow"), ("eyh", "fEYhigh")):
                        self.assertEqual(got[key], GRAPH[member])
                    self.assertEqual((got["title"], got["x_title"], got["y_title"]), ("eff", "E [GeV]", "efficiency"))
                    self.assertEqual(formats.read_root_object(path, "cov", "TMatrixDSym", backend=backend)["matrix"],
                                     MATRIX)


if __name__ == "__main__":
    unittest.main()
