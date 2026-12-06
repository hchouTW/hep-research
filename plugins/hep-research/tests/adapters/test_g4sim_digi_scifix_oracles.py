"""Oracles of the WP1a sci-fixes of g4sim_digi (simcal task g4sim-digi, rule 13; docs/evidence/sci-fixes.json entries G4SIM-DIGI-*).

Each test runs the production binary only, never the test-hook build, so it also runs on the parent commits. Expected values do not
come from g4sim_digi: the binomial moments of PDG RPP 2026, 39. Probability, Table 39.1 (p. 8); CPython's own integer and string
rules and its float ** (float_pow, which calls the C library's pow); and core/simulation/digitize.py, the normative reference, where a
test says so. Tolerances are statistical and fixed in advance: five standard errors of the estimate. Skipped where no C++17 compiler
is found.
"""
from __future__ import annotations

import itertools
import math
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import g4sim_digi_support as support  # noqa: E402

INT64 = 2 ** 63
BTPE_EVENTS = 40_000
BTPE_CASES = ((8e18, 0.3), (9e18, 0.5), (6.00001e18, 0.2), (9.2e18, 0.45))  # N_b in [6e18, 2^63), where k = |y - m| passes 3.04e9
BOUNDARY = (0, 2 ** 53, 2 ** 62 - 512, 2 ** 62, 2 ** 63 - 1024, 2 ** 63)  # photon numbers, each an exact double
KEY_ALPHABET = "019-+ _x."


def binomial_job(probability: float, seed: int) -> dict:
    """Two channels whose efficiencies sum to one, no dark counts: channel 0 is Binomial(N_b, p) and channel 1 is N_b minus it."""
    job = support.base_job(seed=seed, channels=2, light_yield_per_MeV=1e6, resolution_scale=0.5)
    job["efficiencies"] = {"0": [probability, 1.0 - probability]}
    job["sensor"] = {**job["sensor"], "dark_rate_per_ns": 0.0}
    return job


def standardized(counts: list, totals: list, probability: float) -> list:
    """z = (r - N p) / sqrt(N p q) per event, with Table 39.1's binomial mean N p and variance N p q."""
    q = 1.0 - probability
    return [(r - n * probability) / math.sqrt(n * probability * q) for r, n in zip(counts, totals)]


def moments(values: list) -> tuple:
    mean = math.fsum(values) / len(values)
    return mean, math.fsum((v - mean) ** 2 for v in values) / (len(values) - 1)


def canonical_key(key: str) -> bool:
    """WP1a item 3: a key is canonical when CPython reads it as an int whose str is the key itself, within int64."""
    try:
        value = int(key)
    except ValueError:
        return False
    return str(value) == key and -INT64 <= value < INT64


def squares_unlike_products(low: float, high: float, count: int, seed: int) -> list:
    """Doubles in [low, high) whose Python square (CPython float_pow, the C library's pow) is not x * x, from a seeded search."""
    chooser = random.Random(seed)
    return [x for x in (chooser.uniform(low, high) for _ in range(count)) if x ** 2 != x * x]


class Folded(float):
    """A float whose ** 2 is x * x: the released binary's folded std::pow(x, 2.0), emulated in the Python reference (negative control)."""

    def __pow__(self, exponent):
        return float(self) * float(self) if exponent == 2 else float(self) ** exponent


@unittest.skipUnless(support.COMPILER, "no C++ compiler")
class BinaryCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.program = support.build(cls.folder)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def run_binary(self, job: dict, rows: list) -> support.Outcome:
        return support.run(self.program, self.folder / "case", support.keyed(job), rows)


