"""T-HADBENCH: the hadronic-response benchmark of skills/hep-detector/scripts/geant4_benchmarks.py (setup-matched), the
longitudinal-profile depth origin, and the input-label rule of the script's outputs.

Every Geant4 input here is SYNTHETIC (per-event CSVs and simulation-summary/1 files built in the test, run records
with an effective-config tree written in the test); no live Geant4 run is compared, so nothing here is validation
evidence for a physics list. Oracles never import the module under test for an expected value:
- published parametrisations transcribed with their locators: linear/1 <E_vis> = u + v E for pi+ in the W-AHCAL,
  u = 3.95 +- 3.16 MIP, v = 25.56 +- 0.61 MIP/GeV against the available energy (arXiv:1311.3505 Table 4, PDF p. 26),
  pi available energy the total energy sqrt(p^2 + m^2) (eq. 7.2, PDF p. 17); power-law/1 E_reco/E = 1 - a E^(m-1)
  (arXiv:1412.2653 eq. 3.4, PDF p. 13) for protons, m = 0.88 +- 0.04, a = 0.28 +- 0.05 (Table 2, PDF p. 15), proton
  available energy the kinetic energy (eq. 3.2), EM scale 0.0236 +- 0.0002 GeV/MIP (sec. 3.2, PDF p. 12); the
  reference uncertainty propagated without correlation, written out here;
- estimator closure: the gauss-2rms/1 core mean of a pure Gaussian sample equals its sample mean within the SE, and
  a low tail moves the plain mean, not the core mean;
- the declared-size/1 control model in closed form: with one material for the active and absorber volumes the
  stopping power cancels, so the expected shift is (t_A + t_P) / (t_A + (1 + d) t_P) - 1;
- the W-AHCAL fit range 3-10 GeV/c is a beam momentum (arXiv:1311.3505 sec. 7, PDF p. 15), compared as such
  (published.range_quantity beam-momentum), while the fit's abscissa is the available energy;
- the tolerance is the sum of its reported parts (published + systematic + EM scale x response + k x hypot(MC SE,
  MIP-unit SE x response), the response in units of the reference), written out here, and the MIP-unit part
  equals the MIP unit's own reported SE / value.
Tolerances are fixed here before the first run. Every subprocess call has a timeout.
Session T-HADBENCH-4 adds: validation evidence blocked by synthetic, asimov or failed labels; a failed run labelled
failed; strict JSON (non-finite and nonsensical numbers refused, nothing written); the atomic --out write under a
1 KiB file-size limit; every target slab classified, absorber changes compared with each other and actives unchanged
in a control; the MIP summary tied to its run record; no upgrading label printed on a rejection.
Session T-HADBENCH-5 adds: a non-finite CSV value, a NaN in a run record and a boolean energy refused; one MIP unit
shared by two sections added linearly (fully correlated), distinct units in quadrature.
Session T-LBL-HADBENCH-2 adds (H/3): one MIP summary file named by two paths is one unit (linear); a boolean or
non-finite thickness_mm in a volume entry is refused without controls too; a control that changes an active volume
names that reason in its gap, not an oversized declaration.
Session G-LBL-MINOR adds: the thickness guard of bench_ms_reference (a boolean, non-finite, non-positive, too large,
non-numeric or missing thickness_mm refused; 0.3, 1 and 1e4 mm evaluated)."""
import hashlib
import json
import os
import resource
import signal
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "geant4_benchmarks.py"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(SCRIPT.parent))
import geant4_benchmarks as G  # noqa: E402  (only for the estimator closure and the control model's structure)
from contracts.validate import geant4_configuration  # noqa: E402  (the target hash the measurement would carry)
from core.simulation import summary as S  # noqa: E402

M_PI = 139.57039  # MeV, PDG; arXiv:1311.3505 sec. 7 uses 139.57 MeV
K = 16
MIP_MEV = 0.8  # SYNTHETIC: most probable muon deposit in one scintillator layer


def h(x: float) -> str:
    return float(x).hex()


def material(name, density, z=26.0, a=55.845):
    return {"name": name, "density_g_cm3": h(density), "state": "solid", "temperature_K": h(293.15),
            "pressure_Pa": h(101325.0), "mean_excitation_energy_eV": h(286.0),
            "elements": [{"symbol": "X", "z": h(z), "a_g_mole": h(a), "mass_fraction": h(1.0)}]}


def record(abs_density=7.874, scint_density=1.06, status=None, abs_mm=20.0, scint_mm=5.0, layers=4,
           abs2_density=None, abs2_mm=3.0):
    """A SYNTHETIC run record: `layers` sampling layers (absorber Abs, with abs2_density a second absorber Abs2 of
    material Pb behind it, then active Scint) in a vacuum world, as the effective-config tree a g4sim probe records."""
    lvs = [{"id": 0, "name": "World", "solid": {"type": "G4Box", "parameters": {
        "half_x_mm": h(500.0), "half_y_mm": h(500.0), "half_z_mm": h(500.0)}}, "material": "Vac", "field": None},
        {"id": 1, "name": "Abs", "solid": {"type": "G4Box", "parameters": {
            "half_x_mm": h(abs_mm / 2), "half_y_mm": h(100.0), "half_z_mm": h(100.0)}}, "material": "Fe", "field": None},
        {"id": 2, "name": "Scint", "solid": {"type": "G4Box", "parameters": {
            "half_x_mm": h(scint_mm / 2), "half_y_mm": h(100.0), "half_z_mm": h(100.0)}}, "material": "PS",
         "field": None}]
    stack = [(1, abs_mm), (2, scint_mm)]
    mats = [material("Vac", 1e-25), material("Fe", abs_density), material("PS", scint_density, z=3.5, a=6.5)]
    if abs2_density is not None:
        lvs.append({"id": 3, "name": "Abs2", "solid": {"type": "G4Box", "parameters": {
            "half_x_mm": h(abs2_mm / 2), "half_y_mm": h(100.0), "half_z_mm": h(100.0)}}, "material": "Pb",
            "field": None})
        stack = [(1, abs_mm), (3, abs2_mm), (2, scint_mm)]
        mats.append(material("Pb", abs2_density, z=82.0, a=207.2))
    pls = [{"name": "World", "copy_number": 0, "logical": 0, "mother_logical": None, "translation_mm": [h(0.0)] * 3,
            "rotation": None, "kind": "placement"}]
    x = 0.0
    for k in range(layers):
        for lv, t in stack:
            pls.append({"name": lvs[lv]["name"], "copy_number": k, "logical": lv, "mother_logical": 0,
                        "translation_mm": [h(x + t / 2), h(0.0), h(0.0)], "rotation": None, "kind": "placement"})
            x += t
    tree = {"logical_volumes": lvs, "placements": pls, "global_field": None, "materials": mats}
    doc = {"artifact_type": "computational-run", "artifact_id": "run",
           "extension": {"simulation": {"effective_config": {"recorded": True, "geometry": {"tree": tree}}}}}
    if status is not None:
        doc["status"] = status
    return doc


def study_material(name, density, z_over_a, i_ev, st):
    return {"name": name, "density_g_cm3": density, "z_over_a": z_over_a, "mean_excitation_eV": i_ev,
            "sternheimer": dict(zip(("a", "k", "x0", "x1", "Cbar", "delta0"), st)), "reference_origin": "independent",
            "reference_source": "SYNTHETIC test material (values for the test only)"}


