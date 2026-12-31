"""propagation_fit.py, cr-flux-fits plan r15 work package M1: fit-side modulation through the modulation model library
(contracts/tool_contracts/solar_modulation_models.json) behind the call G1 made to the force-field contract.

The provider is the SYNTHETIC isotopic toy of tests/adapters/fixtures/cr_propagation/g1/ (as in
test_propagation_fit_g1.py). Criteria:
- M1-5: after the switch, a force-field fit is unchanged: the same fit with the G1 tool call (the force-field script's
  command line, restored by a patch) gives the identical best fit, -2 ln L and modulated values; and a fit with the
  Cholis 2016 model (cholis2016, Eq. 12) runs end to end and recovers the truth of a SYNTHETIC Asimov dataset;
- M1-6: a dataset used with a charge_dependent model and lacking charge_sign for any of its terms is refused
  (negative fixtures: no charge_sign, a ratio with one sign);
- M1-7: every M1 parameter name, the charge-sign terms included, passes the naming gate: the N13 extractor
  (skills/hep-theory/scripts/extract_names.py) reads them from the parameter_point of the fit's own modulated
  predictions and contracts/naming_check.py judges them in gate mode (the mode of tools/check_naming.py).
The datasets are SYNTHETIC."""
import copy
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "propagation_fit.py"
G1_FIXTURES = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "g1"
FORCE_FIELD = PLUGIN / "skills" / "hep-measurement" / "scripts" / "solar_modulation_force_field.py"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

if HAVE:
    from test_propagation_fit_g1 import (EKN_EDGES, PHI, RIGIDITY_EDGES, TRUTH, observable, record,  # noqa: E402
                                         registry)

PERIOD = "2011_2016"
HELIO = {"b_tot_nt": 5.0, "tilt_deg": 60.0, "polarity": "neg"}   # SYNTHETIC inputs: qA < 0 for the positive nuclei
CHOLIS_TRUTH = {"delta": 0.5, "phi0_gv": 0.35, "phi1_gv": 3.9, "R0_mod_gv": 0.5}
CHOLIS_BOUNDS = {"phi0_gv": [0.0, 1.0], "phi1_gv": [0.0, 10.0], "R0_mod_gv": [0.1, 2.0]}


def legacy_arguments(ekn, table, z, a, phi):
    """The arguments of G1's tool call (base c60fce0e0): the force-field script's command line, one E_k/n node."""
    from core.constants.physical import nuclear_mass_gev
    return ["--modulate", "--energy", repr(float(ekn)),
            "--energy-kind", "Ek_per_nucleon", "--mass", repr(nuclear_mass_gev(z, a)), "--charge", str(abs(z)),
            "--mass-number", str(a), "--phi", repr(float(phi)), "--lis-table", str(table)]


