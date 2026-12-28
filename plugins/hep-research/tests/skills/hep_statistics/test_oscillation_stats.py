"""hep-statistics DOM-6: oscillation_stats.py (Feldman-Cousins intervals of oscillation parameters with a periodic
delta_CP and the theta23 octant, mass-ordering tests, raster and global scans, pull and covariance methods).
Fast tier: oracles, negative benchmarks, label and ledger propagation, property and metamorphic tests (spec Part B
sections 6.8 DOM-6 and 7.1-7.3). The acceptance criterion for the mass ordering (toy distribution against the normal
approximation, R1 approximation rule) is the preregistered study docs/dev/hep-statistics-plan/studies/DOM-6/ (Slurm),
whose script is tested in test_oscillation_stats_study.py."""
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
SCRIPT = SCRIPTS / "oscillation_stats.py"


def load_script(name, path=None):
    spec = importlib.util.spec_from_file_location(f"dom6_{name}", path or SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


O = load_script("oscillation_stats")
try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def cli(op, doc, *args, applicability=None):
    with tempfile.TemporaryDirectory() as scratch_dir:
        p = Path(scratch_dir) / "in.json"
        p.write_text(json.dumps(doc))
        extra = []
        if applicability is not None:
            q = Path(scratch_dir) / "app.json"
            q.write_text(json.dumps(applicability))
            extra = ["--applicability", str(q)]
        res = subprocess.run([sys.executable, str(SCRIPT), op, "--input", str(p), *args, *extra], capture_output=True,
                             text=True, timeout=300)
    return res.returncode, json.loads(res.stdout)


def two_flavour(observed=(40, 60, 35, 20, 12), mode="appearance", norm=True, s=0.1, dm2_role="fixed"):
    bins = [{"energy_gev": e, "unoscillated": 200.0, "background": 5.0, "observed": n}
            for e, n in zip([0.5, 1.0, 1.5, 2.0, 3.0], observed)]
    pars = [{"name": "sin2_2theta", "value": s, "role": "poi"}, {"name": "dm2", "value": 1.0, "role": dm2_role}]
    if norm:
        pars.append({"name": "signal_norm", "value": 1.0, "role": "nuisance", "constraint": {"sigma": 0.1}})
    return {"channels": [{"name": "c", "probability": {"kind": "two-flavour", "mode": mode}, "baseline_km": 1.0,
                          "bins": bins}], "parameters": pars}


def three_flavour(delta=350.0, scale=300.0, energies=(2.5,), role="poi", observed_at=None, extra=(), theta23_role="fixed",
                  background=2.0):
    pars = [{"name": "theta12", "value": 33.4}, {"name": "theta13", "value": 8.6},
            {"name": "theta23", "value": 45.0 if theta23_role == "fixed" else 42.0, "role": theta23_role},
            {"name": "delta_cp", "value": delta, "role": role}, {"name": "dm21", "value": 7.4e-5},
            {"name": "dm31", "value": 2.5e-3}] + list(extra)

    def chan(name, anti):
        return {"name": name, "probability": {"kind": "three-flavour", "from": "mu", "to": "e", "antineutrino": anti,
                                              "density_g_cm3": 2.8},
                "baseline_km": 1300.0, "bins": [{"energy_gev": e, "unoscillated": scale, "background": background,
                                                 "observed": 0} for e in energies]}
    doc = {"channels": [chan("nu", False), chan("nubar", True)], "parameters": pars}
    exp = O.parse_experiment(doc)
    th = [r["init"] for r in exp.rows]
    if observed_at:
        for k, v in observed_at.items():
            th[exp.names.index(k)] = v
    mu = iter(exp.expected(th))
    for c in doc["channels"]:
        for b in c["bins"]:
            b["observed"] = int(round(next(mu)))
    return doc


class Oracles(unittest.TestCase):
    def test_two_flavour_probability_is_the_closed_form(self):
        exp = O.parse_experiment(two_flavour())
        k = O.phase_k()
        self.assertAlmostEqual(k, 1.2669, places=4)          # hep-theory's dm^2 L / 4E factor
        p = exp.channels[0].probabilities((0.3, 2.0), "deg")
        for e, q in zip([0.5, 1.0, 1.5, 2.0, 3.0], p):
            self.assertAlmostEqual(q, 0.3 * math.sin(k * 2.0 * 1.0 / e) ** 2, places=14)
        mu = exp.expected([0.3, 2.0, 1.1])
        self.assertAlmostEqual(mu[0], 1.1 * 200.0 * p[0] + 5.0, places=10)
        doc = two_flavour(mode="disappearance")
        doc["channels"][0]["bins"][0]["energies_gev"] = [0.4, 0.6]
        del doc["channels"][0]["bins"][0]["energy_gev"]
        q = O.parse_experiment(doc).channels[0].probabilities((0.3, 2.0), "deg")[0]
        self.assertAlmostEqual(q, 1 - 0.15 * (math.sin(k * 2.0 / 0.4) ** 2 + math.sin(k * 2.0 / 0.6) ** 2), places=14)

    @unittest.skipUnless(HAVE_NUMPY, "three-flavour probabilities need NumPy")
    def test_three_flavour_reduces_to_two_flavour(self):
        """theta12 = theta13 = 0 and dm21 = 0 in vacuum: P(mu -> mu) = 1 - sin^2 2theta23 sin^2(k dm31 L / E)."""
        pars = [{"name": "theta12", "value": 0.0}, {"name": "theta13", "value": 0.0}, {"name": "theta23", "value": 40.0},
                {"name": "delta_cp", "value": 0.0}, {"name": "dm21", "value": 0.0}, {"name": "dm31", "value": 2.4e-3}]
        doc = {"channels": [{"name": "d", "probability": {"kind": "three-flavour", "from": "mu", "to": "mu"},
                             "baseline_km": 295.0, "bins": [{"energy_gev": e, "unoscillated": 1.0, "observed": 0}
                                                            for e in (0.4, 0.6, 1.0)]}], "parameters": pars}
        exp = O.parse_experiment(doc)
        p = exp.channels[0].probabilities(tuple(r["init"] for r in exp.rows), "deg")
        s = math.sin(math.radians(80.0)) ** 2
        for e, q in zip((0.4, 0.6, 1.0), p):
            self.assertAlmostEqual(q, 1 - s * math.sin(O.phase_k() * 2.4e-3 * 295.0 / e) ** 2, places=12)

    @unittest.skipUnless(HAVE_NUMPY, "three-flavour probabilities need NumPy")
    def test_probabilities_are_hep_theorys(self):
        doc = three_flavour()
        exp = O.parse_experiment(doc)
        vals = tuple(r["init"] for r in exp.rows)
        ref = O.theory().probabilities(*vals, 1300.0, 2.5, 2.8, 0.5, anti=True)["matrix"]["mu"]["e"]
        self.assertEqual(exp.channels[1].probabilities(vals, "deg")[0], ref)

    def test_arcs_join_across_the_wrap_point(self):
        vals = [45.0 * k for k in range(8)]
        acc = [True, False, False, False, True, True, True, True]
        a = O.accepted_arcs(vals, acc, 360.0)
        self.assertEqual(len(a["arcs"]), 1)
        arc = a["arcs"][0]
        self.assertEqual((arc["from"], arc["to"], arc["wraps"], arc["n_values"]), (180.0, 0.0, True, 5))
        self.assertEqual(arc["to_unwrapped"], 360.0)
        b = O.accepted_arcs(vals, [True, True, False, False, True, False, True, True], 360.0)
        self.assertEqual([(x["from"], x["to"], x["wraps"]) for x in b["arcs"]],
                         [(180.0, 180.0, False), (270.0, 45.0, True)])
        self.assertTrue(O.accepted_arcs(vals, [True] * 8, 360.0)["full_circle"])
        self.assertTrue(O.accepted_arcs(vals, [False] * 8, 360.0)["empty"])
        self.assertEqual(O.accepted_runs([{"mu": m, "accepted": a} for m, a in zip(vals, acc)]),
                         [[0.0, 0.0], [180.0, 315.0]])

    def test_pull_equals_covariance_for_linear_shifts(self):
        doc = {"observed": [10.2, 11.5, 9.1, 12.0], "prediction": [10, 10, 10, 11],
               "stat_covariance": [[1.0, 0.2, 0, 0], [0.2, 1.44, 0, 0], [0, 0, 1.21, 0.1], [0, 0, 0.1, 1.0]],
               "shifts": [{"name": "norm", "up": [0.5, 0.5, 0.5, 0.55]}, {"name": "tilt", "up": [-0.3, 0, 0.3, 0.4]}]}
        out, _ = O.pull_covariance(doc, None)
        self.assertLess(abs(out["difference"]), 1e-12 * out["chi2_covariance"])
        # an independent evaluation: the pull minimum by brute-force Newton on chi2(xi)
        from core.stats.fit_diagnostics import newton_fit
        y, t, V = doc["observed"], doc["prediction"], doc["stat_covariance"]
        S = [s["up"] for s in doc["shifts"]]
        from core.stats._linalg import solve

        def chi2(x):
            r = [y[i] - t[i] - sum(x[k] * S[k][i] for k in range(2)) for i in range(4)]
            q = [row[0] for row in solve(V, [[v] for v in r])]
            return sum(a * b for a, b in zip(r, q)) + sum(v * v for v in x)
        fit = newton_fit(chi2, [0.0, 0.0])
        self.assertAlmostEqual(fit.fval, out["chi2_pull"], places=9)
        for k in range(2):
            self.assertAlmostEqual(fit.x[k], out["pulls"][k]["value"], places=6)

    def test_mass_ordering_asimov_t0_is_the_gaussian_chi2(self):
        """All parameters fixed: T0 = 2 sum (mu_o - mu_t - mu_t ln(mu_o / mu_t)), which tends to the Gaussian chi2
        sum (mu_o - mu_t)^2 / mu_t when |mu_o - mu_t| << mu_t (a large common background)."""
        if not HAVE_NUMPY:
            self.skipTest("three-flavour probabilities need NumPy")
        doc = three_flavour(delta=270.0, scale=3000.0, energies=(1.5, 2.5, 4.0), role="fixed", background=20000.0)
        exp = O.parse_experiment(doc)
        args = SimpleNamespace(toys=0, seed=None, ensemble=None)
        out, _ = O.mass_ordering(exp, args, None)
        rows_no = O._ordering_rows(exp, False)
        rows_io = O._ordering_rows(exp, True)
        mu_no = exp.expected([r["init"] for r in rows_no])
        mu_io = exp.expected([r["init"] for r in rows_io])
        exact = 2 * sum(o - t - t * math.log(o / t) for o, t in zip(mu_io, mu_no))
        gauss = sum((o - t) ** 2 / t for o, t in zip(mu_io, mu_no))
        self.assertAlmostEqual(out["asimov"]["T0_normal"], exact, delta=1e-6 * exact)
        self.assertLess(abs(exact / gauss - 1), 0.05)
        self.assertAlmostEqual(out["median_sensitivity"]["normal_true_z"], math.sqrt(exact), delta=1e-6)

    def test_gaussian_tail(self):
        self.assertAlmostEqual(O.gaussian_tail(9.0, 9.0, True, 1.0), 0.5, places=12)
        self.assertAlmostEqual(O.gaussian_tail(0.0, 9.0, True, -1.0), 1 - O._ND.cdf(1.5), places=12)
        self.assertIsNone(O.gaussian_tail(1.0, 0.0, True, 1.0))


@unittest.skipUnless(HAVE_NUMPY, "three-flavour probabilities need NumPy")
class PeriodicInterval(unittest.TestCase):
    def test_delta_cp_interval_through_zero_is_one_arc(self):
        doc = three_flavour(delta=350.0)
        code, out = cli("interval", doc, "--points", "8", "--toys", "15", "--seed", "7", "--ensemble",
                        "conditional-fluctuated-aux")
        self.assertEqual(code, 0, out)
        arcs = out["accepted_set"]["arcs"]
        acc = [r["accepted"] for r in out["construction"]["rows"]]
        self.assertTrue(acc[0] and acc[-1])                       # both sides of the wrap point accepted
        wrapping = [a for a in arcs if a["wraps"]]
        self.assertEqual(len(wrapping), 1)
        self.assertGreater(wrapping[0]["to_unwrapped"], 315.0)
        self.assertLess(wrapping[0]["to"], wrapping[0]["from"])
        self.assertTrue(out["periodic"])
        self.assertGreaterEqual(out["global_fit"]["theta"]["delta_cp"], 0.0)
        self.assertLess(out["global_fit"]["theta"]["delta_cp"], 360.0)
        names = {i["name"] for i in out["assumption_ledger"]}
        self.assertTrue({"periodic-grid-one-period", "fit-converged", "ensemble-consistency"} <= names)
        self.assertIn("wilks_set", out["not_used"])

    def test_nll_is_periodic_and_unbounded(self):
        exp = O.parse_experiment(three_flavour(delta=10.0))
        model = O.build_model(exp)
        i = model.index("delta_cp")
        self.assertIsNone(model.parameters[i].lower)
        self.assertIsNone(model.parameters[i].upper)
        th = model.init()
        a = model.nll(th)
        th[i] += 360.0
        self.assertAlmostEqual(model.nll(th), a, places=9)

    def test_octant_starts_and_check(self):
        exp = O.parse_experiment(three_flavour(delta=270.0, role="fixed", theta23_role="poi",
                                               observed_at={"theta23": 42.0}))
        model = O.build_model(exp)
        free = [model.index("theta23")]
        starts = O._expanded_starts(model, exp, model.init(), free)
        self.assertEqual(sorted(s[model.index("theta23")] for s in starts), [42.0, 48.0])
        prob = O.OscProblem(model, exp, "theta23")
        glob = prob.fit(None, None)
        self.assertTrue(glob.ok)
        ctx = O._ctx("interval", None)
        octant = O._octant_check(ctx, exp, model, glob)
        self.assertIn("delta_nll", octant)
        item = ctx.ledger()[-1]
        self.assertEqual(item["name"], "octant-resolved")
        # mu -> e appearance depends on sin^2 theta23 only weakly through the octant here: unresolved, warned
        if octant["delta_nll"] < 0.5:
            self.assertEqual(item["action"], "warned")


class Negatives(unittest.TestCase):
    def test_rejections(self):
        bad = two_flavour()
        bad["parameters"][0]["upper"] = 1.5
        self.assertEqual(cli("interval", bad, "--poi-range", "0", "1", "--toys", "5", "--seed", "1", "--ensemble",
                             "plug-in")[0], 2)
        bad = two_flavour()
        bad["channels"][0]["bins"][0]["observed"] = 2.5
        self.assertEqual(cli("interval", bad, "--poi-range", "0", "1", "--toys", "5", "--seed", "1")[0], 2)
        code, out = cli("interval", two_flavour(), "--poi-range", "0", "1")
        self.assertEqual(code, 2)
        self.assertIn("Wilks", out["error"])
        code, out = cli("interval", two_flavour(), "--toys", "5", "--seed", "1", "--ensemble", "plug-in")
        self.assertEqual(code, 2)                                  # non-periodic POI without --poi-range
        self.assertEqual(cli("mass-ordering", two_flavour(), "--toys", "5", "--seed", "1", "--ensemble", "plug-in")[0],
                         2)
        self.assertEqual(cli("raster", two_flavour(), "--dm2-values", "2,1", "--toys", "5", "--seed", "1",
                             "--ensemble", "plug-in")[0], 2)
        self.assertEqual(cli("raster", two_flavour(), "--dm2-values", "1,2")[0], 2)     # no toys
        self.assertEqual(cli("interval", {"channels": []})[0], 2)
        r = subprocess.run([sys.executable, str(SCRIPT), "interval", "--bogus"], capture_output=True, text=True,
                           timeout=60)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["status"], "rejected")

    def test_periodic_rules(self):
        doc = three_flavour() if HAVE_NUMPY else None
        bounded = json.loads(json.dumps(doc or {"channels": [{"name": "a", "probability": {
            "kind": "three-flavour", "from": "mu", "to": "e"}, "baseline_km": 1.0, "bins": [
            {"energy_gev": 1.0, "unoscillated": 1.0, "observed": 1}]}], "parameters": [
            {"name": n, "value": v} for n, v in (("theta12", 33.0), ("theta13", 8.0), ("theta23", 45.0),
                                                 ("delta_cp", 0.0), ("dm21", 7e-5), ("dm31", 2.5e-3))]}))
        bounded["parameters"][3].update(lower=0.0, upper=360.0, role="poi")
        with self.assertRaises(O.OscError) as cm:
            O.parse_experiment(bounded)
        self.assertIn("periodic-parameter-unbounded", str(cm.exception))
        if HAVE_NUMPY:
            code, out = cli("interval", doc, "--poi-range", "0", "180", "--toys", "5", "--seed", "1", "--ensemble",
                            "plug-in", "--theta-gen", "{}")
            self.assertEqual(code, 2)
            self.assertIn("periodic-grid-one-period", out["error"])

    def test_mass_ordering_without_toys_is_incomplete(self):
        if not HAVE_NUMPY:
            self.skipTest("three-flavour probabilities need NumPy")
        code, out = cli("mass-ordering", three_flavour(delta=270.0, scale=3000.0, role="fixed"))
        self.assertEqual(code, 3)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "gaussian-limit")
        self.assertEqual((item["result"], item["action"]), ("fail", "none"))
        self.assertNotIn("toys", out["observed"])
        self.assertIn("never the observed significance", out["median_sensitivity"]["definition"])

    def test_numpy_missing_is_incomplete(self):
        exp = O.parse_experiment(three_flavour(delta=10.0)) if HAVE_NUMPY else None
        if exp is None:
            self.skipTest("builds its input with NumPy")
        exp.channels[0]._cache.clear()
        with mock.patch.dict(sys.modules, {"numpy": None}):
            with self.assertRaises(O.OscIncomplete):
                exp.channels[0].probabilities((33.4, 8.6, 45.0, 11.0, 7.4e-5, 2.5e-3), "deg")

    def test_pull_covariance_negatives(self):
        base = {"observed": [1.0, 2.0], "prediction": [1.0, 1.5], "stat_sigma": [1.0, 1.0],
                "shifts": [{"name": "a", "up": [0.1, 0.2]}]}
        with self.assertRaises(O.OscError):
            O.pull_covariance(dict(base, stat_covariance=[[1, 2], [2, 1]]), None)   # not positive definite
        with self.assertRaises(O.OscError):
            O.pull_covariance(dict(base, prediction=[1.0]), None)
        out, parts = O.pull_covariance(dict(base, shifts=[{"name": "a", "up": [0.1, 0.2], "down": [-0.05, -0.1]}]),
                                       None)
        res = O._finish(out, parts)
        self.assertIn("asymmetric", res)
        self.assertIn("linear-in-pulls", {i["name"] for i in res["assumption_ledger"] if i["action"] == "warned"})
        out, parts = O.pull_covariance(base, None)
        app = {"declarations": [{"name": "gaussian-errors", "justification": "large counts"}]}
        from core.stats import applicability
        out, parts = O.pull_covariance(base, applicability.parse_options(app))
        item = next(i for i in O._finish(out, parts)["assumption_ledger"] if i["name"] == "gaussian-errors")
        self.assertEqual(item["action"], "declared")


