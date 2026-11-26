"""skills/hep-measurement/scripts/solar_modulation_models.py, cr-flux-fits plan r15 work package M1: the modulation
model library and its tool contract.

Criteria:
- M1-1: every model's force-field limit agrees with the existing force-field script (run as a process, its documented
  CLI) within 1e-6 relative: energy-dependent-ff with phi_L = phi_H, cholis2016 with qA > 0 or phi1 = 0,
  cholis2016-per-period with qA > 0 or drift = 0; three species, three energy kinds, a power law and a table LIS;
- M1-3 (the numeric part; the symbolic part is the profile's derive_models.py): units and dimensions of the inputs
  (B in nT, tilt in degrees, R and R0 in GV), and the limits;
- M1-4: the contract passes contracts/tool_contract.py, the usage-line help check included;
- M1-6 (tool side): a charge-dependent model refuses a call without charge_sign or polarity.
Benchmark (not a frozen criterion): Cholis et al. 2016 Table II (arXiv:1511.01507v3, p. 10), Phi from Eq. (12) for 16
eras, both signs, R = 1, 2, 3 GV, with phi0 = 0.35 GV, phi1 = 3.9 GV, R0 = 0.5 GV and the tabulated B and alpha.
"""
import csv
import datetime as dt
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-measurement" / "scripts"
TOOL = SCRIPTS / "solar_modulation_models.py"
FORCE_FIELD = SCRIPTS / "solar_modulation_force_field.py"
CONTRACT = PLUGIN / "contracts" / "tool_contracts" / "solar_modulation_models.json"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(SCRIPTS))
import solar_modulation_models as smm  # noqa: E402

M1_1_TOLERANCE = 1e-6        # frozen M1-1: relative, against the force-field script
CHOLIS_TABLE_TOLERANCE_GV = 0.02  # Table II prints B to 0.1 nT, alpha to 0.1 degree and Phi to 0.01 GV (see VALIDATION)
SPECIES = (("proton", 0.938272, 1, 1), ("helium-4", 3.727379, 2, 4), ("carbon-12", 11.174862, 6, 12))
KINDS = {"Ek_total": [0.2, 1.0, 5.0, 40.0], "Ek_per_nucleon": [0.2, 1.0, 5.0, 40.0], "rigidity": [0.8, 2.0, 10.0, 80.0]}
PROTON_MASS = 0.938272


def run(script, *args, timeout=120):
    return subprocess.run([sys.executable, "-I", str(script), *map(str, args)], capture_output=True, text=True,
                          timeout=timeout)


def tool(*args):
    proc = run(TOOL, *args)
    return proc, (json.loads(proc.stdout) if proc.stdout.strip() else None)


def force_field_script(energy, kind, mass, charge, a, phi, lis_args):
    args = ["--modulate", "--energy", repr(energy), "--energy-kind", kind, "--mass", repr(mass), "--charge", charge,
            "--phi", repr(phi), *lis_args]
    if kind == "Ek_per_nucleon":
        args += ["--mass-number", a]
    proc = run(FORCE_FIELD, *args)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(proc.stdout)["flux_toa"]


