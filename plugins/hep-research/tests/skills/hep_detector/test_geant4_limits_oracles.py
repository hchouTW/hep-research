"""Detection limit, tolerance and standard error of the Geant4 slab benchmarks (sci-fix evidence).

Every case goes through geant4_benchmarks.run_benchmark(benchmark, study, folder) on block summaries, an interface that
the commits before the corrections have too. Expected values come from SciPy, SymPy, numerical integration, or from
the meaning of the reported number: a detection limit promises that a shift of its size is caught with a probability
of at least about 0.977 (program spec A1.10), and a standard error is the scatter of the reported value over repeated
runs.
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
             "observable": "loss", "particle": "mu-", "energy_MeV": 300.0, "material": "Si_study",
             "slab": "Si", "thickness_mm": THICK_MM,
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
    """GEANT4-DL-CONTROL-TOLERANCE: a control is judged with its own tolerance, so the limit contains at least that one.
    The toys and the integral test what the limit promises and know no rule for the tolerance; the comparison with
    SciPy repeats the rule of the script (the larger of the two) and checks only its arithmetic."""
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

    def test_probability_at_the_limit_by_integration(self):
        """SciPy: the probability that a control with a true shift equal to the reported limit fails its verdict, the
        integral over its Gaussian mean and its chi-square distributed variance on 15 degrees of freedom. Both runs
        that give the limit have exactly their expected scatter; the limit is then a number, not correlated with the
        control's error as in the toys (0.975 at ratio 8). A precise control (ratio 0.25) is caught nearly always:
        the larger tolerance makes its limit conservative."""
        from scipy.integrate import quad
        nu = K - 1
        for ratio, low in ((0.25, 0.999), (0.5, 0.999), (1, 0.977), (2, 0.977), (4, 0.97), (8, 0.97)):
            exact = [z * math.sqrt(nu / K) for z in ZIGZAG]     # sample variance 1
            trial = one_control(self.loss_benchmark(scaled(0.0, self.SCATTER, exact),
                                                    scaled(0.0, ratio * self.SCATTER, exact)))
            limit, se = trial["detection_limit_relative"], ratio * self.SCATTER / math.sqrt(K)

            def caught(v):
                tolerance = ACCURACY + K_SIGMA * se * math.sqrt(v / nu)
                return stats.chi2.pdf(v, nu) * stats.norm.sf((tolerance - limit) / se)
            with self.subTest(ratio=ratio):
                self.assertGreaterEqual(quad(caught, 0, 100, epsabs=1e-8, limit=200)[0], low)

    def test_a_control_reports_the_tolerance_it_is_judged_with(self):
        for ratio, shift, nominal, control in self.cases():
            c = one_control(self.loss_benchmark(nominal, control))
            with self.subTest(ratio=ratio, shift=shift):
                own = ACCURACY + K_SIGMA * float(stats.sem(control)) / LOSS
                self.assertIn("tolerance_total", c)
                self.assertAlmostEqual(c["tolerance_total"], own, delta=0.02 * own)
                self.assertEqual(c["status"] == "caught", abs(c["relative_difference"]) > c["tolerance_total"])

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
        """Arithmetic, not independent support for the rule, which is the same here: 24 benchmarks, the larger of the
        two tolerances (3 SciPy standard errors + accuracy), the offset and SciPy's Welch interval, within 2 % (the
        printed ionization loss is within 0.3 % of the script's Bethe value)."""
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