class Scans(unittest.TestCase):
    DOC = {"channels": [{"name": "s", "probability": {"kind": "two-flavour", "mode": "appearance"}, "baseline_km": 1.0,
                         "bins": [{"energy_gev": e, "unoscillated": 100.0, "background": 20.0, "observed": n}
                                  for e, n in zip([1.0, 2.0, 3.0, 4.0], [18, 17, 19, 20])]}],
           "parameters": [{"name": "sin2_2theta", "value": 0.01, "role": "poi"},
                          {"name": "dm2", "value": 1.0, "role": "nuisance"}]}
    ARGS = ("--dm2-values", "0.5,2,8", "--mixing-range", "0", "0.5", "--mixing-points", "6", "--toys", "30",
            "--seed", "3", "--ensemble", "plug-in", "--theta-gen", "{}")

    def test_raster_and_global_answer_different_questions(self):
        code, ras = cli("raster", self.DOC, *self.ARGS)
        self.assertEqual(code, 0, ras)
        code, glo = cli("global-scan", self.DOC, *self.ARGS)
        self.assertEqual(code, 0, glo)
        self.assertIn("raster", ras["question"])
        self.assertIn("jointly", glo["question"])
        self.assertEqual([r["dm2"] for r in ras["rows"]], [0.5, 2.0, 8.0])
        for row in ras["rows"]:
            self.assertEqual(row["interval"]["lower"], 0.0)        # no signal in the data: intervals start at 0
        self.assertEqual(len(glo["rows"]), 18)
        self.assertEqual(glo["best_fit"]["sin2_2theta"], 0.0)
        mixing = next(i for i in glo["assumption_ledger"] if i["name"] == "minimum-inside-dm2-grid")
        self.assertEqual(mixing["result"], "pass")                 # dm2 undefined at zero mixing: no edge warning
        self.assertTrue(all(r["accepted"] for r in glo["rows"] if r["sin2_2theta"] == 0.0))

    def test_toy_p_value_counts_the_data_as_one_toy(self):
        """(k + 1) / (n + 1) (NEYMAN-TOY-P-VALUE): k / n under-covers for a finite number of toys. The raster takes its
        p-values from core/stats/intervals.py neyman_grid (tests/core/test_neyman_toy_p_value.py)."""
        _, out = cli("global-scan", self.DOC, *self.ARGS)
        for r in out["rows"]:
            self.assertAlmostEqual(r["p"], (r["k"] + 1) / (r["n"] + 1), delta=1e-12)
            self.assertEqual(r["accepted"], r["p"] > 1.0 - out["cl"])

    def test_global_scan_determinism(self):
        _, a = cli("global-scan", self.DOC, *self.ARGS)
        _, b = cli("global-scan", self.DOC, *self.ARGS)
        self.assertEqual(a["rows"], b["rows"])