def legacy_tool(self, ekn, table, z, a, phi):
    """G1's tool call: one process per E_k/n node."""
    proc = subprocess.run([self.python, "-I", str(FORCE_FIELD), *legacy_arguments(ekn, table, z, a, phi)],
                          capture_output=True, text=True, timeout=120, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return float(json.loads(proc.stdout)["flux_toa"])


def legacy_nodes(self, nodes, table, z, a, phi):
    """G1's tool call node by node, in place of the batched force field of N2 (escalation 65)."""
    return [legacy_tool(self, e, table, z, a, phi) for e in nodes]


# reads one JSON argument list per line and answers each with the JSON line of what main() of the script printed for it
LEGACY_WORKER = """
import contextlib, importlib.util, io, json, sys
spec = importlib.util.spec_from_file_location("force_field_script", sys.argv[1])
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
for line in sys.stdin:
    sys.argv = [script.__file__, *json.loads(line)]
    with contextlib.redirect_stdout(io.StringIO()) as printed:
        script.main()
    print(json.dumps(printed.getvalue()), flush=True)
"""


class LegacyWorker:
    """G1's tool call node by node in one process: the script's own main() with the command line of legacy_tool, without
    a new interpreter per node (a fit makes about 3,000 of these calls). A call that fails ends the worker, and with it
    the test."""

    def __init__(self):
        self.proc = subprocess.Popen([sys.executable, "-I", "-c", LEGACY_WORKER, str(FORCE_FIELD)], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self.calls = 0

    def tool(self, ekn, table, z, a, phi):
        self.calls += 1
        self.proc.stdin.write(json.dumps(legacy_arguments(ekn, table, z, a, phi)) + "\n")
        self.proc.stdin.flush()
        return float(json.loads(json.loads(self.proc.stdout.readline()))["flux_toa"])

    def nodes(self, nodes, table, z, a, phi):
        return [self.tool(e, table, z, a, phi) for e in nodes]

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.proc.stdin.close()
        self.proc.wait(timeout=60)
        self.proc.stdout.close()


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class M1Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def datasets(self, values=None, signs=(["pos", "pos"], "pos"), period=PERIOD):
        import propagation_fit as pf
        bc = values[0] if values else [0.1, 0.1, 0.1]
        c = values[1] if values else [1.0, 1.0, 1.0]
        return [pf.Dataset("bc", record(bc, RIGIDITY_EDGES), "B/C", self.work, period, signs[0]),
                pf.Dataset("c", record(c, EKN_EDGES, "C", ("kinetic_energy_per_nucleon", "GeV/n")), "C", self.work,
                           period, signs[1])]

    def values_at(self, spec, point, kind="plain", datasets=None):
        """Fit-side values at point through the Evaluator and the toy, for modulation spec."""
        import propagation_fit as pf
        from core.provider.runner import ProviderRunner
        ds = datasets or self.datasets()
        fs = pf._fit_side_modulation(spec, ds)
        decl = json.loads((G1_FIXTURES / {"plain": "isotopic-toy-declaration.json",
                                           "modulating": "isotopic-toy-modulating-declaration.json"}[kind])
                          .read_text(encoding="utf-8"))
        try:
            with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": kind}), \
                    ProviderRunner(registry(kind), session="serve") as runner:
                ev = pf.Evaluator(runner, decl["id"], decl["version"], ds, {}, 10, decomposable=False, fit_side=fs)
                comps = ev.components(point)
            return {k: v[0] for k, v in comps.items()}, ev, fs
        finally:
            fs.close()

    def config(self, spec, free, truth, values, signs=(["pos", "pos"], "pos"), provider="g1-isotopic-toy"):
        start = {n: truth[n] * 0.85 for n in free}
        return {"provider": {"id": provider, "version": "1.0.0"},
                "datasets": [{"name": "bc", "measurement": record(values[0], RIGIDITY_EDGES), "observable": "B/C",
                              "period": PERIOD, **({"charge_sign": signs[0]} if signs[0] is not None else {})},
                             {"name": "c", "measurement": record(values[1], EKN_EDGES, "C",
                                                                 ("kinetic_energy_per_nucleon", "GeV/n")),
                              "observable": "C", "period": PERIOD,
                              **({"charge_sign": signs[1]} if signs[1] is not None else {})}],
                "parameters": {n: {"start": start[n]} for n in free},
                "fixed": {n: v for n, v in truth.items() if n not in free},
                "modulation": copy.deepcopy(spec),
                "gate_plan": {"mappings": [{"field": f, "action": "equivalent",
                                            "justification": "SYNTHETIC data generated by the toy itself"}
                                           for f in ("process", "phase_space")]}}


class ForceFieldUnchanged(M1Base):
    """M1-5, first part: the switch leaves force-field results unchanged."""

    def test_values_equal_the_g1_tool_call(self):
        import propagation_fit as pf
        spec = {"by": "fit"}
        switched, _, fs_new = self.values_at(spec, TRUTH, kind="modulating")
        with mock.patch.object(pf.FitSideModulation, "_force_field_nodes", legacy_nodes):
            legacy, _, _ = self.values_at(spec, TRUTH, kind="modulating")
        with LegacyWorker() as worker, mock.patch.object(
                pf.FitSideModulation, "_force_field_nodes", lambda _, *call: worker.nodes(*call)):
            one_process, _, _ = self.values_at(spec, TRUTH, kind="modulating")  # what the fit below uses
        for name in ("bc", "c"):
            self.assertTrue(np.array_equal(switched[name], legacy[name]), (name, switched[name], legacy[name]))
            self.assertTrue(np.array_equal(one_process[name], legacy[name]), (name, one_process[name], legacy[name]))
        self.assertEqual(fs_new.record()["tool"], "skills/hep-measurement/scripts/solar_modulation_models.py")

    def test_fit_equals_the_g1_fit(self):
        """The G1 positive fit (delta and phi free, modulating toy) with the new and with the G1 tool call."""
        import propagation_fit as pf
        from test_propagation_fit_g1 import FitSideModulation as G1Case
        toa = G1Case.provider_side(TRUTH)
        cfg = self.config({"by": "fit"}, ("delta", PHI), TRUTH, toa, signs=(None, None),
                          provider="g1-isotopic-toy-modulating")
        with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "modulating"}):
            switched = pf.run(copy.deepcopy(cfg), self.work, registry("modulating"), max_evaluations=200)
            with LegacyWorker() as worker, mock.patch.object(
                    pf.FitSideModulation, "_force_field_nodes", lambda _, *call: worker.nodes(*call)):
                legacy = pf.run(copy.deepcopy(cfg), self.work, registry("modulating"), max_evaluations=200)
        self.assertGreater(worker.calls, 1000)  # the legacy fit did go through the tool, node by node
        self.assertEqual(switched["status"], "ok", switched.get("reason"))
        self.assertEqual(legacy["status"], "ok", legacy.get("reason"))
        fn, fo = switched["fits"][0], legacy["fits"][0]
        self.assertEqual(fn["convergence"]["status"], "converged")
        self.assertEqual(fn["chi2"], fo["chi2"])
        self.assertEqual(fn["best_fit_coordinates"], fo["best_fit_coordinates"])
        self.assertEqual([(p["name"], p["best_fit_coordinate"], p["sigma_coordinate"]) for p in fn["parameters"]],
                         [(p["name"], p["best_fit_coordinate"], p["sigma_coordinate"]) for p in fo["parameters"]])
        self.assertEqual(switched["modulation"]["model"], "force-field")
        self.assertEqual(switched["modulation"]["parameters"], {"bc": PHI, "c": PHI})
        self.assertEqual(switched["modulation"]["tool_calls"], legacy["modulation"]["tool_calls"])


