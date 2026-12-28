"""Detection limit, tolerance and standard error of the Geant4 slab benchmarks (sci-fix evidence).

Every case goes through geant4_benchmarks.run_benchmark(benchmark, study, folder) on block summaries, an interface that
the commits before the corrections have too. Expected values come from SciPy, SymPy, numerical integration, or from
the meaning of the reported number: a detection limit promises that a shift of its size is caught with a probability
of 0.977 (program spec A1.10), and a standard error is the scatter of the reported value over repeated runs.
Acceptance bands were fixed before the first run: three binomial standard errors for a fraction of toys. All events
SYNTHETIC, all seeds fixed."""
import contextlib
import io
import json
import math
import random
import statistics
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
REF = PLUGIN / "examples" / "geant4-thin-silicon" / "refdata" / "pdg-silicon-2024.json"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-detector" / "scripts"))
import geant4_benchmarks as G  # noqa: E402  (run_benchmark only; no expected value comes from it)
from core.simulation import summary as S  # noqa: E402
try:
    from scipy import stats
except ImportError:
    stats = None
try:
    import sympy
except ImportError:
    sympy = None

K = 16                                       # blocks, one event each
ACCURACY, K_SIGMA = 0.03, 3.0
ION, DENSITY, THICK_MM = 1.665, 2.329, 0.3   # 300 MeV muon in silicon: printed ionization loss (PDG muon table)
LOSS = ION * DENSITY * THICK_MM / 10         # MeV
TRANSMITTED = [{"column": "primary_fate", "op": "==", "value": 1},
               {"column": "primary_end_process", "op": "==", "value": "Transportation"}]
STOPPED = [{"column": "primary_fate", "op": "==", "value": 0}] + [
    {"column": "primary_end_process", "op": "!contains", "value": h}
    for h in ("Inelastic", "hadElastic", "nCapture", "CoulombScat")]


def silicon():
    v = json.loads(REF.read_text(encoding="utf-8"))["values"]
    return {"name": "Si_study", "density_g_cm3": DENSITY, "z_over_a": 14 / 28.0855, "z": 14, "a_g_mole": 28.0855,
            "mean_excitation_eV": v["mean_excitation_eV"], "reference_origin": "independent",
            "sternheimer": {k: x for k, x in v["sternheimer"].items() if k != "I_eV"},
            "radiation_length_mm": 93.7, "reference_source": "PDG atomic and nuclear properties, silicon, 2024"}


STUDY = {"schema": "geant4-study-spec/1", "materials": [silicon()]}


class _Runs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.d = Path(folder.name)

    def summary(self, name, losses, high):
        """The block summary of a run whose K blocks (one transmitted primary each) lost `losses` MeV."""
        rows = [{"event": i, "primary_eloss_MeV": x, "primary_fate": 1, "primary_end_process": "Transportation"}
                for i, x in enumerate(losses)]
        decl = [{"name": "loss", "source_column": "primary_eloss_MeV", "selection": TRANSMITTED,
                 "bins": {"lo": 0.0, "hi": high, "width": high / 10}}]
        (self.d / name).write_text(json.dumps(S.build(rows, decl, 1, len(rows))))
        return name

    def loss_benchmark(self, nominal, control=None, high=10 * LOSS, **over):
        b = {"benchmark": "stopping-power", "summary": self.summary("nominal.json", nominal, high),
             "observable": "loss", "particle": "mu-", "energy_MeV": 300.0, "material": "Si_study", "slab": "Si", "thickness_mm": THICK_MM,
             "tolerance": {"reference_accuracy_relative": ACCURACY, "k_sigma": K_SIGMA}}
        if control is not None:
            b["negative_controls"] = [{"summary": self.summary("control.json", control, high), "injected": "loss"}]
        return G.run_benchmark({**b, **over}, STUDY, self.d)


def one_control(result):
    return result["negative_control"]["controls"][0]


def scaled(centre, scatter, normals, unit=LOSS):
    return [unit * (1 + centre + scatter * z) for z in normals]