class LabelsAndLedger(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate(self):
        code, out = cli("interval", two_flavour(), "--poi-range", "0", "0.5", "--points", "6", "--toys", "20", "--seed",
                        "7", "--ensemble", "conditional-fluctuated-aux")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["label"], "[General method]")
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="Feldman-Cousins", test_statistic="t-mu",
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["synthetic"], backend=None, poi=["sin2_2theta"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="dom6", objective="DOM-6",
                            created="2026-12-16")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate
        names = [i["name"] for i in publication_gate(art)["ledger_summary"]]
        self.assertIn("grid-resolution", names)

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "oscillation_stats.json").read_text())
        from core.stats import applicability
        for op in contract["operations"]:
            self.assertEqual(applicability.load(O.ENTRY, op["operation_id"])["conditions"],
                             op["applicability"]["conditions"])

    def test_help_without_numpy(self):
        code = ("import sys; sys.modules['numpy'] = None; sys.modules['scipy'] = None; sys.argv = ['x', '--help'];"
                f"import runpy; runpy.run_path({str(SCRIPT)!r}, run_name='__main__')")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("mass-ordering", r.stdout)


class PropertyAndMetamorphic(unittest.TestCase):
    def test_arc_rotation_metamorphic(self):
        """Rotating the accepted pattern by one grid step rotates every arc by one step (mod the period)."""
        vals = [30.0 * k for k in range(12)]
        acc = [True, True, False, False, True, False, False, False, False, True, True, True]
        a = O.accepted_arcs(vals, acc, 360.0)
        b = O.accepted_arcs(vals, acc[-1:] + acc[:-1], 360.0)
        rot = sorted(((x["from"] + 30.0) % 360.0, x["n_values"]) for x in a["arcs"])
        self.assertEqual(rot, sorted((x["from"], x["n_values"]) for x in b["arcs"]))

    def test_arcs_partition_the_accepted_values(self):
        try:
            from hypothesis import given, settings, strategies as st
        except ImportError:
            self.skipTest("Hypothesis is not installed")

        @settings(max_examples=200, deadline=None)
        @given(st.lists(st.booleans(), min_size=2, max_size=40))
        def prop(acc):
            n = len(acc)
            vals = [360.0 * k / n for k in range(n)]
            out = O.accepted_arcs(vals, acc, 360.0)
            if all(acc):
                self.assertTrue(out["full_circle"])
                return
            self.assertEqual(sum(a["n_values"] for a in out["arcs"]), sum(acc))
            self.assertLessEqual(sum(1 for a in out["arcs"] if a["wraps"]), 1)
        prop()

    def test_pull_covariance_bin_order_invariance(self):
        doc = {"observed": [10.2, 11.5, 9.1], "prediction": [10, 10, 10], "stat_sigma": [1, 1.2, 1.1],
               "shifts": [{"name": "norm", "up": [0.5, 0.5, 0.5]}, {"name": "tilt", "up": [-0.3, 0, 0.3]}]}
        perm = [2, 0, 1]
        pdoc = {"observed": [doc["observed"][i] for i in perm], "prediction": [doc["prediction"][i] for i in perm],
                "stat_sigma": [doc["stat_sigma"][i] for i in perm],
                "shifts": [{"name": s["name"], "up": [s["up"][i] for i in perm]} for s in doc["shifts"]]}
        a, _ = O.pull_covariance(doc, None)
        b, _ = O.pull_covariance(pdoc, None)
        self.assertAlmostEqual(a["chi2_covariance"], b["chi2_covariance"], places=12)
        self.assertAlmostEqual(a["pulls"][1]["value"], b["pulls"][1]["value"], places=12)

    def test_channel_order_metamorphic_for_mass_ordering(self):
        if not HAVE_NUMPY:
            self.skipTest("three-flavour probabilities need NumPy")
        doc = three_flavour(delta=270.0, scale=3000.0, role="fixed")
        rev = dict(doc, channels=list(reversed(doc["channels"])))
        args = SimpleNamespace(toys=0, seed=None, ensemble=None)
        a, _ = O.mass_ordering(O.parse_experiment(doc), args, None)
        b, _ = O.mass_ordering(O.parse_experiment(rev), args, None)
        self.assertAlmostEqual(a["statistic"]["observed"], b["statistic"]["observed"], places=8)
        self.assertAlmostEqual(a["asimov"]["T0_inverted"], b["asimov"]["T0_inverted"], places=8)

    def test_mass_ordering_toys_are_deterministic(self):
        if not HAVE_NUMPY:
            self.skipTest("three-flavour probabilities need NumPy")
        doc = three_flavour(delta=270.0, scale=600.0, energies=(1.5, 2.5), role="fixed",
                            extra=[{"name": "signal_norm", "value": 1.0, "role": "nuisance",
                                    "constraint": {"sigma": 0.05}}])
        args = ("--toys", "60", "--seed", "11", "--ensemble", "plug-in")
        c1, a = cli("mass-ordering", doc, *args)
        c2, b = cli("mass-ordering", doc, *args)
        self.assertEqual(a["observed"]["toys"], b["observed"]["toys"])
        self.assertIn(c1, (0, 3))
        self.assertEqual(a["observed"]["toys"]["seeds"], {"normal": 11, "inverted": 12})
        item = next(i for i in a["assumption_ledger"] if i["name"] == "gaussian-limit")
        self.assertIn(item["action"], ("calibrated", "method-switched", "none"))
        self.assertIn("ensemble-consistency", {i["name"] for i in a["assumption_ledger"]})


