"""cr-flux-fits E1: covariance_fit.py fits of a binned plugin model with bounds, fixed parameters, scales and an
energy-dependent scale nuisance that moves the bin edges, as the positron diffuse-plus-source fit uses them
(profile theory:cr-positron-phenomenology, driver tests/adapters/fixtures/cr_propagation/e1p/e1_campaign.py).

Oracles: Asimov data are recovered exactly; data generated at 1/E_s = 0 put the bounded fit on the boundary (E1-1:
1/E_s = 0 is reachable), with no error quoted for the parameter there and the Karush-Kuhn-Tucker condition holding;
an injected energy scale is recovered and its profile is minimal there (E1-3); the fit document carries bin edges
only, the table's representative abscissa E~ cannot change it, and a point evaluation at E~ differs from the bin
average (E1-2). Inputs are SYNTHETIC values on synthetic or published bin edges; no fit to observed data runs here.
"""
import copy
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-statistics" / "scripts"
DRIVER_DIR = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "e1p"
MODEL = PLUGIN / "profiles" / "theory" / "cr-positron-phenomenology" / "scripts" / "positron_model.py"
RECORD = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets" / "positron-flux-2019-v2.json"

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

if HAVE:
    sys.path.insert(0, str(SCRIPTS))
    sys.path.insert(0, str(MODEL.parent))
    import covariance_fit as cf  # noqa: E402
    import positron_model as pm  # noqa: E402

TRUTH = [6.51e-2, -4.07, 6.80e-5, -2.58, 1.10, 1.23e-3]
NULL = TRUTH[:5] + [0.0]
SCALES = [1e-2, 0.1, 1e-5, 0.1, 0.1, 1e-4, 1e-2]
SHAPE = {"x": [0.5, 2.0, 300.0, 1000.0], "factor": [2.0, 1.0, 1.0, 1.25]}


def synthetic_bins(n=40):
    e = np.geomspace(0.5, 1000.0, n + 1)
    return np.column_stack([e[:-1], e[1:]])


def observed(theta, bins, s=0.0):
    """The measured-bin prediction at energy scale s, written independently of covariance_fit: true edges
    e / (1 + s w(e)), counts conserved, divided by the measured width."""
    w = np.interp(np.log(bins), np.log(SHAPE["x"]), SHAPE["factor"])
    t = bins / (1.0 + s * w)
    return pm.bin_average(theta, t) * (t[:, 1] - t[:, 0]) / (bins[:, 1] - bins[:, 0])


def doc(bins, y, cov, fixed=(), center=0.0, scale=True, start=None, bounds=True, sigma=0.02):
    ds = {"name": "synthetic", "y": list(map(float, y)), "cov": np.asarray(cov).tolist(), "bins": bins.tolist()}
    if scale:
        ds["scale_nuisance"] = {"sigma": sigma, "kind": "energy", "shape": SHAPE, "center": center}
    n = 7 if scale else 6
    d = {"model": "plugin", "model_options": {"plugin": {"path": str(MODEL), "function": "predict", "n_params": 6}},
         "start": list(start or TRUTH), "datasets": [ds], "scales": SCALES[:n]}
    if bounds:
        d["bounds"] = [None] * 5 + [[0.0, None]] + [None] * (n - 6)
    if fixed:
        d["fixed"] = [{"index": i, "value": v} for i, v in fixed]
    return d


def diag_cov(mu, rel=0.03):
    return np.diag((rel * np.asarray(mu)) ** 2)


