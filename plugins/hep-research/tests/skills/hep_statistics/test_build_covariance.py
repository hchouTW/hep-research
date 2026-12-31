"""S3: build_covariance.py, a covariance proposal from declared correlation models. Oracles: every kernel is positive
semi-definite; `full` equals the outer product; the time-series recipe of test_time_series_covariance.py is reproduced
(none + full relative + exp-time) and passes core/stats/validate_covariance.py; an invalid user correlation is
refused; the ell scan reports chi2 values that match a direct computation. Inputs are SYNTHETIC, except the
record-driven classes below (cr-flux-fits WP H2), which also read the AMS-02 profile's dataset records and the committed
covariance set in skills/hep-statistics/assets/crflux-covariance/: the log10-gauss kernel of Derome et al. 2019 Eq. 15,
a time-integrated build equal to the sum of its per-source blocks, the series build with no time-independent component
in the assembled C (H2-3, read from the component tags), the derived time-independent part, refusals of an unstated
time class, a missing length or an asymmetric '(+)'/'(-)' pair entered as two sources, and the committed set
(H2-1, H2-2): scale factors 0.5, 1, 2, third-party members that pass the validator and a Cholesky factorization,
fingerprints of every member, and a rebuild of the small members that matches them. HEP_SLOW_TESTS=1 rebuilds and
checks every member (about an hour in all), in test_build_covariance_members_*.py."""
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "build_covariance.py"
VALIDATOR = PLUGIN / "core" / "stats" / "validate_covariance.py"
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import numpy as np
    HAVE_NP = True
except ImportError:  # pragma: no cover
    HAVE_NP = False


def run(*args, doc=None):
    with tempfile.TemporaryDirectory() as d:
        argv = [str(a) for a in args]
        if doc is not None:
            p = Path(d) / "in.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            argv = [a.replace("@IN", str(p)).replace("@DIR", d) for a in argv]
        cp = subprocess.run([sys.executable, "-B", str(SCRIPT), *argv], capture_output=True, text=True, timeout=600)
        extra = {}
        out_path = Path(d) / "cov.json"
        if out_path.exists():
            extra["file"] = json.loads(out_path.read_text(encoding="utf-8"))
    out = json.loads(cp.stdout) if cp.stdout.strip().startswith("{") else {"raw": cp.stdout, "err": cp.stderr}
    return cp.returncode, out, extra


def series(n=12):
    t = [float(i) for i in range(n)]
    x = [10 ** (0.1 * i) for i in range(n)]
    v = [100.0 * (1.0 + 0.2 * math.sin(2 * math.pi * ti / 11.0)) for ti in t]
    return t, x, v


