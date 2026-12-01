"""propagation_fit.py, cr-flux-fits plan r15 work package G1: fit-side isotopic modulation (P17).

The provider here is the SYNTHETIC isotopic toy of tests/adapters/fixtures/cr_propagation/g1/ (power-law LIS of 10B,
11B and 12C): "plain" has no modulation block, "modulating" is a test double of USINE (a declared modulation block;
with phi in the point it modulates each isotope itself with the force-field function of the plugin's tool). Criteria:
- G1-1 offline analogue: fit-side and provider-side modulation at the same toy point agree within 1e-3 relative in
  every bin (the live USINE comparison is the campaign of g1_fit_side_consistency.py, recorded under
  tests/adapters/fixtures/cr_propagation/g1/);
- G1-2: a top-of-atmosphere prediction on the fit-side path is refused (double-modulation); a provider that declares a
  modulation block still serves fit-side modulation unmodulated (no phi in any request, want isotopic-lis), and a fit
  on that path converges to the truth of a SYNTHETIC Asimov dataset;
- G1-3: a ratio is never modulated directly: a ratio-only provider is refused before any evaluation, every force-field
  call carries the Z and A of an isotope, and the fit-side ratio is the ratio of the modulated isotope sums.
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
G1 = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "g1"
TOY = G1 / "isotopic_toy_provider.py"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-measurement" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

PHI = "phi_2011_2016_gv"
K2_TOLERANCE = 1e-3          # frozen G1-1: the K2 conformance tolerance, relative, every bin
RIGIDITY_EDGES = [3.0, 6.0, 12.0, 30.0]
EKN_EDGES = [0.5, 1.0, 3.0, 10.0]
TRUTH = {"delta": 0.5, PHI: 0.7}


def declaration(kind: str) -> dict:
    name = {"plain": "isotopic-toy-declaration.json", "modulating": "isotopic-toy-modulating-declaration.json"}[kind]
    return json.loads((G1 / name).read_text(encoding="utf-8"))


def registry(kind: str) -> dict:
    from core.provider.registry import REGISTRY_FORMAT
    decl = declaration(kind)
    return {"format": REGISTRY_FORMAT, "providers": [{"declaration": decl, "version": decl["version"],
                                                       "entrypoint_path": str(TOY), "component": "tests",
                                                       "user_supplied": False}]}


def record(values, edges, observable="B/C", axis=("rigidity", "GV"), level="top-of-atmosphere", rel=0.02):
    from contracts import CONTRACTS_VERSION
    ratio = observable == "B/C"
    species = [{"name": "boron", "charge_sign": "pos"}, {"name": "carbon", "charge_sign": "pos"}] if ratio else \
        [{"name": "carbon", "charge_sign": "pos"}]
    unit = "1" if ratio else ("(GV m^2 s sr)^-1" if axis[0] == "rigidity" else "(GeV/n m^2 s sr)^-1")
    obs = {"quantity": "ratio" if ratio else "flux", "process": f"SYNTHETIC {observable}", "species": species,
           "variables": [{"name": axis[0], "unit": axis[1], "edges": edges}],
           "phase_space": {"definition": "SYNTHETIC", "fiducial": False}, "level": level,
           "normalization": {"kind": "exposure", "value": "not-applicable"}, "unit": unit,
           "bin_semantics": "bin-averaged",
           "conventions": {"energy_variable": "the ratio of the bin-integrated fluxes (r3 P2)" if ratio else
                           "bin average of the flux over the bin"}}
    return {"contract_version": CONTRACTS_VERSION, "artifact_id": "g1-synthetic", "artifact_type": "dataset-record",
            "objective": "SYNTHETIC dataset of the G1 tests", "bindings": {"experiments": [], "theory": []},
            "versions": {"plugin": "", "contracts": CONTRACTS_VERSION, "profiles": {}},
            "provenance": {"producer_skill": "hep-statistics", "created": "2026-11-23", "evidence_ids": []},
            "inputs": [], "outputs": [], "status": ["synthetic"], "unresolved_inputs": [],
            "extension": {"dataset_id": "synthetic:g1", "source_evidence_ids": [], "observable": obs,
                          "data": {"edges": edges, "values": [float(v) for v in values], "unit": unit,
                                   "uncertainties": [{"name": "statistical", "kind": "statistical",
                                                      "correlation": "uncorrelated",
                                                      "values": [rel * float(v) for v in values]}]},
                          "covariance": {"status": "present"}, "status": "synthetic"}}


def observable(obs_id, axis, edges):
    unit = "GV" if axis == "rigidity" else "GeV/n"
    return {"id": obs_id, "axis": axis, "unit": unit, "bins": [[a, b] for a, b in zip(edges, edges[1:])]}


class StubRunner:
    """A runner double returning one prepared result (to reach checks the core runner would also make)."""

    def __init__(self, result):
        self.result, self.stats, self.requests = result, {"points_sent": 0}, []

    def evaluate(self, request):
        self.requests.append(copy.deepcopy(request))
        self.stats["points_sent"] += 1
        return {"status": "ok", "results": [copy.deepcopy(self.result)]}


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class FitSideModulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.tmp.name)
        cls.env = mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "modulating"})
        cls.env.start()
        cls.toa = cls.provider_side(TRUTH)

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.tmp.cleanup()

    @classmethod
    def provider_side(cls, point, kind="modulating"):
        """The toy's own predictions at point (top-of-atmosphere when the point carries phi)."""
        from core.provider.runner import ProviderRunner
        decl = declaration(kind)
        req = {"protocol": "cr-provider/1", "provider": decl["id"], "provider_version": decl["version"],
               "points": [dict(point)], "observables": [observable("B/C", "rigidity", RIGIDITY_EDGES),
                                                         observable("C", "ekn", EKN_EDGES)],
               "want": ["lis"], "seed": None}
        with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": kind}):
            with ProviderRunner(registry(kind), session="serve") as runner:
                resp = runner.evaluate(req)
        assert resp["status"] == "ok", resp
        return [p["values"]["values"] for p in resp["results"][0]["predictions"]]

    def datasets(self, period="2011_2016"):
        import propagation_fit as pf
        return [pf.Dataset("bc", record(self.toa[0], RIGIDITY_EDGES), "B/C", self.work, period),
                pf.Dataset("c", record(self.toa[1], EKN_EDGES, "C", ("kinetic_energy_per_nucleon", "GeV/n")), "C",
                           self.work, period)]

    def fit_side_values(self, point, kind="modulating", spy=None, again=None):
        """Fit-side values at point through the Evaluator and the toy; again: a second point evaluated with the same
        runner, whose values are returned in place of the first's."""
        import propagation_fit as pf
        from core.provider.runner import ProviderRunner
        decl = declaration(kind)
        ds = self.datasets()
        fs = pf.FitSideModulation({d.name: PHI for d in ds})
        try:
            with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": kind}), \
                    ProviderRunner(registry(kind), session="serve") as runner:
                ev = pf.Evaluator(runner, decl["id"], decl["version"], ds, {}, 10, decomposable=False, fit_side=fs)
                if spy is not None:
                    with mock.patch.object(pf.FitSideModulation, "_force_field_nodes", autospec=True, side_effect=spy):
                        comps = ev.components(point)
                else:
                    comps = ev.components(point)
                if again is not None:
                    ev.sent_before_again = ev.points_sent
                    comps = ev.components(again)
            return {k: v[0] for k, v in comps.items()}, ev, fs
        finally:
            fs.close()

    # ------------------------------------------------------------------ G1-1 (offline analogue)
    def test_fit_side_equals_provider_side(self):
        values, ev, fs = self.fit_side_values(TRUTH)
        for name, toa in (("bc", self.toa[0]), ("c", self.toa[1])):
            dev = np.max(np.abs(values[name] / np.asarray(toa) - 1.0))
            self.assertLessEqual(dev, K2_TOLERANCE, name)
            self.assertLess(dev, 1e-9, name)   # the same function on the same nodes: equal to rounding
        self.assertGreater(fs.tool_calls, 0)
        self.assertLessEqual(max(fs.lis_check.values()), 1e-9)

    # ------------------------------------------------------------------ G1-2
    def test_requests_carry_no_modulation_parameter(self):
        """USINE's double: a declared modulation block, yet fit-side the request has no phi and wants isotopic-lis."""
        import propagation_fit as pf
        values, ev, fs = self.fit_side_values(TRUTH, again={"delta": 0.5, PHI: 0.4})
        self.assertTrue(ev.records)
        for rec in ev.records:
            self.assertNotIn(PHI, rec["point"])
        pred, _ = ev.first_predictions["bc"]
        self.assertEqual(pred["observable"]["level"], "top-of-atmosphere")
        self.assertEqual(pred["parameter_point"][PHI], TRUTH[PHI])
        # the same provider point at another phi is modulated again from the same LIS: no new provider evaluation
        self.assertEqual(ev.points_sent, ev.sent_before_again)
        self.assertEqual(len(ev.records), 2)   # one provider result per dataset, at the first point only
        self.assertTrue(np.all(values["bc"] != np.asarray(self.toa[0])))
        self.assertEqual(pf.ISOTOPIC_LIS_WANT, "isotopic-lis")

    def test_top_of_atmosphere_prediction_is_double_modulation(self):
        import propagation_fit as pf
        from core.provider.runner import ProviderRunner
        decl = declaration("modulating")
        req = {"protocol": "cr-provider/1", "provider": decl["id"], "provider_version": decl["version"],
               "points": [{"delta": 0.5}], "observables": [observable("B/C", "rigidity", RIGIDITY_EDGES)],
               "want": ["lis", "isotopic-lis"], "seed": None}
        with ProviderRunner(registry("modulating"), session="serve") as runner:
            good = runner.evaluate(req)["results"][0]
        bad = copy.deepcopy(good)
        bad["predictions"][0]["observable"]["level"] = "top-of-atmosphere"
        ds = self.datasets()[:1]
        fs = pf.FitSideModulation({"bc": PHI})
        try:
            ev = pf.Evaluator(StubRunner(bad), decl["id"], decl["version"], ds, {}, 10, decomposable=False,
                              fit_side=fs)
            with self.assertRaises(pf.FitRefused) as ctx:
                ev.components(TRUTH)
            self.assertEqual(ctx.exception.reason, "double-modulation")
            missing = copy.deepcopy(good)
            missing.pop("isotopic_lis")
            ev = pf.Evaluator(StubRunner(missing), decl["id"], decl["version"], ds, {}, 10, decomposable=False,
                              fit_side=fs)
            with self.assertRaises(pf.FitRefused) as ctx:   # the stop rule: never a fall-back to provider-side
                ev.components(TRUTH)
            self.assertEqual(ctx.exception.reason, "modulation-needs-isotopic-lis")
        finally:
            fs.close()
        # the provider-side path keeps refusing a top-of-atmosphere prediction it did not ask for
        with self.assertRaises(pf.FitRefused) as ctx:
            pf._refuse_double_modulation(ds, {"bc": (bad["predictions"][0], [])}, False, decl["id"])
        self.assertEqual(ctx.exception.reason, "double-modulation")

    def config(self, by="fit", free=("delta", PHI), **extra):
        cfg = {"provider": {"id": "g1-isotopic-toy-modulating", "version": "1.0.0"},
               "datasets": [{"name": "bc", "measurement": record(self.toa[0], RIGIDITY_EDGES), "observable": "B/C",
                             "period": "2011_2016"},
                            {"name": "c", "measurement": record(self.toa[1], EKN_EDGES, "C",
                                                                ("kinetic_energy_per_nucleon", "GeV/n")),
                             "observable": "C", "period": "2011_2016"}],
               "parameters": {n: {"start": {"delta": 0.45, PHI: 0.6}[n]} for n in free},
               "fixed": {n: TRUTH[n] for n in TRUTH if n not in free},
               "gate_plan": {"mappings": [{"field": f, "action": "equivalent",
                                           "justification": "SYNTHETIC data generated by the toy itself"}
                                          for f in ("process", "phase_space")]}}
        if by is not None:
            cfg["modulation"] = {"by": by}
        cfg.update(extra)
        return cfg

    def test_fit_side_fit_on_a_modulating_provider(self):
        """Positive G1-2: the fit modulates fit-side and recovers the Asimov truth; no request carried phi."""
        import propagation_fit as pf
        res = pf.run(self.config(), self.work, registry("modulating"), max_evaluations=200)
        self.assertEqual(res["status"], "ok", res.get("reason"))
        self.assertEqual(res["modulation"]["by"], "fit")
        self.assertEqual(res["modulation"]["bounds_gv"], {PHI: [0.2, 1.2]})
        self.assertGreater(res["modulation"]["tool_calls"], 0)
        fit = res["fits"][0]
        self.assertEqual(fit["convergence"]["status"], "converged")
        for p in fit["parameters"]:   # linear axes: the coordinate is the value
            self.assertLessEqual(abs(p["best_fit_coordinate"] - TRUTH[p["name"]]) / p["sigma_coordinate"], 0.01, p)
        self.assertTrue(all(g["comparable"] for g in res["gate"]))
        for rec in res["provider_evaluations"]["records"]:
            self.assertNotIn(PHI, rec["point"])

    def test_default_path_is_unchanged(self):
        """Without modulation.by a provider whose block covers the period keeps modulating (as before G1)."""
        import propagation_fit as pf
        res = pf.run(self.config(by=None, free=("delta",)), self.work, registry("modulating"), max_evaluations=50)
        self.assertEqual(res["status"], "ok", res.get("reason"))
        self.assertEqual(res["modulation"]["by"], "provider")
        self.assertTrue(all(PHI in r["point"] for r in res["provider_evaluations"]["records"]))

    def test_fit_side_bounds(self):
        import propagation_fit as pf
        cfg = self.config(free=("delta",))
        cfg["provider"]["id"] = "g1-isotopic-toy"
        with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "plain"}):
            with self.assertRaises(pf.FitInputError) as ctx:   # the plain toy declares no range for phi
                pf.run(cfg, self.work, registry("plain"), max_evaluations=0)
            self.assertIn(f"modulation.bounds.{PHI}", str(ctx.exception))
            cfg["modulation"]["bounds"] = {PHI: [0.0, 2.0]}
            with self.assertRaises(pf.FitRefused) as ctx:   # past the path choice: the budget of 0 evaluations
                pf.run(cfg, self.work, registry("plain"), max_evaluations=0)
            self.assertEqual(ctx.exception.reason, "evaluation-budget")
        cfg = self.config(free=("delta",))
        cfg["modulation"]["bounds"] = {PHI: [0.0, 2.0]}   # beyond the provider's declared [0.2, 1.2]
        with self.assertRaises(pf.FitInputError):
            pf.run(cfg, self.work, registry("modulating"), max_evaluations=0)
        with self.assertRaises(pf.FitInputError):
            pf.run(self.config(by="sideways"), self.work, registry("modulating"), max_evaluations=0)

    def test_nuisances_refused_fit_side(self):
        import propagation_fit as pf
        cfg = self.config(free=("delta",), nuisances=[{"name": "n", "kind": "production-norm", "channel": "C->B",
                                                       "prior_sigma": 0.1}])
        with self.assertRaises(pf.FitRefused) as ctx:
            pf.run(cfg, self.work, registry("modulating"), max_evaluations=0)
        self.assertEqual(ctx.exception.reason, "not-decomposable")

    def test_tables_not_behind_the_prediction(self):
        import propagation_fit as pf
        with mock.patch.dict(os.environ, {"G1_TOY_MODE": "scaled-isotopes"}):
            with self.assertRaises(pf.FitRefused) as ctx:
                self.fit_side_values(TRUTH)
        self.assertEqual(ctx.exception.reason, "isotopic-lis-inconsistent")

    def test_no_extrapolation(self):
        import propagation_fit as pf
        fs = pf.FitSideModulation({})
        try:
            iso = {"charge": 6, "mass_number": 12, "ekn": [1.0, 2.0, 4.0], "flux": [1.0, 0.2, 0.04]}
            with self.assertRaises(pf.FitRefused) as ctx:
                fs.toa_table("12C", iso, 1.2, 1.0, 3.9)   # needs the LIS up to 4.5 GeV/n
            self.assertEqual(ctx.exception.reason, "isotopic-lis-range")
            self.assertEqual(fs.tool_calls, 0)
            self.assertEqual(fs.toa_table("12C", iso, 0.0, 1.0, 4.0), (iso["ekn"], iso["flux"]))
        finally:
            fs.close()

    # ------------------------------------------------------------------ G1-3 a ratio is never modulated
    def test_ratio_only_provider_is_refused(self):
        """The closed form returns ratios only (no isotopic-lis): refused before any provider evaluation."""
        import propagation_fit as pf
        reg = self.work / "registry.json"
        if not reg.exists():
            proc = subprocess.run([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--write",
                                   str(reg)], capture_output=True, text=True, timeout=300)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        rec = record(self.toa[0], RIGIDITY_EDGES)
        cfg = {"provider": {"id": "cr-secondary-ratio-closed-form", "version": "0.1.0"},
               "datasets": [{"name": "bc", "measurement": rec, "observable": "B/C", "period": "2011_2016"}],
               "parameters": {"delta": {"start": 0.5}}, "fixed": {"D0_cm2_s": 3e28, "L_kpc": 4.0, PHI: 0.7},
               "modulation": {"by": "fit", "bounds": {PHI: [0.0, 2.0]}}}
        calls = []
        with mock.patch.object(pf.Evaluator, "_evaluate", side_effect=lambda *a: calls.append(a)):
            with self.assertRaises(pf.FitRefused) as ctx:
                pf.run(cfg, self.work, json.loads(reg.read_text()), max_evaluations=10)
        self.assertEqual(ctx.exception.reason, "modulation-needs-isotopic-lis")
        self.assertIn("isotopic-lis", str(ctx.exception))
        self.assertEqual(calls, [])

    def test_force_field_acts_on_isotopes_only(self):
        """Every force-field call carries an isotope's Z and A; the ratio is the ratio of the modulated sums, which
        differs from modulating the LIS ratio as one species."""
        import propagation_fit as pf
        from solar_modulation_force_field import force_field
        from core.constants.physical import nuclear_mass_gev
        seen = []
        real = pf.FitSideModulation._force_field_nodes   # batched per table since N2 (escalation 65)

        def spy(self_, nodes, table, z, a, phi):
            seen.append((z, a))
            return real(self_, nodes, table, z, a, phi)
        values, ev, fs = self.fit_side_values(TRUTH, spy=spy)
        self.assertEqual(set(seen), {(5, 10), (5, 11), (6, 12)})

        def exact(nuc, z, a, r_lo, r_hi):   # the modulated isotope integrated by quadrature, independent of the fit
            from scipy.integrate import quad
            lo, hi = (pf.FitSideModulation.ekn_edges("rigidity", [r_lo, r_hi], z, a))
            amp, sec = {"10B": (300.0, True), "11B": (700.0, True), "12C": (1e4, False)}[nuc]

            def toa(e):
                return force_field(e, "Ek_per_nucleon", nuclear_mass_gev(z, a), z, TRUTH[PHI], "modulate",
                                   lis=lambda x: amp * x ** -(2.7 + (TRUTH["delta"] if sec else 0.0)),
                                   mass_number=a)["flux_toa"]
            return quad(toa, lo, hi, epsrel=1e-10)[0]
        pairs = list(zip(RIGIDITY_EDGES, RIGIDITY_EDGES[1:]))
        ratio = [(exact("10B", 5, 10, *b) + exact("11B", 5, 11, *b)) / exact("12C", 6, 12, *b) for b in pairs]
        # the nodes are 20 per decade, so the power-law interpolation of a modulated spectrum is not exact
        np.testing.assert_allclose(values["bc"], ratio, rtol=2e-3)
        lis_ratio = self.provider_side({"delta": 0.5}, "plain")[0]
        carbon_factor = []
        for lo, hi in pairs:   # the ratio modulated as one species (carbon's Z and A): wrong, and visibly different
            e = pf.FitSideModulation.ekn_edges("rigidity", [math.sqrt(lo * hi)], 6, 12)[0]
            f = force_field(e, "Ek_per_nucleon", nuclear_mass_gev(6, 12), 6, TRUTH[PHI], "modulate",
                            lis=lambda x: x ** -2.7, mass_number=12)
            carbon_factor.append(f["flux_toa"] / e ** -2.7)
        wrong = np.asarray(lis_ratio) * np.asarray(carbon_factor)
        self.assertGreater(np.max(np.abs(np.asarray(values["bc"]) / wrong - 1.0)), 1e-2)