def bethe_symbolic(mass, charge=1, v=None):
    """SymPy's Bethe mean rate S(E) in MeV cm2/g for a material (default silicon) and a heavy particle (PDG RPP 2024
    eqs. 34.4, 34.5 and 34.7), constants from scipy.constants; returns (S, dS/dE) as functions of the kinetic energy
    in MeV."""
    from scipy import constants
    v, e = v or silicon(), sympy.symbols("e", positive=True)
    st, me = v["sternheimer"], constants.value("electron mass energy equivalent in MeV")
    k = 4 * constants.pi * constants.N_A * (constants.value("classical electron radius") * 100) ** 2 * me
    gamma = 1 + e / mass
    beta2, eta = 1 - 1 / gamma ** 2, sympy.sqrt(gamma ** 2 - 1)
    w_max = 2 * me * eta ** 2 / (1 + 2 * gamma * me / mass + (me / mass) ** 2)
    x, ln10 = sympy.log(eta, 10), sympy.log(10)
    delta = sympy.Piecewise((st["delta0"] * 10 ** (2 * (x - st["x0"])), x < st["x0"]),
                            (2 * ln10 * x - st["Cbar"] + st["a"] * (st["x1"] - x) ** st["k"], x < st["x1"]),
                            (2 * ln10 * x - st["Cbar"], True))
    log_term = sympy.log(2 * me * eta ** 2 * w_max / (v["mean_excitation_eV"] * 1e-6) ** 2) / 2
    s = k * charge ** 2 * v["z_over_a"] / beta2 * (log_term - beta2 - delta / 2)
    return tuple(sympy.lambdify(e, f, "math", cse=True) for f in (s, sympy.diff(s, e)))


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
        over = {"tolerance": {"reference_accuracy_relative": 0.05, "k_sigma": K_SIGMA}, **over}  # judged to 0.29
        return self.loss_benchmark(losses, control, high=energy, energy_MeV=energy, thickness_mm=10 * depth / DENSITY,
                                   **{"particle": "proton", **over})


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
        SciPy. Protons, muons and alphas (their mass and charge enter)."""
        for particle, mass, charge, energies in (("proton", self.MASS, 1, (100.0, 1000.0, 10000.0)),
                                                 ("mu-", 105.6583755, 1, (30.0, 100.0, 1000.0)),
                                                 ("alpha", 3727.3794118, 2, (200.0,))):
            rate, slope = bethe_symbolic(mass, charge)
            for energy, fraction in ((e, f) for e in energies for f in (0.05, 0.14, 0.25, 0.29)):
                loss, s = energy * fraction, rate(energy * (1 - fraction / 2))
                depth = loss / s        # near enough: only the size of the ratio, which the SE is divided by, needs it
                losses = [loss * (1 + 0.02 * z) for z in ZIGZAG]
                want = float(stats.sem(losses)) / loss * (1 + loss * slope(energy * (1 - fraction / 2)) / (2 * s))
                r = self.slab(losses, depth, energy=energy, particle=particle,
                              tolerance={"reference_accuracy_relative": 0.3, "k_sigma": K_SIGMA})
                with self.subTest(particle=particle, energy=energy, fraction=fraction):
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


# (density g/cm3, Z / A, I / eV, Sternheimer a, k, x0, x1, Cbar, delta0, X0 g/cm2, [(Z, A, mass fraction)]). Read
# 2026-12-28 from the PDG Atomic and Nuclear Properties, 2024 edition: headers of the muon tables muE_*.pdf (five digits
# of a) and the HTML pages (X0); Z / A = Z over the printed A, mass fractions of water from the atomic masses
MATERIALS = {
    "H2O": (1.0, 0.55509, 79.7, 0.09116, 3.4773, 0.2400, 2.8004, 3.5017, 0.0, 36.08,
            [(1, 1.008, 0.1119), (8, 15.999, 0.8881)]),
    "Al": (2.699, 0.48181, 166.0, 0.08024, 3.6345, 0.1708, 3.0127, 4.2395, 0.12, 24.01, [(13, 26.982, 1.0)]),
    "Si": (2.329, 0.49848, 173.0, 0.14921, 3.2546, 0.2015, 2.8716, 4.4355, 0.14, 21.82, [(14, 28.086, 1.0)]),
    "Fe": (7.874, 0.46557, 286.0, 0.14680, 2.9632, -0.0012, 3.1531, 4.2911, 0.12, 13.84, [(26, 55.845, 1.0)]),
    "Pb": (11.35, 0.39575, 823.0, 0.09359, 3.1608, 0.3776, 3.8073, 6.2018, 0.14, 6.37, [(82, 207.2, 1.0)])}
PARTICLES = {"mu-": (105.6583755, 1), "pi+": (139.57039, 1), "proton": (938.27208943, 1), "deuteron": (1875.612945, 1),
             "alpha": (3727.3794118, 2)}


def study_material(name):
    v = MATERIALS[name]
    return {"name": name, "density_g_cm3": v[0], "z_over_a": v[1], "mean_excitation_eV": v[2],
            "sternheimer": dict(zip(("a", "k", "x0", "x1", "Cbar", "delta0"), v[3:9])),
            "radiation_length_mm": 10 * v[9] / v[0], "reference_origin": "independent", "reference_source": "SYNTHETIC"}


class Transport:
    """An own transport of primaries through a slab: energy loss by the Bethe rate (no straggling) and multiple
    scattering in three dimensions, small Gaussian steps whose mean 1 - cos(theta) per path is the integral of the
    single-scattering cross section. It knows neither a radiation length nor a scattering-angle formula."""

    def __init__(self, material, particle):
        import numpy as np
        self.np, self.v = np, MATERIALS[material]
        self.mass, self.charge = PARTICLES[particle]
        self.rate, _ = bethe_symbolic(self.mass, self.charge, study_material(material))

    def depth(self, energy, end):
        from scipy.integrate import quad
        return quad(lambda e: 1 / self.rate(e), end, energy, epsabs=0, epsrel=1e-9)[0]

    def mean_energy_error(self, energy, fraction):
        """Relative difference of the exact mean loss and thickness x Bethe at the mean energy, straight tracks."""
        return energy * fraction / self.depth(energy, energy * (1 - fraction)) / self.rate(
            energy * (1 - fraction / 2)) - 1

    def scattering(self, e):
        """Mean 1 - cos(theta) per g/cm2 by SciPy's integral over u = 1 - cos(theta) of the cross section in the Geant4
        Physics Reference Manual 11.5: Wentzel's with the screening parameter of Moliere and Bethe (eq. 9.15, p. 99),
        its Z^2 part times the nuclear form factor squared (eqs. 9.57, 9.60, 9.61, pp. 112-113), its Z part, the
        electrons, up to the largest angle in a collision with one at rest, sin(theta) = m_e / M. The projectile's
        charge in the screening parameter follows Gottschalk, arXiv:1804.00022v1 eqs. 12-15, p. 11."""
        from scipy import constants
        from scipy.integrate import quad
        alpha, hbarc = constants.fine_structure, constants.value("reduced Planck constant times c in MeV fm")
        p2, beta2 = e * (e + 2 * self.mass), 1 - 1 / (1 + e / self.mass) ** 2
        electrons = 1 - math.sqrt(1 - (constants.value("electron mass energy equivalent in MeV") / self.mass) ** 2)
        total = 0.0
        for z, a, w in self.v[10]:
            screen = 0.885 * constants.value("Bohr radius") * 1e15 / z ** (1 / 3)
            chi = hbarc ** 2 / p2 / screen ** 2 / 2 * (1.13 + 3.76 * (alpha * z * self.charge) ** 2 / beta2)    # 2 A
            size = 2 * p2 / hbarc ** 2 * (1.27 * a ** 0.27) ** 2 / 12       # (q R)^2 / 12 = size u

            def nucleus(log_u):
                u = math.exp(log_u)
                return (u / (u + chi)) ** 2 / (1 + size * u) ** 4
            logs = (z ** 2 * quad(nucleus, math.log(chi) - 12, math.log(2), epsrel=1e-6, limit=200)[0]
                    + z * (math.log((electrons + chi) / chi) - electrons / (electrons + chi)))
            total += w * constants.N_A / a * 1e-26 * 2 * constants.pi * (self.charge * alpha * hbarc) ** 2 / (
                p2 * beta2) * logs
        return total

    def run(self, energy, fraction, seed, events=4000, steps=250):
        """(areal density in which the mean energy falls by `fraction`, losses of the transmitted, mean path excess)"""
        np, rng = self.np, self.np.random.default_rng(seed)
        depth = self.depth(energy, energy * (1 - fraction))
        grid = np.geomspace(0.02 * energy, energy, 400)
        rate, scatter = (np.array([f(float(e)) for e in grid]) for f in (self.rate, self.scattering))
        x, e, path = np.zeros(events), np.full(events, float(energy)), np.zeros(events)
        u = np.zeros((events, 3))
        u[:, 0] = 1
        inside = np.arange(events)
        for _ in range(6 * steps):
            forward = u[inside, 0]
            left = np.where(forward > 1e-6, (depth - x[inside]) / np.maximum(forward, 1e-6), np.inf)
            ds = np.minimum(depth / steps, left)
            x[inside] += forward * ds
            path[inside] += ds
            half = e[inside] - np.interp(e[inside], grid, rate) * ds / 2    # midpoint; Euler steps: 0.1 % off at 0.5
            e[inside] -= np.interp(half, grid, rate) * ds
            kick = rng.normal(size=(len(inside), 3)) * np.sqrt(np.interp(e[inside], grid, scatter) * ds)[:, None]
            kick -= (kick * u[inside]).sum(1)[:, None] * u[inside]      # two transverse angles, mean theta^2 / 2 each
            v = u[inside] + kick
            u[inside] = v / np.linalg.norm(v, axis=1)[:, None]
            inside = inside[(x[inside] < depth * (1 - 1e-12)) & (x[inside] >= 0) & (e[inside] > 0.03 * energy)]
            if not len(inside):
                break
        through = x >= depth * (1 - 1e-12)
        return depth, energy - e[through], float(path[through].mean()) / depth - 1


@unittest.skipUnless(stats and sympy, "the oracles are SciPy and SymPy")
class MeanEnergyLimit(_IntegratedLoss):
    """GEANT4-LOSS-MEAN-ENERGY-LIMIT: Bethe at the mean energy stands for the mean over a slab crossed on a straight
    line. The benchmark judges only slabs whose estimated reference error, the error of the mean-energy value plus the
    path excess by multiple scattering, is at most a tenth of the declared accuracy."""

    def judge(self, material, particle, energy, depth, losses, accuracy=ACCURACY, study=None, control=None):
        """The benchmark on block means of the given losses."""
        size = len(losses) // K
        b = {"benchmark": "stopping-power", "observable": "loss", "particle": particle, "energy_MeV": energy,
             "material": material, "slab": "S", "thickness_mm": 10 * depth / MATERIALS[material][0],
             "summary": self.summary("nominal.json", [statistics.fmean(map(float, losses[i * size:(i + 1) * size]))
                                                      for i in range(K)], energy),
             "tolerance": {"reference_accuracy_relative": accuracy, "k_sigma": K_SIGMA}}
        return G.run_benchmark(b, {"materials": [study or study_material(material)]}, self.d)

    # material, particle, energy (MeV), loss fraction; BAD: to be refused at 3 % accuracy
    GOOD = (("H2O", "proton", 100.0, 0.2), ("Si", "proton", 100.0, 0.2), ("Si", "mu-", 100.0, 0.14),
            ("Si", "alpha", 100.0, 0.2), ("Al", "pi+", 30.0, 0.05), ("Fe", "proton", 100.0, 0.14),
            ("Fe", "mu-", 100.0, 0.05), ("Pb", "proton", 100.0, 0.1), ("Pb", "mu-", 1000.0, 0.1))
    BAD = (("Pb", "mu-", 10.0, 0.29), ("Pb", "mu-", 100.0, 0.29), ("Pb", "pi+", 30.0, 0.29),
           ("Pb", "mu-", 10.0, 0.14), ("Pb", "mu-", 100.0, 0.14), ("Pb", "proton", 20.0, 0.29),
           ("Fe", "mu-", 10.0, 0.29), ("Al", "mu-", 10.0, 0.25), ("Si", "proton", 100.0, 0.5),
           ("Si", "alpha", 100.0, 0.5))

    def test_a_perfect_run_is_judged_only_where_the_reference_is_right(self):
        """19 slabs, runs from the own transport, so physics without an error. Judged runs are within a tenth of the
        accuracy (band 1.25: the scattering strength is a model) and pass; every refused run is further off than
        0.75 of that tenth."""
        for seed, case in enumerate(self.GOOD + self.BAD):
            depth, losses, _ = Transport(*case[:2]).run(*case[2:], seed=seed)
            r = self.judge(*case[:3], depth, losses)
            off = statistics.fmean(map(float, losses)) / depth / Transport(*case[:2]).rate(
                case[2] - statistics.fmean(map(float, losses)) / 2) - 1
            with self.subTest(case=case, off=round(off, 5)):
                if case in self.GOOD:
                    self.assertLess(abs(off), 1.25 * ACCURACY / 10)
                    self.assertEqual(r["verdict"], "pass")
                    self.assertAlmostEqual(r["relative_difference"], off, delta=1e-5)
                else:
                    self.assertGreater(abs(off), 0.75 * ACCURACY / 10)
                    self.assertEqual(r["verdict"], "not-applicable")

    def test_path_excess_against_the_own_transport(self):
        """The reported excess for the slabs of charge 1 up to a loss of 0.29, light and heavy material, and for alphas in
        iron. Band: 25 % (set before the first run; X0 stands for the integrated cross section) and 0.0002, a
        fifteenth of the limit at 3 % accuracy."""
        cases = [c for c in self.GOOD + self.BAD if c[1] != "alpha" and c[3] < 0.3] + [("Fe", "alpha", 100.0, 0.5)]
        for seed, case in enumerate(cases):
            depth, losses, excess = Transport(*case[:2]).run(*case[2:], seed=seed + 100)
            slab = self.judge(*case[:3], depth, losses).get("thin_slab_approximation", {})
            self.assertIn("path_excess", slab)
            with self.subTest(case=case, excess=round(excess, 5)):
                self.assertAlmostEqual(slab["path_excess"], excess, delta=0.25 * excess + 0.0002)

    def test_path_excess_against_printed_scattering_lengths(self):
        """Protons: the excess is <theta_space^2> / 2 = <theta_plane^2>, averaged over the depth, with
        d<theta_plane^2> = (15.0 MeV / (p v))^2 dx / X_S, the integral of the screened Rutherford cross section up to the nuclear size
        (Gottschalk, arXiv:0908.1413v1 eq. 24, p. 8, after Rossi and ICRU Report 35; 3 to 300 MeV, nuclei only). The
        script has the radiation length instead of X_S, so its excess is larger by X_S / X0, printed in Table 2 (p. 9)
        for the same X0. Band: 0.5 % (15.0 and the ratio are rounded to 0.04 %, quadrature)."""
        from scipy.integrate import quad
        for material, length, ratio in (("H2O", 46.88, 1.299), ("Al", 28.75, 1.197), ("Pb", 6.62, 1.040)):
            t = Transport(material, "proton")
            for energy, fraction in ((50.0, 0.1), (100.0, 0.004), (100.0, 0.29), (250.0, 0.2)):
                depth = t.depth(energy, energy * (1 - fraction))

                def rate(e):    # by energy; what is scattered at x acts on the rest of the slab
                    pv = e * (e + 2 * t.mass) / (e + t.mass)
                    return (15.0 / pv) ** 2 / length * (1 - t.depth(energy, e) / depth) / t.rate(e)
                want = quad(rate, energy * (1 - fraction), energy, epsabs=0, epsrel=1e-6)[0]
                run = [energy * fraction * (1 + 1e-4 * z) for z in ZIGZAG]
                slab = self.judge(material, "proton", energy, depth, run).get("thin_slab_approximation", {})
                self.assertIn("path_excess", slab)
                with self.subTest(material=material, energy=energy, fraction=fraction):
                    self.assertLess(abs(slab["path_excess"] / want / ratio - 1), 0.005)

    def test_scale_energy_is_the_printed_one(self):
        """E_s = sqrt(4 pi / alpha) m_e c^2 = 21.2052 MeV, PDG RPP 2026, sec. 34, Table 34.1 (p. 2)."""
        self.assertAlmostEqual(G.E_SCATTER, 21.2052, delta=5e-5)

    def test_mean_energy_error_against_scipy(self):
        """The other part, for 24 slabs: SciPy's integral of dE / S on a straight line, to 2e-5; and the sum and the
        tenth of the accuracy it is compared with."""
        for particle, energy in (("proton", 20.0), ("proton", 5000.0), ("mu-", 100.0), ("alpha", 100.0)):
            t = Transport("Si", particle)
            for fraction in (0.004, 0.05, 0.14, 0.25, 0.35, 0.5):
                slab = self.judge("Si", particle, energy, t.depth(energy, energy * (1 - fraction)), [
                    energy * fraction * (1 + 1e-4 * z) for z in ZIGZAG]).get("thin_slab_approximation", {})
                self.assertIn("mean_energy_error", slab)
                with self.subTest(particle=particle, energy=energy, fraction=fraction):
                    want = t.mean_energy_error(energy, fraction)
                    self.assertAlmostEqual(slab["mean_energy_error"], want, delta=2e-5)
                    self.assertAlmostEqual(slab["reference_error"], abs(want) + slab["path_excess"], delta=2e-5)
                    self.assertAlmostEqual(slab["reference_error_limit"], ACCURACY / 10, delta=1e-12)

    def test_the_declared_accuracy_decides(self):
        """An error is compared with the accuracy, not a loss with a fixed fraction: protons of 5 GeV that lose 0.35 of
        their energy in silicon have a good reference (0.01 %) and are judged; protons of 100 MeV at 0.25 (0.2 %) are
        judged against 3 % and not against 0.2 %."""
        for energy, fraction, accuracy, judged in ((5000.0, 0.35, 0.03, True), (100.0, 0.25, 0.03, True),
                                                   (100.0, 0.25, 0.002, False), (100.0, 0.004, 0.002, True)):
            t = Transport("Si", "proton")
            r = self.judge("Si", "proton", energy, t.depth(energy, energy * (1 - fraction)), [
                energy * fraction * (1 + 1e-4 * z) for z in ZIGZAG], accuracy)
            with self.subTest(energy=energy, fraction=fraction, accuracy=accuracy):
                self.assertEqual(r["verdict"], "pass" if judged else "not-applicable")

    def test_a_correct_thick_run_failed_before(self):
        """Why the limit exists: 1 GeV protons that lose 0.9 of their energy on straight tracks are more than twice
        the 3 % off."""
        t = Transport("Si", "proton")
        self.assertGreater(abs(t.mean_energy_error(1000.0, 0.9)), 0.06)
        r = self.judge("Si", "proton", 1000.0, t.depth(1000.0, 100.0), [900.0 * (1 + 1e-4 * z) for z in ZIGZAG])
        self.assertEqual(r["verdict"], "not-applicable")
        self.assertIn("thinner slab", r["reason"])
        self.assertIn("range benchmark", r["reason"])
        self.assertFalse(r["validation_evidence"])

    def test_the_message_names_the_larger_part(self):
        for material, particle, energy, fraction, part in (("Si", "proton", 100.0, 0.5, "mean energy"),
                                                           ("Pb", "mu-", 100.0, 0.29, "scattering")):
            t = Transport(material, particle)
            r = self.judge(material, particle, energy, t.depth(energy, energy * (1 - fraction)),
                           [energy * fraction] * K)
            with self.subTest(part=part):
                self.assertEqual(r["verdict"], "not-applicable")
                self.assertIn(part, r["reason"].split("mostly")[-1].split(";")[0])

    def test_the_limit_follows_the_slab_not_the_run(self):
        """Invariant: the declared slab decides, so a run or a control that loses more than expected is still judged
        (and fails), and in a refused slab a run that loses less gets no verdict."""
        depth = self.depth(100.0, 72.0)
        run = [28.0 * (1 + 1e-4 * z) for z in ZIGZAG]
        r = self.slab(run, depth, [1.3 * x for x in run])
        self.assertEqual((r["verdict"], one_control(r)["status"]), ("pass", "caught"))
        self.assertEqual(self.slab([20.0 + 0.1 * z for z in ZIGZAG], self.depth(100.0, 50.0))["verdict"],
                         "not-applicable")

    def test_thin_slabs_are_judged_as_before(self):
        """Negative control: loss fractions of the usual thin slabs."""
        for fraction in (0.004, 0.05, 0.2):
            depth = self.depth(100.0, 100.0 * (1 - fraction))
            run = [100.0 * fraction * (1 + 1e-4 * z) for z in ZIGZAG]
            self.assertEqual(self.slab(run, depth, tolerance={"reference_accuracy_relative": ACCURACY,
                                                              "k_sigma": K_SIGMA})["verdict"], "pass")

    def test_without_a_radiation_length_the_bound_is_safe(self):
        """A study spec without radiation_length_mm: no element has a radiation length below 5.6 g/cm2 (PDG table in
        core/constants), so that bound never gives a verdict the real value would refuse; the message asks for it."""
        elements = json.loads((PLUGIN / "core/constants/data/elements-ciaaw-pdg-2024.json").read_text())["elements"]
        shortest = min(float(v["radiation_length_g_cm2"].split("(")[0]) for v in elements.values())
        for case, verdict in ((("Si", "proton", 100.0, 0.1), "pass"), (("Al", "mu-", 10.0, 0.1), "not-applicable")):
            t = Transport(*case[:2])
            energy, fraction = case[2:]
            depth, losses = t.depth(energy, energy * (1 - fraction)), [energy * fraction] * K
            known = self.judge(*case[:3], depth, losses)
            spec = study_material(case[0])
            del spec["radiation_length_mm"]
            r = self.judge(*case[:3], depth, losses, study=spec)
            with self.subTest(case=case):
                self.assertEqual((known["verdict"], r["verdict"]), ("pass", verdict))
                ratio = (r["thin_slab_approximation"].get("path_excess", 0)
                         / known["thin_slab_approximation"].get("path_excess", 1))
                self.assertGreaterEqual(ratio * shortest / MATERIALS[case[0]][9], 1)
                self.assertLess(ratio * shortest / MATERIALS[case[0]][9], 1.02)
                if verdict != "pass":
                    self.assertIn("radiation_length_mm", r["reason"])

    def perfect(self, material, particle, energy, fraction, **over):
        """The benchmark on the exact mean loss of a straight track."""
        t = Transport(material, particle)
        return self.judge(material, particle, energy, t.depth(energy, energy * (1 - fraction)), [
            energy * fraction * (1 + 1e-4 * z) for z in ZIGZAG], **over)

    def test_a_radiation_length_is_a_finite_positive_number(self):
        """Anything else is an input error that names the key; a negative one would lift the limit."""
        for bad in (-93.7, -0.5, 0, 0.0, None, True, "93.7", float("nan"), float("inf")):
            spec = {**study_material("Si"), "radiation_length_mm": bad}
            with self.subTest(radiation_length_mm=bad):
                with self.assertRaisesRegex(G.BenchmarkError, "radiation_length_mm must be a finite number above 0"):
                    self.perfect("Si", "proton", 100.0, 0.1, study=spec)

    def test_an_accuracy_of_zero_says_so(self):
        r = self.perfect("Si", "proton", 100.0, 0.004, accuracy=0)
        self.assertEqual(r["verdict"], "not-applicable")
        self.assertIn("reference_accuracy_relative is 0", r["reason"])
        self.assertNotIn("thinner slab", r["reason"])

    def test_the_range_benchmark_is_advised_only_where_a_table_exists(self):
        """PSTAR and ASTAR hold protons and alphas. Two refusals for each particle: the limit, and the range."""
        for particle, table in (("proton", True), ("alpha", True), ("mu-", False), ("pi+", False), ("deuteron", False)):
            for depth in (Transport("Si", particle).depth(100.0, 40.0), 500.0):
                r = self.judge("Si", particle, 100.0, depth, [1.0] * K)
                with self.subTest(particle=particle, depth=depth):
                    self.assertEqual(r["verdict"], "not-applicable")
                    self.assertIn("thinner slab", r["reason"])
                    self.assertEqual("range benchmark" in r["reason"], table)

    def test_a_slab_beyond_the_range_is_not_applicable(self):
        """1.3 times the range of the protons, none transmitted: the study is not applicable (exit 3) and no control
        can be planned (exit 2, with that reason); the empty observable is not reached."""
        depth = 1.3 * self.depth(100.0, 2.0)
        rows = [{"event": i, "primary_eloss_MeV": 100.0, "primary_fate": 0, "primary_end_process": "ionIoni"}
                for i in range(K)]
        (self.d / "stopped.json").write_text(json.dumps(S.build(rows, [
            {"name": "loss", "source_column": "primary_eloss_MeV", "selection": TRANSMITTED,
             "bins": {"lo": 0.0, "hi": 200.0, "width": 20.0}}], 1, K)))
        (self.d / "study.json").write_text(json.dumps(STUDY))
        (self.d / "cfg.json").write_text(json.dumps({"schema": "geant4-benchmarks/1", "study_spec": "study.json",
                                                     "benchmarks": [
            {"benchmark": "stopping-power", "summary": "stopped.json", "observable": "loss", "particle": "proton",
             "energy_MeV": 100.0, "material": "Si_study", "slab": "Si", "thickness_mm": 10 * depth / DENSITY,
             "tolerance": {"reference_accuracy_relative": ACCURACY, "k_sigma": K_SIGMA}}]}))

        def main(*args):
            with contextlib.redirect_stdout(io.StringIO()) as printed:
                code = G.main([args[0], "--config", str(self.d / "cfg.json"), *args[1:]])
            return code, json.loads(printed.getvalue())
        code, out = main("run")
        self.assertEqual((code, out["status"]), (3, "incomplete"), out)
        self.assertEqual(out["benchmarks"][0]["verdict"], "not-applicable")
        self.assertIn("thinner slab", out["benchmarks"][0]["reason"])
        code, out = main("plan-controls", "--benchmark", "stopping-power")
        self.assertEqual(code, 2)
        self.assertIn("not applicable", out["error"])


if __name__ == "__main__":
    unittest.main()