@unittest.skipUnless(HAVE_NP, "numpy needed")
class Kernels(unittest.TestCase):
    def doc(self, sources, **kw):
        t, x, v = series()
        return dict({"x": x, "times": t, "values": v, "sources": sources}, **kw)

    def test_every_kernel_is_psd_and_labeled_proposal(self):
        n = 12
        corr = np.eye(n) * 0.5 + 0.5
        sources = [{"name": "stat", "model": "none", "relative": 0.01},
                   {"name": "norm", "model": "full", "relative": 0.05},
                   {"name": "scale", "model": "length", "relative": 0.02, "length": 0.4},
                   {"name": "pivot", "model": "antisymmetric", "relative": 0.01, "pivot": 3.0},
                   {"name": "ar", "model": "ar1", "sigma": 1.0, "rho": 0.6},
                   {"name": "drift", "model": "exp-time", "relative": 0.02, "tau": 3.0},
                   {"name": "user", "model": "matrix", "sigma": 0.5, "correlation": corr.tolist()}]
        code, out, _ = run("build", "--input", "@IN", doc=self.doc(sources))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["label"], "[Proposal]")
        self.assertEqual(out["status_label"], "unvalidated")
        for name, block in out["blocks"].items():
            with self.subTest(source=name):
                b = np.array(block)
                self.assertTrue(np.allclose(b, b.T))
                self.assertGreaterEqual(np.linalg.eigvalsh(b).min(), -1e-9 * max(1.0, np.abs(b).max()))
                self.assertTrue(out["checks"][name]["psd"])
        total = np.array(out["total"])
        self.assertTrue(np.allclose(total, sum(np.array(b) for b in out["blocks"].values())))

    def test_full_equals_outer_product_and_none_is_diagonal(self):
        _, _, v = series()
        code, out, _ = run("build", "--input", "@IN", doc=self.doc([{"name": "norm", "model": "full", "relative": 0.05},
                                                                   {"name": "stat", "model": "none", "sigma": 2.0}]))
        self.assertEqual(code, 0, out)
        a = 0.05 * np.array(v)
        self.assertTrue(np.allclose(np.array(out["blocks"]["norm"]), np.outer(a, a), rtol=1e-12, atol=0))
        self.assertTrue(np.allclose(np.array(out["blocks"]["stat"]), 4.0 * np.eye(12)))

    def test_length_ar1_antisymmetric_shapes(self):
        t, x, v = series()
        code, out, _ = run("build", "--input", "@IN", doc=self.doc([
            {"name": "len", "model": "length", "sigma": 1.0, "length": 0.5},
            {"name": "ar", "model": "ar1", "sigma": 1.0, "rho": 0.6},
            {"name": "anti", "model": "antisymmetric", "sigma": 1.0, "pivot": 3.0}]))
        self.assertEqual(code, 0, out)
        lx = np.log(x)
        self.assertTrue(np.allclose(out["blocks"]["len"], np.exp(-np.abs(np.subtract.outer(lx, lx)) / 0.5)))
        i = np.arange(12)
        ar = np.array(out["blocks"]["ar"])
        self.assertTrue(np.allclose(ar, 0.6 ** np.abs(np.subtract.outer(i, i))))
        inv = np.linalg.inv(ar)  # AR(1): the inverse is tridiagonal
        self.assertLess(np.abs(np.triu(inv, 2)).max(), 1e-9)
        s = np.where(np.array(x) < 3.0, 1.0, -1.0)
        self.assertTrue(np.allclose(out["blocks"]["anti"], np.outer(s, s)))

    def test_time_series_recipe_is_reproduced_and_validates(self):
        from test_time_series_covariance import build_time_covariance, synthetic_series
        t, flux, stat = synthetic_series()
        blocks, total = build_time_covariance(flux, stat, [0.03], [(0.02, 4.0)], t)
        doc = {"times": t.tolist(), "values": flux.tolist(), "sources": [
            {"name": "stat", "model": "none", "sigma": stat.tolist()},
            {"name": "tind", "model": "full", "relative": 0.03},
            {"name": "tdep", "model": "exp-time", "relative": 0.02, "tau": 4.0}]}
        code, out, extra = run("build", "--input", "@IN", "--out", "@DIR/cov.json", doc=doc)
        self.assertEqual(code, 0, out)
        self.assertTrue(np.allclose(np.array(out["total"]), total, rtol=1e-12, atol=1e-12))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "cov.json"
            p.write_text(json.dumps(extra["file"]), encoding="utf-8")
            cp = subprocess.run([sys.executable, "-B", str(VALIDATOR), str(p)], capture_output=True, text=True,
                                timeout=300)
        self.assertEqual(cp.returncode, 0, cp.stdout[-800:])

    def test_invalid_correlation_is_refused(self):
        n = 12
        corr = np.eye(n) + 0.7 * (np.eye(n, k=1) + np.eye(n, k=-1))  # nearest neighbour 0.7: not PSD
        code, out, _ = run("build", "--input", "@IN", doc=self.doc([{"name": "nn", "model": "matrix", "sigma": 1.0,
                                                                     "correlation": corr.tolist()}]))
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        self.assertFalse(out["checks"]["nn"]["psd"])

    def test_scan_over_length(self):
        t, x, v = series()
        res = [0.5 * ((-1) ** i) for i in range(12)]
        doc = self.doc([{"name": "stat", "model": "none", "sigma": 1.0},
                        {"name": "scale", "model": "length", "sigma": 1.0, "length": 0.4}], residuals=res)
        code, out, _ = run("scan", "--input", "@IN", "--source", "scale", "--lengths", "0.1,0.5,2", doc=doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["label"], "[Proposal]")
        self.assertEqual([r["length"] for r in out["scan"]], [0.1, 0.5, 2.0])
        lx = np.log(x)
        for row in out["scan"]:
            c = np.eye(12) + np.exp(-np.abs(np.subtract.outer(lx, lx)) / row["length"])
            r = np.array(res)
            self.assertAlmostEqual(row["chi2"], float(r @ np.linalg.solve(c, r)), delta=1e-9)

    def test_bad_input_exits_2(self):
        for doc in ({"values": [1.0], "sources": [{"name": "a", "model": "nope", "sigma": 1.0}]},
                    {"values": [1.0, 2.0], "sources": [{"name": "a", "model": "length", "sigma": 1.0, "length": 1.0}]},
                    {"values": [1.0, 2.0], "sources": [{"name": "a", "model": "full"}]},
                    {"values": [1.0, 2.0], "sources": []}):
            with self.subTest(doc=doc):
                code, out, _ = run("build", "--input", "@IN", doc=doc)
                self.assertEqual(code, 2, out)
                self.assertEqual(out["status"], "rejected")