FAKE_USINE = """#!{python}
# Offline stand-in for the usine executable (as tests/adapters/test_cr_propagation.FAKE_USINE): copies the recorded
# tables of one run into the output folder named on the command line; it computes nothing.
import shutil, sys
from pathlib import Path
src = Path({src!r})
out = Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
for path in src.iterdir():
    shutil.copyfile(path, out / path.name)
sys.exit(1)
"""


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class UsineFitSideOffline(unittest.TestCase):
    """The real USINE provider through the fit-side path, with the stand-in executable replaying the recorded
    d1-isotopic tables (no USINE run): the request carries no phi and wants isotopic-lis although USINE declares a
    modulation block (G1-2 positive), the fit's unmodulated sums of the isotopic tables equal USINE's own ratios to
    rounding (the same quantity is formed: bin integrals of the summed isotopes, P2, P3), and the modulated ratio is
    formed from the modulated isotopes (G1-3)."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        fake = Path(self._td.name) / "bin" / "usine"
        fake.parent.mkdir()
        src = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "usine" / "outputs" / "d1-isotopic"
        fake.write_text(FAKE_USINE.format(python=sys.executable, src=str(src)))
        fake.chmod(0o755)
        # the stand-in replays tables only (no plot macros): the table reading of provider usine (F1C, HEP_USINE_READ)
        self._env = mock.patch.dict(os.environ, {"HEP_USINE_BIN": str(fake), "HEP_USINE_DATA": self._td.name,
                                                 "HEP_USINE_READ": "table"})
        self._env.start()
        os.environ.pop("HEP_USINE_RUN_DIR", None)
        reg = Path(self._td.name) / "registry.json"
        proc = subprocess.run([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--write", str(reg)],
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.registry = json.loads(reg.read_text())

    def tearDown(self):
        self._env.stop()
        self._td.cleanup()

    def test_usine_serves_fit_side_unmodulated(self):
        import propagation_fit as pf
        from core.provider.registry import parse_registry
        from core.provider.runner import ProviderRunner
        entry = parse_registry(self.registry)["usine"]
        self.assertIn(PHI, entry.declaration["modulation"]["parameters"])
        bc = [2.0, 20.0, 200.0]
        be = [0.1, 1.0, 10.0]
        ds = [pf.Dataset("bc", record([0.2, 0.1], bc), "B/C", Path(self._td.name), "2011_2016"),
              pf.Dataset("be", record([0.5, 0.3], be, "10Be/9Be", ("kinetic_energy_per_nucleon", "GeV/n")),
                         "10Be/9Be", Path(self._td.name), "2011_2016")]
        fs = pf.FitSideModulation({d.name: PHI for d in ds})
        seen = []
        real = pf.FitSideModulation._force_field_nodes   # batched per table since N2 (escalation 65)

        def spy(self_, nodes, table, z, a, phi):
            seen.append((z, a))
            return real(self_, nodes, table, z, a, phi)
        try:
            with ProviderRunner(self.registry, session="serve") as runner:
                ev = pf.Evaluator(runner, "usine", entry.version, ds, {}, 10, decomposable=False, per_point=True,
                                  fit_side=fs)
                point = {"D0_cm2_s": 3.0e28, "delta": 0.5, "L_kpc": 4.0, PHI: 0.7}
                with mock.patch.object(pf.FitSideModulation, "_force_field_nodes", autospec=True, side_effect=spy):
                    toa = ev.components(point)
                lis = ev.components(dict(point, **{PHI: 0.0}))
        finally:
            fs.close()
        self.assertEqual(len(ev.records), 1)   # one USINE run (replayed) for both observables and both phi
        self.assertNotIn(PHI, ev.records[0]["point"])
        self.assertLess(max(fs.lis_check.values()), 1e-12)
        self.assertTrue({(5, 10), (5, 11), (6, 12), (4, 10), (4, 9)} <= set(seen))
        for name in ("bc", "be"):
            self.assertTrue(np.all(np.abs(toa[name][0] / lis[name][0] - 1.0) > 1e-3), name)
        self.assertEqual(ev.first_predictions["bc"][0]["observable"]["level"], "top-of-atmosphere")


class UsineFitSideRecord(unittest.TestCase):
    """G1-1 (live, recorded): the USINE campaigns of g1_fit_side_consistency.py, cases 0-2, read offline. Fit-side and
    provider-side modulation at the same USINE point differ by at most 1e-3 relative in every bin (the K2
    conformance tolerance); the provider-side values are top-of-atmosphere, the fit-side request carried no phi, and
    the unmodulated sums of the isotopic tables equal USINE's own ratios."""

    RECORD = G1 / "usine-fit-side-consistency.json"

    def test_every_bin_within_the_k2_tolerance(self):
        import g1_fit_side_consistency as study
        doc = json.loads(self.RECORD.read_text(encoding="utf-8"))
        self.assertEqual(doc["tolerance"], K2_TOLERANCE)
        self.assertEqual(study.TOLERANCE, K2_TOLERANCE)
        self.assertEqual([c["case"] for c in doc["cases"]], list(range(len(study.CASES))))
        for case in doc["cases"]:
            with self.subTest(case=case["case"]):
                self.assertEqual(case["point"], study.CASES[case["case"]])
                self.assertEqual(case["status"], "passed")
                self.assertEqual(case["campaign"]["tool_exit_status"], 0)
                self.assertTrue(case["campaign"]["usine_prefix_unchanged"])
                n_bins = sum(len(edges) - 1 for _, _, edges in study.OBSERVABLES)
                self.assertEqual(len(case["bins"]), n_bins)
                worst = 0.0
                for row in case["bins"]:
                    dev = abs(row["fit_side"] / row["provider_side"] - 1.0)
                    self.assertLessEqual(dev, K2_TOLERANCE, row)
                    worst = max(worst, dev)
                self.assertAlmostEqual(worst, case["max_relative_difference"], delta=1e-15)
                self.assertEqual(set(case["provider_side_levels"].values()), {"top-of-atmosphere"})
                self.assertIn(PHI, case["provider_side_evaluation"]["point"])
                for rec in case["fit_side_evaluations"]:
                    self.assertNotIn(PHI, rec["point"])
                self.assertLess(max(case["fit_side"]["isotopic_lis_check"].values()), 1e-12)
                self.assertGreater(case["fit_side"]["tool_calls"], 0)


if __name__ == "__main__":
    unittest.main()