class OtherModels(M1Base):
    def test_energy_dependent_force_field_with_equal_potentials_is_the_force_field(self):
        spec = {"by": "fit", "model": "energy-dependent-ff"}
        point = {"delta": 0.5, f"corti_phi_low_{PERIOD}_gv": 0.7, f"corti_phi_high_{PERIOD}_gv": 0.7}
        got, ev, fs = self.values_at(spec, point)
        ref, _, _ = self.values_at({"by": "fit"}, TRUTH)
        for name in ("bc", "c"):
            self.assertLess(np.max(np.abs(got[name] / ref[name] - 1.0)), 1e-12, name)
        unequal, _, _ = self.values_at(spec, dict(point, **{f"corti_phi_high_{PERIOD}_gv": 0.4}))
        self.assertTrue(np.all(unequal["bc"] != ref["bc"]))
        for rec in ev.records:   # the provider never sees a modulation parameter
            self.assertEqual(set(rec["point"]), {"delta"})
        self.assertEqual(fs.names(), {f"corti_phi_low_{PERIOD}_gv", f"corti_phi_high_{PERIOD}_gv"})

    def test_cholis_limits_through_the_fit(self):
        """qA > 0 (polarity pos for positive nuclei) or phi1 = 0: the force field at phi0 B / 4 nT."""
        ref, _, _ = self.values_at({"by": "fit"}, {"delta": 0.5, PHI: 0.35 * 5.0 / 4.0})
        for helio, phi1 in ((dict(HELIO, polarity="pos"), 3.9), (HELIO, 0.0)):
            spec = {"by": "fit", "model": "cholis2016", "heliosphere": {PERIOD: helio}, "rigidity_side": "toa"}
            got, _, _ = self.values_at(spec, dict(CHOLIS_TRUTH, phi1_gv=phi1))
            for name in ("bc", "c"):
                self.assertLess(np.max(np.abs(got[name] / ref[name] - 1.0)), 1e-12, (helio, phi1, name))
        drift, _, _ = self.values_at({"by": "fit", "model": "cholis2016", "heliosphere": {PERIOD: HELIO},
                                      "rigidity_side": "toa"}, CHOLIS_TRUTH)
        self.assertTrue(np.all(drift["c"] < ref["c"]))   # the drift term adds potential: less flux at Earth

    def test_per_period_names_and_limit(self):
        import propagation_fit as pf
        spec = {"by": "fit", "model": "cholis2016-per-period", "heliosphere": {PERIOD: {"polarity": "neg"}},
                "rigidity_side": "toa"}
        positive = self.datasets()
        self.assertEqual(pf.fit_side_names(spec, [PERIOD], positive),
                         ["R0_mod_gv", f"cholis_drift_{PERIOD}_pos_gv", f"phi_{PERIOD}_gv"])
        flipped = dict(spec, heliosphere={PERIOD: {"polarity": "pos"}})
        # review F2: positive nuclei do not drift when A > 0, so the period gets no drift amplitude
        self.assertEqual(pf.fit_side_names(flipped, [PERIOD], positive), ["R0_mod_gv", f"phi_{PERIOD}_gv"])
        negative = self.datasets(signs=(["neg", "neg"], "neg"))
        self.assertEqual(pf.fit_side_names(flipped, [PERIOD], negative),
                         ["R0_mod_gv", f"cholis_drift_{PERIOD}_neg_gv", f"phi_{PERIOD}_gv"])
        point = {"delta": 0.5, PHI: 0.6, f"cholis_drift_{PERIOD}_pos_gv": 0.0, "R0_mod_gv": 0.5}
        got, _, _ = self.values_at(spec, point)
        ref, _, _ = self.values_at({"by": "fit"}, {"delta": 0.5, PHI: 0.6})
        for name in ("bc", "c"):
            self.assertLess(np.max(np.abs(got[name] / ref[name] - 1.0)), 1e-12, name)

    def test_cholis_fit_end_to_end(self):
        """M1-5, second part: a cholis2016 fit (delta and phi0 free) on a SYNTHETIC Asimov dataset made with the
        same model recovers the truth; the result records the model, its inputs and the charge signs."""
        import propagation_fit as pf
        spec = {"by": "fit", "model": "cholis2016", "heliosphere": {PERIOD: HELIO}, "bounds": CHOLIS_BOUNDS,
                "rigidity_side": "toa"}
        asimov, _, _ = self.values_at(spec, CHOLIS_TRUTH)
        cfg = self.config(spec, ("delta", "phi0_gv"), CHOLIS_TRUTH, [asimov["bc"], asimov["c"]])
        with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "plain"}):
            res = pf.run(cfg, self.work, registry("plain"), max_evaluations=200)
        self.assertEqual(res["status"], "ok", res.get("reason"))
        fit = res["fits"][0]
        self.assertEqual(fit["convergence"]["status"], "converged")
        for p in fit["parameters"]:
            self.assertLessEqual(abs(p["best_fit_coordinate"] - CHOLIS_TRUTH[p["name"]]) / p["sigma_coordinate"], 0.01,
                                 p)
        mod = res["modulation"]
        self.assertEqual((mod["by"], mod["model"], mod["charge_dependent"]), ("fit", "cholis2016", True))
        side = dict(HELIO, rigidity_side="toa")
        self.assertEqual(mod["heliosphere"], {"bc": side, "c": side})
        self.assertEqual(mod["validity"]["below_R0"]["rigidity_side"], ["toa"])
        self.assertEqual(mod["validity"]["below_R0"]["at_best_fit"][0]["nodes_below_R0"], 0)   # R0 0.5 GV here
        self.assertEqual(mod["charge_sign"], {"bc": ["pos", "pos"], "c": "pos"})
        self.assertEqual(mod["contract"], "contracts/tool_contracts/solar_modulation_models.json")
        for rec in res["provider_evaluations"]["records"]:
            self.assertEqual(set(rec["point"]), {"delta"})
        self.assertTrue(all(g["comparable"] for g in res["gate"]))