def ordering_input(observed="midpoint"):
    """Two channels x 9 bins, every parameter fixed (the study's configuration A): T is a closed function of the
    counts, T(n) = 2 sum[(mu_IO - mu_NO) - n ln(mu_IO / mu_NO)]."""
    pars = [{"name": "theta12", "value": 33.4}, {"name": "theta13", "value": 8.6}, {"name": "theta23", "value": 45.0},
            {"name": "delta_cp", "value": 270.0}, {"name": "dm21", "value": 7.4e-5}, {"name": "dm31", "value": 2.5e-3}]

    def chan(name, anti):
        return {"name": name, "probability": {"kind": "three-flavour", "from": "mu", "to": "e", "antineutrino": anti,
                                              "density_g_cm3": 2.8}, "baseline_km": 1300.0,
                "bins": [{"energy_gev": 1.0 + 0.5 * k, "unoscillated": 1000.0, "background": 1000.0, "observed": 0}
                         for k in range(9)]}
    doc = {"channels": [chan("nu", False), chan("nubar", True)], "parameters": pars}
    exp = O.parse_experiment(doc)
    mu_no = exp.expected([r["init"] for r in O._ordering_rows(exp, False)])
    mu_io = exp.expected([r["init"] for r in O._ordering_rows(exp, True)])
    obs = iter([round(0.5 * (a + b)) if observed == "midpoint" else round(a) for a, b in zip(mu_no, mu_io)])
    for c in doc["channels"]:
        for b in c["bins"]:
            b["observed"] = int(next(obs))
    return doc, mu_no, mu_io