class BinomialMoments(BinaryCase):
    """BTPE beyond k = 3.04e9 (entry G4SIM-DIGI-BTPE-K-SQUARED)."""

    def draws(self, mean: float, probability: float, seed: int) -> tuple:
        job = binomial_job(probability, seed)
        rows = [(event, 3, 0, mean / 1e6, 0.0, 1) for event in range(BTPE_EVENTS)]
        got = self.run_binary(job, rows)
        self.assertEqual(got.code, 0, got.stderr)
        counts = [row[3] for row in got.rows[::2]]
        totals = [row[3] + other[3] for row, other in zip(got.rows[::2], got.rows[1::2])]
        return counts, totals

    def test_binomial_counts_have_the_table_39_1_mean_and_variance(self):
        """Channel 0 given N_b in [6e18, 2^63) has mean N p and variance N p q (PDG RPP 2026, Table 39.1): the standardized counts of
        40,000 events have mean 0 and variance 1 within five standard errors (1/sqrt(n) and sqrt(2/n), fixed before the first run)."""
        n = BTPE_EVENTS
        for mean, probability in BTPE_CASES:
            with self.subTest(mean=mean, p=probability):
                counts, totals = self.draws(mean, probability, seed=402)
                self.assertTrue(all(6e18 <= total < INT64 for total in totals))
                z_mean, z_variance = moments(standardized(counts, totals, probability))
                self.assertLess(abs(z_mean), 5.0 / math.sqrt(n), z_mean)
                self.assertLess(abs(z_variance - 1.0), 5.0 * math.sqrt(2.0 / n), z_variance)

    def test_negative_control_numpy_binomial_fails_the_same_moments(self):
        """NumPy's binomial at the same N and p shows the released binary's excess variance (observed with NumPy 2.2.2, as with the parent
        binary): the moment test rejects it, so the test sees the defect's kind. Skipped if a NumPy no longer shows it."""
        import numpy

        n = BTPE_EVENTS
        rejected = 0
        for mean, probability in BTPE_CASES:
            trials = int(mean)
            draws = numpy.random.Generator(numpy.random.PCG64(402)).binomial(trials, probability, size=n)
            _, z_variance = moments(standardized([int(v) for v in draws], [trials] * n, probability))
            rejected += abs(z_variance - 1.0) >= 5.0 * math.sqrt(2.0 / n)
        if not rejected:
            self.skipTest(f"NumPy {numpy.__version__} passes the moment test at these N: no negative control")
        self.assertGreaterEqual(rejected, 3)


class Int64Boundary(BinaryCase):
    """Integer ranges (entry G4SIM-DIGI-INT64-RANGE)."""

    def test_every_pair_of_boundary_photon_numbers(self):
        """Every ordered pair (a, b) of BOUNDARY as the photon numbers of two bins of one channel (36 jobs). With resolution_scale 0, light
        yield 1 and E^L = a, the width is 0 and N_b = a exactly in both languages, and efficiency 1 detects every photon. Where CPython's
        exact sum a + b is below 2^63 the rows equal digitize.digitize's; otherwise Python gives a value and C++ exits 2 (int64-range,
        class (b) of WP1a item 5)."""
        job = support.base_job(seed=500, channels=1, light_yield_per_MeV=1.0, resolution_scale=0.0)
        job["efficiencies"] = {"0": [1.0], "1": [1.0]}
        job["sensor"] = {**job["sensor"], "excess_noise": 0.0, "dark_rate_per_ns": 0.0}
        job["electronics"] = {**job["electronics"], "noise_sigma": 0.0, "threshold": 0.0, "lsb": 1.0}
        outcomes = {"equal": 0, "refused": 0}
        for a in BOUNDARY:
            for b in BOUNDARY:
                with self.subTest(a=a, b=b):
                    rows = [(0, 3, 0, float(a), 0.0, 0), (0, 3, 1, float(b), 0.0, 0)]
                    expected = support.reference(job, rows)
                    self.assertEqual(expected[0], "ok", expected[1:])
                    self.assertEqual(expected[1][0][3], a + b)
                    got = self.run_binary(job, rows)
                    if a + b < INT64:
                        self.assertEqual(got.code, 0, got.stderr)
                        self.assertEqual(support.exact(got.rows), support.exact(expected[1]))
                        outcomes["equal"] += 1
                    else:
                        self.assertEqual(got.code, 2, f"C++ exit {got.code}: {got.stderr}")
                        self.assertIn("int64-range", got.stderr)
                        outcomes["refused"] += 1
        self.assertEqual(outcomes, {"equal": 17, "refused": 19})  # sums below 2^63: 5 + 4 + 4 + 3 + 1 + 0 pairs by a