STUDY = {"schema": "geant4-study-spec/1", "materials": [
    study_material("Fe_study", 7.874, 0.46557, 286.0, (0.1468, 2.9632, -0.0012, 3.1531, 4.2911, 0.12)),
    study_material("Scint_study", 1.06, 0.53768, 68.7, (0.1645, 3.2224, 0.1647, 2.5031, 3.2999, 0.0)),
    study_material("Pb_study", 11.35, 0.39575, 823.0, (0.0936, 3.1608, 0.3776, 3.8073, 6.2018, 0.14))]}
ABSORBER = [{"volume": "Abs", "material": "Fe_study", "thickness_mm": 20.0}]
ABSORBER2 = {"volume": "Abs2", "material": "Pb_study", "thickness_mm": 3.0}
ACTIVE = [{"volume": "Scint", "material": "Scint_study", "thickness_mm": 5.0}]


def _refuse_constant(c):
    raise ValueError(f"non-strict JSON constant {c}")


def run(*args, preexec_fn=None):
    """The script's exit code and its stdout, parsed as strict JSON (NaN or Infinity fail the test)."""
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                       timeout=600, preexec_fn=preexec_fn)
    return p.returncode, json.loads(p.stdout, parse_constant=_refuse_constant)


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class _Fixture(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.d = Path(self._t.name)
        self.write("study.json", STUDY)
        self.write("run.json", record())
        self.write("mip-run.json", record())
        self.mip_summary()
        self.measured = geant4_configuration(record()["extension"]["simulation"], ["Abs", "Scint"], "tree-v1")

    def tearDown(self):
        self._t.cleanup()

    def write(self, name, doc):
        (self.d / name).write_text(json.dumps(doc), encoding="utf-8")
        return name

    def mip_summary(self, name="mip.json", n=20000, seed=7, tie="mip-run.json"):
        """A SYNTHETIC muon summary tied (run.run_record.sha256) to the run record file `tie` (None: untied)."""
        rng = random.Random(seed)
        rows = [{"event": i, "edep_Scint_MeV": rng.gauss(MIP_MEV, 0.1)} for i in range(n)]
        decl = [{"name": "mip_layer", "source_column": "edep_Scint_MeV", "bins": {"lo": 0.0, "hi": 2.0, "width": 0.01}}]
        run_info = {"run_record": {"artifact_id": "run", "sha256": sha256(self.d / tie)}} if tie else None
        self.write(name, S.build(rows, decl, n // K, K, run=run_info))

    def events(self, name, mean_mip, n=3200, seed=1, header=(), sd=0.1, tail=0.0):
        """Per-event CSV: the scintillator deposit of an event whose visible energy is mean_mip MIP (10 % spread);
        a fraction `tail` of events at a third of it (a low tail)."""
        rng = random.Random(seed)
        lines = ["# SIMULATION", *header, "event,edep_Scint_MeV"]
        for i in range(n):
            x = mean_mip * rng.gauss(1, sd)
            if tail and rng.random() < tail:
                x /= 3
            lines.append(f"{i},{x * MIP_MEV!r}")
        (self.d / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        return name

    def linear(self, csv="pi.csv", **over):
        b = {"benchmark": "hadronic-response", "csv": csv, "run_record": "run.json", "particle": "pi+",
             "energy_MeV": 6000.0 - M_PI, "target_slabs": ["Abs", "Scint"], "estimator": "mean",
             "sections": [{"name": "hcal", "columns": ["edep_Scint_MeV"],
                           "mip": {"summary": "mip.json", "observable": "mip_layer", "run_record": "mip-run.json"}}],
             "published": {"form": "linear/1", "u": [3.95, 3.16], "v": [25.56, 0.61],
                           "energy_scale": "available-energy", "range_GeV": [3.0, 10.0],
                           "range_quantity": "beam-momentum",
                           "source": "arXiv:1311.3505 Table 4, PDF p. 26; range 3-10 GeV/c sec. 7, PDF p. 15 "
                                     "(transcribed for the test)"},
             "systematic_relative": 0.01, "tolerance": {"k_sigma": 3},
             "cell_threshold_mip": 0.5, "event_selection": "SYNTHETIC: none",
             "measured_configuration": {"target_geometry_sha256": self.measured["target_geometry_sha256"],
                                        "hash_scheme": "tree-v1"},
             "absorber_volumes": ABSORBER, "active_volumes": ACTIVE}
        b.update(over)
        return b

    def config(self, benches, name="cfg.json"):
        return self.d / self.write(name, {"schema": "geant4-benchmarks/1", "study_spec": "study.json",
                                          "benchmarks": benches})


# the linear/1 oracle at E = 6 GeV (arXiv:1311.3505 Table 4): 3.95 + 25.56 x 6 MIP, uncertainty without correlation
REF_LINEAR = 3.95 + 25.56 * 6.0
REF_LINEAR_UNCERTAINTY = math.hypot(3.16, 6.0 * 0.61)


class PublishedOracles(_Fixture):
    def test_linear_reference_value_and_pass(self):
        code, out = run("run", "--config", self.config([self.linear(self.events("pi.csv", REF_LINEAR))]))
        r = out["benchmarks"][0]
        self.assertEqual((code, r["grade"], r["verdict"]), (0, "setup-matched", "pass"), out)
        self.assertAlmostEqual(r["energy_scale"]["value_GeV"], 6.0, delta=1e-6)
        self.assertAlmostEqual(r["reference_value"], REF_LINEAR, delta=1e-4)
        self.assertAlmostEqual(r["reference_se"], REF_LINEAR_UNCERTAINTY, delta=1e-4)
        parts = r["tolerance"]["parts"]
        self.assertAlmostEqual(parts["published_uncertainty"], REF_LINEAR_UNCERTAINTY / REF_LINEAR, delta=1e-6)
        self.assertEqual(parts["systematic"], 0.01)
        self.assertAlmostEqual(r["mip_unit"][0]["mip_MeV"], MIP_MEV, delta=0.01)
        self.assertEqual(r["scope"]["target_geometry_sha256"], self.measured["target_geometry_sha256"])
        self.assertIn("cell_threshold_mip", r["conventions_unchecked"])

    def test_power_law_proton_reference(self):
        """power-law/1 for protons at a kinetic (available) energy of 30 GeV (arXiv:1412.2653 eqs. 3.2, 3.4, Table 2);
        E_reco = 0.0236 GeV/MIP x E_vis."""
        e = 30.0
        ref = 1 - 0.28 * e ** (0.88 - 1)
        ref_se = math.hypot(e ** (0.88 - 1) * 0.05, 0.28 * e ** (0.88 - 1) * math.log(e) * 0.04)
        csv = self.events("p.csv", ref * e / 0.0236)
        sec = dict(self.linear()["sections"][0], gev_per_mip=[0.0236, 0.0002])
        b = self.linear(csv, particle="proton", energy_MeV=30000.0, sections=[sec],
                        published={"form": "power-law/1", "m": [0.88, 0.04], "a": [0.28, 0.05],
                                   "energy_scale": "available-energy", "range_GeV": [10.0, 80.0],
                                   "source": "arXiv:1412.2653 Table 2, PDF p. 15 (transcribed for the test)"})
        code, out = run("run", "--config", self.config([b]))
        r = out["benchmarks"][0]
        self.assertEqual((code, r["verdict"]), (0, "pass"), out)
        self.assertAlmostEqual(r["energy_scale"]["value_GeV"], 30.0, delta=1e-9)
        self.assertAlmostEqual(r["reference_value"], ref, delta=1e-9)
        self.assertAlmostEqual(r["reference_se"], ref_se, delta=1e-9)
        self.assertAlmostEqual(r["tolerance"]["parts"]["em_scale"], 0.0002 / 0.0236 * r["geant4"] / ref, delta=1e-9)


class Estimator(unittest.TestCase):
    def test_gauss_core_mean_closure(self):
        rng = random.Random(5)
        xs = [rng.gauss(10.0, 1.0) for _ in range(4000)]
        mean = math.fsum(xs) / len(xs)
        se = 1.0 / math.sqrt(len(xs))
        self.assertLess(abs(G.gauss_core_mean(xs) - mean), 2 * se)
        tailed = xs + [rng.uniform(3.0, 7.0) for _ in range(400)]  # a low tail of 10 %
        plain = math.fsum(tailed) / len(tailed)
        core = G.gauss_core_mean(tailed)
        self.assertLess(plain, 9.8)                  # the tail pulls the mean down by about 0.45
        self.assertGreater(core, plain + 0.2)        # the core mean moves back toward the core
        self.assertLess(abs(core - 10.0), 0.25)


class ControlModel(unittest.TestCase):
    def test_closed_form_with_one_material(self):
        b = {"benchmark": "hadronic-response",
             "absorber_volumes": [{"volume": "Abs", "material": "Fe_study", "thickness_mm": 20.0}],
             "active_volumes": [{"volume": "Scint", "material": "Fe_study", "thickness_mm": 5.0, "copies": 2}]}
        for d in (0.05, -0.05, 0.2):
            with self.subTest(d=d):
                self.assertAlmostEqual(G.expected_shift(b, STUDY, d), (10 + 20) / (10 + (1 + d) * 20) - 1, delta=1e-12)

    def test_sign_and_size_with_two_materials(self):
        b = {"benchmark": "hadronic-response", "absorber_volumes": ABSORBER, "active_volumes": ACTIVE}
        up, down = G.expected_shift(b, STUDY, 0.07), G.expected_shift(b, STUDY, -0.07)
        self.assertTrue(-0.07 < up < -0.05 and 0.05 < down < 0.08, (up, down))  # absorber up: response down
        with self.assertRaises(G.BenchmarkError):
            G.expected_shift({"benchmark": "hadronic-response", "absorber_volumes": ABSORBER}, STUDY, 0.07)


class NegativeControls(_Fixture):
    def plan(self, b):
        code, out = run("plan-controls", "--config", self.config([b], "plan.json"), "--benchmark", "hadronic-response")
        self.assertEqual(code, 0, out)
        return out

    def controlled(self, signs=("+", "-"), realize=True):
        b = self.linear(self.events("pi.csv", REF_LINEAR), control_rule="declared-size/1")
        plan = self.plan(b)
        ncs = []
        for c in plan["controls"]:
            if c["sign"] not in signs:
                continue
            d = c["injected_relative"]
            csv = self.events(f"ctl{c['sign']}.csv", REF_LINEAR * (1 + c["expected_shift_relative"]),
                              seed=11 if c["sign"] == "+" else 12)
            rr = self.write(f"ctl{c['sign']}.json", record(abs_density=7.874 * (1 + d) if realize else 7.874))
            ncs.append({"csv": csv, "run_record": rr, "injected": f"SYNTHETIC absorber density x {1 + d:.6f}",
                        "injected_relative": d})
        b["negative_controls"] = ncs
        return b, plan

    def test_both_directions_caught_at_the_declared_size(self):
        b, plan = self.controlled()
        self.assertTrue(all(c["injected_relative"] * c["expected_shift_relative"] < 0 for c in plan["controls"]))
        code, out = run("run", "--config", self.config([b]))
        r = out["benchmarks"][0]
        nc = r["negative_control"]
        self.assertEqual((code, nc["status"], nc["control_rule"]), (0, "caught", "declared-size/1"), out)
        self.assertTrue(nc["at_claimed_detection_limit"], nc)
        self.assertEqual(r["scope"]["detection_limit_sign"], "+-")
        self.assertTrue(r["validation_evidence"], r)
        self.assertEqual(r["configuration_gap"], None)

    def test_a_control_without_the_injection_is_not_counted(self):
        b, _ = self.controlled(realize=False)
        code, out = run("run", "--config", self.config([b]))
        r = out["benchmarks"][0]
        self.assertTrue(all(c["expected_shift_relative"] is None and not c["sized"]
                            for c in r["negative_control"]["controls"]), r["negative_control"])
        self.assertFalse(r["negative_control"]["at_claimed_detection_limit"])
        self.assertFalse(r["validation_evidence"])
        self.assertTrue(any("declared size" in g for g in out["gaps"]), out["gaps"])

    def test_one_direction_narrows_the_claim(self):
        b, _ = self.controlled(signs=("+",))
        out = run("run", "--config", self.config([b]))[1]
        r = out["benchmarks"][0]
        self.assertEqual(r["scope"]["detection_limit_sign"], "+")
        self.assertTrue(any("one direction only" in g for g in out["gaps"]), out["gaps"])


class NonPass(_Fixture):
    def tolerance(self):
        out = run("run", "--config", self.config([self.linear(self.events("pi.csv", REF_LINEAR))]))[1]
        return out["benchmarks"][0]["tolerance"]["total"]

    def test_an_offset_nominal_fails(self):
        tol = self.tolerance()
        code, out = run("run", "--config", self.config([self.linear(self.events("off.csv",
                                                                                REF_LINEAR * (1 + 2 * tol)))]))
        self.assertEqual((code, out["status"], out["benchmarks"][0]["verdict"]), (1, "failed", "fail"), out)
        self.assertFalse(out["benchmarks"][0]["validation_evidence"])

    def test_outside_the_published_range_is_not_applicable(self):
        code, out = run("run", "--config", self.config([self.linear(self.events("pi.csv", REF_LINEAR),
                                                                    energy_MeV=20000.0)]))
        self.assertEqual((code, out["benchmarks"][0]["verdict"]), (3, "not-applicable"), out)

    def test_another_target_hash_is_a_configuration_gap(self):
        other = {"target_geometry_sha256": "0" * 64, "hash_scheme": "tree-v1"}
        code, out = run("run", "--config", self.config([self.linear(self.events("pi.csv", REF_LINEAR),
                                                                    measured_configuration=other)]))
        r = out["benchmarks"][0]
        self.assertIn("measured configuration", r["configuration_gap"])
        self.assertFalse(r["validation_evidence"])

    def test_a_mip_run_of_another_target_is_a_configuration_gap(self):
        self.write("mip-run.json", record(scint_mm=6.0))
        code, out = run("run", "--config", self.config([self.linear(self.events("pi.csv", REF_LINEAR))]))
        self.assertIn("MIP calibration", out["benchmarks"][0]["configuration_gap"] or "", out)

    def test_bad_inputs_are_refused(self):
        csv = self.events("pi.csv", REF_LINEAR)
        cases = {"no estimator": self.linear(csv, estimator=None),
                 "kaon": self.linear(csv, particle="kaon+"),
                 "no systematic": {k: v for k, v in self.linear(csv).items() if k != "systematic_relative"},
                 "linear with gev_per_mip": self.linear(csv, sections=[dict(self.linear()["sections"][0],
                                                                            gev_per_mip=[0.02, 0.001])])}
        for name, b in cases.items():
            with self.subTest(name):
                code, out = run("run", "--config", self.config([b]))
                self.assertEqual((code, out["status"]), (2, "rejected"), out)


class DepthOrigin(unittest.TestCase):
    """longitudinal-profile: published.depth_origin front-face accepted, shower-start refused, unstated a gap."""

    def test_depth_origin(self):
        layers = list(range(1, 21))
        rng = random.Random(3)
        cols = ["event"] + [f"edep_copy{t}_MeV" for t in layers]
        rows = []
        for i in range(320):
            q = 4000 * rng.gauss(1, 0.05)
            a, bb = 5.42, 0.5
            rows.append([i] + [max(q * bb * (bb * t) ** (a - 1) * math.exp(-bb * t) / math.gamma(a)
                                   * rng.gauss(1, 0.1) + 1.0, 0.0) for t in layers])
        decl = [{"name": f"layer{t}", "source_column": f"edep_copy{t}_MeV", "bins": {"lo": 0, "hi": 1e6, "width": 1e6}}
                for t in layers]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "study.json").write_text(json.dumps(STUDY), encoding="utf-8")
            (d / "prof.json").write_text(json.dumps(S.build([dict(zip(cols, r)) for r in rows], decl, 20, K)),
                                         encoding="utf-8")

            def go(origin):
                pub = {"alpha": [5.42, 0.11], "beta": [0.50, 0.01], "source": "SYNTHETIC published fit (test)"}
                if origin:
                    pub["depth_origin"] = origin
                b = {"benchmark": "longitudinal-profile", "summary": "prof.json", "particle": "e-",
                     "energy_MeV": 100000.0, "layers": [{"t": t, "observable": f"layer{t}"} for t in layers],
                     "published": pub, "systematic_relative": 0.01}
                (d / "cfg.json").write_text(json.dumps({"schema": "geant4-benchmarks/1", "study_spec": "study.json",
                                                        "benchmarks": [b]}), encoding="utf-8")
                return run("run", "--config", d / "cfg.json")
            code, out = go("shower-start")
            self.assertEqual((code, out["status"]), (2, "rejected"), out)
            self.assertIn("shower-start", out["error"])
            code, out = go(None)
            self.assertTrue(out["benchmarks"][0]["convention_gap"], out)
            self.assertTrue(any("depth_origin" in g for g in out["gaps"]))
            code, out = go("front-face")
            self.assertEqual(out["benchmarks"][0]["depth_origin"], "front-face")
            self.assertNotIn("convention_gap", out["benchmarks"][0])


class InputLabels(_Fixture):
    """The input-label rule (Stage D): sticky labels of every input carried into stdout and the written file."""

    def go(self, *extra, status=None, header=(), csv_name="pi.csv"):
        if status is not None:
            self.write("run.json", record(status=status))
        csv = self.events(csv_name, REF_LINEAR, header=header)
        out_file = self.d / "out" / "bench.json"
        if out_file.exists():
            out_file.unlink()
        code, out = run("run", "--config", self.config([self.linear(csv)]), "--out", out_file, *extra)
        written = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else None
        return code, out, written

    def check_labels(self, out, written, labels):
        for doc in (out, written):
            self.assertEqual(doc["status_labels"], labels, doc.get("error"))
            self.assertEqual(doc["status_label"], labels[0])
            self.assertEqual(doc.get("not_observed", False), "synthetic" in labels or "asimov" in labels)

    def test_synthetic_input(self):
        code, out, written = self.go(header=("# status_label: synthetic",))
        self.assertEqual(code, 0, out)
        self.check_labels(out, written, ["synthetic"])

    def test_synthetic_header_word(self):
        code, out, written = self.go(header=("# SYNTHETIC events for the test",))
        self.check_labels(out, written, ["synthetic"])

    def test_synthetic_plus_unvalidated_keeps_synthetic(self):
        code, out, written = self.go("--status", "unvalidated", status=["synthetic"])
        self.check_labels(out, written, ["synthetic", "unvalidated"])

    def test_synthetic_plus_observed_is_refused(self):
        code, out, written = self.go("--status", "observed", status=["synthetic"])
        self.assertEqual((code, out["status"], written), (2, "rejected", None), out)
        self.assertEqual(out["status_labels"], ["synthetic"])

    def test_an_observed_input_label_is_not_adopted(self):
        code, out, written = self.go(status=["observed"])
        self.check_labels(out, written, ["unvalidated"])

    def test_unlabelled_input_with_observed(self):
        """Negative control of the refusal: with no sticky input label an upgrading --status is kept."""
        code, out, written = self.go("--status", "observed")
        self.assertEqual(code, 0, out)
        self.check_labels(out, written, ["observed"])

    def test_run_status_ok_carries_nothing(self):
        code, out, written = self.go(status="ok")
        self.check_labels(out, written, ["unvalidated"])
        self.assertEqual(out["defaults_used"], ["status"])

    def test_run_status_fail_carries_failed(self):
        code, out, written = self.go(status="fail")
        self.check_labels(out, written, ["failed"])
        code, out, written = self.go("--status", "observed", status="fail")
        self.assertEqual((code, written), (2, None), out)

    def test_rejected_and_unknown_statuses_are_refused(self):
        for bad in ("rejected", "bogus", 3):
            with self.subTest(status=bad):
                code, out, written = self.go(status=bad)
                self.assertEqual((code, out["status"], written), (2, "rejected", None), out)

    def test_a_run_status_as_status_label_is_refused(self):
        self.write("run.json", dict(record(), status_label="ok"))
        code, out, written = self.go()
        self.assertEqual((code, written), (2, None), out)

    def test_two_labels_are_both_written(self):
        code, out, written = self.go(status="synthetic; preliminary")
        self.check_labels(out, written, ["synthetic", "preliminary"])

    def test_projection_with_and_without_a_sticky_input(self):
        code, out, written = self.go("--stat", "projection")  # an abbreviation counts as given
        self.assertEqual(code, 0, out)
        self.check_labels(out, written, ["projection"])
        self.assertEqual(out["defaults_used"], [])
        code, out, written = self.go("--status", "projection", status=["synthetic"])
        self.check_labels(out, written, ["synthetic", "projection"])


class EvidenceLabels(NegativeControls):
    """V/1, V/2: synthetic, asimov or failed labels block validation evidence; a failed run is labelled failed."""

    def test_synthetic_input_blocks_evidence(self):
        b, _ = self.controlled()
        self.write("run.json", record(status=["synthetic"]))
        out_file = self.d / "out.json"
        code, out = run("run", "--config", self.config([b]), "--out", out_file)
        written = json.loads(out_file.read_text(encoding="utf-8"))
        for doc in (out, written):
            r = doc["benchmarks"][0]
            self.assertEqual(r["negative_control"]["status"], "caught", r)
            self.assertFalse(r["validation_evidence"], r)
            self.assertEqual(r["validation_evidence_blocked_by"], ["synthetic"])
            self.assertEqual(doc["status_labels"], ["synthetic"])
            self.assertTrue(any(g.startswith("labelled synthetic") for g in doc["gaps"]), doc["gaps"])

    def test_negative_control_unlabelled_keeps_evidence(self):
        """The same inputs without a sticky label stay evidence (the blocking is the label's doing)."""
        b, _ = self.controlled()
        code, out = run("run", "--config", self.config([b]))
        self.assertTrue(out["benchmarks"][0]["validation_evidence"], out)
        self.assertNotIn("validation_evidence_blocked_by", out["benchmarks"][0])

    def test_a_failed_run_is_labelled_failed_and_blocks_evidence(self):
        good, _ = self.controlled()
        bad = self.linear(self.events("off.csv", REF_LINEAR * 1.5))
        out_file = self.d / "out.json"
        code, out = run("run", "--config", self.config([good, bad]), "--out", out_file, "--status", "observed")
        written = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        for doc in (out, written):
            self.assertEqual(doc["status_label"], "failed")
            self.assertEqual(doc["status_labels"], ["failed"])   # observed dropped next to failed
            self.assertFalse(doc["benchmarks"][0]["validation_evidence"])
            self.assertEqual(doc["benchmarks"][0]["validation_evidence_blocked_by"], ["failed"])

    def test_offset_nominal_written_failed(self):
        out_file = self.d / "out.json"
        code, out = run("run", "--config", self.config([self.linear(self.events("off.csv", REF_LINEAR * 1.5))]),
                        "--out", out_file)
        written = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(code, 1, out)
        for doc in (out, written):
            self.assertEqual((doc["status_label"], doc["status_labels"]), ("failed", ["failed", "unvalidated"]))


class StrictNumbers(_Fixture):
    """V/3: non-finite or nonsensical numbers are refused (exit 2, strict JSON, nothing written)."""

    def refused(self, cfg, *extra):
        out_file = self.d / "never.json"
        code, out = run(*extra[:1], "--config", cfg, *extra[1:], *(("--out", out_file) if extra[:1] == ("run",)
                                                                     else ()))
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertFalse(out_file.exists())
        return out

    def test_bad_numbers_in_a_run_config(self):
        csv = self.events("pi.csv", REF_LINEAR)
        pub = self.linear()["published"]
        sec = dict(self.linear()["sections"][0])
        power = {"form": "power-law/1", "m": [0.88, 0.04], "a": [0.28, 0.05], "energy_scale": "available-energy",
                 "range_GeV": [10.0, 80.0], "source": "SYNTHETIC"}
        cases = {"range nan": self.linear(csv, published=dict(pub, range_GeV=[float("nan"), 10.0])),
                 "range inf": self.linear(csv, published=dict(pub, range_GeV=[3.0, float("inf")])),
                 "range inverted": self.linear(csv, published=dict(pub, range_GeV=[10.0, 3.0])),
                 "range bool": self.linear(csv, published=dict(pub, range_GeV=[True, 10.0])),
                 "range quantity": self.linear(csv, published=dict(pub, range_quantity="rapidity")),
                 "k_sigma nan": self.linear(csv, tolerance={"k_sigma": float("nan")}),
                 "k_sigma inf": self.linear(csv, tolerance={"k_sigma": float("inf")}),
                 "k_sigma negative": self.linear(csv, tolerance={"k_sigma": -1}),
                 "threshold nan": self.linear(csv, cell_threshold_mip=float("nan")),
                 "gev_per_mip negative": self.linear(csv, particle="proton", energy_MeV=30000.0, published=power,
                                                     sections=[dict(sec, gev_per_mip=[-0.0236, 0.0002])])}
        for name, b in cases.items():
            with self.subTest(name):
                self.refused(self.config([b]), "run")  # run() parses stdout as strict JSON

    def test_bad_numbers_in_plan_controls(self):
        csv = self.events("pi.csv", REF_LINEAR)
        for name, vol in {"thickness inf": dict(ABSORBER[0], thickness_mm=float("inf")),
                          "thickness true": dict(ABSORBER[0], thickness_mm=True),
                          "copies true": dict(ABSORBER[0], copies=True)}.items():
            with self.subTest(name):
                b = self.linear(csv, control_rule="declared-size/1", absorber_volumes=[vol])
                self.refused(self.config([b], "plan.json"), "plan-controls", "--benchmark", "hadronic-response")

    def test_reference_nan_energy_is_strict_json(self):
        code, out = run("reference", "--study-spec", self.d / "study.json", "--material", "Fe_study", "--particle",
                        "mu-", "--energy-mev", "nan")
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertEqual(out["inputs"]["energy_mev"], "nan")

    def test_negative_control_finite_numbers_run(self):
        code, out = run("run", "--config", self.config([self.linear(self.events("pi.csv", REF_LINEAR),
                                                                    tolerance={"k_sigma": 0})]))
        self.assertEqual(code, 0, out)


def _limit_file_size():
    """preexec: a 1 KiB file-size limit, SIGXFSZ ignored so that a write beyond it fails with EFBIG."""
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (1024, 1024))


class AtomicWrite(_Fixture):
    """V/4: a failed --out write leaves no partial file, no temporary file, and an existing file unchanged."""

    def test_failed_write_leaves_nothing(self):
        cfg = self.config([self.linear(self.events("pi.csv", REF_LINEAR))])
        out_dir = self.d / "new" / "sub"
        code, out = run("run", "--config", cfg, "--out", out_dir / "bench.json", preexec_fn=_limit_file_size)
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertFalse((self.d / "new").exists(), list((self.d).rglob("*")))
        keep = self.d / "keep.json"
        keep.write_text("old\n", encoding="utf-8")
        code, out = run("run", "--config", cfg, "--out", keep, preexec_fn=_limit_file_size)
        self.assertEqual(code, 2, out)
        self.assertEqual(keep.read_text(encoding="utf-8"), "old\n")
        self.assertEqual([p.name for p in self.d.iterdir() if p.name.startswith(".keep.json")], [])

    def test_negative_control_unlimited_write_succeeds(self):
        cfg = self.config([self.linear(self.events("pi.csv", REF_LINEAR))])
        code, out = run("run", "--config", cfg, "--out", self.d / "new" / "bench.json")
        self.assertEqual(code, 0, out)
        self.assertGreater((self.d / "new" / "bench.json").stat().st_size, 1024)


class TargetClassification(NegativeControls):
    """V/5: every target slab is an absorber or an active volume; a control counts only when every absorber changed
    by the same amount and no active (or unclassified) volume changed."""

    def two_absorbers(self, declare=True):
        self.write("run.json", record(abs2_density=11.35))
        self.write("mip-run.json", record(abs2_density=11.35))
        self.mip_summary()
        measured = geant4_configuration(record(abs2_density=11.35)["extension"]["simulation"],
                                        ["Abs", "Abs2", "Scint"], "tree-v1")
        return {"target_slabs": ["Abs", "Abs2", "Scint"],
                "absorber_volumes": ABSORBER + ([ABSORBER2] if declare else []),
                "measured_configuration": {"target_geometry_sha256": measured["target_geometry_sha256"],
                                           "hash_scheme": "tree-v1"}}

    def make(self, over, ctl_record, run_over=None):
        """Controls planned on `over`; the run config takes run_over (default over) in their place."""
        b = self.linear(self.events("pi.csv", REF_LINEAR), control_rule="declared-size/1", **over)
        plan = self.plan(b)
        b.update(run_over or {})
        ncs = []
        for c in plan["controls"]:
            d = c["injected_relative"]
            csv = self.events(f"ctl{c['sign']}.csv", REF_LINEAR * (1 + c["expected_shift_relative"]),
                              seed=11 if c["sign"] == "+" else 12)
            rr = self.write(f"ctl{c['sign']}.json", ctl_record(1 + d))
            ncs.append({"csv": csv, "run_record": rr, "injected_relative": d, "injected": "SYNTHETIC"})
        b["negative_controls"] = ncs
        return run("run", "--config", self.config([b]))[1]["benchmarks"][0]

    def assert_not_counted(self, r):
        self.assertTrue(all(c["injection_in_run"] is None for c in r["negative_control"]["controls"]), r)
        self.assertFalse(r["validation_evidence"])

    def test_both_absorbers_changed_counts(self):
        """Positive control for the cases below: both declared absorbers scaled together."""
        r = self.make(self.two_absorbers(), lambda f: record(abs_density=7.874 * f, abs2_density=11.35 * f))
        self.assertTrue(r["negative_control"]["at_claimed_detection_limit"], r["negative_control"])
        self.assertIsNone(r["configuration_gap"])
        self.assertTrue(r["validation_evidence"], r)

    def test_only_one_of_two_absorbers_changed_is_not_counted(self):
        r = self.make(self.two_absorbers(), lambda f: record(abs_density=7.874 * f, abs2_density=11.35))
        self.assert_not_counted(r)

    def test_an_active_volume_changed_too_is_not_counted(self):
        r = self.make({}, lambda f: record(abs_density=7.874 * f, scint_density=1.06 * f))
        self.assert_not_counted(r)

    def test_an_undeclared_absorber_is_a_gap(self):
        r = self.make(self.two_absorbers(), lambda f: record(abs_density=7.874 * f, abs2_density=11.35),
                      run_over={"absorber_volumes": ABSORBER})  # Abs2 left out of the classification
        self.assertIn("unclassified target slab", r["configuration_gap"] or "", r)
        self.assertFalse(r["validation_evidence"])
        code, out = run("plan-controls", "--config", self.config([self.linear(
            self.events("pi.csv", REF_LINEAR), control_rule="declared-size/1", **self.two_absorbers(declare=False))],
            "plan.json"), "--benchmark", "hadronic-response")
        self.assertEqual(code, 2, out)


class MipTie(_Fixture):
    """V/6: the MIP summary is tied to the run record whose target hash is checked."""

    def gap(self):
        return run("run", "--config", self.config([self.linear(self.events("pi.csv", REF_LINEAR))]))[1][
            "benchmarks"][0]["configuration_gap"] or ""

    def test_untied_or_other_summary_is_a_gap(self):
        self.assertEqual(self.gap(), "")  # negative control: tied to mip-run.json
        self.mip_summary(tie=None)
        self.assertIn("not tied", self.gap())
        self.write("other.json", dict(record(), artifact_id="another"))  # same target, another run record
        self.mip_summary(tie="other.json")
        self.assertIn("not tied", self.gap())


class ToleranceParts(_Fixture):
    """V/6: the tolerance is the sum of its parts, with the MIP-unit SE and EM-scale terms (oracle written out)."""

    def check(self, r, em):
        p = r["tolerance"]["parts"]
        mip = r["mip_unit"][0]
        self.assertAlmostEqual(p["mip_unit_relative_se"], mip["se_MeV"] / mip["mip_MeV"], delta=1e-15)
        self.assertGreater(p["mip_unit_relative_se"], 1e-4)
        self.assertAlmostEqual(p["em_scale"], em, delta=1e-15)
        total = (p["published_uncertainty"] + p["systematic"] + p["em_scale"]
                 + 3 * math.hypot(r["relative_se"], p["mip_unit_relative_se"] * r["geant4"] / r["reference_value"]))
        self.assertAlmostEqual(r["tolerance"]["total"], total, delta=1e-12)
        self.assertGreater(3 * p["mip_unit_relative_se"] * r["geant4"] / r["reference_value"], 1e-4)

    def test_linear(self):
        r = run("run", "--config", self.config([self.linear(self.events("pi.csv", REF_LINEAR))]))[1]["benchmarks"][0]
        self.check(r, 0.0)

    def test_power_law(self):
        e = 30.0
        ref = 1 - 0.28 * e ** (0.88 - 1)
        sec = dict(self.linear()["sections"][0], gev_per_mip=[0.0236, 0.0002])
        b = self.linear(self.events("p.csv", ref * e / 0.0236), particle="proton", energy_MeV=30000.0, sections=[sec],
                        published={"form": "power-law/1", "m": [0.88, 0.04], "a": [0.28, 0.05],
                                   "energy_scale": "available-energy", "range_GeV": [10.0, 80.0],
                                   "source": "arXiv:1412.2653 Table 2, PDF p. 15 (transcribed for the test)"})
        r = run("run", "--config", self.config([b]))[1]["benchmarks"][0]
        self.check(r, 0.0002 / 0.0236 * r["geant4"] / ref)


class EmScaleUnits(_Fixture):
    """GEANT4-HADRONIC-EM-SCALE-OWN-RESPONSE: the calibration part of the power-law tolerance is the uncertainty the
    electromagnetic scale gives the reported relative difference, in units of the reference. Two sections (two
    distinct calibration constants), responses 30 % below to 30 % above the published one."""
    ENERGY, SCALES = 30.0, ([0.0236, 0.0012], [0.0300, 0.0009])     # GeV; GeV / MIP with uncertainty
    REF = 1 - 0.28 * 30.0 ** (0.88 - 1)
    OFFSETS = (-0.3, -0.1, 0.0, 0.1, 0.3)

    def result(self, offset, scales=SCALES):
        """The benchmark on 640 events whose two sections hold 0.6 and 0.4 of a response (1 + offset) reference."""
        rng = random.Random(3)
        total = (1 + offset) * self.REF * self.ENERGY
        lines = ["# SIMULATION", "event,edep_Scint_MeV,edep_Tail_MeV"]
        for i in range(640):
            lines.append(",".join([str(i)] + [repr(part * total / scale[0] * MIP_MEV * rng.gauss(1, 0.02))
                                              for part, scale in zip((0.6, 0.4), self.SCALES)]))
        (self.d / "two.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        mip = self.linear()["sections"][0]["mip"]
        b = self.linear("two.csv", particle="proton", energy_MeV=1000 * self.ENERGY, sections=[
            {"name": n, "columns": [c], "mip": mip, "gev_per_mip": s}
            for n, c, s in zip(("front", "tail"), ("edep_Scint_MeV", "edep_Tail_MeV"), scales)],
            published={"form": "power-law/1", "m": [0.88, 0.0], "a": [0.28, 0.0], "energy_scale": "available-energy",
                       "range_GeV": [10.0, 80.0], "source": "SYNTHETIC"})
        return G.run_benchmark(b, STUDY, self.d)

    TOYS = 200000

    def toy_spread(self, r):
        """NumPy toys: both constants drawn from Gaussians with their uncertainties, the response rebuilt from the CSV
        of the last result; its spread over the published reference."""
        import numpy as np
        deposits = np.loadtxt(self.d / "two.csv", delimiter=",", skiprows=2)[:, 1:].mean(axis=0)
        visible = deposits / r["mip_unit"][0]["mip_MeV"]
        draws = np.random.default_rng(8).normal(*np.array(self.SCALES).T, size=(self.TOYS, 2))
        return float(np.std(draws @ visible / self.ENERGY)) / self.REF

    def test_against_toys_of_the_calibration(self):
        """The calibration part is the spread of the toys. Band: 3 / sqrt(2 toys)."""
        for offset in self.OFFSETS:
            r = self.result(offset)
            with self.subTest(offset=offset):
                self.assertLess(abs(r["tolerance"]["parts"]["em_scale"] / self.toy_spread(r) - 1),
                                3 / math.sqrt(2 * self.TOYS))

    def test_in_closed_form(self):
        """SymPy's variance of the response sum(constant x visible energy) / E for independent Gaussian constants; its
        square root over the published reference, visible energies from the CSV of the run."""
        import sympy
        from sympy.stats import Normal, variance
        deposits, sigmas = sympy.symbols("d1 d2", positive=True), sympy.symbols("s1 s2", positive=True)
        energy, ref = sympy.symbols("energy ref", positive=True)
        constants = [Normal(f"c{i}", 1, sigma) for i, sigma in enumerate(sigmas)]       # the mean drops out
        terms = [variance(c) * d ** 2 for c, d in zip(constants, deposits)]     # independent: variances add
        spread = sympy.sqrt(sum(terms)) / energy / ref
        for offset in self.OFFSETS:
            r = self.result(offset)
            rows = [ln.split(",")[1:] for ln in (self.d / "two.csv").read_text().splitlines()[2:]]
            visible = [math.fsum(float(x[i]) for x in rows) / len(rows) / r["mip_unit"][0]["mip_MeV"] for i in (0, 1)]
            want = float(spread.subs({**dict(zip(deposits, visible)), **{s: x[1] for s, x in zip(sigmas, self.SCALES)},
                                      energy: self.ENERGY, ref: self.REF}))
            with self.subTest(offset=offset):
                self.assertAlmostEqual(r["tolerance"]["parts"]["em_scale"], want, delta=1e-9)

    def test_moving_one_constant_moves_the_difference(self):
        """Invariant: raising one constant by its uncertainty moves the reported relative difference by its share; the
        two shares in quadrature are the calibration part."""
        for offset in self.OFFSETS:
            r = self.result(offset)
            moves = []
            for i in (0, 1):
                raised = [[c + (s if j == i else 0.0), s] for j, (c, s) in enumerate(self.SCALES)]
                moves.append(self.result(offset, raised)["relative_difference"] - r["relative_difference"])
            with self.subTest(offset=offset):
                self.assertAlmostEqual(r["tolerance"]["parts"]["em_scale"], math.hypot(*moves), delta=1e-9)

    def test_the_oracle_rejects_the_own_response(self):
        """Negative control: the rule before the correction (uncertainty over the run's own response), rebuilt here,
        misses the toys by about the offset, and agrees with them for a run on the reference."""
        before = math.hypot(*(w * s / c for w, (c, s) in zip((0.6, 0.4), self.SCALES)))
        for offset in self.OFFSETS:
            with self.subTest(offset=offset):
                self.assertAlmostEqual(self.toy_spread(self.result(offset)) / before - 1, offset, delta=0.02)


class RangeQuantity(_Fixture):
    """V/6: the fit range is compared in the quantity the source states it in: a pi+ of total energy 3.002 GeV has
    p = sqrt(3.002^2 - 0.13957^2) = 2.9988 GeV/c, inside 3-10 GeV of available energy, outside 3-10 GeV/c."""

    def verdict(self, quantity):
        pub = dict(self.linear()["published"], range_quantity=quantity)
        b = self.linear(self.events("pi.csv", 3.95 + 25.56 * 3.002), energy_MeV=3002.0 - M_PI, published=pub)
        return run("run", "--config", self.config([b]))[1]["benchmarks"][0]

    def test_beam_momentum_range(self):
        r = self.verdict("beam-momentum")
        self.assertEqual(r["verdict"], "not-applicable", r)
        self.assertAlmostEqual(r["published_fit"]["range_value"], math.sqrt(3.002 ** 2 - (M_PI / 1000) ** 2), delta=1e-9)
        self.assertNotEqual(self.verdict("available-energy")["verdict"], "not-applicable")


class RejectionLabels(_Fixture):
    """V/6: a rejection never prints an upgrading label."""

    def test_rejected_run_with_an_upgrading_status(self):
        b = self.linear(self.events("pi.csv", REF_LINEAR), estimator=None)
        for given in ("validated-in-scope", "observed"):
            with self.subTest(given):
                code, out = run("run", "--config", self.config([b]), "--status", given)
                self.assertEqual((code, out["status"], out["status_label"]), (2, "rejected", "unvalidated"), out)
                self.assertNotIn(given, out["status_labels"])
        code, out = run("run", "--config", self.config([b]), "--status", "projection")
        self.assertEqual(out["status_labels"], ["projection"])  # negative control: a non-upgrading label is kept



class StrictInputs(_Fixture):
    """T-HADBENCH-5 (V/3): a non-finite CSV deposit, a NaN in the hadron run record and a boolean energy_MeV are
    refused (exit 2, strict JSON on stdout, nothing written); the same configuration with finite values runs
    (negative control)."""

    def refused(self, b):
        out_file = self.d / "never.json"
        code, out = run("run", "--config", self.config([b]), "--out", out_file)  # run() parses strict JSON
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertFalse(out_file.exists())
        return out

    def bad_csv(self, value):
        self.events("pi.csv", REF_LINEAR)
        lines = (self.d / "pi.csv").read_text(encoding="utf-8").splitlines()
        lines[5] = f"3,{value}"
        (self.d / "pi.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return "pi.csv"

    def test_a_non_finite_deposit_is_refused(self):
        for value in ("nan", "inf", "-inf"):
            for est in ("gauss-2rms/1", "mean"):
                with self.subTest((value, est)):
                    out = self.refused(self.linear(self.bad_csv(value), estimator=est))
                    self.assertIn("not a finite number", out["error"])

    def test_a_nan_in_the_run_record_is_refused(self):
        csv = self.events("pi.csv", REF_LINEAR)
        doc = record()
        doc["extension"]["simulation"]["extra"] = float("nan")
        (self.d / "run.json").write_text(json.dumps(doc), encoding="utf-8")  # json.dumps writes NaN
        self.assertIn("NaN", (self.d / "run.json").read_text(encoding="utf-8"))
        self.assertIn("finite", self.refused(self.linear(csv, control_rule="declared-size/1"))["error"])
        self.assertIn("finite", self.refused(self.linear(csv))["error"])

    def test_a_boolean_energy_is_refused(self):
        self.assertIn("energy_MeV", self.refused(self.linear(self.events("pi.csv", REF_LINEAR), energy_MeV=True))[
            "error"])

    def test_negative_control_finite_inputs_run(self):
        out_file = self.d / "bench.json"
        code, out = run("run", "--config", self.config([self.linear(self.events("pi.csv", REF_LINEAR),
                                                                    estimator="gauss-2rms/1")]), "--out", out_file)
        self.assertEqual(code, 0, out)
        self.assertTrue(out_file.exists())


class SharedMipUnit(_Fixture):
    """T-HADBENCH-5 (V/4): two sections calibrated with one MIP unit share its error, so their shares add linearly
    (fully correlated): the MIP part equals the unit's own se / value; with two distinct units the parts add in
    quadrature, sqrt((w1 s1)^2 + (w2 s2)^2) (negative control). Both sections read the same deposit column, so the
    shares are w_i = (1 / mip_i) / (1 / mip_1 + 1 / mip_2), 1/2 each for one shared unit."""

    def part(self, second_summary):
        e = 30.0
        ref = 1 - 0.28 * e ** (0.88 - 1)
        sec = dict(self.linear()["sections"][0], gev_per_mip=[0.0236, 0.0002])
        sec2 = dict(sec, name="hcal2", mip=dict(sec["mip"], summary=second_summary))
        b = self.linear(self.events("p.csv", ref * e / (2 * 0.0236)), particle="proton", energy_MeV=30000.0,
                        sections=[sec, sec2],
                        published={"form": "power-law/1", "m": [0.88, 0.04], "a": [0.28, 0.05],
                                   "energy_scale": "available-energy", "range_GeV": [10.0, 80.0],
                                   "source": "arXiv:1412.2653 Table 2, PDF p. 15 (transcribed for the test)"})
        code, out = run("run", "--config", self.config([b]))
        self.assertEqual(code, 0, out)
        r = out["benchmarks"][0]
        mips = r["mip_unit"]
        inv = [1 / m["mip_MeV"] for m in mips]
        return (r["tolerance"]["parts"]["mip_unit_relative_se"], [m["se_MeV"] / m["mip_MeV"] for m in mips],
                [x / sum(inv) for x in inv])

    def test_one_shared_unit_adds_linearly(self):
        got, (s1, s2), _ = self.part("mip.json")
        self.assertEqual(s1, s2)
        self.assertAlmostEqual(got, s1, delta=1e-12)  # (1/2 + 1/2) s, not s / sqrt(2)

    def test_negative_control_two_units_add_in_quadrature(self):
        self.mip_summary(name="mip2.json", seed=8)
        got, (s1, s2), (w1, w2) = self.part("mip2.json")
        self.assertNotEqual(s1, s2)
        self.assertAlmostEqual(got, math.hypot(w1 * s1, w2 * s2), delta=1e-9)
        self.assertLess(got, 0.9 * (w1 * s1 + w2 * s2))  # not the linear sum
    def test_one_file_under_two_paths_is_one_unit(self):
        (self.d / "sub").mkdir()
        got, (s1, s2), _ = self.part("sub/../mip.json")
        self.assertEqual(s1, s2)
        self.assertAlmostEqual(got, s1, delta=1e-12)  # linear, as for the same path
        self.assertGreater(got, 1.2 * math.hypot(s1 / 2, s2 / 2))  # not the quadrature sum s / sqrt(2)


class VolumeEntries(_Fixture):
    """H/3: absorber_volumes and active_volumes entries are checked with or without negative controls: a boolean,
    infinite or missing thickness_mm and a boolean copies are refused (exit 2, nothing written); the fixture's finite
    entries run (negative control)."""

    def test_bad_entries_without_controls(self):
        csv = self.events("pi.csv", REF_LINEAR)
        cases = {"absorber thickness true": {"absorber_volumes": [dict(ABSORBER[0], thickness_mm=True)]},
                 "active thickness false": {"active_volumes": [dict(ACTIVE[0], thickness_mm=False)]},
                 "absorber thickness inf": {"absorber_volumes": [dict(ABSORBER[0], thickness_mm=float("inf"))]},
                 "no thickness": {"active_volumes": [{"volume": "Scint", "material": "Scint_study"}]},
                 "copies true": {"absorber_volumes": [dict(ABSORBER[0], copies=True)]}}
        for name, over in cases.items():
            with self.subTest(name):
                out_file = self.d / "never.json"
                b = self.linear(csv, **over)
                self.assertNotIn("negative_controls", b)
                code, out = run("run", "--config", self.config([b]), "--out", out_file)
                self.assertEqual((code, out["status"]), (2, "rejected"), out)
                self.assertRegex(out["error"], "thickness_mm|not a finite number")  # Infinity: strict JSON first
                self.assertFalse(out_file.exists())
        code, out = run("run", "--config", self.config([self.linear(csv)]))
        self.assertEqual(code, 0, out)


class ControlGapReason(_Fixture):
    """H/3: a control whose run changed an active volume is not counted, and the gap says so (not an oversized
    declared size); a realized control gives no such gap (negative control)."""

    plan = NegativeControls.plan
    controlled = NegativeControls.controlled

    def test_an_active_volume_change_is_named(self):
        b = self.linear(self.events("pi.csv", REF_LINEAR), control_rule="declared-size/1")
        plan = self.plan(b)
        ncs = []
        for c in plan["controls"]:
            d = c["injected_relative"]
            csv = self.events(f"ctl{c['sign']}.csv", REF_LINEAR * (1 + c["expected_shift_relative"]),
                              seed=11 if c["sign"] == "+" else 12)
            rr = self.write(f"ctl{c['sign']}.json", record(abs_density=7.874 * (1 + d), scint_density=1.06 * (1 + d)))
            ncs.append({"csv": csv, "run_record": rr, "injected_relative": d, "injected": "SYNTHETIC"})
        b["negative_controls"] = ncs
        code, out = run("run", "--config", self.config([b]))
        r = out["benchmarks"][0]
        self.assertFalse(r["validation_evidence"])
        for c in r["negative_control"]["controls"]:
            self.assertIn("active volume(s) Scint", c.get("injection_not_realized", ""), c)
        gap = next(g for g in out["gaps"] if g.startswith("hadronic-response"))
        self.assertIn("not realized in its run", gap)
        self.assertIn("active volume(s) Scint", gap)
        self.assertNotIn("exceeds", gap)

    def test_negative_control_a_realized_control_has_no_reason(self):
        b, _ = self.controlled()
        out = run("run", "--config", self.config([b]))[1]
        r = out["benchmarks"][0]
        self.assertTrue(r["validation_evidence"], r)
        self.assertFalse(any("injection_not_realized" in c for c in r["negative_control"]["controls"]))
        self.assertFalse(any("not realized" in g for g in out["gaps"]), out["gaps"])


class MsReferenceThicknessGuard(unittest.TestCase):
    """G-LBL-MINOR item 1: bench_ms_reference refuses a thickness_mm that is not a finite number in (0, 1e4] mm, or is
    a boolean (BenchmarkError, which the CLI reports as invalid input), before any input is read; the rule is
    check_inputs' stated range, written out here. A missing thickness_mm is refused too (KeyError, exit 2 at the
    CLI). Negative control: the same SYNTHETIC slab dump with 0.3 mm, and with the edge value 1e4 mm, is evaluated
    (the guard does not refuse a valid thickness)."""

    STUDY = {"materials": [{"name": "G4_Si", "z": 14, "a_g_mole": 28.0855, "density_g_cm3": 2.329,
                            "radiation_length_mm": 93.7, "reference_source": "test", "reference_origin": "independent"}]}

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.dir = Path(self.scratch.name)
        (self.dir / "spec.json").write_text(json.dumps({"elements": [{"name": "Slab"}, {"name": "Plane"}]}))
        rng = random.Random(11)
        rows = ["event_id,track_id,plane_id,dx,dy,dz"]  # SYNTHETIC exit angles of about 1 mrad
        rows += [f"{e},1,1,1.0,{rng.gauss(0, 1e-3)!r},{rng.gauss(0, 1e-3)!r}" for e in range(400)]
        (self.dir / "crossings.csv").write_text("\n".join(rows) + "\n")

    def tearDown(self):
        self.scratch.cleanup()

    def bench(self, **kw):
        b = {"element_spec": "spec.json", "crossings": "crossings.csv", "measuring_plane": "Plane",
             "material": "G4_Si", "particle": "proton", "momentum_MeV": 1000.0, "thickness_mm": 0.3,
             "tolerance": {"reference_accuracy_relative": 0.02, "k_sigma": 3.0}}
        b.update(kw)
        return b

    def test_invalid_thickness_is_refused(self):
        for bad in (True, False, 0, 0.0, -0.3, float("nan"), float("inf"), -float("inf"), 1e4 * (1 + 1e-12), 1e5,
                    "0.3", [0.3]):
            with self.subTest(thickness_mm=bad):
                with self.assertRaises(G.BenchmarkError) as ctx:
                    G.bench_ms_reference(self.bench(thickness_mm=bad), self.STUDY, self.dir)
                self.assertIn("thickness_mm must be in (0, 1e4] mm", str(ctx.exception))

    def test_missing_thickness_is_refused(self):
        b = self.bench()
        del b["thickness_mm"]
        with self.assertRaises(KeyError):
            G.bench_ms_reference(b, self.STUDY, self.dir)

    def test_negative_control_valid_thickness_is_evaluated(self):
        for good in (0.3, 1, 1e4):
            with self.subTest(thickness_mm=good):
                res = G.bench_ms_reference(self.bench(thickness_mm=good), self.STUDY, self.dir)
                self.assertIn(res["verdict"], ("pass", "fail"))
                self.assertAlmostEqual(res["scope"]["thickness_x0"], good / 93.7)


if __name__ == "__main__":
    unittest.main()