def closed_t(n, mu_no, mu_io):
    return 2.0 * sum((b - a) - k * math.log(b / a) for k, a, b in zip(n, mu_no, mu_io))


def draw(seed, i, mu):
    import random
    from core.stats import model_spec as ms
    from core.stats import toy_ensemble as te
    rng = random.Random(te.toy_seed(seed, i))
    return [ms.poisson_draw(rng, m) for m in mu]


@unittest.skipUnless(HAVE_NUMPY, "three-flavour probabilities need NumPy")
class MassOrderingToys(unittest.TestCase):
    def test_toy_p_values_and_z_oracle(self):
        """Toy p-values recomputed outside the tool: the same toy streams (toy_seed(S, i), toy_seed(S + 1, i)) and the
        closed form of T for fixed parameters; z = -Phi^-1(p)."""
        doc, mu_no, mu_io = ordering_input()
        n_obs = [b["observed"] for c in doc["channels"] for b in c["bins"]]
        t_obs = closed_t(n_obs, mu_no, mu_io)
        seed, toys = 41, 400
        code, out = cli("mass-ordering", doc, "--toys", str(toys), "--seed", str(seed), "--ensemble", "plug-in")
        self.assertAlmostEqual(out["statistic"]["observed"], t_obs, delta=1e-6 * max(1.0, abs(t_obs)))
        t_no = [closed_t(draw(seed, i, mu_no), mu_no, mu_io) for i in range(toys)]
        t_io = [closed_t(draw(seed + 1, i, mu_io), mu_no, mu_io) for i in range(toys)]
        k_no = sum(1 for t in t_no if t <= t_obs)
        k_io = sum(1 for t in t_io if t >= t_obs)
        toy = out["observed"]["toys"]
        self.assertEqual((toy["p_normal"]["k"], toy["p_normal"]["n"]), (k_no, toys))
        self.assertEqual((toy["p_inverted"]["k"], toy["p_inverted"]["n"]), (k_io, toys))
        self.assertGreaterEqual(min(k_no, k_io, toys - k_no, toys - k_io), 10)   # both tails decidable here
        from statistics import NormalDist
        self.assertAlmostEqual(toy["z_normal"], -NormalDist().inv_cdf(k_no / toys), places=12)
        self.assertAlmostEqual(toy["z_inverted"], -NormalDist().inv_cdf(k_io / toys), places=12)
        self.assertEqual(toy["failed_toys"], 0)
        check = toy["gaussian_limit_check"]["per_ordering"]
        self.assertTrue(check["normal"]["decided"] and check["inverted"]["decided"])
        item = next(i for i in out["assumption_ledger"] if i["name"] == "gaussian-limit")
        agrees = check["normal"]["agrees"] and check["inverted"]["agrees"]
        self.assertEqual(code, 0 if agrees else 3)
        self.assertEqual(item["result"], "pass" if agrees else "fail")

    def test_resolved_ordering_is_incomplete(self):
        """Observed at the NO expectation (T_obs = T0 = 13): no IO toy reaches T_obs, the Gaussian-limit check cannot
        decide, and the run is incomplete (exit 3) rather than quoting the approximation as calibrated."""
        doc, _no, _io = ordering_input(observed="normal")
        code, out = cli("mass-ordering", doc, "--toys", "60", "--seed", "43", "--ensemble", "plug-in")
        self.assertEqual(code, 3)
        per = out["observed"]["toys"]["gaussian_limit_check"]["per_ordering"]
        self.assertFalse(per["inverted"]["decided"])
        self.assertEqual(out["observed"]["toys"]["p_inverted"]["k"], 0)
        self.assertIn("upper_bound_95", out["observed"]["toys"]["p_inverted"])

    def test_failed_toys_are_counted_and_make_the_run_incomplete(self):
        """Fault injection: every toy fit whose first count is a multiple of 7 fails; the failures are counted per
        stream (recomputed from the same toy streams) and the run is incomplete."""
        doc, mu_no, mu_io = ordering_input()
        real = O._fit_hyp

        def flaky(model, exp, dataset, look=False):
            if dataset is not None and isinstance(dataset["observed"][0], int) and dataset["observed"][0] % 7 == 0:
                return iv.Fit(model.init(), math.inf, False, ["injected"])
            return real(model, exp, dataset, look)
        from core.stats import intervals as iv
        args = SimpleNamespace(toys=60, seed=47, ensemble="plug-in")
        with mock.patch.object(O, "_fit_hyp", flaky):
            out, parts = O.mass_ordering(O.parse_experiment(doc), args, None)
        res = O._finish(out, parts)
        expect = sum(1 for i in range(60) if draw(47, i, mu_no)[0] % 7 == 0) + \
            sum(1 for i in range(60) if draw(48, i, mu_io)[0] % 7 == 0)
        self.assertGreater(expect, 0)
        self.assertEqual(res["observed"]["toys"]["failed_toys"], expect)
        self.assertEqual(res["observed"]["toys"]["p_normal"]["n"] + res["observed"]["toys"]["p_inverted"]["n"],
                         120 - expect)
        self.assertEqual(res["status"], "incomplete")
        self.assertIn("toy-fits-failed", res["incomplete_reasons"])
        item = next(i for i in res["assumption_ledger"] if i["name"] == "toy-failure-rate")
        self.assertEqual(item["action"], "warned")      # above 1% failed