class ForceFieldLimit(unittest.TestCase):
    """M1-1. Each case: (model, parameters, inputs, the force-field potential it must reduce to)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.lis = {}
        for kind, xs in KINDS.items():   # a log-log table LIS per kind, wide enough for every shift used here
            path = Path(cls.tmp.name) / f"lis-{kind}.json"
            pts = [[10 ** (k / 8.0), 1e4 * (10 ** (k / 8.0)) ** -2.7 * (1 + 0.1 * math.sin(k))] for k in range(-16, 33)]
            path.write_text(json.dumps({"variable": kind, "points": pts}), encoding="utf-8")
            cls.lis[kind] = path
        cls.ff_cache = {}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def cases(self):
        b, tilt = 6.0, 55.0
        g = b / 4.0
        return [("force-field", {"phi_gv": 0.62}, {}, 0.62),
                ("energy-dependent-ff", {"low_energy_phi_gv": 0.55, "high_energy_phi_gv": 0.55}, {}, 0.55),
                ("cholis2016", {"phi0_gv": 0.35, "phi1_gv": 3.9, "R0_mod_gv": 0.5},
                 {"field-strength": b, "tilt-deg": tilt, "polarity": "pos", "charge-sign": "pos"}, 0.35 * g),
                ("cholis2016", {"phi0_gv": 0.35, "phi1_gv": 0.0, "R0_mod_gv": 0.5},
                 {"field-strength": b, "tilt-deg": tilt, "polarity": "neg", "charge-sign": "pos"}, 0.35 * g),
                ("cholis2016-per-period", {"phi_gv": 0.48, "drift_gv": 0.3, "R0_mod_gv": 0.5},
                 {"polarity": "neg", "charge-sign": "neg"}, 0.48),
                ("cholis2016-per-period", {"phi_gv": 0.48, "drift_gv": 0.0, "R0_mod_gv": 0.5},
                 {"polarity": "pos", "charge-sign": "neg"}, 0.48)]

    def lis_args(self, kind, table):
        return ["--lis-table", self.lis[kind]] if table else ["--lis-normalization", "1e4", "--lis-index", "2.7"]

    def test_every_model_reduces_to_the_force_field_script(self):
        worst = 0.0
        for model, params, inputs, phi in self.cases():
            for name, mass, z, a in SPECIES:
                for kind, xs in KINDS.items():
                    table = name == "helium-4"   # one species through a table LIS, the others a power law
                    args = ["modulate", "--model", model, "--energy", *map(repr, xs), "--energy-kind", kind,
                            "--mass", repr(mass), "--charge", z, *self.lis_args(kind, table)]
                    if kind == "Ek_per_nucleon":
                        args += ["--mass-number", a]
                    for k, v in params.items():
                        args += ["--param", f"{k}={v!r}"]
                    for k, v in inputs.items():
                        args += [f"--{k}", v]
                    proc, out = tool(*args)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    for x, pnt in zip(xs, out["points"]):
                        key = (x, kind, name, round(phi, 12), table)
                        if key not in self.ff_cache:
                            self.ff_cache[key] = force_field_script(x, kind, mass, z, a, phi, self.lis_args(kind, table))
                        ref = self.ff_cache[key]
                        dev = abs(pnt["flux_toa"] / ref - 1.0)
                        worst = max(worst, dev)
                        with self.subTest(model=model, species=name, kind=kind, x=x):
                            self.assertLessEqual(dev, M1_1_TOLERANCE)
                            self.assertAlmostEqual(pnt["phi_effective_gv"], phi, delta=1e-12)
        self.assertLessEqual(worst, M1_1_TOLERANCE)
        print(f"\nM1-1 largest relative deviation from the force-field script: {worst:.3g}", file=sys.stderr)

    def test_single_energy_output_has_the_force_field_fields(self):
        proc, out = tool("modulate", "--model", "force-field", "--param", "phi_gv=0.5", "--energy", "1.0",
                         "--mass", "0.938272", "--charge", "1", "--lis-normalization", "1e4", "--lis-index", "2.7")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        ref = json.loads(run(FORCE_FIELD, "--modulate", "--energy", "1.0", "--mass", "0.938272", "--charge", "1",
                             "--phi", "0.5", "--lis-normalization", "1e4", "--lis-index", "2.7").stdout)
        for key in ("energy_kind", "energy_toa", "energy_lis", "kinetic_energy_toa_gev", "kinetic_energy_lis_gev",
                    "jacobian", "flux_factor", "flux_lis", "flux_toa"):
            self.assertEqual(out[key], ref[key], key)
        self.assertEqual(out["model"], "force-field")
        self.assertFalse(out["charge_dependent"])


class EnergyDependentForceField(unittest.TestCase):
    """Corti et al. 2016, Sec. 3, Eq. (7) and the transition function after it."""

    def test_pieces_and_smooth_joins(self):
        lo, hi = 0.589, 0.485   # their Table 2 values (589 and 485 MV), used here only as inputs
        tl, th = smm.CORTI_T_LOW_GEV, smm.CORTI_T_HIGH_GEV
        self.assertEqual((tl, th), (0.125, 4.65))
        self.assertEqual(smm.corti_phi(0.01, lo, hi), lo)
        self.assertEqual(smm.corti_phi(50.0, lo, hi), hi)
        self.assertAlmostEqual(smm.corti_phi(0.5 * (tl + th), lo, hi), 0.5 * (lo + hi), delta=1e-15)
        self.assertAlmostEqual(smm.corti_phi(tl, lo, hi), lo, delta=1e-15)
        self.assertAlmostEqual(smm.corti_phi(th, lo, hi), hi, delta=1e-15)
        h = 1e-6
        for edge in (tl, th):   # zero derivative at T_L and T_H, from both sides
            for side in (-1, 1):
                slope = (smm.corti_phi(edge + side * h, lo, hi) - smm.corti_phi(edge, lo, hi)) / (side * h)
                self.assertLess(abs(slope), 1e-5, (edge, side))
        mid = (smm.corti_phi(2.0 + h, lo, hi) - smm.corti_phi(2.0 - h, lo, hi)) / (2 * h)
        t = (2.0 - tl) / (th - tl)
        self.assertAlmostEqual(mid, (hi - lo) * 6 * t * (1 - t) / (th - tl), delta=1e-7)

    def test_phi_is_read_at_the_toa_kinetic_energy_of_the_nucleus(self):
        """T of Eq. (1) is the kinetic energy of the nucleus: a 4He point at 1 GeV/n has T = 4 GeV."""
        proc, out = tool("modulate", "--model", "energy-dependent-ff", "--param", "low_energy_phi_gv=0.6",
                         "--param", "high_energy_phi_gv=0.4", "--energy", "1.0", "--energy-kind", "Ek_per_nucleon",
                         "--mass", "3.727379", "--charge", "2", "--mass-number", "4", "--lis-normalization", "1",
                         "--lis-index", "2.7")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertAlmostEqual(out["kinetic_energy_toa_gev"], 4.0, delta=1e-12)
        self.assertAlmostEqual(out["phi_effective_gv"], smm.corti_phi(4.0, 0.6, 0.4), delta=1e-15)


class CholisModel(unittest.TestCase):
    """Cholis, Hooper and Linden 2016, Eq. (12)."""

    # era, |B| (nT), alpha (deg), polarity A, Phi(q>0) at R = 1, 2, 3 GV, Phi(q<0) at R = 1, 2, 3 GV (Table II, f ~ alpha^4)
    CHOLIS_TABLE = [
        ("07/92", 8.9, 32.1, "pos", (0.78, 0.78, 0.78), (0.90, 0.82, 0.80)),
        ("07/93", 7.9, 35.4, "pos", (0.69, 0.69, 0.69), (0.85, 0.75, 0.72)),
        ("07/97", 6.4, 22.6, "pos", (0.56, 0.56, 0.56), (0.58, 0.57, 0.56)),
        ("05/98", 4.3, 46.3, "pos", (0.38, 0.38, 0.38), (0.63, 0.46, 0.43)),
        ("07/99", 5.8, 73.9, "pos", (0.51, 0.51, 0.51), (2.71, 1.26, 0.97)),
        ("08/02", 7.6, 55.1, "neg", (1.54, 0.96, 0.85), (0.66, 0.66, 0.66)),
        ("12/04", 6.4, 46.5, "neg", (0.95, 0.69, 0.64), (0.56, 0.56, 0.56)),
        ("07-12/06", 5.2, 34.2, "neg", (0.54, 0.48, 0.47), (0.45, 0.45, 0.45)),
        ("01-06/09", 4.0, 21.5, "neg", (0.36, 0.36, 0.35), (0.35, 0.35, 0.35)),
        ("07-12/11", 4.7, 60.5, "neg", (1.21, 0.69, 0.58), (0.41, 0.41, 0.41)),
        ("01-06/12", 4.8, 67.2, "neg", (1.66, 0.85, 0.68), (0.42, 0.42, 0.42)),
        ("01-06/14", 5.3, 67.3, "pos", (0.46, 0.46, 0.46), (1.83, 0.92, 0.75)),
        ("07-12/14", 5.6, 62.0, "pos", (0.49, 0.49, 0.49), (1.54, 0.85, 0.71)),
        ("01-06/15", 6.6, 56.6, "pos", (0.58, 0.58, 0.58), (1.44, 0.87, 0.76)),
        ("07-12/15", 7.0, 51.5, "pos", (0.61, 0.61, 0.61), (1.24, 0.83, 0.74)),
        ("01-06/16", 6.7, 48.8, "pos", (0.59, 0.59, 0.59), (1.07, 0.75, 0.69)),
    ]
    BEST = {"phi0_gv": 0.35, "phi1_gv": 3.9, "R0_mod_gv": 0.5}

    def phi(self, rigidity, b, tilt, polarity, sign, params=None, mass=PROTON_MASS, charge=1):
        p = rigidity * charge
        ek = math.sqrt(p * p + mass * mass) - mass
        return smm.effective_phi("cholis2016", params or self.BEST, ek, mass, charge,
                                 {"b_tot_nt": b, "tilt_deg": tilt, "polarity": polarity, "charge_sign": sign})

    def test_cholis_table(self):
        worst = 0.0
        for era, b, tilt, pol, pos, neg in self.CHOLIS_TABLE:
            for sign, tab in (("pos", pos), ("neg", neg)):
                for r, want in zip((1.0, 2.0, 3.0), tab):
                    got = self.phi(r, b, tilt, pol, sign)
                    worst = max(worst, abs(got - want))
                    with self.subTest(era=era, sign=sign, R=r):
                        self.assertLessEqual(abs(got - want), CHOLIS_TABLE_TOLERANCE_GV)
        print(f"\nTable II: largest |Phi - Phi_table| = {worst:.4f} GV over 96 values", file=sys.stderr)

    def test_cholis_table_first_row_through_the_cli(self):
        proc, out = tool("modulate", "--model", "cholis2016", "--energy", "1", "2", "3", "--energy-kind", "rigidity",
                         "--mass", PROTON_MASS, "--charge", "1", "--charge-sign", "neg", "--polarity", "pos",
                         "--field-strength", "8.9", "--tilt-deg", "32.1", "--param", "phi0_gv=0.35", "--param", "phi1_gv=3.9",
                         "--param", "R0_mod_gv=0.5", "--lis-normalization", "1e4", "--lis-index", "2.7")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(out["charge_dependent"])
        self.assertEqual([round(pt["phi_effective_gv"], 2) for pt in out["points"]], [0.90, 0.82, 0.80])
        self.assertTrue(all(pt["qa_negative"] for pt in out["points"]))

    def test_limits(self):
        b, tilt = 5.0, 60.0
        ff = 0.35 * b / 4.0
        self.assertEqual(self.phi(2.0, b, tilt, "pos", "pos"), ff)       # qA > 0: no drift term
        self.assertEqual(self.phi(2.0, b, tilt, "neg", "neg"), ff)
        self.assertGreater(self.phi(2.0, b, tilt, "neg", "pos"), ff)     # qA < 0
        self.assertEqual(self.phi(2.0, b, tilt, "neg", "pos", dict(self.BEST, phi1_gv=0.0)), ff)
        self.assertEqual(self.phi(2.0, b, 0.0, "neg", "pos"), ff)        # a flat current sheet
        far = self.phi(1e4, b, tilt, "neg", "pos") - ff                  # R >> R0: the term falls as R0 / R
        self.assertAlmostEqual(far / (3.9 * (b / 4) * (tilt / 90) ** 4 * 0.5 / 1e4), 1.0, delta=1e-3)

    def test_units_and_dimensions(self):
        """The rigidity term depends on R / R0 only, B on B / 4 nT only, the tilt on alpha / (pi/2) only: rescaling
        the inputs together leaves Phi unchanged; Phi is linear in phi0 and phi1 (GV)."""
        base = smm.drift_shape(2.0, 0.9, 0.5)
        self.assertAlmostEqual(smm.drift_shape(2000.0, 0.9, 500.0), base, delta=1e-12 * base)   # GV -> MV
        self.assertAlmostEqual((math.radians(60.0) / (math.pi / 2)) ** 4, (60.0 / 90.0) ** 4, delta=1e-15)
        one = self.phi(2.0, 5.0, 60.0, "neg", "pos")
        twice = self.phi(2.0, 10.0, 60.0, "neg", "pos")
        self.assertAlmostEqual(twice, 2 * one, delta=1e-12)              # linear in B / 4 nT
        scaled = self.phi(2.0, 5.0, 60.0, "neg", "pos", {"phi0_gv": 0.7, "phi1_gv": 7.8, "R0_mod_gv": 0.5})
        self.assertAlmostEqual(scaled, 2 * one, delta=1e-12)

    def test_rigidity_and_beta_of_the_nucleus(self):
        """For a nucleus, R = p / |Z| and beta = p / E of the whole nucleus: 4He at R = 2 GV against a proton."""
        he = self.phi(2.0, 5.0, 60.0, "neg", "pos", mass=3.727379, charge=2)
        p = 4.0
        beta = p / math.sqrt(p * p + 3.727379 ** 2)
        want = 0.35 * 1.25 + 3.9 * 1.25 * smm.drift_shape(2.0, beta, 0.5) * (60 / 90) ** 4
        self.assertAlmostEqual(he, want, delta=1e-12)
        self.assertGreater(he, self.phi(2.0, 5.0, 60.0, "neg", "pos"))   # slower at the same rigidity

    def test_per_period_form_equals_eq_12(self):
        b, tilt = 5.5, 50.0
        g, f = b / 4.0, (tilt / 90.0) ** 4
        for r in (0.7, 1.5, 9.0):
            p = r
            ek = math.sqrt(p * p + PROTON_MASS ** 2) - PROTON_MASS
            per = smm.effective_phi("cholis2016-per-period",
                                    {"phi_gv": 0.35 * g, "drift_gv": 3.9 * g * f, "R0_mod_gv": 0.5}, ek, PROTON_MASS,
                                    1, {"polarity": "neg", "charge_sign": "pos"})
            self.assertAlmostEqual(per, self.phi(r, b, tilt, "neg", "pos"), delta=1e-12)

    def test_below_r0_is_noted(self):
        proc, out = tool("modulate", "--model", "cholis2016-per-period", "--energy", "0.3", "--energy-kind", "rigidity",
                         "--mass", PROTON_MASS, "--charge", "1", "--charge-sign", "pos", "--polarity", "neg",
                         "--param", "phi_gv=0.4", "--param", "drift_gv=0.1", "--param", "R0_mod_gv=0.5",
                         "--lis-normalization", "1e4", "--lis-index", "2.7")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(out["note"].startswith("below-R0"))


class Refusals(unittest.TestCase):
    BASE = ["modulate", "--energy", "1", "--mass", "0.938272", "--charge", "1", "--lis-normalization", "1",
            "--lis-index", "2.7"]

    def refused(self, *args):
        proc, out = tool(*self.BASE, *args)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertEqual(out["error_kind"], "invalid-input")
        self.assertNotIn("Traceback", proc.stderr)
        return out["error"]

    def test_charge_dependent_model_needs_charge_sign_and_polarity(self):
        params = ["--param", "phi0_gv=0.35", "--param", "phi1_gv=3.9", "--param", "R0_mod_gv=0.5", "--field-strength", "5",
                  "--tilt-deg", "40"]
        self.assertIn("charge_sign", self.refused("--model", "cholis2016", *params, "--polarity", "pos").replace(
            "charge-sign", "charge_sign"))
        self.assertIn("polarity", self.refused("--model", "cholis2016", *params, "--charge-sign", "pos"))
        self.assertIn("field-strength", self.refused("--model", "cholis2016", "--param", "phi0_gv=0.35", "--param",
                                               "phi1_gv=3.9", "--param", "R0_mod_gv=0.5", "--tilt-deg", "40",
                                               "--polarity", "pos", "--charge-sign", "pos"))

    def test_parameters_are_exact(self):
        self.refused("--model", "force-field")                                       # missing
        self.refused("--model", "force-field", "--param", "phi_gv=0.5", "--param", "phi0_gv=0.3")   # unknown
        self.refused("--model", "force-field", "--param", "phi_gv=0.5", "--param", "phi_gv=0.6")    # twice
        self.refused("--model", "force-field", "--param", "phi_gv=nan")
        self.refused("--model", "force-field", "--param", "phi_gv=-0.1")
        self.refused("--model", "force-field", "--param", "phi_gv=0.5", "--charge-sign", "pos")     # takes no sign
        self.refused("--model", "cholis2016-per-period", "--param", "phi_gv=0.5", "--param", "drift_gv=0.1",
                     "--param", "R0_mod_gv=0", "--polarity", "pos", "--charge-sign", "neg")
        self.refused("--model", "cholis2016", "--param", "phi0_gv=0.35", "--param", "phi1_gv=3.9", "--param",
                     "R0_mod_gv=0.5", "--field-strength", "5", "--tilt-deg", "95", "--polarity", "pos", "--charge-sign",
                     "neg")
        self.refused("--model", "spherical-cow", "--param", "phi_gv=0.5")

    def test_no_extrapolation_of_a_table(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "lis.json"
            path.write_text(json.dumps({"variable": "Ek_total", "points": [[0.5, 10.0], [1.2, 3.0]]}))
            proc, out = tool("modulate", "--model", "force-field", "--param", "phi_gv=0.5", "--energy", "1.0",
                             "--mass", "0.938272", "--charge", "1", "--lis-table", str(path))
            self.assertEqual(proc.returncode, 2)
            self.assertIn("outside the table", out["error"])


class Declarations(unittest.TestCase):
    def test_models_declare_charge_dependence(self):
        proc, out = tool("models")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        dep = {k: v["charge_dependent"] for k, v in out["models"].items()}
        self.assertEqual(dep, {"force-field": False, "energy-dependent-ff": False, "cholis2016": True,
                               "cholis2016-per-period": True})
        self.assertEqual(sorted(out["models"]["cholis2016"]["parameters"]), ["R0_mod_gv", "phi0_gv", "phi1_gv"])
        for decl in out["models"].values():
            self.assertTrue(all(u == "GV" for u in decl["parameters"].values()))
            if decl["charge_dependent"]:
                self.assertTrue({"charge_sign", "polarity"} <= set(decl["inputs"]))

    def test_contract_passes_tool_contract_py(self):
        """M1-4, with the help check (each operation is a subcommand whose usage line lists the declared options)."""
        proc = run(PLUGIN / "contracts" / "tool_contract.py", CONTRACT, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"], "pass")
        doc = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertEqual([op["operation_id"] for op in doc["operations"]], ["modulate", "inputs", "models"])


class HeliosphericInputs(unittest.TestCase):
    """inputs: rotation averages through bartels_rotation.py average, with the lag (rotation 2426 starts 2011-05-15)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        start = dt.date(2011, 3, 1)
        cls.days = [start + dt.timedelta(days=k) for k in range(150)]
        cls.tilt, cls.field = Path(cls.tmp.name) / "tilt.csv", Path(cls.tmp.name) / "field.csv"
        for path, col, f in ((cls.tilt, "tilt_deg", lambda k: 40.0 + 0.1 * k), (cls.field, "b_nt", lambda k: 5.0)):
            with path.open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["date", col])
                for k, d in enumerate(cls.days):
                    w.writerow([d.isoformat(), f(k)])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def inputs(self, lag, *extra):
        return tool("inputs", "--tilt-series", self.tilt, "--tilt-column", "tilt_deg", "--field-series", self.field,
                    "--field-column", "b_nt", "--date-column", "date", "--rotation", "2426", "2427",
                    "--helio-lag-days", lag, "--min-coverage", "0.9", "--polarity", "neg", *extra)

    def test_averages_with_lag(self):
        for lag in (0, 27, 30):
            proc, out = self.inputs(lag)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            row = out["heliosphere"]["br2426"]
            first = (dt.date(2011, 5, 15) - dt.timedelta(days=lag) - self.days[0]).days
            want = sum(40.0 + 0.1 * k for k in range(first, first + 27)) / 27
            with self.subTest(lag=lag):
                self.assertAlmostEqual(row["tilt_deg"], want, delta=1e-9)
                self.assertEqual(row["b_tot_nt"], 5.0)
                self.assertEqual(row["polarity"], "neg")
                self.assertTrue(out["complete"])

    def test_incomplete_coverage_is_exit_3(self):
        proc, out = tool("inputs", "--tilt-series", self.tilt, "--tilt-column", "tilt_deg", "--field-series",
                         self.field, "--field-column", "b_nt", "--date-column", "date", "--rotation", "2430",
                         "--helio-lag-days", "0", "--min-coverage", "0.9", "--polarity", "neg")
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertEqual(out["status"], "incomplete")
        self.assertFalse(out["complete"])


if __name__ == "__main__":
    unittest.main()