class ReviewRework(M1Base):
    """Physics review of M1, rework round 1: F1 rigidity side, F2 unconstrained parameters, F3 species note, F4 nodes
    below R0, F5 opposite-sign ratio and a fit with the drift parameters free."""

    def cholis(self, side="toa", **extra):
        return dict({"by": "fit", "model": "cholis2016", "heliosphere": {PERIOD: HELIO}, "bounds": CHOLIS_BOUNDS,
                     "rigidity_side": side}, **extra)

    def test_rigidity_side_is_required_and_changes_the_low_rigidity_values(self):
        import propagation_fit as pf
        spec = self.cholis()
        del spec["rigidity_side"]
        cfg = self.config(spec, ("delta",), CHOLIS_TRUTH, [[0.1] * 3, [1.0] * 3])
        with self.assertRaises(pf.FitInputError) as ctx:
            pf.run(cfg, self.work, registry("plain"), max_evaluations=0)
        self.assertIn("rigidity_side", str(ctx.exception))
        toa, _, _ = self.values_at(self.cholis("toa"), CHOLIS_TRUTH)
        lis, ev, _ = self.values_at(self.cholis("lis"), CHOLIS_TRUTH)
        self.assertGreater(lis["c"][0] / toa["c"][0], 1.05)         # lowest C bin (about 2 GV): the sides differ
        self.assertLess(abs(lis["bc"][-1] / toa["bc"][-1] - 1), 0.01)   # 12-30 GV: they nearly agree
        pred, _ = ev.first_predictions["c"]
        self.assertIn("'rigidity_side': 'lis'", pred["observable"]["process"])   # every result carries its side

    def test_opposite_sign_ratio(self):
        """F5: each term of a ratio is modulated with its own sign; only the qA < 0 side drifts (A < 0 here). The
        reviewer's probe values are the regression."""
        spec = self.cholis()
        expected = {("pos", "pos"): 0.0991, ("neg", "pos"): 0.1271, ("pos", "neg"): 0.0807}   # lowest B/C bin
        for (num, den), bc_low in expected.items():
            got, _, _ = self.values_at(spec, CHOLIS_TRUTH, datasets=self.datasets(signs=([num, den], "pos")))
            with self.subTest(signs=(num, den)):
                self.assertAlmostEqual(got["bc"][0] / bc_low, 1.0, delta=1e-3)
        pos, _, _ = self.values_at(spec, CHOLIS_TRUTH, datasets=self.datasets(signs=(["pos", "pos"], "pos")))
        neg, _, _ = self.values_at(spec, CHOLIS_TRUTH, datasets=self.datasets(signs=(["pos", "pos"], "neg")))
        self.assertAlmostEqual(pos["c"][0] / 5167.2, 1.0, delta=1e-4)   # q > 0 drifts when A < 0
        self.assertAlmostEqual(neg["c"][0] / 8484.4, 1.0, delta=1e-4)   # q < 0 does not

    def asimov_fit(self, free):
        import propagation_fit as pf
        spec = self.cholis()
        asimov, _, _ = self.values_at(spec, CHOLIS_TRUTH)
        cfg = self.config(spec, free, CHOLIS_TRUTH, [asimov["bc"], asimov["c"]])
        with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "plain"}):
            res = pf.run(cfg, self.work, registry("plain"), max_evaluations=400)
        self.assertEqual(res["status"], "ok", res.get("reason"))
        fit = res["fits"][0]
        self.assertEqual(fit["convergence"]["status"], "converged")
        return fit

    def test_fit_with_the_drift_parameters_free(self):
        """F5: phi0_gv and phi1_gv free on data with qA < 0 terms (positive nuclei, A < 0): converged at the truth,
        both constrained. With phi1_gv and R0_mod_gv free the fit converges at the truth too, but these data (R from
        about 2 GV up, R0 = 0.5 GV) constrain only a combination: the Fisher screen reports the degenerate direction,
        since far above R0 the drift term depends on phi1 R0 / R."""
        fit = self.asimov_fit(("phi0_gv", "phi1_gv"))
        for p in fit["parameters"]:
            self.assertTrue(p["constrained"], p)
            self.assertLessEqual(abs(p["best_fit"] - CHOLIS_TRUTH[p["name"]]) / p["sigma_coordinate"], 0.01, p)
        fit = self.asimov_fit(("phi1_gv", "R0_mod_gv"))
        for p in fit["parameters"]:
            self.assertAlmostEqual(p["best_fit"], CHOLIS_TRUTH[p["name"]], delta=1e-6 * CHOLIS_TRUTH[p["name"]])
        self.assertTrue(fit["degenerate_directions"])
        self.assertIn("R0_mod_gv", fit["degenerate_directions"][0]["combination"])

    def test_unconstrained_parameters_are_refused(self):
        """F2: with A > 0 and only positive nuclei no term drifts: phi1_gv and R0_mod_gv do not enter the prediction
        and cannot be fitted; fixed, the configuration passes the model checks."""
        import propagation_fit as pf
        spec = self.cholis(heliosphere={PERIOD: dict(HELIO, polarity="pos")})
        for free in (("delta", "phi1_gv"), ("delta", "R0_mod_gv")):
            cfg = self.config(spec, free, CHOLIS_TRUTH, [[0.1] * 3, [1.0] * 3])
            with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "plain"}):
                with self.assertRaises(pf.FitRefused) as ctx:
                    pf.run(cfg, self.work, registry("plain"), max_evaluations=0)
            self.assertEqual(ctx.exception.reason, "modulation-parameter-unconstrained", free)
        cfg = self.config(spec, ("delta",), CHOLIS_TRUTH, [[0.1] * 3, [1.0] * 3])
        with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "plain"}):
            with self.assertRaises(pf.FitRefused) as ctx:
                pf.run(cfg, self.work, registry("plain"), max_evaluations=0)
        self.assertEqual(ctx.exception.reason, "evaluation-budget")   # past the checks
        per = {"by": "fit", "model": "cholis2016-per-period", "heliosphere": {PERIOD: {"polarity": "pos"}},
               "rigidity_side": "toa"}
        fs = pf._fit_side_modulation(per, self.datasets())
        try:
            self.assertEqual(fs.unconstrained, ["R0_mod_gv"])
            self.assertEqual(fs.names(), {f"phi_{PERIOD}_gv", "R0_mod_gv"})   # no drift amplitude for the period
            self.assertEqual(fs.bindings["bc"]["drift_gv"], 0.0)
        finally:
            fs.close()

    def test_nodes_below_r0_are_counted(self):
        """F4: R0 = 3 GV puts the lowest C nodes (about 2.2-3 GV) below R0; the count reaches the validity record."""
        point = dict(CHOLIS_TRUTH, R0_mod_gv=3.0)
        _, _, fs = self.values_at(self.cholis(), point)
        counts = list(fs.below_r0.values())
        self.assertTrue(any(n > 0 for n, _ in counts), counts)
        rec = fs.validity([("SYNTHETIC", point)])["below_R0"]
        self.assertGreater(rec["at_best_fit"][0]["nodes_below_R0"], 0)
        self.assertEqual(rec["rigidity_side"], ["toa"])
        _, _, fs = self.values_at(self.cholis(), CHOLIS_TRUTH)
        self.assertEqual(fs.validity([("SYNTHETIC", CHOLIS_TRUTH)])["below_R0"]["at_best_fit"][0]["nodes_below_R0"], 0)

    def test_corti_flags_the_nuclei(self):
        """F3: energy-dependent-ff on B and C isotopes: every isotope is outside the validated species (protons)."""
        spec = {"by": "fit", "model": "energy-dependent-ff"}
        point = {"delta": 0.5, f"corti_phi_low_{PERIOD}_gv": 0.6, f"corti_phi_high_{PERIOD}_gv": 0.5}
        _, _, fs = self.values_at(spec, point)
        self.assertEqual(fs.validity()["outside_validated_species"]["isotopes"], ["10B", "11B", "12C"])


