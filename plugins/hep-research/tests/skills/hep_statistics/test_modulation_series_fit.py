"""modulation_series_fit.py (cr-flux-fits T1): force field and M1 models against their sources, LIS calls per outer
iteration independent of the number of periods (T1-2), tau alternatives and nuisances (T1-3), full covariance with
adjacent-difference uncertainties (T1-4), the 50-iteration and 20-sweep caps (T1-5), the Gate F refusals of provider
mode and spline mode without them (T1-6), no file access inside a fit, bounds, and the M1 unconstrained refusal."""
import builtins
import copy
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "modulation_series_fit.py"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-measurement" / "scripts"))

try:
    import numpy as np
    import modulation_series_fit as tool
    import propagation_fit as pf_tool
except ImportError:  # pragma: no cover
    np = None

LENGTHS = str(PLUGIN / "skills" / "hep-statistics" / "assets" / "crflux-covariance" / "lengths.json")
EDGES = [1.0, 1.5, 2.2, 3.3, 5.0, 8.0, 13.0]
KNOTS = [0.3, 0.8, 2.0, 5.0, 12.0, 30.0]


def truth_ln_flux(r):
    return math.log(1e4) - 2.8 * math.log(r) + 1.5 * math.log(r * r / (r * r + 1.0))


def record(n_periods, first=2426, skip=(), status="unvalidated"):
    """A small per-period proton record (values 1.0, replaced by the truth prediction in `synthetic_config`)."""
    nb = len(EDGES) - 1
    periods = []
    for k in range(n_periods):
        br = first + k
        if br in skip:
            continue
        periods.append({"period": f"br{br}", "bartels_rotation": br, "data": {
            "edges": EDGES, "values": [1.0] * nb, "unit": "m^-2 sr^-1 s^-1 GV^-1", "uncertainties": [
                {"name": "statistical", "kind": "statistical", "values": [0.004] * nb,
                 "ams02:time_class": "statistical (per period)"},
                {"name": "time_dependent", "kind": "systematic", "values": [0.006] * nb,
                 "ams02:time_class": "time-dependent"},
                {"name": "time_independent", "kind": "systematic", "values": [0.01] * nb,
                 "ams02:time_class": "time-independent"}]}})
    return {"status": [status], "extension": {
        "dataset_id": "test:proton-series", "ams02:periods": periods,
        "observable": {"quantity": "differential-flux", "species": [{"name": "proton"}],
                       "variables": [{"name": "rigidity", "unit": "GV", "edges": EDGES}]}}}


def phi_of(br):
    return 0.5 + 0.2 * math.sin(0.3 * (br - 2426))


def base_config(n_periods, taus=(0.0, 27.0, 135.0), skip=()):
    truth = {f"lis_p_knot_{k}": truth_ln_flux(r) for k, r in enumerate(KNOTS)}
    rec = record(n_periods, skip=skip)
    return {"status": "unvalidated",
            "lis": {"source": "spline", "species": {"p": {"z": 1, "a": 1, "knots_gv": KNOTS}}},
            "series": [{"name": "p", "measurement": rec, "species": "p", "range": [1.0, 13.0]}],
            "covariance": {"lengths": LENGTHS, "scale": 1.0, "tau_corr_days": list(taus)},
            "modulation": {"model": "force-field", "bounds": {"phi_gv": [0.05, 2.0]}},
            "fixed": {"lis_p_knot_0": truth["lis_p_knot_0"], "lis_p_knot_1": truth["lis_p_knot_1"]},
            "start": dict({k: v + 0.03 for k, v in truth.items()}, phi_gv=0.6)}, truth


