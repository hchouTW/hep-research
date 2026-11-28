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
# Table II entries outside their printed-precision bound: one, an apparent slip in the source (see the test)
CHOLIS_TABLE_EXCEPTIONS = {("01-06/14", "neg", 2.0)}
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
                 {"field-strength": b, "tilt-deg": tilt, "polarity": "pos", "charge-sign": "pos", "rigidity-side": "toa"},
                 0.35 * g),
                ("cholis2016", {"phi0_gv": 0.35, "phi1_gv": 0.0, "R0_mod_gv": 0.5},
                 {"field-strength": b, "tilt-deg": tilt, "polarity": "neg", "charge-sign": "pos", "rigidity-side": "lis"},
                 0.35 * g),
                ("cholis2016-per-period", {"phi_gv": 0.48, "drift_gv": 0.3, "R0_mod_gv": 0.5},
                 {"polarity": "neg", "charge-sign": "neg", "rigidity-side": "lis"}, 0.48),
                ("cholis2016-per-period", {"phi_gv": 0.48, "drift_gv": 0.0, "R0_mod_gv": 0.5},
                 {"polarity": "pos", "charge-sign": "neg", "rigidity-side": "toa"}, 0.48)]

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

    def test_species_other_than_the_proton_are_flagged(self):
        """F3: Corti et al. fit protons only; a nucleus carries the note outside-validated-species, a proton not."""
        common = ["modulate", "--model", "energy-dependent-ff", "--param", "low_energy_phi_gv=0.6", "--param",
                  "high_energy_phi_gv=0.4", "--energy", "1.0", "--lis-normalization", "1", "--lis-index", "2.7"]
        proc, out = tool(*common, "--mass", "0.938272", "--charge", "1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("note", out)
        proc, out = tool(*common, "--mass", "3.727379", "--charge", "2")
        self.assertTrue(out["note"].startswith("outside-validated-species"))
        proc, out = tool(*common, "--mass", "1.875613", "--charge", "1")   # a deuteron: Z = 1, not the proton mass
        self.assertTrue(out["note"].startswith("outside-validated-species"))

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

    # era, experiment, |B| (nT), alpha (deg), polarity A, Phi(q>0) at R = 1, 2, 3 GV, Phi(q<0) at R = 1, 2, 3 GV
    # (f ~ alpha^4; the parenthesised f ~ alpha values are not used)
    CHOLIS_TABLE = [   # all 27 eras of Table II (p. 10), transcribed from the arXiv v3 text
        ("07/92", "IMAX", 8.9, 32.1, "pos", (0.78, 0.78, 0.78), (0.90, 0.82, 0.80)),
        ("07/93", "BESS", 7.9, 35.4, "pos", (0.69, 0.69, 0.69), (0.85, 0.75, 0.72)),
        ("07/97", "BESS", 6.4, 22.6, "pos", (0.56, 0.56, 0.56), (0.58, 0.57, 0.56)),
        ("05/98", "CAPRICE", 4.3, 46.3, "pos", (0.38, 0.38, 0.38), (0.63, 0.46, 0.43)),
        ("06/98", "AMS-01", 4.5, 45.2, "pos", (0.39, 0.39, 0.39), (0.63, 0.48, 0.44)),
        ("07/98", "BESS", 4.6, 46.6, "pos", (0.40, 0.40, 0.40), (0.68, 0.50, 0.46)),
        ("07/99", "BESS", 5.8, 73.9, "pos", (0.51, 0.51, 0.51), (2.71, 1.26, 0.97)),
        ("08/02", "BESS", 7.6, 55.1, "neg", (1.54, 0.96, 0.85), (0.66, 0.66, 0.66)),
        ("12/04", "BESS Polar I", 6.4, 46.5, "neg", (0.95, 0.69, 0.64), (0.56, 0.56, 0.56)),
        ("07-12/06", "PAMELA", 5.2, 34.2, "neg", (0.54, 0.48, 0.47), (0.45, 0.45, 0.45)),
        ("01-06/07", "PAMELA", 4.9, 32.1, "neg", (0.49, 0.45, 0.44), (0.43, 0.43, 0.43)),
        ("07-12/07", "PAMELA", 4.4, 31.1, "neg", (0.44, 0.40, 0.40), (0.39, 0.39, 0.39)),
        ("12/07", "BESS Polar II", 4.5, 32.5, "neg", (0.45, 0.41, 0.40), (0.39, 0.39, 0.39)),
        ("01-06/08", "PAMELA", 4.5, 34.7, "neg", (0.47, 0.42, 0.41), (0.39, 0.39, 0.39)),
        ("07-12/08", "PAMELA", 4.2, 28.8, "neg", (0.40, 0.38, 0.37), (0.37, 0.37, 0.37)),
        ("01-06/09", "PAMELA", 4.0, 21.5, "neg", (0.36, 0.36, 0.35), (0.35, 0.35, 0.35)),
        ("07-12/09", "PAMELA", 4.1, 18.7, "neg", (0.36, 0.36, 0.36), (0.36, 0.36, 0.36)),
        ("01-06/10", "PAMELA", 4.7, 39.7, "neg", (0.56, 0.46, 0.44), (0.41, 0.41, 0.41)),
        ("07-12/10", "PAMELA", 4.6, 39.9, "neg", (0.55, 0.45, 0.43), (0.40, 0.40, 0.40)),
        ("01-06/11", "PAMELA", 4.7, 48.3, "neg", (0.73, 0.52, 0.48), (0.41, 0.41, 0.41)),
        ("07-12/11", "AMS-02/PAMELA", 4.7, 60.5, "neg", (1.21, 0.69, 0.58), (0.41, 0.41, 0.41)),
        ("01-06/12", "AMS-02/PAMELA", 4.8, 67.2, "neg", (1.66, 0.85, 0.68), (0.42, 0.42, 0.42)),
        ("01-06/14", "AMS-02", 5.3, 67.3, "pos", (0.46, 0.46, 0.46), (1.83, 0.92, 0.75)),
        ("07-12/14", "AMS-02", 5.6, 62.0, "pos", (0.49, 0.49, 0.49), (1.54, 0.85, 0.71)),
        ("01-06/15", "AMS-02", 6.6, 56.6, "pos", (0.58, 0.58, 0.58), (1.44, 0.87, 0.76)),
        ("07-12/15", "AMS-02", 7.0, 51.5, "pos", (0.61, 0.61, 0.61), (1.24, 0.83, 0.74)),
        ("01-06/16", "AMS-02", 6.7, 48.8, "pos", (0.59, 0.59, 0.59), (1.07, 0.75, 0.69)),
    ]
    BEST = {"phi0_gv": 0.35, "phi1_gv": 3.9, "R0_mod_gv": 0.5}

    def phi(self, rigidity, b, tilt, polarity, sign, params=None, mass=PROTON_MASS, charge=1):
        p = rigidity * charge
        ek = math.sqrt(p * p + mass * mass) - mass
        return smm.effective_phi("cholis2016", params or self.BEST, ek, mass, charge,
                                 {"b_tot_nt": b, "tilt_deg": tilt, "polarity": polarity, "charge_sign": sign})

    def printed_bound(self, r, b, tilt, pol, sign):
        """|dPhi/dB| 0.05 nT + |dPhi/dalpha| 0.05 deg + 0.005 GV: the table prints B to 0.1 nT, alpha to 0.1 degree
        and Phi to 0.01 GV, propagated linearly."""
        h = 1e-6
        d_b = (self.phi(r, b + h, tilt, pol, sign) - self.phi(r, b - h, tilt, pol, sign)) / (2 * h)
        d_a = (self.phi(r, b, min(tilt + h, 90.0), pol, sign) - self.phi(r, b, tilt - h, pol, sign)) / (2 * h)
        return abs(d_b) * 0.05 + abs(d_a) * 0.05 + 0.005 + 1e-9

    def test_cholis_table(self):
        """All 162 values of Table II, each within its own printed-precision bound, with one documented exception."""
        self.assertEqual(len(self.CHOLIS_TABLE), 27)
        worst, checked = 0.0, 0
        for era, _, b, tilt, pol, pos, neg in self.CHOLIS_TABLE:
            for sign, tab in (("pos", pos), ("neg", neg)):
                for r, want in zip((1.0, 2.0, 3.0), tab):
                    got = self.phi(r, b, tilt, pol, sign)
                    worst = max(worst, abs(got - want))
                    checked += 1
                    if (era, sign, r) in CHOLIS_TABLE_EXCEPTIONS:
                        continue
                    with self.subTest(era=era, sign=sign, R=r):
                        self.assertLessEqual(abs(got - want), self.printed_bound(r, b, tilt, pol, sign))
        self.assertEqual(checked, 162)
        print(f"\nTable II: largest |Phi - Phi_table| = {worst:.4f} GV over {checked} values", file=sys.stderr)

    def test_cholis_table_exception_is_inconsistent_with_its_own_inputs(self):
        """01-06/14, q < 0, R = 2 GV prints 0.92 GV. Eq. (12) gives 0.9378 GV, and even the lower edges of the printed
        inputs (5.25 nT, 67.25 degrees) give about 0.928 GV, while R = 1 and 3 GV of the same row agree: an
        apparent slip in the source, not in the code."""
        got = self.phi(2.0, 5.3, 67.3, "pos", "neg")
        self.assertAlmostEqual(got, 0.9378, delta=5e-5)
        low_edges = self.phi(2.0, 5.25, 67.25, "pos", "neg")
        self.assertGreater(low_edges - 0.005, 0.92)   # beyond the printed Phi's own rounding as well
        for r, want in ((1.0, 1.83), (3.0, 0.75)):
            self.assertLessEqual(abs(self.phi(r, 5.3, 67.3, "pos", "neg") - want),
                                 self.printed_bound(r, 5.3, 67.3, "pos", "neg"))

    def test_beta_of_the_proton_mass_is_what_the_cholis_table_supports(self):
        """Table II supports beta of the proton mass: with beta = 1 the 01-06/14 q < 0 value at 1 GV would be about
        1.47 GV against the printed 1.83 GV (and the code's 1.848 GV)."""
        g, f = 5.3 / 4.0, (67.3 / 90.0) ** 4
        beta_one = 0.35 * g + 3.9 * g * smm.drift_shape(1.0, 1.0, 0.5) * f
        self.assertAlmostEqual(beta_one, 1.47, delta=0.01)
        self.assertAlmostEqual(self.phi(1.0, 5.3, 67.3, "pos", "neg"), 1.848, delta=5e-4)

    def test_cholis_table_first_row_through_the_cli(self):
        proc, out = tool("modulate", "--model", "cholis2016", "--energy", "1", "2", "3", "--energy-kind", "rigidity",
                         "--mass", PROTON_MASS, "--charge", "1", "--charge-sign", "neg", "--polarity", "pos",
                         "--field-strength", "8.9", "--tilt-deg", "32.1", "--rigidity-side", "toa", "--param",
                         "phi0_gv=0.35", "--param", "phi1_gv=3.9",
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

    # Phi (GV) on the two sides for 01-06/14, q < 0, best-fit parameters (physics review of M1, F1, side.py), and the
    # TOA-side over LIS-side flux for a LIS falling as (T + m)^-2.7 in total energy
    SIDES = {1.0: (1.848, 0.914, 0.18), 2.0: (0.938, 0.774, 0.77), 5.0: (0.630, 0.611, 0.98), 10.0: (0.545, 0.541, 1.00)}

    def side_points(self, side, lis_path):
        proc, out = tool("modulate", "--model", "cholis2016", "--energy", *map(str, self.SIDES), "--energy-kind",
                         "rigidity", "--mass", PROTON_MASS, "--charge", "1", "--charge-sign", "neg", "--polarity",
                         "pos", "--field-strength", "5.3", "--tilt-deg", "67.3", "--rigidity-side", side, "--param",
                         "phi0_gv=0.35", "--param", "phi1_gv=3.9", "--param", "R0_mod_gv=0.5", "--lis-table",
                         lis_path)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return out["points"]

    def test_rigidity_side_alternatives(self):
        """F1: the TOA and LIS readings of R and beta agree at high R and differ at low R by the reviewer's amounts;
        the LIS reading is self-consistent (T_LIS = T + |Z| Phi(R(T_LIS)))."""
        with tempfile.TemporaryDirectory() as scratch:
            lis_r = Path(scratch) / "lis-r.json"
            pts_r = []
            for k in range(-40, 61):   # J ~ (T + m)^-2.7 per GeV, written per GV: dJ/dR = dJ/dT beta (Z = 1)
                r = 10 ** (k / 20.0)
                ek = math.sqrt(r * r + PROTON_MASS ** 2) - PROTON_MASS
                pts_r.append([r, (ek + PROTON_MASS) ** -2.7 * r / math.sqrt(r * r + PROTON_MASS ** 2)])
            lis_r.write_text(json.dumps({"variable": "rigidity", "points": pts_r}), encoding="utf-8")
            toa, lis = self.side_points("toa", lis_r), self.side_points("lis", lis_r)
        for (r, (phi_toa, phi_lis, ratio)), a, b in zip(self.SIDES.items(), toa, lis):
            with self.subTest(R=r):
                self.assertEqual((a["rigidity_side"], b["rigidity_side"]), ("toa", "lis"))
                self.assertAlmostEqual(a["phi_effective_gv"], phi_toa, delta=5e-4)
                self.assertAlmostEqual(b["phi_effective_gv"], phi_lis, delta=5e-4)
                self.assertAlmostEqual(a["flux_toa"] / b["flux_toa"], ratio, delta=5e-3)
                # self-consistency: Phi at the LIS energy equals phi_eff
                ek_lis = b["kinetic_energy_lis_gev"]
                again = smm.effective_phi("cholis2016", self.BEST, ek_lis, PROTON_MASS, 1,
                                          {"b_tot_nt": 5.3, "tilt_deg": 67.3, "polarity": "pos", "charge_sign": "neg"})
                self.assertAlmostEqual(again, b["phi_effective_gv"], delta=1e-12)
                self.assertAlmostEqual(b["rigidity_read_gv"],
                                       math.sqrt(ek_lis * (ek_lis + 2 * PROTON_MASS)), delta=1e-9)
        high = smm.solve_phi("cholis2016", self.BEST, 1000.0, PROTON_MASS, 1,
                             {"b_tot_nt": 5.3, "tilt_deg": 67.3, "polarity": "pos", "charge_sign": "neg",
                              "rigidity_side": "lis"})[0]
        self.assertLess(abs(high / self.phi(1000.9, 5.3, 67.3, "pos", "neg") - 1), 1e-3)   # they agree at high R
        same = smm.solve_phi("cholis2016", self.BEST, 0.5, PROTON_MASS, 1,
                             {"b_tot_nt": 5.3, "tilt_deg": 67.3, "polarity": "pos", "charge_sign": "pos",
                              "rigidity_side": "lis"})[0]
        self.assertAlmostEqual(same, 0.35 * 5.3 / 4, delta=1e-12)   # qA > 0: no rigidity dependence, one answer

    def test_zero_potential_is_the_identity(self):
        """phi_eff = 0 in every model (all potentials 0) returns the LIS."""
        base = ["--energy", "1", "3", "--mass", "0.938272", "--charge", "1", "--lis-normalization", "1e4",
                "--lis-index", "2.7"]
        cases = [("force-field", ["--param", "phi_gv=0"]),
                 ("energy-dependent-ff", ["--param", "low_energy_phi_gv=0", "--param", "high_energy_phi_gv=0"]),
                 ("cholis2016", ["--param", "phi0_gv=0", "--param", "phi1_gv=0", "--param", "R0_mod_gv=0.5",
                                 "--field-strength", "5", "--tilt-deg", "60", "--polarity", "neg", "--charge-sign",
                                 "pos", "--rigidity-side", "lis"]),
                 ("cholis2016-per-period", ["--param", "phi_gv=0", "--param", "drift_gv=0", "--param",
                                            "R0_mod_gv=0.5", "--polarity", "neg", "--charge-sign", "pos",
                                            "--rigidity-side", "toa"])]
        for model, args in cases:
            proc, out = tool("modulate", "--model", model, *base, *args)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            for pnt in out["points"]:
                with self.subTest(model=model, x=pnt["energy_toa"]):
                    self.assertEqual(pnt["phi_effective_gv"], 0.0)
                    self.assertAlmostEqual(pnt["flux_toa"] / pnt["flux_lis"], 1.0, delta=1e-15)

    def test_below_r0_is_noted(self):
        proc, out = tool("modulate", "--model", "cholis2016-per-period", "--energy", "0.3", "--energy-kind", "rigidity",
                         "--mass", PROTON_MASS, "--charge", "1", "--charge-sign", "pos", "--polarity", "neg",
                         "--rigidity-side", "toa", "--param", "phi_gv=0.4", "--param", "drift_gv=0.1", "--param",
                         "R0_mod_gv=0.5",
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

    def test_rigidity_side_and_field_range(self):
        cholis = ["--model", "cholis2016", "--param", "phi0_gv=0.35", "--param", "phi1_gv=3.9", "--param",
                  "R0_mod_gv=0.5", "--tilt-deg", "40", "--polarity", "pos", "--charge-sign", "neg"]
        self.assertIn("rigidity-side", self.refused(*cholis, "--field-strength", "5"))        # no side: refused
        self.refused(*cholis, "--field-strength", "5", "--rigidity-side", "earth")
        self.assertIn("nT", self.refused(*cholis, "--field-strength", "5e-9", "--rigidity-side", "toa"))   # in T
        self.refused(*cholis, "--field-strength", "50000", "--rigidity-side", "toa")          # in G x 1e4 or pT
        self.refused("--model", "force-field", "--param", "phi_gv=0.5", "--rigidity-side", "toa")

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

    def test_lag_is_a_whole_number_of_days(self):
        proc, out = self.inputs("1.5")
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn("whole number", out["error"])

    def test_incomplete_coverage_is_exit_3(self):
        proc, out = tool("inputs", "--tilt-series", self.tilt, "--tilt-column", "tilt_deg", "--field-series",
                         self.field, "--field-column", "b_nt", "--date-column", "date", "--rotation", "2430",
                         "--helio-lag-days", "0", "--min-coverage", "0.9", "--polarity", "neg")
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertEqual(out["status"], "incomplete")
        self.assertFalse(out["complete"])


if __name__ == "__main__":
    unittest.main()