class ChargeSignRequired(M1Base):
    """M1-6, negative fixtures."""

    def spec(self):
        return {"by": "fit", "model": "cholis2016", "heliosphere": {PERIOD: HELIO}, "bounds": CHOLIS_BOUNDS,
                "rigidity_side": "toa"}

    def test_missing_charge_sign_is_refused(self):
        import propagation_fit as pf
        for signs in ((None, "pos"), (["pos", "pos"], None)):
            cfg = self.config(self.spec(), ("delta",), CHOLIS_TRUTH, [[0.1] * 3, [1.0] * 3], signs=signs)
            calls = []
            with mock.patch.object(pf.Evaluator, "_evaluate", side_effect=lambda *a: calls.append(a)), \
                    mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "plain"}):
                with self.assertRaises(pf.FitRefused) as ctx:
                    pf.run(cfg, self.work, registry("plain"), max_evaluations=10)
            self.assertEqual(ctx.exception.reason, "charge-sign-missing", signs)
            self.assertEqual(calls, [])   # refused before any provider evaluation
        # the same datasets without charge_sign are accepted by a model that is not charge dependent
        cfg = self.config({"by": "fit", "model": "energy-dependent-ff",
                           "bounds": {f"corti_phi_low_{PERIOD}_gv": [0.0, 2.0], f"corti_phi_high_{PERIOD}_gv": [0.0, 2.0]}},
                          ("delta",), {"delta": 0.5, f"corti_phi_low_{PERIOD}_gv": 0.6,
                                       f"corti_phi_high_{PERIOD}_gv": 0.5}, [[0.1] * 3, [1.0] * 3],
                          signs=(None, None))
        with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "plain"}):
            with self.assertRaises(pf.FitRefused) as ctx:   # past the model checks: the budget of 0 evaluations
                pf.run(cfg, self.work, registry("plain"), max_evaluations=0)
        self.assertEqual(ctx.exception.reason, "evaluation-budget")

    def test_a_ratio_with_one_sign_is_refused(self):
        import propagation_fit as pf
        cfg = self.config(self.spec(), ("delta",), CHOLIS_TRUTH, [[0.1] * 3, [1.0] * 3], signs=("pos", "pos"))
        with self.assertRaises(pf.FitInputError) as ctx:   # the G3 rule: one charge_sign per term of a ratio
            pf.run(cfg, self.work, registry("plain"), max_evaluations=0)
        self.assertIn("charge_sign", str(ctx.exception))
        cfg = self.config(self.spec(), ("delta",), CHOLIS_TRUTH, [[0.1] * 3, [1.0] * 3], signs=(["pos"], "pos"))
        with self.assertRaises(pf.FitInputError):
            pf.run(cfg, self.work, registry("plain"), max_evaluations=0)

    def test_model_configuration_is_checked(self):
        import propagation_fit as pf
        base = self.config(self.spec(), ("delta",), CHOLIS_TRUTH, [[0.1] * 3, [1.0] * 3])
        bad = []
        cfg = copy.deepcopy(base)
        del cfg["modulation"]["heliosphere"]
        bad.append((cfg, "modulation.heliosphere"))
        cfg = copy.deepcopy(base)
        cfg["modulation"]["heliosphere"][PERIOD] = {"b_tot_nt": 5.0, "polarity": "neg"}
        bad.append((cfg, "modulation.heliosphere"))
        cfg = copy.deepcopy(base)
        cfg["modulation"]["heliosphere"][PERIOD]["tilt_deg"] = 120.0
        bad.append((cfg, "tilt_deg"))
        cfg = copy.deepcopy(base)
        del cfg["modulation"]["bounds"]["phi1_gv"]
        bad.append((cfg, "modulation.bounds.phi1_gv"))
        cfg = copy.deepcopy(base)
        cfg["modulation"]["bounds"]["R0_mod_gv"] = [0.0, 2.0]
        bad.append((cfg, "R0_mod_gv"))
        cfg = copy.deepcopy(base)
        cfg["modulation"]["by"] = "provider"
        bad.append((cfg, "fit-side model"))
        cfg = copy.deepcopy(base)
        cfg["modulation"]["model"] = "spherical-cow"
        bad.append((cfg, "modulation.model"))
        for cfg, words in bad:
            with self.subTest(words=words):
                with self.assertRaises(pf.FitInputError) as ctx:
                    pf.run(cfg, self.work, registry("plain"), max_evaluations=0)
                self.assertIn(words, str(ctx.exception))


