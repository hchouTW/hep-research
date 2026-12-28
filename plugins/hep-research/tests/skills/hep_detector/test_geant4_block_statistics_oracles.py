"""Oracles for two corrections of the Geant4 study statistics, GEANT4-BATCH-MEANS-SE and GEANT4-MPV-ESTIMATOR, through
geant4_benchmarks.run_benchmark(benchmark, study, folder), which existed before them.

One SYNTHETIC run is written twice next to each other: its per-event CSV and its block summary (core.simulation.summary,
also older than the corrections). Every benchmark entry names both, so the same call reads the CSV before the
corrections (seeded event bootstrap, five-point peak fit) and the summary after them, and the tests compare the output
keys both have (geant4, geant4_se, detection_limit_relative) with values computed here by SciPy, SymPy, NumPy or exact
rationals. The unit-level oracles of the block functions stay in tests/core/test_simulation_s1_evidence.py. The third
correction of that series, exact intervals at low counts, has no input that both versions read."""
import json
import math
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
REF = PLUGIN / "examples" / "geant4-thin-silicon" / "refdata" / "pdg-silicon-2024.json"
sys.path.insert(0, str(PLUGIN / "skills" / "hep-detector" / "scripts"))
sys.path.insert(0, str(PLUGIN))
import numpy as np  # noqa: E402

import geant4_benchmarks as G  # noqa: E402
from core.simulation import summary as S  # noqa: E402

COLS = ("event", "primary_eloss_MeV", "edep_Si_MeV", "primary_fate", "primary_end_process")
TRANSMITTED = [{"column": "primary_fate", "op": "==", "value": 1},
               {"column": "primary_end_process", "op": "==", "value": "Transportation"}]
WIDTH = 0.004  # MeV, bins from 0
THICKNESS_MM = 0.3


def silicon():
    values = json.loads(REF.read_text(encoding="utf-8"))["values"]
    sternheimer = {k: v for k, v in values["sternheimer"].items() if k != "I_eV"}
    return {"name": "Si_study", "density_g_cm3": values["density_g_cm3"], "z_over_a": round(14 / 28.0855, 6),
            "mean_excitation_eV": values["mean_excitation_eV"], "sternheimer": sternheimer,
            "reference_origin": "independent", "reference_source": "PDG silicon, 2024 (test copy)"}


class _Run(unittest.TestCase):
    def setUp(self):
        run_dir = tempfile.TemporaryDirectory()
        self.addCleanup(run_dir.cleanup)
        self.folder = Path(run_dir.name)

    def benchmark(self, name, particle, energy, blocks, resamples=200):
        """The benchmark on a run whose block b holds the energy losses blocks[b] (all blocks the same length)."""
        rows = [(i, repr(float(x)), repr(float(x)), 1, "Transportation") for i, x in enumerate(np.ravel(blocks))]
        (self.folder / "run.csv").write_text("# SIMULATION\n" + ",".join(COLS) + "\n"
                                             + "".join(",".join(map(str, r)) + "\n" for r in rows))
        decl = [{"name": "loss_MeV", "source_column": "primary_eloss_MeV", "selection": TRANSMITTED,
                 "bins": {"lo": 0.0, "hi": 0.4, "width": WIDTH}}]
        events = [dict(zip(COLS, (r[0], float(r[1]), float(r[2]), 1, r[4]))) for r in rows]
        (self.folder / "run.json").write_text(json.dumps(S.build(events, decl, len(blocks[0]), len(blocks))))
        entry = {"benchmark": name, "csv": "run.csv", "summary": "run.json", "observable": "loss_MeV",
                 "particle": particle, "energy_MeV": energy, "material": "Si_study", "slab": "Si",
                 "thickness_mm": THICKNESS_MM, "binning": {"bin_width_MeV": WIDTH},
                 "tolerance": {"reference_accuracy_relative": 0.05, "k_sigma": 3.0},
                 "bootstrap": {"resamples": resamples, "seed": 1}}
        return G.run_benchmark(entry, {"schema": "geant4-study-spec/1", "materials": [silicon()]}, self.folder)