class FaultsAndInputs(unittest.TestCase):
    DOC = Scans.DOC
    ARGS = ("--dm2-values", "0.5,8", "--mixing-range", "0", "0.5", "--mixing-points", "3", "--toys", "20",
            "--seed", "3", "--ensemble", "plug-in")

    def test_theta_gen_is_validated(self):
        doc = dict(self.DOC, parameters=self.DOC["parameters"] + [
            {"name": "signal_norm", "value": 1.0, "role": "nuisance", "constraint": {"sigma": 0.1}, "lower": 0.0}])
        for bad, needle in (("{bad", "not JSON"), ("[1, 2]", "JSON object"), ('{"dm2": 5.0}', "not a nuisance"),
                            ('{"sin2_2theta": 0.1}', "not a nuisance"), ('{"signal_norm": "x"}', "finite number"),
                            ('{"signal_norm": -1}', "outside"), ('{"theta12": 1}', "not a nuisance")):
            code, out = cli("global-scan", doc, *self.ARGS, "--theta-gen", bad)
            self.assertEqual((code, out["status"]), (2, "rejected"), bad)
            self.assertIn(needle, out["error"], bad)
        code, out = cli("raster", doc, *self.ARGS, "--theta-gen", "{bad")
        self.assertEqual(code, 2)
        code, out = cli("interval", two_flavour(), "--poi-range", "0", "0.5", "--points", "4", "--toys", "5",
                        "--seed", "1", "--ensemble", "plug-in", "--theta-gen", '{"sin2_2theta": 0.2}')
        self.assertEqual(code, 2)
        self.assertIn("not a nuisance", out["error"])
        code, out = cli("interval", two_flavour(), "--poi-range", "0", "0.5", "--points", "4", "--toys", "5",
                        "--seed", "1", "--ensemble", "conditional-fluctuated-aux", "--theta-gen", "{}")
        self.assertEqual(code, 2)
        self.assertIn("only with --ensemble plug-in", out["error"])
        code, out = cli("global-scan", doc, *self.ARGS, "--theta-gen", '{"signal_norm": 1.1}')
        self.assertEqual(code, 0, out)

    def test_conditional_generator_never_falls_back(self):
        exp = O.parse_experiment(two_flavour())
        model = O.build_model(exp)
        from core.stats import intervals as iv
        with mock.patch.object(O, "multistart_fit", lambda *a, **k: iv.Fit(model.init(), math.inf, False, ["injected"])):
            with self.assertRaises(O.OscFailed):
                model.toy_generator("conditional-fluctuated-aux", model.init(), None)
            gen = model.toy_generator("plug-in", model.init(), None)       # plug-in needs no fit
        self.assertTrue(callable(gen))

    def test_global_scan_failed_toys_are_counted(self):
        real = O.OscProblem.fit

        def flaky(self_, dataset=None, mu=None, starts=()):
            if dataset is not None and dataset["observed"][0] % 5 == 0:
                return iv.Fit(self_.model.init(), math.inf, False, ["injected"])
            return real(self_, dataset, mu, starts)
        from core.stats import intervals as iv
        args = SimpleNamespace(toys=20, seed=3, ensemble="plug-in", theta_gen=None, cl=0.9, dm2_values="0.5,8",
                               dm2_range=None, dm2_points=None, mixing_range=[0.0, 0.5], mixing_points=3)
        exp = O.parse_experiment(self.DOC)
        with mock.patch.object(O.OscProblem, "fit", flaky):
            out, parts = O.global_scan(exp, args, None)
        res = O._finish(out, parts)
        # recompute: toy i of every grid value draws from toy_seed(3, i) around that value's expectation
        expect = 0
        for m in (0.5, 8.0):
            model = O.build_model(exp, O._two_flavour_rows(exp, m))
            for s in (0.0, 0.25, 0.5):
                th = model.init()
                th[model.index("sin2_2theta")] = s
                expect += sum(1 for i in range(20) if draw(3, i, exp.expected(th))[0] % 5 == 0)
        self.assertGreater(expect, 0)
        self.assertEqual(res["failed_toys"], expect)
        self.assertEqual(sum(r["n"] for r in res["rows"]), 6 * 20 - expect)
        self.assertEqual(res["status"], "incomplete")
        self.assertEqual(res["cost"]["fits"], 6 * 20 * 7)
        self.assertIn("common random numbers", res["random_numbers"])

    def test_global_scan_cost_guard(self):
        code, out = cli("global-scan", self.DOC, "--dm2-values", ",".join(str(0.1 * k) for k in range(1, 51)),
                        "--mixing-range", "0", "0.5", "--mixing-points", "50", "--toys", "10", "--seed", "3",
                        "--ensemble", "plug-in")
        self.assertEqual(code, 2)
        self.assertIn("fits", out["error"])


