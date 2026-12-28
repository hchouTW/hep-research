"""Detection limit, tolerance and standard error of the Geant4 slab benchmarks (sci-fix evidence).

Every case goes through geant4_benchmarks.run_benchmark(benchmark, study, folder) on block summaries, an interface that
the commits before the corrections have too. Expected values come from SciPy, SymPy, numerical integration, or from
the meaning of the reported number: a detection limit promises that a shift of its size is caught with a probability
of 0.977 (program spec A1.10), and a standard error is the scatter of the reported value over repeated runs.
Acceptance bands were fixed before the first run: three binomial standard errors for a fraction of toys. All events
SYNTHETIC, all seeds fixed."""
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
            "radiation_length_mm": 93.7, "reference_source": "PDG atomic and nuclear properties, silicon, 2024 (test copy)"}


STUDY = {"schema": "geant4-study-spec/1", "materials": [silicon()]}


class _Runs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.d = Path(folder.name)

    def summary(self, name, losses, high=None):
        """The block summary of a run whose K blocks (one transmitted primary each) lost `losses` MeV."""
        rows = [{"event": i, "primary_eloss_MeV": x, "primary_fate": 1, "primary_end_process": "Transportation"}
                for i, x in enumerate(losses)]
        high = high or 10 * LOSS
        decl = [{"name": "loss", "source_column": "primary_eloss_MeV", "selection": TRANSMITTED,
                 "bins": {"lo": 0.0, "hi": high, "width": high / 10}}]
        (self.d / name).write_text(json.dumps(S.build(rows, decl, 1, len(rows))))
        return name

    def loss_benchmark(self, nominal, control=None, **over):
        b = {"benchmark": "stopping-power", "summary": self.summary("nominal.json", nominal), "observable": "loss",
             "particle": "mu-", "energy_MeV": 300.0, "material": "Si_study", "slab": "Si", "thickness_mm": THICK_MM,
             "tolerance": {"reference_accuracy_relative": ACCURACY, "k_sigma": K_SIGMA}}
        if control is not None:
            b["negative_controls"] = [{"summary": self.summary("control.json", control), "injected": "loss"}]
        return G.run_benchmark({**b, **over}, STUDY, self.d)


def one_control(result):
    return result["negative_control"]["controls"][0]


def scaled(centre, scatter, normals, unit=LOSS):
    return [unit * (1 + centre + scatter * z) for z in normals]


OFFSETS = (-0.3, -0.1, -0.06, 0.0, 0.06, 0.1, 0.3)
ZIGZAG = [(-1) ** i for i in range(K)]      # mean 0: K / 2 blocks each at 1 + offset + scatter and 1 + offset - scatter


@unittest.skipUnless(stats, "the oracle is scipy.stats")
class ToleranceUnits(_Runs):
    """GEANT4-TOLERANCE-SE-OWN-MEAN: |value - reference| / reference is compared with accuracy + k SE / reference, whatever
    the value is. Three benchmarks: stopping-power, range, longitudinal-profile."""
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
        rows = [{"event": i, **{c: 1.0 + 4000 * float(stats.gamma.pdf(t, 5.42, scale=2.0 * v)) for t, c in cols.items()}}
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
        """17 benchmarks: accuracy + 3 scipy.stats.sem of the block values over the reference. Band: 1 % of the statistical part
        (the printed ionization loss and the script's Bethe value differ by up to 0.3 %; fit precision)."""
        for name, offset, values, r in self.results(0.03):
            with self.subTest(benchmark=name, offset=offset):
                want = K_SIGMA * float(stats.sem(values))
                self.assertLess(abs(r["tolerance"]["parts"]["mc_statistics"] / want - 1), 0.01)
                self.assertAlmostEqual(r["tolerance"]["total"], ACCURACY + want, delta=0.01 * want)

    @unittest.skipUnless(sympy, "the closed form comes from SymPy")
    def test_tolerance_in_closed_form(self):
        """SymPy's variance of one block drawn from the K blocks 1 + offset + s and 1 + offset - s: the SE is s / sqrt(K - 1) of
        the reference and the offset drops out."""
        from sympy.stats import FiniteRV, variance
        offset, s = sympy.symbols("offset s", positive=True)
        half = sympy.Rational(1, 2)
        se = sympy.simplify(sympy.sqrt(variance(FiniteRV("block", {1 + offset + s: half, 1 + offset - s: half})) / (K - 1)))
        self.assertEqual(se.free_symbols, {s})
        want = K_SIGMA * float(se.subs(s, 0.02))
        for name, offset, _, r in self.results(0.02):
            with self.subTest(benchmark=name, offset=offset):
                self.assertLess(abs(r["tolerance"]["parts"]["mc_statistics"] / want - 1), 0.01)

    def test_same_error_and_same_distance_give_the_same_verdict(self):
        """Invariant: with one scatter, a value above and a value below the reference by the same distance get the same tolerance
        (1 % of it) and the same verdict. SE 0.01 (tolerance 0.06), distances 0.0590 and 0.0610."""
        scatter = 0.01 * math.sqrt(K - 1)
        for name, make in (("range", self.range_benchmark), ("longitudinal-profile", self.profile_benchmark)):
            for distance, verdict in ((0.0590, "pass"), (0.0610, "fail")):
                with self.subTest(benchmark=name, distance=distance):
                    got = [make([1 + sign * distance + scatter * z for z in ZIGZAG]) for sign in (1, -1)]
                    self.assertEqual([r["verdict"] for r in got], [verdict] * 2)
                    totals = [r["tolerance"]["total"] for r in got]
                    self.assertLess(abs(totals[0] / totals[1] - 1), 0.01)

    def test_the_oracle_rejects_the_own_mean(self):
        """Negative control: the rule before the correction (SE over the run's own mean), rebuilt here, is off by more than the
        band for every offset but 0, where the two rules agree."""
        for offset in OFFSETS:
            values = [1 + offset + 0.03 * z for z in ZIGZAG]
            own = float(stats.sem(values)) / statistics.fmean(values)
            self.assertEqual(abs(own / float(stats.sem(values)) - 1) > 0.01, offset != 0, offset)


if __name__ == "__main__":
    unittest.main()