class BatchMeansStandardError(_Run):
    """GEANT4-BATCH-MEANS-SE: the SE of the mean energy loss comes from the K block means on K - 1 degrees of freedom,
    so it holds when events of a block are correlated; the detection limit uses the t quantile."""

    def test_standard_error_and_detection_limit_match_scipy(self):
        """scipy.stats.sem of the block means and scipy.stats.t.ppf(0.977, 2 (K - 1)) for a control of the same size,
        with block offsets of 2% on an event spread of 5%. Tolerance 1e-10 relative (double-precision sums). The event
        bootstrap gives a 2 to 5 times smaller SE."""
        from scipy import stats
        rng = np.random.default_rng(11)
        for k, size in ((4, 200), (16, 100), (32, 50)):
            blocks = 0.41 * (1 + 0.02 * rng.standard_normal((k, 1)) + 0.05 * rng.standard_normal((k, size)))
            means = blocks.mean(axis=1)
            with self.subTest(blocks=k):
                r = self.benchmark("stopping-power", "proton", 100.0, blocks)
                self.assertAlmostEqual(r["geant4"] * THICKNESS_MM / 10 / means.mean(), 1.0, delta=1e-10)
                self.assertAlmostEqual(r["geant4_se"] * THICKNESS_MM / 10 / stats.sem(means), 1.0, delta=1e-10)
                shift = stats.t.ppf(0.977, 2 * (k - 1)) * math.sqrt(2) * stats.sem(means) / means.mean()
                self.assertAlmostEqual(r["detection_limit_relative"] - r["tolerance"]["total"]
                                       - abs(r["relative_difference"]), shift, delta=1e-10)

    def test_standard_error_and_detection_limit_match_sympy(self):
        """Exact: K blocks at m (1 +- d) with half the events of each at +- e (MeV) about the block mean. SymPy takes the
        sample variance of the block means in exact rationals (SE = m d / sqrt(K - 1)), and sympy.stats' Student t on
        2 (K - 1) degrees of freedom gives the detection limit its probability 0.977."""
        import sympy
        from sympy import stats as sst
        m, d, e = sympy.Rational(41, 100), sympy.Rational(1, 100), sympy.Rational(1, 100)
        for k in (4, 16):
            means = [m * (1 + (-1) ** b * d) for b in range(k)]
            grand = sum(means) / k
            se = sympy.sqrt(sum((x - grand) ** 2 for x in means) / (k - 1) / k)
            self.assertEqual(sympy.simplify(se - m * d / sympy.sqrt(k - 1)), 0)
            blocks = [[float(x + (-1) ** i * e) for i in range(100)] for x in means]
            with self.subTest(blocks=k):
                r = self.benchmark("stopping-power", "proton", 100.0, blocks)
                self.assertAlmostEqual(r["geant4_se"] * THICKNESS_MM / 10 / float(se), 1.0, delta=1e-9)
                excess = r["detection_limit_relative"] - r["tolerance"]["total"] - abs(r["relative_difference"])
                t = sympy.Float(excess / float(sympy.sqrt(2) * se / m), 30)
                probability = sst.cdf(sst.StudentT("T", 2 * (k - 1)))(t)
                self.assertAlmostEqual(float(sympy.N(probability, 30)), 0.977, delta=1e-9)


class MostProbableLoss(_Run):
    """GEANT4-MPV-ESTIMATOR: the most probable energy loss is the mean over the blocks of the vertex of the parabola
    through the fullest bin of the block's histogram and its two neighbours; it was the vertex of a five-point
    least-squares parabola on all events."""

    def mpv(self, blocks):
        return self.benchmark("thin-layer-mpv", "mu-", 10000.0, blocks, resamples=2)["geant4"]

    def test_most_probable_loss_matches_numpy_polyfit(self):
        """numpy.histogram and numpy.polyfit (degree 2 through three bin centres) on Moyal-shaped blocks, 1e-9
        relative; a five-point numpy.polyfit on all events, the estimator before the correction, misses it by more
        than 0.2% (a tenth of a 2% tolerance)."""
        rng = np.random.default_rng(12)
        edges = np.arange(101) * WIDTH
        centres = (edges[1:] + edges[:-1]) / 2

        def vertex(values, half):
            counts = np.histogram(values, edges)[0]
            top = int(np.argmax(counts))
            near = slice(top - half, top + half + 1)
            a, b, _ = np.polyfit(centres[near] - centres[top], counts[near], 2)
            return centres[top] - b / (2 * a)

        for location, scale in ((0.085, 0.008), (0.0861, 0.007)):
            z = rng.standard_normal((8, 3000))
            losses = np.minimum(location - scale * np.log(z ** 2), 0.39)  # Moyal: -ln(chi^2 with 1 dof), mode at 0
            with self.subTest(location=location):
                want = np.mean([vertex(block, 1) for block in losses])
                self.assertAlmostEqual(self.mpv(losses) / want, 1.0, delta=1e-9)
                self.assertGreater(abs(vertex(losses, 2) / want - 1.0), 0.002)

    def test_most_probable_loss_over_every_count_triple(self):
        """Exhaustive: every count triple (y-, y0, y+) with entries 0 to 12 and y0 the only maximum, in the bins 20, 21
        and 22 of four blocks (one bin higher in every second block); the vertex comes from the interpolating parabola
        solved in exact rationals: with u = x / width - 21.5 the values at u = -1, 0, 1 give a = (y- + y+)/2 - y0, b =
        (y+ - y-)/2 and the vertex -b / (2 a)."""
        wrong, cases = [], 0
        for low in range(13):
            for high in range(13):
                for top in range(max(low, high) + 1, 13):
                    counts = {20: low, 21: top, 22: high}
                    block = [(j + 0.5) * WIDTH for j, n in counts.items() for _ in range(n)]
                    a, b = Fraction(low + high, 2) - top, Fraction(high - low, 2)
                    for u, y in ((-1, low), (0, top), (1, high)):
                        self.assertEqual(a * u * u + b * u + top, y)
                    want = float(Fraction(43, 2) - b / (2 * a) + Fraction(1, 2)) * WIDTH  # half the blocks 1 bin up
                    got = self.mpv([[x + (i % 2) * WIDTH for x in block] for i in range(4)])
                    cases += 1
                    if abs(got / want - 1.0) > 1e-9:
                        wrong.append((low, top, high, got, want))
        self.assertEqual((cases, len(wrong)), (650, 0), wrong[:3])


if __name__ == "__main__":
    unittest.main()