@unittest.skipUnless(HAVE_NUMPY, "three-flavour probabilities need NumPy")
class OctantInterval(unittest.TestCase):
    def test_unresolved_octant_gives_two_runs(self):
        """nu_mu disappearance with theta12 = theta13 = 0, dm21 = 0 in vacuum depends on sin^2 2theta23 only, so the
        likelihood is symmetric about 45 deg: the FC set of theta23 at truth 40 deg is two runs (around 40 and 50),
        maximal mixing is excluded, and octant-resolved warns."""
        pars = [{"name": "theta12", "value": 0.0}, {"name": "theta13", "value": 0.0},
                {"name": "theta23", "value": 40.0, "role": "poi"}, {"name": "delta_cp", "value": 0.0},
                {"name": "dm21", "value": 0.0}, {"name": "dm31", "value": 2.5e-3}]
        doc = {"channels": [{"name": "d", "probability": {"kind": "three-flavour", "from": "mu", "to": "mu"},
                             "baseline_km": 295.0, "bins": [{"energy_gev": e, "unoscillated": 2000.0, "background": 5.0,
                                                             "observed": 0} for e in (0.6, 0.9)]}], "parameters": pars}
        exp = O.parse_experiment(doc)
        for b, m in zip(doc["channels"][0]["bins"], exp.expected([r["init"] for r in exp.rows])):
            b["observed"] = int(round(m))
        code, out = cli("interval", doc, "--poi-range", "36", "54", "--points", "10", "--toys", "15", "--seed", "5",
                        "--ensemble", "plug-in", "--theta-gen", "{}")
        self.assertEqual(code, 0, out)
        runs = out["accepted_set"]["runs"]
        self.assertEqual(len(runs), 2)
        self.assertLess(runs[0][1], 45.0)
        self.assertGreater(runs[1][0], 45.0)
        self.assertFalse(out["accepted_set"]["convex"])
        self.assertAlmostEqual(out["octant"]["lower"]["theta23"] + out["octant"]["upper"]["theta23"], 90.0, places=3)
        self.assertEqual(out["octant"]["minimum_at_octant_boundary"], [])
        item = next(i for i in out["assumption_ledger"] if i["name"] == "octant-resolved")
        self.assertEqual(item["action"], "warned")


if __name__ == "__main__":
    unittest.main()
