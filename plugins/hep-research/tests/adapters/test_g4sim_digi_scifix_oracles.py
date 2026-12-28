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


    def test_fourth_moment_follows_the_symbolic_binomial(self):
        """The mean of z^4 against 3 + k4 / k2^2, with the cumulants k2 and k4 derived by SymPy: the generating function of one trial is
        SymPy's own (sympy.stats, Bernoulli), and N_b independent trials multiply its logarithm. Tolerance five standard errors of
        the mean of z^4, sqrt(E z^8 - (E z^4)^2) = sqrt(105 - 9) for one event at these N, fixed before the first run; another seed
        than the test of the mean and variance."""
        import sympy
        from sympy import stats

        n = BTPE_EVENTS
        p, t, trials = sympy.symbols("p t trials", positive=True)
        log_generating = trials * sympy.log(stats.moment_generating_function(stats.Bernoulli("trial", p))(t))
        k2, k4 = (sympy.diff(log_generating, t, order).subs(t, 0) for order in (2, 4))
        fourth = 3 + k4 / k2 ** 2
        for mean, probability in BTPE_CASES:
            with self.subTest(mean=mean, p=probability):
                counts, totals = self.draws(mean, probability, seed=403)
                expected = float(fourth.subs({p: sympy.Rational(str(probability)), trials: int(mean)}))
                got = math.fsum(z ** 4 for z in standardized(counts, totals, probability)) / n
                self.assertLess(abs(got - expected), 5.0 * math.sqrt(96.0 / n), (got, expected))

    def test_exchanging_the_two_channels_exchanges_the_counts(self):
        """Invariant: with the efficiencies p and 1 - p exchanged, channel 0 follows the distribution that channel 1 had. The
        variances of the standardized counts agree within five standard errors of their difference, and no count leaves 0 to N_b."""
        n = BTPE_EVENTS
        for mean, probability in BTPE_CASES:
            with self.subTest(mean=mean, p=probability):
                variances = []
                for efficiency, seed in ((probability, 404), (1.0 - probability, 405)):
                    counts, totals = self.draws(mean, efficiency, seed)
                    self.assertTrue(all(0 <= r <= total for r, total in zip(counts, totals)))
                    variances.append(moments(standardized(counts, totals, efficiency))[1])
                self.assertLess(abs(variances[0] - variances[1]), 5.0 * math.sqrt(4.0 / n), variances)


def wrapped(value: int) -> int:
    """The integer that 64-bit two's-complement arithmetic leaves of value: the released binary's sums (negative control)."""
    return (value + INT64) % (2 * INT64) - INT64


def first_double_from(numerator: int, parts: int) -> float:
    """The smallest double a with parts * a >= numerator, in exact integers (numerator / parts is above 2^53)."""
    a = numerator / parts
    while int(a) * parts >= numerator:
        a = math.nextafter(a, 0.0)
    while int(a) * parts < numerator:
        a = math.nextafter(a, math.inf)
    return a