ASSETS = PLUGIN / "skills" / "hep-statistics" / "assets" / "crflux-covariance"
RECORDS = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets"
# the AMS-02 profile is optional (tools/check_ams_optional.py removes it): tests that read its records skip without it
HAVE_PROFILE = RECORDS.is_dir()
NO_PROFILE = "the AMS-02 profile is not installed (its dataset records are needed)"
LENGTHS = {"kernel": "log10-gauss", "components": {
    "statistical": {"length": 0, "basis": "test"}, "acceptance": {"length": 0.3, "basis": "test"},
    "rigidity_scale": {"length": "inf", "basis": "test"}, "time_dependent": {"length": 0.5, "basis": "test"},
    "time_independent": {"length": 0.2, "basis": "test"}}, "aliases": {"timedependent": "time_dependent"},
    "assumptions": ["synthetic"]}
EDGES = [1.0, 2.0, 4.0, 8.0, 16.0, 32.0]


def _unc(name, values, cls, kind="systematic"):
    return {"name": name, "kind": kind, "values": values, "correlation": "unknown", "x:time_class": cls}


def integrated_record():
    v = [100.0, 50.0, 20.0, 8.0, 3.0]
    return {"extension": {"data": {"edges": EDGES, "values": v, "unit": "m^-2 sr^-1 s^-1 GV^-1", "uncertainties": [
        _unc("statistical", [1.0, 0.8, 0.5, 0.3, 0.2], "statistical (per period)", "statistical"),
        _unc("acceptance", [2.0, 1.0, 0.4, 0.16, 0.06], "not-applicable: time-integrated table (one period)"),
        _unc("rigidity_scale", [0.5, 0.3, 0.2, 0.1, 0.1], "not-applicable: time-integrated table (one period)")]}}}


def series_record(with_ti=True, total=None, cls_td="time-dependent"):
    periods = []
    for k, br in enumerate((2426, 2427, 2429)):
        unc = [_unc("statistical", [1.0 + k, 0.8, 0.5, 0.3, 0.2], "statistical (per period)", "statistical"),
               _unc("timedependent", [0.6, 0.4, 0.3, 0.2, 0.1], cls_td)]
        if with_ti:
            unc.append(_unc("time_independent", [3.0, 2.0, 1.0, 0.5, 0.2], "time-independent"))
        p = {"period": f"br{br}", "bartels_rotation": br,
             "data": {"edges": EDGES, "values": [100.0, 50.0, 20.0, 8.0, 3.0], "unit": "u", "uncertainties": unc}}
        if total is not None:
            p["x:systematic_total"] = total
        periods.append(p)
    return {"extension": {"x:periods": periods}}


def run_rec(cmd, record, *extra, lengths=None):
    with tempfile.TemporaryDirectory() as d:
        rp, lp, op = Path(d) / "rec.json", Path(d) / "len.json", Path(d) / "cov.json"
        rp.write_text(json.dumps(record), encoding="utf-8")
        lp.write_text(json.dumps(lengths or LENGTHS), encoding="utf-8")
        cp = subprocess.run([sys.executable, "-B", str(SCRIPT), cmd, "--record", str(rp), "--lengths", str(lp),
                             "--out", str(op), *map(str, extra)], capture_output=True, text=True, timeout=600)
        doc = json.loads(op.read_text(encoding="utf-8")) if op.exists() else None
    return cp.returncode, json.loads(cp.stdout), doc


def gauss(x, ell):
    lx = np.log10(np.asarray(x))
    return np.exp(-0.5 * (np.subtract.outer(lx, lx) / ell) ** 2)