@unittest.skipUnless(HAVE, "NumPy and SciPy needed")
class BinnedBoundedFit(unittest.TestCase):
    def setUp(self):
        self.bins = synthetic_bins()

    def test_asimov_is_recovered_with_errors(self):
        mu = observed(TRUTH, self.bins)
        r = cf.fit_datasets(doc(self.bins, mu, diag_cov(mu)), allow_plugin=True)
        self.assertLess(r["chi2"], 1e-8)
        for a, b in zip(r["theta"], TRUTH):
            self.assertAlmostEqual(a / b, 1.0, delta=1e-5)
        self.assertEqual(r["at_bound"], [])
        self.assertTrue(all(e is not None and e > 0 for e in r["theta_errors"]))
        self.assertEqual(r["dof"], 40 - 6)
        self.assertTrue(r["datasets"][0]["bins"])
        self.assertEqual(r["datasets"][0]["covariance"]["judged_on"], "correlation matrix (scale-free)")

    def test_null_data_reach_the_boundary(self):
        """E1-1: 1/E_s = 0 is reachable: the bounded fit stops on it, quotes no error there, and the likelihood
        rises into the bound; the fit with 1/E_s fixed at 0 has the same chi2 (q = 0)."""
        mu = observed(NULL, self.bins)
        r = cf.fit_datasets(doc(self.bins, mu, diag_cov(mu)), allow_plugin=True)
        self.assertEqual(r["at_bound"], [5])
        self.assertEqual(r["theta"][5], 0.0)
        self.assertIsNone(r["theta_errors"][5])
        self.assertTrue(all(row[5] is None for row in r["parameter_covariance"]))
        n = cf.fit_datasets(doc(self.bins, mu, diag_cov(mu), fixed=[(5, 0.0)]), allow_plugin=True)
        self.assertEqual(n["fixed"], [{"index": 5, "value": 0.0}])
        self.assertEqual(n["dof"], 40 - 5)
        self.assertAlmostEqual(n["chi2"], r["chi2"], delta=1e-8)

    def test_a_cutoff_in_the_data_is_not_at_the_boundary(self):
        mu = observed(TRUTH, self.bins)
        rng = np.random.default_rng(3)
        cov = diag_cov(mu, 0.02)
        y = mu + np.sqrt(np.diag(cov)) * rng.standard_normal(len(mu))
        free = cf.fit_datasets(doc(self.bins, y, cov, start=NULL), allow_plugin=True)
        null = cf.fit_datasets(doc(self.bins, y, cov, fixed=[(5, 0.0)], start=NULL), allow_plugin=True)
        self.assertEqual(free["at_bound"], [])
        self.assertGreater(free["theta"][5], 0.0)
        self.assertGreater(null["chi2"] - free["chi2"], 4.0)

    def test_toys_under_the_null_pile_up_at_zero(self):
        """Chernoff: under 1/E_s = 0 about half the toys give q = 0 (MLE on the boundary). 40 toys: a coarse check
        (binomial 0.5, the range is 4 standard deviations); the campaign's toys check it with 1e5 toys."""
        mu = observed(NULL, self.bins)
        cov = diag_cov(mu)
        chol = np.linalg.cholesky(cov)
        zeros, n = 0, 40
        for i in range(n):
            rng = np.random.default_rng([11, i])
            y = mu + chol @ rng.standard_normal(len(mu))
            aux = 0.02 * rng.standard_normal()
            f = cf.fit_datasets(doc(self.bins, y, cov, center=aux, start=NULL), allow_plugin=True)
            g = cf.fit_datasets(doc(self.bins, y, cov, center=aux, start=NULL, fixed=[(5, 0.0)]), allow_plugin=True)
            q = g["chi2"] - f["chi2"]
            self.assertGreater(q, -1e-5)  # both minima converge to EDM <= 1e-5 (in -ln L)
            if f["at_bound"] == [5]:  # the free maximum is the null itself: q = 0 up to convergence
                zeros += 1
                self.assertLess(abs(q), 1e-4)
            else:
                self.assertGreater(f["theta"][5], 0.0)
        self.assertLessEqual(abs(zeros - n / 2), 4 * math.sqrt(n / 4), zeros)

    def test_injected_energy_scale_is_recovered_and_profiled(self):
        """E1-3: the edge-moving energy-scale nuisance with the stated shape: an injected s = +0.01 is recovered,
        and the profile chi2 of the nuisance is smallest at the injected value."""
        mu = observed(TRUTH, self.bins, s=0.01)
        cov = diag_cov(mu, 0.005)
        wide = cf.fit_datasets(doc(self.bins, mu, cov, sigma=1.0), allow_plugin=True)  # a prior that does not pull
        self.assertAlmostEqual(wide["scale_nuisances"][0]["s"], 0.01, delta=1e-5)
        self.assertLess(wide["chi2"], 1e-3)
        r = cf.fit_datasets(doc(self.bins, mu, cov), allow_plugin=True)
        (sn,) = r["scale_nuisances"]
        self.assertEqual(sn["shape"], SHAPE)
        self.assertTrue(0.0 < sn["s"] < 0.01, sn)  # the N(0, 0.02^2) constraint pulls the estimate toward 0
        self.assertGreater(sn["error"], 0.0)
        prof = {v: cf.fit_datasets(doc(self.bins, mu, cov, fixed=[(6, v)]), allow_plugin=True)["chi2"]
                for v in (-0.01, 0.0, 0.01, 0.02)}
        self.assertEqual(min(prof, key=prof.get), 0.01)

    def test_center_moves_the_constraint(self):
        mu = observed(TRUTH, self.bins)
        r = cf.fit_datasets(doc(self.bins, mu, diag_cov(mu), center=0.03), allow_plugin=True)
        (sn,) = r["scale_nuisances"]
        self.assertEqual(sn["center"], 0.03)
        self.assertGreater(sn["s"], 0.0)
        self.assertAlmostEqual(sn["pull"], (sn["s"] - 0.03) / 0.02, delta=1e-12)

    def test_prediction_written_independently_matches(self):
        """The edge-moving prediction of covariance_fit equals the one written here: all parameters fixed at the
        generating point gives chi2 = the constraint term only."""
        mu = observed(TRUTH, self.bins, s=0.015)
        d = doc(self.bins, mu, diag_cov(mu), fixed=[(i, v) for i, v in enumerate(TRUTH[:5])] + [(6, 0.015)])
        r = cf.fit_datasets(d, allow_plugin=True)  # only 1/E_s is free
        self.assertAlmostEqual(r["theta"][5] / TRUTH[5], 1.0, delta=1e-6)
        self.assertAlmostEqual(r["chi2"], (0.015 / 0.02) ** 2, delta=1e-8)

    def test_scales_and_bounds_do_not_move_an_interior_minimum(self):
        mu = observed(TRUTH, self.bins)
        rng = np.random.default_rng(5)
        cov = diag_cov(mu)
        y = mu + np.sqrt(np.diag(cov)) * rng.standard_normal(len(mu))
        a = cf.fit_datasets(doc(self.bins, y, cov), allow_plugin=True)
        b = cf.fit_datasets(doc(self.bins, y, cov, bounds=False), allow_plugin=True)
        self.assertEqual(a["at_bound"], [])
        self.assertAlmostEqual(a["chi2"], b["chi2"], delta=1e-6)
        for x1, x2, e in zip(a["theta"], b["theta"], a["theta_errors"]):
            self.assertLess(abs(x1 - x2), 1e-3 * e)

    def test_cli_route_equals_the_library(self):
        mu = observed(NULL, self.bins)
        d = doc(self.bins, mu * 1.01, diag_cov(mu))
        lib = cf.fit_datasets(copy.deepcopy(d), allow_plugin=True)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "in.json"
            p.write_text(json.dumps(d), encoding="utf-8")
            cp = subprocess.run([sys.executable, "-B", str(SCRIPTS / "covariance_fit.py"), "fit", "--input", str(p),
                                 "--allow-plugin"], capture_output=True, text=True, timeout=600)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        cli = json.loads(cp.stdout)
        self.assertEqual(cli["status"], "ok")
        self.assertAlmostEqual(cli["chi2"], lib["chi2"], delta=1e-10)
        self.assertEqual(cli["at_bound"], lib["at_bound"])

    def test_refusals(self):
        mu = observed(TRUTH, self.bins)
        good = doc(self.bins, mu, diag_cov(mu))
        bad = []
        d = copy.deepcopy(good)
        d["model"] = "constant"
        bad.append(("bins need a plugin", d))
        d = copy.deepcopy(good)
        d["datasets"][0]["x"] = [1.0] * 40
        bad.append(("x and bins", d))
        d = copy.deepcopy(good)
        del d["datasets"][0]["bins"]
        d["datasets"][0]["x"] = list(range(1, 41))
        bad.append(("shape without bins", d))
        d = copy.deepcopy(good)
        d["datasets"][0]["scale_nuisance"]["shape"] = {"x": [2.0, 1.0], "factor": [1.0, 1.0]}
        bad.append(("decreasing shape", d))
        d = copy.deepcopy(good)
        d["fixed"] = [{"index": 5, "value": -1e-3}]
        bad.append(("fixed outside bounds", d))
        d = copy.deepcopy(good)
        d["start"][5] = -1e-3
        bad.append(("start outside bounds", d))
        d = copy.deepcopy(good)
        d["bounds"] = [None] * 3
        bad.append(("bounds length", d))
        d = copy.deepcopy(good)
        d["scales"] = [1.0] * 6 + [0.0]
        bad.append(("zero scale", d))
        d = copy.deepcopy(good)
        d["datasets"][0]["bins"][3] = [5.0, 4.0]
        bad.append(("reversed bin", d))
        for why, d in bad:
            with self.subTest(why=why):
                with self.assertRaises(cf.CovFitInputError):
                    cf.fit_datasets(d, allow_plugin=True)

    def test_plain_input_with_bounds_goes_to_the_datasets_mode(self):
        mu = observed(TRUTH, self.bins)
        d = {"model": "plugin", "model_options": doc(self.bins, mu, diag_cov(mu))["model_options"],
             "y": mu.tolist(), "cov": diag_cov(mu).tolist(), "bins": self.bins.tolist(), "start": TRUTH,
             "bounds": [None] * 5 + [[0.0, None]]}
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "in.json"
            p.write_text(json.dumps(d), encoding="utf-8")
            cp = subprocess.run([sys.executable, "-B", str(SCRIPTS / "covariance_fit.py"), "fit", "--input", str(p),
                                 "--allow-plugin"], capture_output=True, text=True, timeout=600)
        out = json.loads(cp.stdout)
        self.assertEqual((cp.returncode, out["status"], out["mode"]), (0, "ok", "datasets"), out)