class NamingGate(M1Base):
    """M1-7: the names the fit writes into the parameter_point of its modulated predictions, for every model."""

    SPECS = [
        ({"by": "fit"}, {"delta": 0.5, PHI: 0.7}),
        ({"by": "fit", "model": "energy-dependent-ff"},
         {"delta": 0.5, f"corti_phi_low_{PERIOD}_gv": 0.7, f"corti_phi_high_{PERIOD}_gv": 0.5}),
        ({"by": "fit", "model": "cholis2016", "heliosphere": {PERIOD: HELIO}, "rigidity_side": "toa"},
         CHOLIS_TRUTH),
        ({"by": "fit", "model": "cholis2016-per-period", "heliosphere": {PERIOD: {"polarity": "neg"}},
          "rigidity_side": "lis"},
         {"delta": 0.5, PHI: 0.6, f"cholis_drift_{PERIOD}_pos_gv": 0.2, "R0_mod_gv": 0.5}),
        # SYNTHETIC negative-sign labels, so that the A > 0 period has a drifting term (review F2)
        ({"by": "fit", "model": "cholis2016-per-period", "heliosphere": {PERIOD: {"polarity": "pos"}},
          "rigidity_side": "toa"},
         {"delta": 0.5, PHI: 0.6, f"cholis_drift_{PERIOD}_neg_gv": 0.2, "R0_mod_gv": 0.5}, (["neg", "neg"], "neg")),
    ]

    def gate(self, names):
        from contracts.naming_check import registries, run_check
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "art").mkdir()
            (root / "naming").mkdir()
            (root / "art" / "m1-names.json").write_text(json.dumps(
                {"artifact_type": "prediction", "artifact_id": "m1-names", "status": "synthetic",
                 "extension": {"parameter_point": {n: 1.0 for n in names}}}), encoding="utf-8")
            proc = subprocess.run([sys.executable, "-I", str(PLUGIN / "skills" / "hep-theory" / "scripts" /
                                                             "extract_names.py"), "--surface", "N13", "--root",
                                   str(root), "--out", str(root / "naming" / "inv.json")],
                                  capture_output=True, text=True, timeout=300)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            inv = json.loads((root / "naming" / "inv.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(e["name"] for e in inv["entities"]), sorted(names))
        rules, surfaces = registries()
        rep = run_check([inv], rules=rules, surfaces=surfaces, waivers=[], report_all=True, mode="gate",
                        expect=("N13",), scope={"gate": ["N13"]})
        rep.pop("_judged", None)
        return rep

    def test_every_m1_name_passes_the_gate(self):
        names = set()
        for spec, point, *signs in self.SPECS:
            _, ev, _ = self.values_at(spec, point, datasets=self.datasets(signs=signs[0]) if signs else None)
            for pred, _ in ev.first_predictions.values():
                names.update(pred["parameter_point"])
        names.add("helio_lag_days")   # the lag of the heliospheric inputs (canonical table; the inputs operation)
        self.assertTrue({"phi0_gv", "phi1_gv", "R0_mod_gv", f"corti_phi_low_{PERIOD}_gv",
                         f"cholis_drift_{PERIOD}_pos_gv", f"cholis_drift_{PERIOD}_neg_gv"} <= names, names)
        rep = self.gate(sorted(names))
        self.assertEqual(rep["status"], "pass", [f for f in rep["findings"] if f["severity"] != "info"])
        self.assertEqual(rep["naming"]["counts"]["violated"], 0)
        # the charge sign is a term of its own, never in the period slot (G3 period grammar)
        from core.provider.periods import PHI_NAME, period_label_problem
        for n in names:
            m = PHI_NAME.match(n)
            if m:
                self.assertIsNone(period_label_problem(m.group(1), synthetic=True), n)

    def test_the_gate_catches_a_generic_name(self):
        rep = self.gate(["phi0_gv", "tmp"])
        self.assertNotEqual(rep["naming"]["counts"]["violated"], 0)


if __name__ == "__main__":
    unittest.main()