class PythonSquares(BinaryCase):
    """Squares through libm pow (entry G4SIM-DIGI-SQUARES-LIBM-POW)."""

    def test_rows_follow_cpython_squares_where_pow_differs_from_the_product(self):
        """Production jobs whose yield_relative_width (40 values in [0.125, 0.75)) or resolution_scale (40 values in [2^21, 3 * 2^22))
        has x ** 2 != x * x, found by a seeded search, at means near 1e15 where a 1-ulp change of the shape or the variance moves N_b on
        some events: the rows equal digitize.digitize's, whose squares are CPython's float ** (float_pow, the C library's pow on |x|).
        The Python reference with a folded square changes the rows of at least one job (negative control: the input discriminates)."""
        widths = squares_unlike_products(0.125, 0.75, 120_000, 20261206)[:40]
        scales = squares_unlike_products(2.0 ** 21, 3.0 * 2.0 ** 22, 120_000, 20261207)[:40]
        self.assertEqual((len(widths), len(scales)), (40, 40))
        rows = [(event, 3, 0, 1e6, 0.0, 1) for event in range(20)]
        jobs = [support.base_job(seed=700 + at, channels=2, light_yield_per_MeV=1e9, yield_relative_width=w) for at, w in enumerate(widths)]
        jobs += [support.base_job(seed=800 + at, channels=2, light_yield_per_MeV=1e9, resolution_scale=s) for at, s in enumerate(scales)]
        changed = {"width": 0, "scale": 0}
        for job in jobs:
            stage = job["stage"]
            kind = "width" if "yield_relative_width" in stage else "scale"
            expected = support.reference(job, rows)
            folded = {**job, "stage": {**stage, **{k: Folded(v) for k, v in stage.items() if k in ("yield_relative_width", "resolution_scale")}}}
            changed[kind] += expected[0] == "ok" and support.exact(support.reference(folded, rows)[1]) != support.exact(expected[1])
            with self.subTest(kind, value=stage.get("yield_relative_width", stage["resolution_scale"])):
                self.assertEqual(expected[0], "ok", expected[1:])
                got = self.run_binary(job, rows)
                self.assertEqual(got.code, 0, got.stderr)
                self.assertEqual(support.exact(got.rows), support.exact(expected[1]))
        self.assertTrue(all(changed.values()), f"jobs whose Python rows change with a folded square: {changed}")


class CanonicalKeys(BinaryCase):
    """Non-canonical bin keys (entry G4SIM-DIGI-PYTHON-REFUSALS)."""

    def test_every_short_key_is_accepted_exactly_when_cpython_reads_it_back(self):
        """Every string of 1 to 3 characters over KEY_ALPHABET except "0" (818 keys) as an extra efficiencies key, which Python never
        reads: g4sim_digi accepts the job, with digitize.digitize's rows, exactly when str(int(key)) == key (CPython's int and str),
        and otherwise exits 2 (bin-key)."""
        keys = [''.join(chars) for size in (1, 2, 3) for chars in itertools.product(KEY_ALPHABET, repeat=size)]
        keys.remove("0")
        rows = [(0, 3, b, 0.3, 0.01, 4) for b in range(4)]
        counts = {True: 0, False: 0}
        for key in keys:
            with self.subTest(key=key):
                job = support.base_job(seed=330)
                job["efficiencies"][key] = list(job["efficiencies"]["0"])
                expected = support.reference(job, rows)
                self.assertEqual(expected[0], "ok", expected[1:])
                got = self.run_binary(job, rows)
                if canonical_key(key):
                    self.assertEqual(got.code, 0, got.stderr)
                    self.assertEqual(support.exact(got.rows), support.exact(expected[1]))
                else:
                    self.assertEqual(got.code, 2, f"C++ exit {got.code} for {key!r}: {got.stderr}")
                    self.assertIn("bin-key", got.stderr)
                counts[canonical_key(key)] += 1
        self.assertEqual(counts, {True: 34, False: 784})  # canonical: 1, 9; 10-99 of these digits and -1, -9; 100-999 and -10 to -99


if __name__ == "__main__":
    unittest.main()