def with_truth_values(cfg, truth):
    """Replace the record's values by the model's prediction at the truth (and the uncertainties by 1% fractions)."""
    model = tool.SeriesModel(copy.deepcopy(cfg), PLUGIN)
    params = dict(truth)
    params.update({f"phi_{lab}_gv": phi_of(model.rotation[lab]) for lab in model.grid})
    params.update({n: 0.0 for n in model.nuisance_names})
    lis_p, glob, V, b = model.unpack(params)
    curves = model.source.evaluate(lis_p)
    mean = model.base_mean(model.series[0], curves, V, glob)
    rec = cfg["series"][0]["measurement"]
    for row, mu in zip(rec["extension"]["ams02:periods"], mean):
        row["data"]["values"] = mu.tolist()
        for u, frac in zip(row["data"]["uncertainties"], (0.004, 0.006, 0.01)):
            u["values"] = (frac * mu).tolist()
    return cfg, params


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class ForceFieldAndModels(unittest.TestCase):
    def test_force_field_matches_the_force_field_script_and_n1(self):
        import solar_modulation_force_field as ff
        sp = pf_tool.SplineLIS("p", 1, 1, KNOTS)
        y = [truth_ln_flux(r) for r in KNOTS]
        spline = sp.spline(y)
        curve = tool.LisCurve("p", 1, 1, sp.mass, spline, sp.x[0], sp.x[-1])
        r = np.array([1.2, 3.0, 9.5])
        got = tool.toa_flux(curve, r, 0.55)
        self.assertTrue(np.allclose(got, sp.toa_flux_r(y, r, 0.55, spline), rtol=1e-12, atol=0))

        def lis(r_lis):   # rigidity kind: the script passes R and expects the flux per GV
            return math.exp(float(spline(math.log(r_lis))))
        for rv, g in zip(r, got):
            ref = ff.force_field(float(rv), "rigidity", sp.mass, 1, 0.55, "modulate", lis, None, None)
            self.assertAlmostEqual(ref["flux_toa"] / g, 1.0, delta=1e-10)

    def test_energy_dependent_force_field_uses_m1_effective_phi(self):
        import solar_modulation_models as m1
        cfg, truth = base_config(2)
        cfg["modulation"] = {"model": "energy-dependent-ff",
                             "bounds": {"low_energy_phi_gv": [0.05, 2.0], "high_energy_phi_gv": [0.05, 2.0]}}
        model = tool.SeriesModel(cfg, PLUGIN)
        self.assertEqual(model.slots, ["low_energy_phi_gv", "high_energy_phi_gv"])
        self.assertIn("corti_phi_low_br2426_gv", model.v_names)
        curves = model.source.evaluate(truth)
        V = np.array([[0.4, 0.7], [0.5, 0.6]])
        phi = model.phi_eff(model.series[0], curves["p"], V, {})
        s = model.series[0]
        p = s.nodes_r[2, 3]
        ek = math.sqrt(p * p + curves["p"].mass ** 2) - curves["p"].mass
        want = m1.effective_phi("energy-dependent-ff", {"low_energy_phi_gv": 0.5, "high_energy_phi_gv": 0.6}, ek,
                                curves["p"].mass, 1, {})
        self.assertAlmostEqual(phi[1, 2, 3], want, places=14)
        self.assertIn("parameter_meaning", tool._header(model)["modulation"])

    def test_cholis_per_period_drift_only_where_a_sign_drifts_and_unconstrained_refused(self):
        cfg, truth = base_config(3)
        cfg["series"][0]["charge_sign"] = "pos"
        cfg["modulation"] = {"model": "cholis2016-per-period", "rigidity_side": "toa",
                             "heliosphere": {"br2426": {"polarity": "neg"}, "br2427": {"polarity": "pos"},
                                             "br2428": {"polarity": "pos"}},
                             "bounds": {"phi_gv": [0.05, 2.0], "drift_gv": [0.0, 3.0], "R0_mod_gv": [0.1, 5.0]}}
        model = tool.SeriesModel(copy.deepcopy(cfg), PLUGIN)
        self.assertEqual([n for n in model.v_names if "drift" in n], ["cholis_drift_br2426_pos_gv"])
        self.assertEqual(model.u_glob, ["R0_mod_gv"])
        for h in cfg["modulation"]["heliosphere"].values():
            h["polarity"] = "pos"
        with self.assertRaises(pf_tool.FitRefused) as ctx:
            tool.SeriesModel(copy.deepcopy(cfg), PLUGIN)
        self.assertEqual(ctx.exception.reason, "modulation-parameter-unconstrained")
        cfg["fixed"]["R0_mod_gv"] = 1.0
        tool.SeriesModel(cfg, PLUGIN)   # fixed: accepted


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Fits(unittest.TestCase):
    def fit(self, n_periods, taus=(0.0, 27.0, 135.0), skip=(), loop=None):
        cfg, truth = base_config(n_periods, taus, skip)
        cfg, params = with_truth_values(cfg, truth)
        if loop:
            cfg["loop"] = loop
        return tool.run_fit(cfg, PLUGIN), params

    def test_lis_calls_per_outer_iteration_do_not_depend_on_the_number_of_periods(self):
        """T1-2: each outer iteration evaluates the LIS once per free LIS parameter (Jacobian) and once per trial
        step; every period is modulated from those evaluations. The count is the same for 4, 12 and 36 periods."""
        counts = {}
        for n in (4, 12, 36):
            res, _ = self.fit(n, taus=(0.0, 27.0, 135.0))
            for f in res["fits"]:
                self.assertEqual(f["status"], "ok", f.get("detail"))
                per = f["lis_calls_per_outer_iteration"]
                n_free = 4
                self.assertTrue(all(n_free <= c <= n_free + tool.MAX_TRIALS for c in per), per)
                self.assertEqual(per[0], n_free + 1)
                counts.setdefault(f["tau_corr_days"], []).append(max(per))
        for tau, maxima in counts.items():
            self.assertEqual(len(set(maxima)), 1, (tau, maxima))

    def test_only_the_lis_source_is_called_for_the_lis(self):
        cfg, truth = base_config(6)
        cfg, _ = with_truth_values(cfg, truth)
        model = tool.SeriesModel(cfg, PLUGIN)
        calls = []
        original = model.source.evaluate
        model.source.evaluate = lambda p: calls.append(1) or original(p)
        out = tool.fit_one(model, 27.0, [s.y_record for s in model.series],
                           [s.covariance(27.0) for s in model.series], tool._start(model, cfg["start"], pf_tool))
        self.assertEqual(out["status"], "ok")
        self.assertEqual(len(calls), out["lis_calls_total"])

    def test_tau_alternatives_nuisances_and_full_covariance(self):
        """T1-3 and T1-4 on a recovered truth: three tau, the time-independent part as nuisances (never in C), the
        full covariance and per period the uncertainty of the difference to the previous period."""
        res, params = self.fit(8, skip=(2430,))
        self.assertEqual([f["tau_corr_days"] for f in res["fits"]], [0.0, 27.0, 135.0])
        comps = {c["name"]: c for c in res["series"][0]["covariance_components"]}
        self.assertFalse(comps["time_independent"]["in_matrix"])
        self.assertTrue(comps["time_dependent"]["in_matrix"])
        self.assertEqual(res["series"][0]["missing_periods"], [])
        self.assertNotIn("br2430", [p["period"] for p in res["period_grid"]])
        for f in res["fits"]:
            self.assertEqual(f["status"], "ok")
            self.assertLess(f["chi2"], 1e-6)       # values are the truth prediction
            self.assertTrue(all(n.startswith("p_time_independent_mode_") for n in f["nuisance_pulls"]))
            names = f["covariance"]["names"]
            self.assertEqual(len(f["covariance"]["matrix"]), len(names))
            for row in f["period_series"]:
                ent = row["parameters"]["phi_gv"]
                self.assertAlmostEqual(ent["value"], params[ent["name"]], places=5)
                self.assertGreater(ent["sigma"], 0)
            later = [r["parameters"]["phi_gv"] for r in f["period_series"][1:]]
            self.assertTrue(all("adjacent_difference" in e and e["adjacent_difference"]["sigma"] > 0 for e in later))
            self.assertIn("ljung_box_p", f["residual_autocorrelation"]["p"])
        corr0 = res["fits"][0]["covariance"]["correlation"]
        self.assertTrue(np.allclose(np.diag(corr0), 1.0))

    def test_fewer_than_three_tau_alternatives_are_refused(self):
        cfg, truth = base_config(3, taus=(0.0, 27.0))
        with self.assertRaises(pf_tool.FitInputError):
            tool.run_fit(cfg, PLUGIN)

    def test_outer_iteration_cap_writes_not_converged(self):
        """T1-5: a tolerance no fit can reach forces the outer loop to its 50-iteration cap."""
        with tempfile.TemporaryDirectory() as work:
            cfg, truth = base_config(4)
            cfg, _ = with_truth_values(cfg, truth)
            cfg["start"]["phi_gv"] = 0.9
            cfg["loop"] = {"edm_tolerance": 0.0}
            path = Path(work) / "cfg.json"
            path.write_text(json.dumps(cfg))
            proc = subprocess.run([sys.executable, str(SCRIPT), "fit", "--input", str(path), "--out",
                                   str(Path(work) / "out")], capture_output=True, text=True, timeout=600)
            self.assertEqual(proc.returncode, 1, proc.stderr[-500:])
            doc = json.loads((Path(work) / "out" / "result.json").read_text())
        self.assertEqual(doc["status"], "not-converged")
        for f in doc["fits"]:
            self.assertEqual(f["status"], "not-converged")
            self.assertEqual(f["reason"], "outer-iteration-cap")
            self.assertEqual(f["iterations"], tool.OUTER_CAP)
            self.assertEqual(len(f["lis_calls_per_outer_iteration"]), 50)
            self.assertNotIn("covariance", f)

    def test_sweep_cap_writes_not_converged(self):
        """T1-5: an inner tolerance of 0 forces the per-period profiling to its 20-sweep cap."""
        res, _ = self.fit(4, loop={"inner_edm_tolerance": 0.0})
        self.assertEqual(res["status"], "not-converged")
        for f in res["fits"]:
            self.assertEqual(f["reason"], "sweep-cap")
            self.assertEqual(f["sweeps"], tool.SWEEP_CAP)

    def test_tolerances_can_only_be_tightened(self):
        cfg, truth = base_config(3)
        cfg["loop"] = {"edm_tolerance": 1e-3}
        with self.assertRaises(pf_tool.FitInputError):
            tool.SeriesModel(cfg, PLUGIN)

    def test_no_file_access_inside_a_fit(self):
        """Escalation 28: records and covariances are read once; a fit opens no file."""
        cfg, truth = base_config(5)
        cfg, _ = with_truth_values(cfg, truth)
        model = tool.SeriesModel(cfg, PLUGIN)
        ys = [s.y_record for s in model.series]
        weights = tool.weights_of([s.covariance(27.0) for s in model.series])
        start = tool._start(model, cfg["start"], pf_tool)
        real_open = builtins.open

        def refuse(*a, **k):
            raise AssertionError("file opened inside a fit")
        builtins.open = refuse
        try:
            res = tool.Fitter(model, 27.0, ys, weights).fit(start)
        finally:
            builtins.open = real_open
        self.assertTrue(res["converged"])

    def test_bounds_are_respected(self):
        cfg, truth = base_config(4, taus=(0.0, 27.0, 135.0))
        cfg["modulation"]["bounds"]["phi_gv"] = [0.05, 0.6]   # some truth phi lie above 0.6
        cfg, _ = with_truth_values(cfg, truth)
        res = tool.run_fit(cfg, PLUGIN)
        for f in res["fits"]:
            if "parameters" in f:
                for p in f["parameters"]:
                    if p["name"].startswith("phi_"):
                        self.assertLessEqual(p["value"], 0.6 + 1e-12)
                self.assertIn(f["status"], ("not-converged",))

    def test_closure_rows_and_start_recorded(self):
        cfg, truth = base_config(4)
        cfg, params = with_truth_values(cfg, truth)
        cfg["status"] = "synthetic"
        start = cfg.pop("start")
        cfg["series"][0]["measurement"]["status"] = ["synthetic"]
        cfg["closure"] = {"truth": {k: v for k, v in params.items() if not k.startswith("p_time")},
                          "tau_corr_days": 27.0, "n": 2, "seed": 5, "first": 3, "start": start}
        out = tool.run_closure(cfg, PLUGIN)
        cl = out["closure"]
        self.assertFalse(cl["start_equals_truth"])
        self.assertEqual([t["index"] for t in cl["toys"]], [3, 4])
        self.assertTrue(all(t["converged"] for t in cl["toys"]))
        self.assertIn("synthetic", out["labels"])
        again = tool.run_closure(copy.deepcopy(cfg), PLUGIN)["closure"]["toys"]
        self.assertEqual(again[0]["x"], cl["toys"][0]["x"])     # a toy depends on (seed, index) only


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class GateF(unittest.TestCase):
    """T1-6: provider mode refused without the noise treatment F1C declared as the default, and refused while F1C
    has declared none (closed-gate fixture: F1C blocked, as now); spline mode needs no declaration."""

    CLOSED = {"format": "crflux-gate-f/1", "f1c_state": "blocked", "declared_default": None,
              "f1c_merge_commit": None, "source": "test fixture: F1C blocked (escalation 37), Gate F closed"}

    def provider_cfg(self, gate, treatment="more-digits"):
        cfg, _ = base_config(3)
        cfg["lis"] = {"source": "provider", "registry": "no-such-registry.json", "provider": "usine",
                      "provider_version": "0.4.0", "parameters": {"D0": {"bounds": [1.0, 10.0]}},
                      "nuclides": {"p": {"nuclide": "1H", "z": 1, "a": 1}}, "observables": [],
                      "noise_treatment": treatment}
        if gate is not None:
            cfg["lis"]["gate_declaration"] = gate
        return cfg

    def refused(self, cfg):
        with self.assertRaises(pf_tool.FitRefused) as ctx:
            tool.SeriesModel(cfg, PLUGIN)
        return ctx.exception.reason

    def test_closed_gate_fixture_refuses_every_provider_run(self):
        for treatment in tool.NOISE_TREATMENTS + (None,):
            self.assertEqual(self.refused(self.provider_cfg(dict(self.CLOSED), treatment)), "gate-f-closed")
        opened_unmerged = dict(self.CLOSED, f1c_state="open")
        self.assertEqual(self.refused(self.provider_cfg(opened_unmerged)), "gate-f-closed")
        self.assertEqual(self.refused(self.provider_cfg(None)), "gate-f-closed")

    def test_provider_run_without_the_declared_default_is_refused(self):
        declared = dict(self.CLOSED, f1c_state="merged", declared_default="more-digits-whitened")
        for treatment in ("more-digits", "response-surface", None):
            self.assertEqual(self.refused(self.provider_cfg(dict(declared), treatment)), "noise-treatment-not-default")

    def test_refused_on_the_command_line_with_exit_1(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "cfg.json"
            path.write_text(json.dumps(self.provider_cfg(dict(self.CLOSED))))
            proc = subprocess.run([sys.executable, str(SCRIPT), "fit", "--input", str(path)], capture_output=True,
                                  text=True, timeout=300)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(json.loads(proc.stdout)["reason"], "gate-f-closed")

    def test_spline_mode_needs_no_declaration(self):
        cfg, truth = base_config(3)
        cfg, _ = with_truth_values(cfg, truth)
        self.assertNotIn("gate_declaration", cfg["lis"])
        res = tool.run_fit(cfg, PLUGIN)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["lis"]["source"], "spline")
        bad = copy.deepcopy(cfg)
        bad["lis"]["gate_declaration"] = dict(self.CLOSED)    # a provider-only key in spline mode
        with self.assertRaises(pf_tool.FitInputError):
            tool.SeriesModel(bad, PLUGIN)


if __name__ == "__main__":
    unittest.main()