@unittest.skipUnless(HAVE and RECORD.is_file(), "NumPy, SciPy and the experiment profile's positron record needed")
class EnergyAxisOnly(unittest.TestCase):
    """E1-2: the fit runs on the energy axis, on bin integrals; the representative abscissa E~ does not enter."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(DRIVER_DIR))
        import e1_campaign
        cls.drv = e1_campaign

    def test_the_fit_document_holds_bin_edges_only(self):
        rec, bins, y = self.drv.record()
        self.assertEqual(rec["extension"]["observable"]["variables"][0]["name"], "energy")
        self.assertEqual(rec["extension"]["observable"]["bin_semantics"], "bin-averaged")
        edges = rec["extension"]["data"]["edges"]
        d = self.drv.fit_doc(bins, y, np.eye(len(y)))
        (ds,) = d["datasets"]
        self.assertNotIn("x", ds)
        self.assertEqual(ds["bins"], [[a, b] for a, b in zip(edges[:-1], edges[1:])])
        self.assertEqual(ds["scale_nuisance"]["kind"], "energy")

    def test_the_representative_abscissa_cannot_change_the_fit_input(self):
        rec = json.loads(RECORD.read_text(encoding="utf-8"))
        rep = rec["extension"]["ams02:representative_abscissa"]
        self.assertEqual(rep["name"], "energy_mean")
        changed = copy.deepcopy(rec)
        changed["extension"]["ams02:representative_abscissa"]["values"] = [v * 1.37 for v in rep["values"]]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "changed.json"
            p.write_text(json.dumps(changed), encoding="utf-8")
            _, b1, y1 = self.drv.record(RECORD)
            _, b2, y2 = self.drv.record(p)
        c = np.eye(len(y1))
        self.assertEqual(json.dumps(self.drv.fit_doc(b1, y1, c)), json.dumps(self.drv.fit_doc(b2, y2, c)))

    def test_point_values_at_the_representative_abscissa_differ_from_bin_averages(self):
        """So the choice matters: Phi(E~) is not the bin average in the wide high-energy bins."""
        rec, bins, _ = self.drv.record()
        e_tilde = np.asarray(rec["extension"]["ams02:representative_abscissa"]["values"])
        avg = pm.bin_average(TRUTH, bins)
        pt = pm.flux(TRUTH, e_tilde)
        self.assertGreater(float(np.max(np.abs(pt / avg - 1.0))), 1e-3)

    def test_driver_prediction_equals_the_fit_prediction(self):
        _, bins, _ = self.drv.record()
        mu = self.drv._predict(TRUTH, 0.012, bins)
        self.assertTrue(np.allclose(mu, observed(TRUTH, bins, 0.012), rtol=1e-13, atol=0))

    def test_covariance_members_match_the_committed_fingerprints_and_the_gate_passes(self):
        """The driver builds each H2 member it names and checks it against fingerprints.json; the start-point
        prediction passes the comparison gate before any fit (plan step E1 (4))."""
        with tempfile.TemporaryDirectory() as td:
            for scale in self.drv.SCALES:
                c, info = self.drv.covariance(scale, Path(td))
                self.assertEqual((info["member"], info["n"]), (f"positron-flux-2019-v2@scale{scale}", 74))
            _, bins, _ = self.drv.record()
            g = self.drv.gate_start(bins, Path(td))
        self.assertEqual((g["exit_code"], g["status"], g["transformations"]), (0, "comparable",
                                                                               ["level-identification"]))

    def test_summarize_counts_toys_conservatively(self):
        """E1-R8 on made-up records (no fit): failed toys count as exceeding, duplicates are refused."""
        member = {"scale": 1, "status": "ok", "significance": {"q": 9.0},
                  "free": {"chi2": 50.0, "dof": 68, "theta": TRUTH, "theta_errors": [0.1] * 6,
                           "scale_nuisances": [{"s": 0.0}]}, "null": {"chi2": 59.0}}
        gen = {"theta_null": NULL, "energy_scale_null": 0.0, "chi2_null_data": 59.0}
        toys = [{"toy": i, "q": q} for i, q in enumerate([0.0, 0.0, 1.0, 10.0, 0.5, 0.0, 9.5, 0.0])]
        toys.append({"toy": 8, "free_status": "failed", "null_status": "ok"})
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "data").mkdir()
            (d / "data" / "c0000-a01.json").write_text(json.dumps({"output": {"status": "ok", "members": [member]}}))
            (d / "toys").mkdir()
            (d / "toys" / "a.json").write_text(json.dumps({"output": {"toys": toys[:5], "generator": gen}}))
            (d / "toys" / "b.json").write_text(json.dumps({"attempt_id": "c0001-a01", "result": {
                "output": {"toys": toys[5:], "generator": gen}}}))  # as the partition runner writes it
            (d / "toys" / "b.meta.json").write_text(json.dumps({"attempt_id": "c0001-a01", "exit_code": 0}))
            self.assertEqual(self.drv.main(["summarize", "--fit-results", str(d / "data"), "--toys", str(d / "toys"),
                                            "--out", str(d / "s.json")]), 0)
            res = json.loads((d / "s.json").read_text())
            (d / "toys" / "c.json").write_text(json.dumps({"output": {"toys": toys[:1], "generator": gen}}))
            with self.assertRaises(ValueError):
                self.drv.load_toys([d / "toys"])
        tc = res["toy_calibrated"]
        self.assertEqual((tc["failed_as_exceeding"]["k"], tc["failed_as_exceeding"]["n"]), (3, 9))
        self.assertEqual((tc["failed_excluded"]["k"], tc["failed_excluded"]["n"]), (2, 8))
        self.assertEqual(res["chernoff_check"]["fraction_q_zero"], 0.5)
        self.assertTrue(res["toy_indices_contiguous"])
        self.assertTrue(res["stop_rule_2pct_failed"])

    def test_significance_readings(self):
        s = self.drv.significances(16.0)
        self.assertAlmostEqual(s["profile_1dof"]["z"], 4.0)
        self.assertAlmostEqual(s["profile_1dof"]["p"], 0.5 * math.erfc(4.0 / math.sqrt(2)), delta=1e-12)
        from scipy import stats
        z6 = s["ams_contour_6par"]["z"]
        self.assertAlmostEqual(stats.chi2.isf(math.erfc(z6 / math.sqrt(2)), 6), 16.0, delta=1e-6)
        self.assertLess(z6, 4.0)
        self.assertEqual(self.drv.significances(-1e-9)["q"], 0.0)


if __name__ == "__main__":
    unittest.main()
