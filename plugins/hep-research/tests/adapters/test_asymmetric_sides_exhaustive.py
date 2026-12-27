"""One rule in three tools (sci-fix evidence): an asymmetric uncertainty, written as the components "<name> (+)" and
"<name> (-)", is one source with two sides. Neither side may be lost, averaged into the other or counted as a second
source. Every case of a stated finite domain runs through hepdata_export.py, build_covariance.py and geant4_run.py
table; the expected output is an account of the input written here (each side given must be found, or the input
refused), the matrix from its definition, or SciPy's Clopper-Pearson interval. All values SYNTHETIC."""
import contextlib
import hashlib
import io
import itertools
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for folder in (ROOT, ROOT / "adapters" / "hepdata" / "assets", ROOT / "adapters" / "geant4" / "assets",
               ROOT / "skills" / "hep-statistics" / "scripts"):
    sys.path.insert(0, str(folder))
import hepdata_export as hx  # noqa: E402

try:
    import numpy as np
except ImportError:
    np = None
try:
    from scipy.stats import binomtest
except ImportError:
    binomtest = None

FIXTURE = ROOT / "contracts" / "fixtures" / "artifacts" / "valid" / "dataset_record.json"
SIDE = re.compile(r"(.*) \(([+-])\)")


def _main(main, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main([str(a) for a in argv])
    return code, json.loads(buf.getvalue())


class HepdataTable(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        for name in ("cov+0", "cov+1", "cov-0", "cov-1"):   # one file per component: a shared one is one matrix
            (self.d / f"{name}.json").write_text(json.dumps({"matrix": [[0.04 * (i == j) for j in range(4)]
                                                                         for i in range(4)]}))
        self.count = 0

    def export(self, components):
        """(status, errors of the first bin beside the fixture's own statistical one)."""
        doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
        doc["extension"]["data"]["uncertainties"] += components
        art, self.count = self.d / "a.json", self.count + 1
        art.write_text(json.dumps(doc))
        out = self.d / f"out{self.count}"
        code, rep = _main(hx.main, ["--artifact", art, "--out", out, "--table-name", "T"])
        if code:
            return ("refused" if str(rep.get("reason", "")).startswith("Refused: uncertaint") else rep), None
        rows = json.loads((out / "T.yaml").read_text(encoding="utf-8"))["dependent_variables"][0]["values"]
        return "written", rows[0]["errors"][1:]

    @staticmethod
    def comp(name, side, value, flag=None):
        c = {"name": f"{name} ({side})", "kind": "systematic", "correlation": "fully-correlated"}
        if isinstance(value, str):
            c["covariance_ref"] = value
        else:
            c["values"] = [value] * 4
        if flag is not None:
            c["gaussian"] = flag
        return c

    def test_every_set_of_non_gaussian_sides(self):
        """Domain: two uncertainties, each with no side, "(+)", "(-)" or both, gaussian false with per-bin values, in
        both list orders: 32 records. Expected: refused exactly when an uncertainty has one side only; otherwise the
        table's errors are the asymmetric errors of the input, both sides with their own value."""
        wrong = []
        for (i, a), (j, b), order in itertools.product(enumerate(("", "+", "-", "+-")), enumerate(("", "+", "-", "+-")),
                                                       (1, -1)):
            value = {("jes", "+"): 0.21, ("jes", "-"): 0.32, ("bkg", "+"): 0.43, ("bkg", "-"): 0.54}
            comps = [self.comp(n, s, value[n, s], False) for n, sides in (("jes", a), ("bkg", b)) for s in sides]
            status, errors = self.export(comps[::order])
            if 1 in (len(a), len(b)):
                ok = status == "refused"
            else:
                want = {n: {"plus": value[n, "+"], "minus": -value[n, "-"]} for n, s in (("jes", a), ("bkg", b)) if s}
                ok = status == "written" and len(errors) == len(want) and {
                    e["label"]: e.get("asymerror") for e in errors} == want
            if not ok:
                wrong.append((a, b, order, status, errors))
        self.assertEqual(wrong, [], f"{len(wrong)} of 32 records wrong")

    def test_every_pair_of_sides_in_every_form(self):
        """Domain: one uncertainty, each side given zero, one or two times in the forms gaussian false with values,
        gaussian true with values, no flag with values, gaussian false with a covariance only: 15 x 15 = 225 records.
        Expected: a gaussian-false side with values needs exactly one partner of the same form, else the record is
        refused; the exact pair is one asymmetric error; without such a side every component is one error of the
        table (none is lost)."""
        forms = {"false": (True, False), "true": (True, True), "unset": (True, None), "covariance": (False, False)}
        sides = [c for n in range(3) for c in itertools.combinations_with_replacement(forms, n)]
        self.assertEqual(len(sides), 15)
        wrong = []
        for plus, minus in itertools.product(sides, repeat=2):
            comps = [self.comp("jes", s, 0.1 * (k + 1) if forms[f][0] else f"cov{s}{k}.json", forms[f][1])
                     for s, given in (("+", plus), ("-", minus)) for k, f in enumerate(given)]
            status, errors = self.export(comps)
            if "false" in plus + minus:
                ok = (status == "written" and len(errors) == 1 and "asymerror" in errors[0]) \
                    if (plus, minus) == (("false",), ("false",)) else status == "refused"
            else:
                ok = status == "written" and len(errors) == len(comps)
            if not ok:
                wrong.append((plus, minus, status, errors))
        self.assertEqual(wrong, [], f"{len(wrong)} of 225 records wrong")


@unittest.skipUnless(np, "build_covariance.py needs numpy")
class CovarianceMatrix(unittest.TestCase):
    EDGES = [1.0, 2.0, 4.0, 8.0, 16.0, 32.0]
    STAT = [1.0, 0.8, 0.5, 0.3, 0.2]
    VALUE = {"+": [0.4, 0.2, 0.1, 0.05, 0.02], "-": [0.3, 0.3, 0.2, 0.05, 0.04]}
    FLAGS = {"false": False, "true": True, "unset": None}

    def build(self, command, sides, *extra):
        import build_covariance as bc
        series = command == "series"
        comps = [{"name": "statistical", "kind": "statistical", "values": self.STAT, "correlation": "unknown",
                  "x:time_class": "statistical (per period)"}]
        for s, flag in sides.items():
            c = {"name": f"energy ({s})", "kind": "systematic", "values": self.VALUE[s], "correlation": "unknown",
                 "x:time_class": "time-dependent" if series else "not-applicable: time-integrated table (one period)"}
            comps.append(c if flag is None else dict(c, gaussian=flag))
        spectrum = {"edges": self.EDGES, "values": [100.0, 50.0, 20.0, 8.0, 3.0], "unit": "u", "uncertainties": comps}
        rec = {"extension": {"x:periods": [{"period": f"br{b}", "bartels_rotation": b, "data": spectrum}
                                           for b in (2426, 2427)]} if series else {"data": spectrum}}
        lengths = {"kernel": "log10-gauss", "assumptions": ["synthetic"], "components": {
            "statistical": {"length": 0, "basis": "test"}, "energy (+)": {"length": "inf", "basis": "test"},
            "energy (-)": {"length": "inf", "basis": "test"}}}
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "rec.json").write_text(json.dumps(rec))
            (d / "len.json").write_text(json.dumps(lengths))
            code, out = _main(bc.main, [command, "--record", d / "rec.json", "--lengths", d / "len.json", "--out",
                                        d / "cov.json", *extra])
            return code, out, json.loads((d / "cov.json").read_text())["matrix"] if code == 0 else None

    def test_every_flag_of_both_sides(self):
        """Domain: each side absent or present with gaussian false, true or no flag (16 records) x dataset, dataset
        with every present side excluded, and series (tau 0): 48 builds. Expected: refused (exit 2) exactly when a
        pair, or a lone gaussian-false side, would enter C; otherwise C is diag(stat^2) plus the outer product of a
        lone symmetric side (length inf: fully correlated), block-diagonal over the periods of a series."""
        states = ("absent", *self.FLAGS)
        wrong, refused = [], 0
        for plus, minus in itertools.product(states, repeat=2):
            sides = {s: self.FLAGS[f] for s, f in (("+", plus), ("-", minus)) if f != "absent"}
            names = ",".join(f"energy ({s})" for s in sides)
            for how in ("dataset", "excluded", "series"):
                extra = ["--exclude", names] if how == "excluded" and names else []
                extra += ["--tau-days", "0"] if how == "series" else []
                code, out, matrix = self.build("series" if how == "series" else "dataset", sides, *extra)
                entering = {} if how == "excluded" else sides
                bad = len(entering) == 2 or False in entering.values()
                refused += bad
                if bad:
                    if (code, out["status"]) != (2, "rejected"):
                        wrong.append((how, plus, minus, code, out["status"]))
                    continue
                ref = np.diag(np.square(self.STAT))
                for s in entering:
                    ref = ref + np.outer(self.VALUE[s], self.VALUE[s])
                if how == "series":
                    ref = np.kron(np.eye(2), ref)
                if code or not np.allclose(matrix, ref, rtol=1e-12, atol=0):
                    wrong.append((how, plus, minus, code, "matrix"))
        self.assertEqual(refused, 22)   # dataset and series: 9 pairs and 2 lone gaussian-false sides each
        self.assertEqual(wrong, [], f"{len(wrong)} of 48 builds wrong")


@unittest.skipUnless(binomtest, "the oracle is scipy.stats.binomtest")
class Geant4Table(unittest.TestCase):
    N = 32

    def test_every_count_against_the_scipy_interval(self):
        """geant4_run.py table, figure of merit charge-confusion-rate, one replica. Domain: k = 0..32 flipped charges
        in 32 tracks. Oracle: scipy.stats.binomtest's exact (Clopper-Pearson) central 90% interval of k / 32: the
        table's "(+)" side is upper - k / 32 and its "(-)" side k / 32 - lower, each to 1e-9, never their half-sum
        (the two differ except at k = 16)."""
        import geant4_run
        from core.simulation import summary
        decl = {"name": "flip", "source_column": "charge_flip", "estimator": "proportion", "thresholds": [0.5],
                "selection": [{"column": "selected", "op": "==", "value": 1}],
                "bins": {"lo": 0.0, "hi": 2.0, "width": 1.0}}
        wrong = []
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            for k in range(self.N + 1):
                rows = [{"event": i, "charge_flip": int(i < k), "selected": 1} for i in range(self.N)]
                text = json.dumps(summary.build(rows, [decl], 2, self.N // 2, run={"tail_sources_simulated": []}))
                (d / "s.json").write_text(text)
                (d / "reco.json").write_text(json.dumps({
                    "artifact_id": "r", "artifact_type": "computational-run", "status": ["unvalidated"], "extension": {
                        "environment": {"work": str(d)}, "reconstruction": {
                            "replicas": 1, "tail_sources_simulated": [], "reco_spec": {"output": {"observables": [decl]}},
                            "outputs": [{"replica": 0, "summary": {
                                "ref": "s.json", "sha256": hashlib.sha256(text.encode()).hexdigest()}}]}}}))
                code, out = _main(geant4_run.main, [
                    "table", "--reco-record", d / "reco.json", "--figure-of-merit", "charge-confusion-rate",
                    "--observable", "flip", "--out", d / "t.json", "--id", "t", "--created", "2026-12-27"])
                self.assertEqual(code, 0, out)
                written = json.loads((d / "t.json").read_text())["extension"]["data"]
                self.assertAlmostEqual(written["values"][0], k / self.N, places=12)
                sides = {m.group(2): c["values"][0] for c in written["uncertainties"]
                         for m in [SIDE.fullmatch(c["name"])] if m}
                ci = binomtest(k, self.N).proportion_ci(0.90, method="exact")
                want = {"+": ci.high - k / self.N, "-": k / self.N - ci.low}
                if set(sides) != set(want) or len(written["uncertainties"]) != 2 or any(
                        abs(sides[s] - want[s]) > 1e-9 for s in want):
                    wrong.append((k, [(c["name"], c["values"]) for c in written["uncertainties"]], want))
        self.assertEqual(wrong, [], f"{len(wrong)} of {self.N + 1} tables wrong")


if __name__ == "__main__":
    unittest.main()