class Int64Boundary(BinaryCase):
    """Integer ranges (entry G4SIM-DIGI-INT64-RANGE)."""

    def noiseless_job(self, bins: int) -> dict:
        """N_b = E^L exactly, every photon detected, no dark counts and no noise: the photoelectrons are the sum over the bins."""
        job = support.base_job(seed=501, channels=1, light_yield_per_MeV=1.0, resolution_scale=0.0)
        job["efficiencies"] = {str(b): [1.0] for b in range(bins)}
        job["sensor"] = {**job["sensor"], "excess_noise": 0.0, "dark_rate_per_ns": 0.0}
        job["electronics"] = {**job["electronics"], "noise_sigma": 0.0, "threshold": 0.0, "lsb": 1.0}
        return job

    def test_equal_bins_are_summed_exactly_up_to_the_closed_form_limit(self):
        """Analytic: a signed type of width 64 holds -2^63 to 2^63 - 1 (C++ draft N4861, 6.8.1 paragraph 1), so m bins of a photons
        each have a photoelectron number exactly when a < 2^63 / m. For m = 1 to 8: the last double below that limit gives m a, the
        first one at or above it is refused, and so is the first one at or above 2^64 / m (m >= 3), where a wrapped sum is a
        small number with nothing else to show the error (negative control: wrapped). digitize.py is not used."""
        for m in range(1, 9):
            limit = first_double_from(INT64, m)
            values = [math.nextafter(limit, 0.0), limit] + ([first_double_from(2 * INT64, m)] if m >= 3 else [])
            for a in values:
                total = m * int(a)
                with self.subTest(bins=m, a=a):
                    self.assertEqual(wrapped(total) == total, total < INT64)
                    if total >= 2 * INT64:
                        self.assertTrue(0 <= wrapped(total) < INT64 / 1000)
                    got = self.run_binary(self.noiseless_job(m), [(0, 3, b, a, 0.0, 0) for b in range(m)])
                    if total < INT64:
                        self.assertEqual(got.code, 0, got.stderr)
                        self.assertEqual([row[3] for row in got.rows], [total])
                    else:
                        self.assertEqual(got.code, 2, f"C++ exit {got.code}, rows {got.rows}: {got.stderr}")
                        self.assertIn("int64-range", got.stderr)

    def test_negative_codes_scale_with_the_lsb_down_to_minus_2_63(self):
        """Analytic: code = signal / lsb truncated toward zero, so with lsb = 2^-60 a signal of about -1 to -4 is an exact integer c, and
        lsb = 2^-(60 + j) gives c 2^j, which a signed type of width 64 holds down to -2^63 (N4861, 6.8.1 paragraph 1); below
        that the code is refused. The released binary gave -9e18 for every code below -9e18."""
        job = self.noiseless_job(1)
        job["electronics"] = {**job["electronics"], "noise_sigma": 1.0, "threshold": -1e9, "bits": 62}
        rows = [(event, 3, 0, 0.0, 0.0, 0) for event in range(200)]
        at_lsb = lambda j: {**job, "electronics": {**job["electronics"], "lsb": 2.0 ** -(60 + j)}}  # noqa: E731
        got = self.run_binary(at_lsb(0), rows)
        self.assertEqual(got.code, 0, got.stderr)
        codes = {row[0]: row[5] for row in got.rows if row[5] is not None and -2 ** 62 < row[5] < -2 ** 60}
        self.assertGreater(len(codes), 10)
        outcomes = {"equal": 0, "refused": 0}
        for event, code in codes.items():
            for j in (1, 2, 3):
                with self.subTest(event=event, j=j):
                    one = self.run_binary(at_lsb(j), [rows[event]])
                    if code * 2 ** j >= -INT64:
                        self.assertEqual((one.code, one.rows and one.rows[0][5]), (0, code * 2 ** j), one.stderr)
                        outcomes["equal"] += 1
                    else:
                        self.assertEqual(one.code, 2, f"C++ exit {one.code}, rows {one.rows}: {one.stderr}")
                        self.assertIn("int64-range", one.stderr)
                        outcomes["refused"] += 1
        self.assertTrue(all(outcomes.values()), outcomes)

    def test_order_and_partition_of_the_bins_do_not_matter(self):
        """Invariant: the photoelectrons of a channel depend on the total only, not on the order of the bins or on how it is split."""
        parts = (2 ** 61, 2 ** 60, 2 ** 53, 0)
        totals = set()
        for order in itertools.permutations(parts):
            got = self.run_binary(self.noiseless_job(4), [(0, 3, b, float(a), 0.0, 0) for b, a in enumerate(order)])
            self.assertEqual(got.code, 0, got.stderr)
            totals.add(got.rows[0][3])
        one = self.run_binary(self.noiseless_job(1), [(0, 3, 0, float(sum(parts)), 0.0, 0)])
        self.assertEqual(totals, {one.rows[0][3]})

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