OFFSETS = (-0.3, -0.1, -0.06, 0.0, 0.06, 0.1, 0.3)
ZIGZAG = [(-1) ** i for i in range(K)]      # mean 0: K / 2 blocks each at 1 + offset + scatter and 1 + offset - scatter


@unittest.skipUnless(stats, "the oracle is scipy.stats")
class ToleranceUnits(_Runs):
    """GEANT4-TOLERANCE-SE-OWN-MEAN: |value - reference| / reference is compared with accuracy + k SE / reference,
    whatever the value is. Three benchmarks: stopping-power, range, longitudinal-profile."""
    TMAX = 4.42 / 0.5
    LAYERS = [t for t in range(1, 21) if t not in (5, 7, 10)]

    def range_benchmark(self, values):
        """values: the end depth of each block over the table's range, 1 g/cm2 at 100 MeV."""
        rows = [{"event": i, "primary_end_x_mm": 10 / DENSITY * v, "primary_fate": 0, "primary_end_process": "ionIoni"}
                for i, v in enumerate(values)]
        decl = [{"name": "depth", "source_column": "primary_end_x_mm", "selection": STOPPED,
                 "bins": {"lo": 0.0, "hi": 100.0, "width": 10.0}}]
        (self.d / "range.json").write_text(json.dumps(S.build(rows, decl, 1, K)))
        (self.d / "table.json").write_text(json.dumps({"source": "SYNTHETIC", "points": [
            {"energy_MeV": e, "projected_range_g_cm2": r} for e, r in ((50, 0.3), (100, 1.0), (200, 3.0))]}))
        return G.run_benchmark({"benchmark": "range", "summary": "range.json", "observable": "depth",
                                "particle": "proton", "energy_MeV": 100, "material": "Si_study", "slab": "Si",
                                "thickness_mm": 50.0, "reference_table": "table.json", "tolerance": {
                                    "reference_accuracy_relative": ACCURACY, "k_sigma": K_SIGMA}}, STUDY, self.d)

    def profile_benchmark(self, values):
        """values: the shower maximum of each block over the published one; SciPy's gamma density in depth."""
        cols = {t: f"edep_copy{t}_MeV" for t in self.LAYERS}
        rows = [{"event": i, **{c: 1.0 + 4000 * float(stats.gamma.pdf(t, 5.42, scale=2.0 * v))
                                for t, c in cols.items()}}
                for i, v in enumerate(values)]
        decl = [{"name": f"layer{t}", "source_column": c, "bins": {"lo": 0, "hi": 1e6, "width": 1e6}}
                for t, c in cols.items()]
        (self.d / "profile.json").write_text(json.dumps(S.build(rows, decl, 1, K)))
        return G.run_benchmark({"benchmark": "longitudinal-profile", "summary": "profile.json", "particle": "e-",
                                "energy_MeV": 1e5, "layers": [{"t": t, "observable": f"layer{t}"} for t in self.LAYERS],
                                "published": {"alpha": [5.42, 0.0], "beta": [0.5, 0.0], "source": "SYNTHETIC"},
                                "systematic_relative": ACCURACY, "tolerance": {"k_sigma": K_SIGMA}}, STUDY, self.d)

    def results(self, scatter):
        """(benchmark, offset, block values over the reference, result)"""
        for name, make in (("stopping-power", lambda v: self.loss_benchmark([LOSS * x for x in v])),
                           ("range", self.range_benchmark), ("longitudinal-profile", self.profile_benchmark)):
            for offset in OFFSETS if name != "longitudinal-profile" else (-0.1, 0.0, 0.1):  # its fits are slow
                values = [1 + offset + scatter * z for z in ZIGZAG]
                yield name, offset, values, make(values)

    def test_tolerance_against_scipy(self):
        """17 benchmarks: accuracy + 3 scipy.stats.sem of the block values over the reference. Band: 1 % of the
        statistical part (the printed ionization loss and the script's Bethe value differ by up to 0.3 %; fit
        precision)."""
        for name, offset, values, r in self.results(0.03):
            with self.subTest(benchmark=name, offset=offset):
                want = K_SIGMA * float(stats.sem(values))
                self.assertLess(abs(r["tolerance"]["parts"]["mc_statistics"] / want - 1), 0.01)
                self.assertAlmostEqual(r["tolerance"]["total"], ACCURACY + want, delta=0.01 * want)

    @unittest.skipUnless(sympy, "the closed form comes from SymPy")
    def test_tolerance_in_closed_form(self):
        """SymPy's variance of one block drawn from the K blocks 1 + offset + s and 1 + offset - s: the SE is s /
        sqrt(K - 1) of the reference and the offset drops out."""
        from sympy.stats import FiniteRV, variance
        offset, s = sympy.symbols("offset s", positive=True)
        half = sympy.Rational(1, 2)
        block = FiniteRV("block", {1 + offset + s: half, 1 + offset - s: half})
        se = sympy.simplify(sympy.sqrt(variance(block) / (K - 1)))
        self.assertEqual(se.free_symbols, {s})
        want = K_SIGMA * float(se.subs(s, 0.02))
        for name, offset, _, r in self.results(0.02):
            with self.subTest(benchmark=name, offset=offset):
                self.assertLess(abs(r["tolerance"]["parts"]["mc_statistics"] / want - 1), 0.01)

    def test_same_error_and_same_distance_give_the_same_verdict(self):
        """Invariant: with one scatter, a value above and a value below the reference by the same distance get the
        same tolerance (1 % of it) and the same verdict. SE 0.01 (tolerance 0.06), distances 0.0590 and 0.0610."""
        scatter = 0.01 * math.sqrt(K - 1)
        for name, make in (("range", self.range_benchmark), ("longitudinal-profile", self.profile_benchmark)):
            for distance, verdict in ((0.0590, "pass"), (0.0610, "fail")):
                with self.subTest(benchmark=name, distance=distance):
                    got = [make([1 + sign * distance + scatter * z for z in ZIGZAG]) for sign in (1, -1)]
                    self.assertEqual([r["verdict"] for r in got], [verdict] * 2)
                    totals = [r["tolerance"]["total"] for r in got]
                    self.assertLess(abs(totals[0] / totals[1] - 1), 0.01)

    def test_the_oracle_rejects_the_own_mean(self):
        """Negative control: the rule before the correction (SE over the run's own mean), rebuilt here, is off by more
        than the band for every offset but 0, where the two rules agree."""
        for offset in OFFSETS:
            values = [1 + offset + 0.03 * z for z in ZIGZAG]
            own = float(stats.sem(values)) / statistics.fmean(values)
            self.assertEqual(abs(own / float(stats.sem(values)) - 1) > 0.01, offset != 0, offset)