@unittest.skipUnless(HAVE_NP, "numpy needed")
class RecordDriven(unittest.TestCase):
    """cr-flux-fits H2: covariances from dataset records (P22, P23)."""

    def test_log10_gauss_kernel_limits_and_shape(self):
        x = [10 ** (0.25 * i) for i in range(9)]
        for ell, ref in ((0, np.eye(9)), ("inf", np.ones((9, 9))), (0.5, gauss(x, 0.5))):
            doc = {"x": x, "sources": [{"name": "a", "model": "log10-gauss", "sigma": 1.0, "length": ell}]}
            code, out, _ = run("build", "--input", "@IN", doc=doc)
            self.assertEqual(code, 0, out)
            self.assertTrue(np.allclose(out["blocks"]["a"], ref, rtol=1e-13, atol=0))
        # one decade apart at length 1 decade: exp(-1/2)
        self.assertAlmostEqual(float(gauss([1.0, 10.0], 1.0)[0, 1]), math.exp(-0.5), places=14)

    def test_dataset_is_the_sum_of_its_sources_and_scales_every_length(self):
        rec = integrated_record()
        x = np.sqrt(np.array(EDGES[:-1]) * np.array(EDGES[1:]))
        u = {c["name"]: np.array(c["values"]) for c in rec["extension"]["data"]["uncertainties"]}
        for factor in (0.5, 1.0, 2.0):
            code, out, doc = run_rec("dataset", rec, "--scale", factor)
            self.assertEqual(code, 0, out)
            ref = (np.diag(u["statistical"] ** 2) + np.outer(u["acceptance"], u["acceptance"]) * gauss(x, 0.3 * factor)
                   + np.outer(u["rigidity_scale"], u["rigidity_scale"]))
            self.assertTrue(np.allclose(doc["matrix"], ref, rtol=1e-13, atol=0))
            self.assertEqual(doc["covariance_label"], "model-supplied")
            tags = {c["name"]: c for c in doc["components"]}
            self.assertEqual(tags["rigidity_scale"]["length"], "inf")
            self.assertEqual(tags["statistical"]["length"], 0)
            self.assertAlmostEqual(tags["acceptance"]["length"], 0.3 * factor)
            self.assertEqual(out["validation"]["validator_status"], "pass")
            self.assertTrue(out["validation"]["cholesky"])
        code, out, doc = run_rec("dataset", rec, "--exclude", "rigidity_scale")
        self.assertEqual(code, 0, out)
        self.assertFalse({c["name"]: c for c in doc["components"]}["rigidity_scale"]["in_matrix"])

    def test_missing_length_and_unknown_exclusion_are_refused(self):
        lengths = json.loads(json.dumps(LENGTHS))
        del lengths["components"]["acceptance"]
        code, out, _ = run_rec("dataset", integrated_record(), lengths=lengths)
        self.assertEqual(code, 2, out)
        self.assertIn("never defaulted", out["error"])
        code, out, _ = run_rec("dataset", integrated_record(), "--exclude", "nope")
        self.assertEqual(code, 2, out)
        lengths = json.loads(json.dumps(LENGTHS))
        lengths["components"]["acceptance"].pop("basis")
        code, out, _ = run_rec("dataset", integrated_record(), lengths=lengths)
        self.assertEqual(code, 2, out)

    def test_asymmetric_pair_is_never_two_independent_sources(self):
        lengths = json.loads(json.dumps(LENGTHS))
        for side in ("energy (+)", "energy (-)"):
            lengths["components"][side] = {"length": 0.3, "basis": "test"}
        integ_cls = "not-applicable: time-integrated table (one period)"

        def with_sides(rec_unc, cls, sides=("+", "-")):
            for sign in sides:
                rec_unc.append(dict(_unc(f"energy ({sign})", [0.4, 0.2, 0.1, 0.05, 0.02], cls), gaussian=False))

        rec = integrated_record()
        with_sides(rec["extension"]["data"]["uncertainties"], integ_cls)
        code, out, doc = run_rec("dataset", rec, lengths=lengths)
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "rejected")
        self.assertIn("two sides of one asymmetric", out["error"])
        self.assertIsNone(doc)
        code, out, doc = run_rec("dataset", rec, "--exclude", "energy (+),energy (-)", lengths=lengths)
        self.assertEqual(code, 0, out)
        self.assertEqual({c["name"] for c in doc["components"] if c["in_matrix"]},
                         {"statistical", "acceptance", "rigidity_scale"})
        code, out, _ = run_rec("dataset", rec, "--exclude", "energy (+)", lengths=lengths)
        self.assertEqual(code, 2, out)          # one side excluded: the other would enter C as a symmetric source
        self.assertIn("exclude both sides", out["error"])
        lone = integrated_record()
        with_sides(lone["extension"]["data"]["uncertainties"], integ_cls, sides=("+",))
        code, out, _ = run_rec("dataset", lone, lengths=lengths)
        self.assertEqual(code, 2, out)
        self.assertIn("non-Gaussian asymmetric", out["error"])
        rec = series_record()
        for p in rec["extension"]["x:periods"]:
            with_sides(p["data"]["uncertainties"], "time-dependent")
        code, out, _ = run_rec("series", rec, "--tau-days", 100, lengths=lengths)
        self.assertEqual(code, 2, out)
        self.assertIn("two sides of one asymmetric", out["error"])
        self.assertIn("series has no --exclude", out["error"])

    def test_series_has_no_time_independent_component_in_c(self):
        """H2-3 on a synthetic series: the tags say so and the matrix equals C_stat + C_tdep exactly."""
        rec = series_record()
        x = np.sqrt(np.array(EDGES[:-1]) * np.array(EDGES[1:]))
        for tau in (0.0, 27.0, 270.0):
            code, out, doc = run_rec("series", rec, "--tau-days", tau)
            self.assertEqual(code, 0, out)
            in_c = [c for c in doc["components"] if c["in_matrix"]]
            self.assertEqual(sorted(c["name"] for c in in_c), ["statistical", "timedependent"])
            self.assertFalse(any(c["time_class"] == "time-independent" for c in in_c))
            self.assertEqual([n["name"] for n in doc["nuisances"]], ["time_independent"])
            periods = rec["extension"]["x:periods"]
            st = np.concatenate([p["data"]["uncertainties"][0]["values"] for p in periods])
            td = np.concatenate([p["data"]["uncertainties"][1]["values"] for p in periods])
            t = np.array([27.0 * p["bartels_rotation"] for p in periods])
            rt = np.eye(3) if tau == 0 else np.exp(-np.abs(np.subtract.outer(t, t)) / tau)
            ref = np.diag(st ** 2) + np.outer(td, td) * np.kron(rt, gauss(x, 0.5))
            self.assertTrue(np.allclose(doc["matrix"], ref, rtol=1e-13, atol=0))
            self.assertEqual(len(doc["labels"]), 15)
            self.assertEqual(doc["labels"][5], "br2427:1-2")
        nu = doc["nuisances"][0]
        self.assertEqual(nu["sigma_per_period"]["br2426"], [3.0, 2.0, 1.0, 0.5, 0.2])
        self.assertTrue(np.allclose(nu["energy_correlation"], gauss(x, 0.2)))

    def test_series_derives_the_time_independent_part_from_the_total(self):
        total = [3.0, 2.0, 1.0, 0.5, 0.1]
        code, out, doc = run_rec("series", series_record(with_ti=False, total=total), "--tau-days", 27,
                                 "--derive-time-independent")
        self.assertEqual(code, 0, out)
        nu = doc["nuisances"][0]
        self.assertTrue(nu["derived"])
        ref = np.sqrt(np.array(total) ** 2 - np.array([0.6, 0.4, 0.3, 0.2, 0.1]) ** 2)
        self.assertTrue(np.allclose(nu["sigma_per_period"]["br2429"], ref))
        self.assertFalse(any(c["in_matrix"] and c["time_class"] == "time-independent" for c in doc["components"]))
        code, out, _ = run_rec("series", series_record(with_ti=False, total=[0.5, 2.0, 1.0, 0.5, 0.1]),
                               "--tau-days", 27, "--derive-time-independent")
        self.assertEqual(code, 2, out)  # total below the time-dependent part: refused, not clipped

    def test_nuisance_prior_is_judged_by_h2_1(self):
        """Rework round 2: a time-independent prior that is numerically singular fails its member; the eigenmode
        basis keeps the modes above the committed fraction and passes the validator and Cholesky."""
        edges = [10 ** (1.5 * i / 40) for i in range(41)]
        periods = []
        for br in (2426, 2427):
            unc = [_unc("statistical", [1.0] * 40, "statistical (per period)", "statistical"),
                   _unc("timedependent", [0.5] * 40, "time-dependent"),
                   _unc("time_independent", [2.0] * 40, "time-independent")]
            periods.append({"period": f"br{br}", "bartels_rotation": br,
                            "data": {"edges": edges, "values": [10.0] * 40, "unit": "u", "uncertainties": unc}})
        rec = {"extension": {"x:periods": periods}}
        lengths = json.loads(json.dumps(LENGTHS))
        lengths["components"]["time_independent"]["length"] = 0.3
        code, out, _ = run_rec("series", rec, "--tau-days", 0, lengths=lengths)
        self.assertEqual(code, 1, out)
        self.assertIn("nuisance prior fails H2-1", out["reason"])
        self.assertEqual(out["validation"]["validator_status"], "pass")  # C itself passes
        code, out, _ = run_rec("series", rec, "--tau-days", 0, "--nuisance-basis", "eigenmodes", lengths=lengths)
        self.assertEqual(code, 2, out)  # no committed rule in this lengths file: refused, never defaulted
        lengths["nuisance_prior_rule"] = {"eigen_fraction_min": 1e-6}
        code, out, doc = run_rec("series", rec, "--tau-days", 0, "--nuisance-basis", "eigenmodes", lengths=lengths)
        self.assertEqual(code, 0, out)
        nu = doc["nuisances"][0]
        x = np.sqrt(np.array(edges[:-1]) * np.array(edges[1:]))
        w = np.sort(np.linalg.eigvalsh(gauss(x, 0.3)))[::-1]
        self.assertEqual(len(nu["mode_variances"]), int((w >= 1e-6 * w[0]).sum()))
        self.assertLess(len(nu["mode_variances"]), 40)

    def test_unstated_time_class_is_refused(self):
        code, out, _ = run_rec("series", series_record(cls_td="not-stated"), "--tau-days", 27)
        self.assertEqual(code, 2, out)
        self.assertIn("nothing is split or assumed", out["error"])

    @unittest.skipUnless(HAVE_PROFILE, NO_PROFILE)
    def test_real_helium_series_keeps_its_time_independent_column_out_of_c(self):
        """H2-3 on the H1 record with its own time-independent column (three rotations)."""
        rec = json.loads((RECORDS / "helium-flux-br-2025.json").read_text(encoding="utf-8"))
        lengths = json.loads((ASSETS / "lengths.json").read_text(encoding="utf-8"))
        # its full time-independent prior (40 bins, l = 0.1) fails H2-1 (rework round 2); the committed eigenmode
        # rule gives a prior that passes
        code, out, _ = run_rec("series", rec, "--tau-days", 135, "--periods", "br2426,br2427,br2428", lengths=lengths)
        self.assertEqual(code, 1, out)
        self.assertFalse(out["nuisance_validation"]["passed"])
        code, out, doc = run_rec("series", rec, "--tau-days", 135, "--periods", "br2426,br2427,br2428",
                                 "--nuisance-basis", "eigenmodes", lengths=lengths)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["nuisance_validation"]["validator_status"], "pass")
        self.assertTrue(out["nuisance_validation"]["cholesky"])
        nu = doc["nuisances"][0]
        self.assertEqual(nu["prior_basis"], "eigenmodes")
        self.assertLess(nu["dropped_variance_fraction"], 1e-6)
        self.assertGreaterEqual(min(nu["mode_variances"]), 1e-6 * max(nu["mode_variances"]))
        tags = {c["name"]: c for c in doc["components"]}
        self.assertEqual(tags["time_independent"]["time_class"], "time-independent")
        self.assertFalse(tags["time_independent"]["in_matrix"])
        self.assertTrue(tags["time_dependent"]["in_matrix"] and tags["statistical"]["in_matrix"])
        n = 3 * len(rec["extension"]["ams02:periods"][0]["data"]["values"])
        self.assertEqual(len(doc["matrix"]), n)
        # the diagonal is statistical^2 + time-dependent^2 only
        per = [p for p in rec["extension"]["ams02:periods"] if p["period"] in ("br2426", "br2427", "br2428")]
        u = [{c["name"]: np.array(c["values"]) for c in p["data"]["uncertainties"]} for p in per]
        diag = np.concatenate([x["statistical"] ** 2 + x["time_dependent"] ** 2 for x in u])
        self.assertTrue(np.allclose(np.diag(doc["matrix"]), diag, rtol=1e-13, atol=0))