@unittest.skipUnless(stats, "the oracle is scipy.stats")
class ControlTolerance(_Runs):
    """GEANT4-DL-CONTROL-TOLERANCE: a control is judged with its own tolerance, so the limit contains it."""
    TOYS = 400
    SCATTER = 0.02      # block scatter of the nominal, relative to the reference: SE 0.005

    def caught_at_the_limit(self, ratio, sign, seed, offset=0.0):
        """Fraction of toys whose control, with a true shift equal to the limit reported for the same scatters, is
        caught. ratio: standard error of the control over that of the nominal; offset: true offset of the nominal."""
        rng = random.Random(seed)
        caught = 0
        for _ in range(self.TOYS):
            nominal = scaled(offset, self.SCATTER, [rng.gauss(0, 1) for _ in range(K)])
            z = [rng.gauss(0, 1) for _ in range(K)]
            trial = one_control(self.loss_benchmark(nominal, scaled(offset, ratio * self.SCATTER, z)))
            limit = trial["detection_limit_relative"]
            control = one_control(self.loss_benchmark(nominal, scaled(offset + sign * limit, ratio * self.SCATTER, z)))
            caught += control["status"] == "caught"
        return caught / self.TOYS

    def assert_promise(self, fraction):
        self.assertGreaterEqual(fraction, 0.977 - 3 * math.sqrt(0.977 * 0.023 / self.TOYS))

    def test_wide_controls_at_the_limit_are_caught(self):
        """The promise 0.977 itself, for controls with 2 and 4 times the standard error of the nominal, both signs."""
        for ratio, sign, seed in ((2, 1, 1), (2, -1, 2), (4, 1, 3), (4, -1, 4)):
            with self.subTest(ratio=ratio, sign=sign):
                self.assert_promise(self.caught_at_the_limit(ratio, sign, seed))

    def test_controls_no_wider_than_the_nominal_kept_the_promise(self):
        """Negative control: equal standard errors, also with a nominal off the reference against the shift."""
        self.assert_promise(self.caught_at_the_limit(1, 1, 5))
        self.assert_promise(self.caught_at_the_limit(1, -1, 6, offset=0.02))

    @staticmethod
    def welch(nominal, control, tolerance):
        """tolerance + |offset| + the half-width of SciPy's Welch interval at 0.954 (0.977 on each side)."""
        ci = stats.ttest_ind(control, nominal, equal_var=False).confidence_interval(0.954)
        return tolerance + abs(statistics.fmean(nominal) / LOSS - 1) + (ci.high - ci.low) / 2 / LOSS

    def cases(self):
        rng = random.Random(11)
        for ratio in (0.25, 0.5, 1, 2, 4, 8):
            for shift in (0.08, -0.08, 0.3, -0.3):
                yield (ratio, shift, scaled(0.005, self.SCATTER, [rng.gauss(0, 1) for _ in range(K)]),
                       scaled(0.005 + shift, ratio * self.SCATTER, [rng.gauss(0, 1) for _ in range(K)]))

    def test_limit_against_scipy(self):
        """24 benchmarks: the larger of the two tolerances (3 SciPy standard errors + accuracy), the offset and
        SciPy's Welch interval, within 2 % (the printed ionization loss is within 0.3 % of the script's Bethe
        value)."""
        for ratio, shift, nominal, control in self.cases():
            with self.subTest(ratio=ratio, shift=shift):
                tolerance = ACCURACY + K_SIGMA * max(float(stats.sem(x)) for x in (nominal, control)) / LOSS
                got = one_control(self.loss_benchmark(nominal, control))["detection_limit_relative"]
                self.assertLess(abs(got / self.welch(nominal, control, tolerance) - 1), 0.02)

    def test_the_oracle_rejects_the_tolerance_of_the_nominal(self):
        """Negative control: the rule before the correction, rebuilt here, is off by more than 5 % for every wide
        control."""
        for ratio, shift, nominal, control in self.cases():
            if ratio >= 2:
                own, other = (ACCURACY + K_SIGMA * float(stats.sem(x)) / LOSS for x in (nominal, control))
                self.assertGreater(1 - self.welch(nominal, control, own) / self.welch(nominal, control, other), 0.05)

    def test_a_shift_beyond_the_noise_margin_is_always_caught(self):
        """Invariant: the limit minus its own noise margin t SE lies outside the control's tolerance, for any scatter:
        a control there (1 % further, for the rounding of the reference) has the verdict fail."""
        for ratio in (0.25, 1, 2, 4, 8):
            for sign in (1, -1):
                nominal = scaled(0.0, self.SCATTER, ZIGZAG)
                trial = one_control(self.loss_benchmark(nominal, scaled(0.0, ratio * self.SCATTER, ZIGZAG)))
                se = self.SCATTER / math.sqrt(K - 1)
                squares = [se ** 2, (ratio * se) ** 2]
                nu = sum(squares) ** 2 / sum(x ** 2 / (K - 1) for x in squares)
                edge = trial["detection_limit_relative"] - float(stats.t.ppf(0.977, nu)) * math.sqrt(sum(squares))
                control = scaled(sign * edge * 1.01, ratio * self.SCATTER, ZIGZAG)
                with self.subTest(ratio=ratio, sign=sign):
                    self.assertEqual(one_control(self.loss_benchmark(nominal, control))["status"], "caught")

    def test_multiple_scattering_reference_uses_the_same_rule(self):
        """The detector-level path: a control with a sixteenth of the events has about four times the standard error.
        Its limit is accuracy + 3 SE of the control + |offset| + SciPy's t quantile times the SE of the shift."""
        width, events = 0.0008, 16000
        (self.d / "spec.json").write_text(json.dumps({"elements": [{"name": "Slab"}, {"name": "Plane"}]}))
        for name, n, seed in (("nominal.csv", events, 21), ("wide.csv", events // 16, 22)):
            rng = random.Random(seed)
            (self.d / name).write_text("event_id,track_id,plane_id,dx,dy,dz\n" + "".join(
                f"{e},1,1,1.0,{rng.gauss(0, width)},{rng.gauss(0, width)}\n" for e in range(n)))
        r = G.run_benchmark({
            "benchmark": "multiple-scattering-reference", "element_spec": "spec.json", "crossings": "nominal.csv",
            "measuring_plane": "Plane", "material": "Si_study", "particle": "proton", "momentum_MeV": 1000.0,
            "thickness_mm": 0.3, "tolerance": {"reference_accuracy_relative": 0.02, "k_sigma": K_SIGMA},
            "negative_controls": [{"crossings": "wide.csv", "injected_relative": 0.1}]}, STUDY, self.d)
        c, se_n = one_control(r), r["relative_se"]
        se_c = math.sqrt(c["se_of_shift"] ** 2 - se_n ** 2)
        self.assertGreater(se_c, 2 * se_n)
        nu = c["se_of_shift"] ** 4 / ((se_n ** 4 + se_c ** 4) / (K - 1))
        want = 0.02 + K_SIGMA * se_c + abs(r["relative_difference"]) + float(stats.t.ppf(0.977, nu)) * c["se_of_shift"]
        self.assertAlmostEqual(c["detection_limit_relative"], want, delta=1e-6)


def bethe_symbolic(mass):
    """SymPy's Bethe mean rate S(E) in MeV cm2/g for silicon and a particle of charge 1 (PDG RPP 2024 eqs. 34.4, 34.5
    and 34.7), constants from scipy.constants; returns (S, dS/dE) as functions of the kinetic energy in MeV."""
    from scipy import constants
    v, e = silicon(), sympy.symbols("e", positive=True)
    st, me = v["sternheimer"], constants.value("electron mass energy equivalent in MeV")
    k = 4 * constants.pi * constants.N_A * (constants.value("classical electron radius") * 100) ** 2 * me
    gamma = 1 + e / mass
    beta2, eta = 1 - 1 / gamma ** 2, sympy.sqrt(gamma ** 2 - 1)
    w_max = 2 * me * eta ** 2 / (1 + 2 * gamma * me / mass + (me / mass) ** 2)
    x, ln10 = sympy.log(eta, 10), sympy.log(10)
    delta = sympy.Piecewise((st["delta0"] * 10 ** (2 * (x - st["x0"])), x < st["x0"]),
                            (2 * ln10 * x - st["Cbar"] + st["a"] * (st["x1"] - x) ** st["k"], x < st["x1"]),
                            (2 * ln10 * x - st["Cbar"], True))
    s = k * v["z_over_a"] / beta2 * (sympy.log(2 * me * eta ** 2 * w_max / (v["mean_excitation_eV"] * 1e-6) ** 2) / 2
                                     - beta2 - delta / 2)
    return sympy.lambdify(e, s, "math"), sympy.lambdify(e, sympy.diff(s, e), "math")


class _IntegratedLoss(_Runs):
    """Slabs of silicon in which a proton loses a stated fraction of its energy by SciPy's integral of dE / S."""
    MASS, ENERGY = 938.27208943, 100.0

    @classmethod
    def setUpClass(cls):
        cls.rate, cls.slope = map(staticmethod, bethe_symbolic(cls.MASS))

    def depth(self, energy, end):
        """Areal density (g/cm2) in which the mean energy falls from energy to end."""
        from scipy.integrate import quad
        return quad(lambda e: 1 / self.rate(e), end, energy, epsabs=0, epsrel=1e-10)[0]

    def loss(self, energy, depth):
        """The loss (MeV) in an areal density, from the same integral."""
        from scipy.optimize import brentq
        return energy - brentq(lambda end: self.depth(energy, end) - depth, 0.05 * energy, energy, xtol=1e-12)

    def slab(self, losses, depth, control=None, energy=ENERGY, **over):
        """losses: block values in MeV in a slab of the given areal density."""
        return self.loss_benchmark(losses, control, high=energy, particle="proton", energy_MeV=energy,
                                   thickness_mm=10 * depth / DENSITY, **over)


@unittest.skipUnless(stats and sympy, "the oracles are SciPy and SymPy")
class ThickSlab(_IntegratedLoss):
    """GEANT4-LOSS-SE-MOVING-REFERENCE: the Bethe reference is taken at the mean energy of the run, energy - loss / 2,
    so it moves with the measured loss."""

    def ratio_scatter(self, fraction, runs, seed):
        """Scatter of the reported relative difference over repeated runs, over the root mean square of the reported
        SE."""
        depth, centre = self.depth(self.ENERGY, self.ENERGY * (1 - fraction)), self.ENERGY * fraction
        rng = random.Random(seed)
        got = [self.slab([centre * rng.gauss(1, 0.02) for _ in range(K)], depth) for _ in range(runs)]
        return statistics.stdev(r["relative_difference"] for r in got) / math.sqrt(
            statistics.fmean(r["relative_se"] ** 2 for r in got))

    def test_standard_error_is_the_scatter_of_repeated_runs(self):
        """What a standard error means: 1000 runs each at loss fractions 0.25 and 0.29. Band: three times 1 / sqrt(2
        runs)."""
        for fraction, seed in ((0.25, 31), (0.29, 32)):
            with self.subTest(fraction=fraction):
                self.assertLess(abs(self.ratio_scatter(fraction, 1000, seed) - 1), 3 / math.sqrt(2000))

    def test_thin_slab_was_right_before(self):
        """Negative control: at a loss fraction of 0.004 the reference hardly moves."""
        self.assertLess(abs(self.ratio_scatter(0.004, 500, 33) - 1), 3 / math.sqrt(1000))

    def test_standard_error_against_the_symbolic_derivative(self):
        """r(L) = L / (t S(E - L / 2)): SE(r) = SE(L) / (t S) (1 + L S' / (2 S)), S and S' from SymPy, SE(L) from
        SciPy."""
        for energy in (100.0, 1000.0, 10000.0):
            for fraction in (0.05, 0.14, 0.25, 0.29):
                loss, depth = energy * fraction, self.depth(energy, energy * (1 - fraction))
                losses = [loss * (1 + 0.02 * z) for z in ZIGZAG]
                s, slope = self.rate(energy - loss / 2), self.slope(energy - loss / 2)
                want = float(stats.sem(losses)) / (depth * s) * (1 + loss * slope / (2 * s))
                r = self.slab(losses, depth, energy=energy)
                with self.subTest(energy=energy, fraction=fraction):
                    self.assertLess(abs(r["relative_se"] / want - 1), 0.002)
                    self.assertAlmostEqual(r["tolerance"]["parts"]["mc_statistics"], K_SIGMA * want, delta=0.006 * want)

    def test_the_oracle_rejects_a_fixed_reference(self):
        """Negative control: the rule before the correction (SE of the loss over the reference), rebuilt here, is off the
        derivative by more than 5 % in slabs with loss fractions of 0.14 and more, and by less than 0.2 % at 0.004."""
        for fraction in (0.004, 0.14, 0.25, 0.29):
            loss = self.ENERGY * fraction
            e_mid = self.ENERGY - loss / 2
            before = 1 / (1 + loss * self.slope(e_mid) / (2 * self.rate(e_mid)))
            with self.subTest(fraction=fraction):
                self.assertTrue(before > 1.05 if fraction >= 0.14 else abs(before - 1) < 0.002, before)

    def injected(self, fraction, change):
        """(areal density, nominal loss, loss with the density changed), by integration."""
        depth = self.depth(self.ENERGY, self.ENERGY * (1 - fraction))
        return depth, self.ENERGY * fraction, self.loss(self.ENERGY, depth * (1 + change))

    def test_shift_is_the_injected_density_change(self):
        """Bethe's rate per areal density is unchanged, so loss / (thickness S(mean energy)) rises by the density
        change. Band 0.002: twice the change of the error of the mean-energy approximation (0.1 % at these
        fractions)."""
        for fraction in (0.05, 0.14, 0.25):
            for change in (0.06, -0.06):
                depth, nominal, moved = self.injected(fraction, change)
                runs = [[mean * (1 + 0.001 * z) for z in ZIGZAG] for mean in (nominal, moved)]
                r = self.slab(runs[0], depth, runs[1])
                with self.subTest(fraction=fraction, change=change):
                    self.assertAlmostEqual(one_control(r)["shift"], change, delta=0.002)

    def test_shift_and_verdict_use_one_scale(self):
        """Invariant: the shift is the difference of the two relative differences that decide the verdicts."""
        for fraction in (0.004, 0.14, 0.29):
            depth, nominal, moved = self.injected(fraction, 0.08)
            r = self.slab([nominal * (1 + 0.01 * z) for z in ZIGZAG], depth, [moved * (1 + 0.02 * z) for z in ZIGZAG])
            c = one_control(r)
            with self.subTest(fraction=fraction):
                self.assertAlmostEqual(c["shift"], c["relative_difference"] - r["relative_difference"], delta=1e-12)

    def test_a_density_change_of_the_limit_is_caught(self):
        """The promise 0.977 in a slab with loss fraction 0.29, the density changed by the reported limit; 400 toys
        per sign."""
        toys = 400
        for sign, seed in ((1, 41), (-1, 42)):
            rng, caught = random.Random(seed), 0
            depth, centre, _ = self.injected(0.29, 0.0)
            moved = {}
            for _ in range(toys):
                nominal = [centre * rng.gauss(1, 0.02) for _ in range(K)]
                z = [rng.gauss(0, 0.02) for _ in range(K)]
                limit = round(one_control(self.slab(nominal, depth, [centre * (1 + x) for x in z]))[
                    "detection_limit_relative"], 4)
                if limit not in moved:
                    moved[limit] = self.injected(0.29, sign * limit)[2]
                control = one_control(self.slab(nominal, depth, [moved[limit] * (1 + x) for x in z]))
                caught += control["status"] == "caught"
            with self.subTest(sign=sign):
                self.assertGreaterEqual(caught / toys, 0.977 - 3 * math.sqrt(0.977 * 0.023 / toys))

    def test_planned_injections_have_the_expected_shift(self):
        """plan-controls (declared-size/1) at loss fraction 0.25: the shift computed by integration for the planned
        density change is the expected shift it prints, within 0.002."""
        depth, nominal, _ = self.injected(0.25, 0.0)
        self.slab([nominal * (1 + 0.02 * z) for z in ZIGZAG], depth)     # writes nominal.json
        (self.d / "study.json").write_text(json.dumps(STUDY))
        (self.d / "cfg.json").write_text(json.dumps({"schema": "geant4-benchmarks/1", "study_spec": "study.json",
                                                     "benchmarks": [
            {"benchmark": "stopping-power", "summary": "nominal.json", "observable": "loss", "particle": "proton",
             "energy_MeV": self.ENERGY, "material": "Si_study", "slab": "Si", "thickness_mm": 10 * depth / DENSITY,
             "tolerance": {"reference_accuracy_relative": ACCURACY, "k_sigma": K_SIGMA}}]}))
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            G.main(["plan-controls", "--config", str(self.d / "cfg.json"), "--benchmark", "stopping-power"])
        plans = json.loads(printed.getvalue())["controls"]
        self.assertEqual([p["sign"] for p in plans], ["+", "-"])

        def ratio(loss):
            return loss / (depth * self.rate(self.ENERGY - loss / 2))
        for plan in plans:
            moved = self.loss(self.ENERGY, depth * (1 + plan["injected_relative"]))
            with self.subTest(sign=plan["sign"]):
                self.assertAlmostEqual(plan["expected_shift_relative"], ratio(moved) - ratio(nominal), delta=0.002)


@unittest.skipUnless(stats and sympy, "the oracles are SciPy and SymPy")
class MeanEnergyLimit(_IntegratedLoss):
    """GEANT4-LOSS-MEAN-ENERGY-LIMIT: Bethe at the mean energy stands for the mean over the slab. SciPy's integral of
    dE / S gives the exact mean loss, so a run that loses exactly that has no error, and its reported relative
    difference is the error of the approximation. The benchmark judges only slabs in which the particle loses at most
    0.30 of its energy."""
    LIMIT, WORST = 0.30, 0.003      # a tenth of the usual reference accuracy of 0.03

    def exact(self, energy, fraction, control=None):
        depth = self.depth(energy, energy * (1 - fraction))
        run = [energy * fraction * (1 + 1e-4 * z) for z in ZIGZAG]
        return self.slab(run, depth, control and [x * control for x in run], energy=energy)

    def test_exact_loss_is_never_judged_against_a_wrong_reference(self):
        """48 runs with the exact mean loss: pass while the approximation is good to 0.3 %, no verdict above the
        limit."""
        for energy in (10.0, 20.0, 100.0, 300.0, 1000.0, 3000.0):
            for fraction in (0.05, 0.15, 0.25, 0.299, 0.301, 0.5, 0.8, 0.9):
                depth = self.depth(energy, energy * (1 - fraction))
                error = energy * fraction / depth / self.rate(energy * (1 - fraction / 2)) - 1
                r = self.exact(energy, fraction)
                with self.subTest(energy=energy, fraction=fraction):
                    self.assertAlmostEqual(r["relative_difference"], error, delta=2e-5)
                    if fraction < self.LIMIT:
                        self.assertLess(abs(error), self.WORST)
                    self.assertEqual(r["verdict"], "pass" if fraction < self.LIMIT else "not-applicable")

    def test_a_correct_thick_run_failed_before(self):
        """Why the limit exists: at 1 GeV and a loss fraction of 0.9 the approximation alone is off by more than twice
        the 3 %."""
        r = self.exact(1000.0, 0.9)
        self.assertGreater(abs(r["relative_difference"]), 0.06)
        self.assertNotIn(r["verdict"], ("pass", "fail"))
        self.assertIn("0.3", r["reason"])
        self.assertFalse(r["validation_evidence"])

    def test_the_limit_follows_the_slab_not_the_run(self):
        """Invariant: the declared slab decides, so a run or a control that loses more than expected is still judged
        (and fails), and in a slab beyond the limit a run that loses less gets no verdict."""
        r = self.exact(100.0, 0.28, control=1.3)
        self.assertEqual((r["verdict"], one_control(r)["status"]), ("pass", "caught"))
        depth = self.depth(100.0, 60.0)
        self.assertEqual(self.slab([20.0 + 0.1 * z for z in ZIGZAG], depth)["verdict"], "not-applicable")

    def test_thin_slabs_are_judged_as_before(self):
        """Negative control: loss fractions of the usual thin slabs."""
        for fraction in (0.004, 0.05, 0.2):
            self.assertEqual(self.exact(100.0, fraction)["verdict"], "pass")


if __name__ == "__main__":
    unittest.main()