def _members():
    sys.path.insert(0, str(SCRIPT.parent))
    import build_covariance as bc
    return bc.expand_manifest(json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8")))


@unittest.skipUnless(HAVE_NP, "numpy needed")
@unittest.skipUnless(HAVE_PROFILE, NO_PROFILE)
class CommittedSet(unittest.TestCase):
    """H2-1, H2-2: the covariance set committed before any fit."""

    def setUp(self):
        self.manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
        self.fp = json.loads((ASSETS / "fingerprints.json").read_text(encoding="utf-8"))

    def test_set_holds_the_three_scale_factors_and_the_third_party_matrices(self):
        self.assertEqual(sorted(self.manifest["scale_factors"]), [0.5, 1, 2])
        ids = [m["id"] for m in _members()]
        for stem in self.manifest["time_integrated"]:
            for f in ("0.5", "1", "2"):
                self.assertIn(f"{stem}@scale{f}", ids)
        self.assertEqual({t["dataset_record"] for t in self.manifest["third_party"]},
                         {"boron-to-carbon-2016-v2", "antiproton-flux-2016", "antiproton-to-proton-2016-v2"})
        self.assertEqual(sorted(self.fp["members"]), sorted(ids))
        import hashlib
        self.assertEqual(self.fp["manifest_sha256"], hashlib.sha256((ASSETS / "manifest.json").read_bytes()).hexdigest())
        self.assertEqual(self.fp["lengths_sha256"], hashlib.sha256((ASSETS / "lengths.json").read_bytes()).hexdigest())

    def test_lengths_are_per_source_with_a_basis(self):
        lengths = json.loads((ASSETS / "lengths.json").read_text(encoding="utf-8"))
        self.assertEqual(lengths["kernel"], "log10-gauss")
        comps = lengths["components"]
        self.assertEqual((comps["statistical"]["length"], comps["rigidity_scale"]["length"],
                          comps["unfolding"]["length"]), (0, "inf", 0.5))
        for name, entry in comps.items():
            self.assertTrue(entry.get("basis"), name)
        # every source name of every record in the set has a length
        names = set()
        for stem in self.manifest["time_integrated"]:
            rec = json.loads((RECORDS / f"{stem}.json").read_text(encoding="utf-8"))
            names |= {u["name"] for u in rec["extension"]["data"]["uncertainties"]}
        for s in self.manifest["series"]:
            rec = json.loads((RECORDS / f"{s['record']}.json").read_text(encoding="utf-8"))
            names |= {u["name"] for u in rec["extension"]["ams02:periods"][0]["data"]["uncertainties"]}
        for name in names:
            self.assertIn(lengths["aliases"].get(name, name), comps, name)

    def test_third_party_matrices_pass_the_validator_and_cholesky(self):
        for t in self.manifest["third_party"]:
            with self.subTest(member=t["id"]):
                path = ASSETS / t["file"]
                doc = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(doc["covariance_label"], "third-party")
                self.assertNotIn("tolerances", doc)
                cp = subprocess.run([sys.executable, "-B", str(VALIDATOR), str(path)], capture_output=True, text=True,
                                    timeout=300)
                self.assertEqual(cp.returncode, 0, cp.stdout[-800:])
                rep = json.loads(cp.stdout)
                self.assertEqual((rep["status"], rep["warnings"]), ("pass", []))
                np.linalg.cholesky(np.array(doc["matrix"]))
                rec = json.loads((RECORDS / f"{t['dataset_record']}.json").read_text(encoding="utf-8"))
                self.assertEqual(len(doc["matrix"]), len(rec["extension"]["data"]["values"]))

    def _rebuild(self, pattern):
        with tempfile.TemporaryDirectory() as d:
            cp = subprocess.run([sys.executable, "-B", str(SCRIPT), "set", "--manifest", str(ASSETS / "manifest.json"),
                                 "--records-dir", str(RECORDS), "--out", d, "--members", pattern,
                                 "--fingerprints", str(ASSETS / "fingerprints.json")],
                                capture_output=True, text=True, timeout=7200)
            summary = json.loads((Path(d) / "summary.json").read_text(encoding="utf-8"))
        return cp.returncode, json.loads(cp.stdout), summary

    def test_small_members_rebuild_to_their_fingerprints_and_pass(self):
        pattern = "boron-to-carbon-2016-v2@*,antiproton-flux-2016@*,heisig2020-*,proton-flux-br-2025@xs-long-f80@*"
        code, out, summary = self._rebuild(pattern)
        self.assertEqual(code, 0, out)
        import fnmatch
        want = [m["id"] for m in _members() if any(fnmatch.fnmatch(m["id"], p) for p in pattern.split(","))]
        self.assertEqual(sorted(summary["members"]), sorted(want))
        self.assertEqual(len(want), 33)
        for k, row in summary["members"].items():
            with self.subTest(member=k):
                self.assertTrue(row["passed"])
                self.assertNotIn("fingerprint_mismatch", row)
                if row["kind"] == "series-nuisances":  # not a covariance in C: a valid energy correlation
                    self.assertTrue(all(n["valid_prior"] for n in row["fingerprint"]["nuisances"]))
                    self.assertEqual(row["covariance_label"], "nuisance-definition")
                else:
                    self.assertEqual((row["validator_status"], row["warnings"], row["cholesky"]), ("pass", [], True))

    def test_rework_variants_cross_sections_and_rigidity_scale(self):
        """P22 long-range cross-section variants and the no-rigidity-scale members N2 needs (H2 rework round 1)."""
        ids = {m["id"]: m for m in _members()}
        nuclear = [v for v in self.manifest["variants"] if v["id"] == "no-rigidity-scale"][0]["time_integrated"]
        for stem in nuclear:
            rec = json.loads((RECORDS / f"{stem}.json").read_text(encoding="utf-8"))
            self.assertIn("rigidity_scale", {u["name"] for u in rec["extension"]["data"]["uncertainties"]}, stem)
            for f in ("0.5", "1", "2"):
                for vid in ("no-rigidity-scale", "xs-long-f50", "xs-long-f80", "xs-long-f50-no-rigidity-scale",
                            "xs-long-f80-no-rigidity-scale"):
                    self.assertIn(f"{stem}@{vid}@scale{f}", ids)
        for s in self.manifest["series"]:
            for f in ("0.5", "1", "2"):
                self.assertEqual(ids[f"{s['record']}@xs-long-f50@scale{f}@nuisances"]["kind"], "series-nuisances")
        lengths = json.loads((ASSETS / "lengths.json").read_text(encoding="utf-8"))
        for vid in ("xs-long-f50", "xs-long-f80"):
            for name in ("acceptance", "systematic_total", "time_independent"):
                split = lengths["variants"][vid]["components"][name]["split"]
                self.assertEqual(max(p["length"] for p in split), 1.0)
                self.assertAlmostEqual(sum(p["fraction"] for p in split), 1.0)
        for doc in (lengths["components"]["rigidity_scale"], self.manifest):
            self.assertIn("counts the rigidity-scale uncertainty twice",
                          doc.get("warning") or doc.get("double_counting_warning"))
        # a no-rigidity-scale member equals the nominal one minus the rigidity-scale block, and the split matrix is
        # the variance-weighted sum of its two Gaussian kernels
        rec = json.loads((RECORDS / "boron-to-carbon-2016-v2.json").read_text(encoding="utf-8"))
        u = {c["name"]: np.array(c["values"]) for c in rec["extension"]["data"]["uncertainties"]}
        e = np.array(rec["extension"]["data"]["edges"])
        x = np.sqrt(e[:-1] * e[1:])
        L = json.loads((ASSETS / "lengths.json").read_text(encoding="utf-8"))
        code, _, nom = run_rec("dataset", rec, lengths=L)
        code2, out2, nors = run_rec("dataset", rec, "--exclude", "rigidity_scale", "--lengths-variant", "xs-long-f80",
                                    lengths=L)
        self.assertEqual((code, code2), (0, 0), out2)
        acc = np.outer(u["acceptance"], u["acceptance"])
        diff = np.array(nom["matrix"]) - np.array(nors["matrix"])
        ref = (np.outer(u["rigidity_scale"], u["rigidity_scale"]) + acc * gauss(x, 0.1)
               - acc * (0.8 * gauss(x, 1.0) + 0.2 * gauss(x, 0.1)))
        self.assertTrue(np.allclose(diff, ref, rtol=1e-10, atol=1e-14 * np.abs(ref).max()))
        self.assertEqual(out2["validation"]["validator_status"], "pass")
        self.assertNotIn("rigidity_scale", [c["name"] for c in nors["components"] if c["in_matrix"]])

    def test_rework2_helium_priors_superseded_by_eigenmode_members(self):
        fp = self.fp
        for f in ("1", "2"):
            replacement = f"helium-flux-br-2025@scale{f}@nuisances-eigenmodes"
            self.assertIn(replacement, fp["members"])
            for tau in ("0", "27", "135", "675"):
                superseded_id = f"helium-flux-br-2025@scale{f}@tau{tau}d"
                self.assertIn(superseded_id, fp["members"])  # kept, never dropped
                self.assertEqual(fp["superseded"][superseded_id], {"part": "nuisance-prior", "by": replacement})
        code, out, summary = self._rebuild("helium-flux-br-2025@*@nuisances,helium-flux-br-2025@*nuisances-eigenmodes")
        self.assertEqual(code, 0, out)
        rows = summary["members"]
        for k, row in rows.items():
            with self.subTest(member=k):
                if k.endswith("@nuisances-eigenmodes") or "@scale0.5@" in k:
                    self.assertTrue(row["passed"])
                    self.assertTrue(all(n["h2_1"]["validator_status"] == "pass" and n["h2_1"]["cholesky"]
                                        for n in row["fingerprint"]["nuisances"]))
                else:  # the full priors at scale 1 and 2 fail H2-1: excluded as superseded, not passing
                    self.assertFalse(row["passed"])
                    self.assertIn("excluded", row)
                    self.assertEqual(row["superseded"]["part"], "member")
        self.assertEqual(len(summary["superseded_and_failing"]), 4)

    def test_the_slow_tier_rebuilds_every_member(self):
        # in parts, one module each (test_build_covariance_members_*.py), so that CI can run them at the same time
        from tests.skills.hep_statistics import covariance_set_members as parts
        found = [int(k) for path in Path(__file__).parent.glob("test_build_covariance_members_*.py")
                 for k in re.findall(r"check_part\(self, (\d+)\)", path.read_text(encoding="utf-8"))]
        self.assertEqual(sorted(found), list(range(1, parts.PARTS + 1)))
        self.assertEqual(sorted(m for k in found for m in parts.members(k)), sorted(m["id"] for m in _members()))


if __name__ == "__main__":
    unittest.main()
