"""g4sim_digi against core/simulation/digitize.py, the normative reference, on a fixed grid of jobs (simcal task g4sim-digi, WP1a): identical
channel rows where Python gives a value, and exit 2 wherever Python raises. Builds the binary into a temporary folder; skipped where no C++17
compiler is found. Larger cases run with HEP_SLOW_TESTS=1."""
from __future__ import annotations

import json
import math
import os
import platform
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "adapters" / "geant4" / "assets"))

import g4sim_digi_support as support  # noqa: E402
import g4sim_simcal_eval as evaluator  # noqa: E402

from core.simulation import digitize, response, rng  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
HOOKS = "G4SIM_DIGI_TEST_HOOKS"  # the test-only build: never set by CMakeLists.txt
TOP, BOTTOM = 1.0 - 2.0 ** -53, 2.0 ** -53  # the largest and smallest uniform variates of rng.uniforms_of
SQUARE_LITERAL = float.fromhex("0x1.83e0b101c793ep+0")  # x ** 2 is 0x1.25d88e30cf74ep+1 on glibc 2.34 and 2.39, x * x ...74fp+1


def squares_unlike_products(count: int = 200_000, seed: int = 20261205) -> list:
    """Doubles in [0.5, 3] whose Python square (libm pow) is not x * x, from a seeded search."""
    chooser = random.Random(seed)
    return [x for x in (chooser.uniform(0.5, 3.0) for _ in range(count)) if x ** 2 != x * x]


def bits(value: float) -> str:
    return struct.pack(">d", value).hex()


class InjectedStream:
    """A stub stream for rng._poisson_ptrs: its output groups are the given pairs, as the test-only build of Samplers.hh takes them."""

    def __init__(self, pairs: list):
        self.pairs = iter(pairs)

    def group(self) -> tuple:
        return next(self.pairs)


def bin_rows(events: int, seed: int, volumes=(3, 17), bins: int = 8, large=(-4, 0.3)) -> list:
    chooser = random.Random(seed)
    rows = []
    for event in range(events):
        for volume in volumes:
            for b in sorted(chooser.sample(range(bins), chooser.randint(1, bins))):
                e_large = 10 ** chooser.uniform(*large) if chooser.random() < 0.8 else 0.0
                rows.append((event, volume, b, e_large, 10 ** chooser.uniform(-5, -1), chooser.randint(0, 60) if e_large else 0))
    return rows


def mapped_timing(seed: int, bins: int = 8, edges: int = 41) -> dict:
    chooser = random.Random(seed)
    return {"decay_ns": 40.0, "transit": {"kind": "mapped", "edges_ns": [0.25 * k for k in range(edges)],
                                          "counts": {str(b): [chooser.randint(0, 50) for _ in range(40)] for b in range(bins)}}}


EXPONENTIAL = {"decay_ns": 2.1, "rise_ns": 0.5, "transit": {"kind": "exponential", "transit_ns": 1.0}}


@unittest.skipUnless(support.COMPILER, "no C++ compiler")
class Equivalence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.program = support.build(cls.folder)
        cls.hooked = support.build(cls.folder, "g4sim_digi_hooks", defines=(*support.identity_defines(), HOOKS))
        cls.count = 0

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def run_binary(self, job: dict, rows: list, **options) -> support.Outcome:
        type(self).count += 1
        return support.run(self.program, self.folder / f"case{self.count}", job, rows, **options)

    def assert_same(self, job: dict, rows: list, **options) -> list:
        """C++ and Python give identical channel rows; returns them."""
        expected = support.reference(job, rows)
        self.assertEqual(expected[0], "ok", expected[1:])
        got = self.run_binary(support.keyed(job) if "keys" not in job else job, rows, **options)
        self.assertEqual(got.code, 0, got.stderr)
        self.assertEqual(support.exact(got.rows), support.exact(expected[1]))
        return expected[1]

    def assert_both_fail(self, job: dict, rows: list, reason: str | None = None, raw: dict | None = None, **options) -> BaseException:
        """Python raises and C++ exits 2 (with `reason` in its message when given). `raw` is sent to C++ as it is."""
        expected = support.reference(job, rows)
        self.assertEqual(expected[0], "raise", "Python gave a value")
        got = self.run_binary(raw if raw is not None else support.keyed(job), rows, **options)
        self.assertEqual(got.code, 2, f"C++ exit {got.code}: {got.stderr}")
        if reason:
            self.assertIn(reason, got.stderr)
        return expected[1]

    def assert_stricter(self, job: dict, rows: list, reason: str, raw: dict | None = None, **options) -> None:
        """A C++-stricter class of WP1a item 5: Python gives a value, C++ exits 2 for `reason`."""
        expected = support.reference(job, rows)
        self.assertEqual(expected[0], "ok", expected[1:])
        got = self.run_binary(raw if raw is not None else support.keyed(job), rows, **options)
        self.assertEqual(got.code, 2, f"C++ exit {got.code}: {got.stderr}")
        self.assertIn(reason, got.stderr)

    # WP1a item 1 (interim D83 (9) fix)
    def test_a_job_with_conditions_exits_2_even_when_null(self):
        job, rows = support.base_job(), bin_rows(2, 1)
        for conditions in (None, {"schema": "condition-snapshot/1", "readout": "bar", "cells": []}):
            got = self.run_binary({**support.keyed(job), "conditions": conditions}, rows)
            self.assertEqual(got.code, 2, got.stderr)
            self.assertIn("conditions", got.stderr)
        self.assertEqual(support.reference({**job, "conditions": None}, rows)[0], "raise")  # check_job: None.get

    def test_a_job_with_event_time_ns_alone_is_accepted(self):
        job = {**support.base_job(), "event_time_ns": {"0": 2 ** 60 + 1, "1": float("nan"), "2": float("inf")}}
        self.assert_same(job, bin_rows(3, 2))


    # the physics and options of the grid
    def test_poisson_and_gaussian_regimes_around_the_poisson_limit(self):
        job = support.base_job(seed=11)
        means = (0.0, 1e-3, 2.5, 9.999999999999998, 10.0, 10.000000000000002, 10.5, 29.9, 30.0, 31.0, 1e3, 1e5)
        rows = [(event, 3 + at, at % 8, mean / 100.0, 0.0, 7) for event in range(6) for at, mean in enumerate(means)]
        self.assert_same(job, rows)
        self.assert_same(support.base_job(seed=12, resolution_scale=0.0), rows)

    def test_the_yield_factor_on_and_off(self):
        rows = bin_rows(6, 21)
        for width in (0.0, -0.25, 0.05, 0.3, 1.0):
            self.assert_same(support.base_job(seed=13, yield_relative_width=width), rows)
        job = support.base_job(seed=13)
        self.assertNotIn("yield_relative_width", job["stage"])
        self.assert_same(job, rows)

    def test_several_channel_counts_and_empty_bins(self):
        for channels in (1, 2, 3, 7):
            job = support.base_job(seed=30 + channels, channels=channels)
            job["efficiencies"]["2"] = [0.0] * channels  # a bin that detects nothing
            job["efficiencies"]["5"] = [1.0] + [0.0] * (channels - 1)
            rows = bin_rows(4, 40 + channels) + [(9, 5, 4, 0.0, 0.0, 0), (9, 6, 2, 0.5, 0.1, 3)]
            self.assert_same(job, rows)

    def test_threshold_edges_and_adc_saturation(self):
        rows = bin_rows(4, 50) + [(7, 9, 0, 0.0, 0.0, 0)]  # an empty bin: charge 0.0
        for electronics in ({"noise_sigma": 0.0, "threshold": 0.0}, {"noise_sigma": 0.0, "threshold": 5e-324}, {"threshold": 0.0},
                            {"bits": 1, "lsb": 1e-3}, {"bits": 3, "lsb": 0.5}, {"bits": 62, "lsb": 1e-300}, {"threshold": 1e300}):
            job = support.base_job(seed=51)
            job["electronics"] = {**job["electronics"], **electronics}
            self.assert_same(job, rows)

    def test_timing_with_and_without_times_gives_identical_channel_rows(self):
        rows = bin_rows(4, 60)
        for timing in (EXPONENTIAL, {**EXPONENTIAL, "rise_ns": 0.0}, {"decay_ns": 3.0, "transit": {"kind": "exponential", "transit_ns": 2.0}},
                       mapped_timing(61), {**mapped_timing(62), "rise_ns": 1.5}):
            job = {**support.base_job(seed=63), "timing": timing}
            expected = self.assert_same(job, rows, no_times=True)
            with_times = self.run_binary(support.keyed(job), rows)
            self.assertEqual(with_times.code, 0, with_times.stderr)
            self.assertEqual(support.exact(with_times.rows), support.exact(expected))
            python_times = support.reference(job, rows)[2]
            self.assertEqual(len(with_times.times.splitlines()), len(python_times))

    def test_no_times_keeps_the_transit_checks_of_bins_with_a_detected_photon(self):
        rows = [(0, 3, b, 0.2, 0.01, 4) for b in range(8)]
        missing = {**support.base_job(seed=70), "timing": mapped_timing(71, bins=7)}  # bin 7 has no row
        self.assert_both_fail(missing, rows, "map-bin", no_times=True)
        empty = {**support.base_job(seed=70), "timing": mapped_timing(71)}
        empty["timing"]["transit"]["counts"]["4"] = [0] * 40
        self.assert_both_fail(empty, rows, "map-transit", no_times=True)
        for job in (missing, empty):  # the same bins detecting nothing: Python never looks the row up
            job["efficiencies"]["7"] = job["efficiencies"]["4"] = [0.0] * 4
            self.assert_same(job, rows, no_times=True)

    def test_no_times_skips_the_time_block_limit(self):
        job = {**support.base_job(seed=80, channels=2), "timing": EXPONENTIAL}
        job["efficiencies"] = {str(b): [0.5, 0.5] for b in range(8)}
        rows = [(0, 3, 1, 420.0, 0.0, 9)]  # about 42,000 photons, all detected: two blocks of 2^15
        one_block = support.keyed(job, blocks=1)
        with_times = self.run_binary(one_block, rows)
        self.assertEqual(with_times.code, 2)
        self.assertIn("time-blocks", with_times.stderr)
        expected = support.reference(job, rows)
        self.assertGreater(expected[1][0][3] + expected[1][1][3], 2 ** 15)
        got = self.run_binary(one_block, rows, no_times=True)
        self.assertEqual(got.code, 0, got.stderr)
        self.assertEqual(support.exact(got.rows), support.exact(expected[1]))

    def test_no_times_takes_no_times_file(self):
        job = {**support.base_job(seed=81), "timing": EXPONENTIAL}
        got = self.run_binary(support.keyed(job), bin_rows(1, 82), no_times=True, times=True)
        self.assertEqual(got.code, 2)
        self.assertIn("usage", got.stderr)

    @unittest.skipUnless(SLOW, "HEP_SLOW_TESTS=1")
    def test_a_larger_grid(self):
        chooser = random.Random(90)
        for case in range(40):
            job = support.base_job(seed=100 + case, channels=chooser.randint(1, 6), light_yield_per_MeV=10 ** chooser.uniform(0, 4),
                                   resolution_scale=chooser.uniform(0, 3), yield_relative_width=chooser.choice((0.0, 0.02, 0.2)))
            if case % 3:
                job["timing"] = mapped_timing(case) if case % 3 == 1 else EXPONENTIAL
            self.assert_same(job, bin_rows(20, 200 + case, volumes=(1, 2, 2 ** 33 + 5)), no_times=True)


    # inputs on which Python raises (WP1a item 5), and the C++-stricter class (a)
    def test_a_non_finite_signal_over_lsb_at_or_above_the_threshold_is_rejected(self):
        rows = [(0, 3, b, 0.5, 0.01, 4) for b in range(4)]
        subnormal = support.base_job(seed=300)
        subnormal["electronics"] = {**subnormal["electronics"], "lsb": 5e-324, "threshold": 0.0}
        self.assert_both_fail(subnormal, rows, "signal-range")
        infinite = support.base_job(seed=301)
        infinite["sensor"] = {**infinite["sensor"], "gain": 1e308, "excess_noise": 0.0}
        self.assert_both_fail(infinite, rows, "signal-range")
        nan = support.base_job(seed=302)
        nan["electronics"] = {**nan["electronics"], "noise_sigma": float("nan")}
        self.assert_both_fail(nan, rows, "signal-nan")

    def test_an_infinite_signal_raises_above_the_threshold_and_reads_none_below_it(self):
        job = support.base_job(seed=310, channels=1)
        job["efficiencies"] = {str(b): [0.5] for b in range(8)}
        job["electronics"] = {**job["electronics"], "noise_sigma": float("inf")}  # every signal is +inf or -inf
        outcomes = {"raise": 0, "ok": 0}
        for event in range(12):
            rows = [(event, 3, 1, 0.5, 0.01, 4)]
            expected = support.reference(job, rows)
            outcomes[expected[0]] += 1
            if expected[0] == "ok":
                self.assertIsNone(expected[1][0][5])
                self.assert_same(job, rows)
            else:
                self.assert_both_fail(job, rows, "signal-range")
        self.assertTrue(all(outcomes.values()), outcomes)

    def test_mismatched_transit_arrays_are_rejected_at_load(self):
        rows = [(0, 3, b, 0.3, 0.01, 4) for b in range(8)]
        shorter = {**support.base_job(seed=320), "timing": mapped_timing(321, edges=40)}
        shorter["timing"]["transit"]["counts"] = {str(b): [0] * 39 + [7] for b in range(8)}  # Python reads past the edges
        error = self.assert_both_fail(shorter, rows, "transit-edges")
        self.assertIsInstance(error, IndexError)
        self.assert_both_fail(shorter, rows, "transit-edges", no_times=True)
        before = {**support.base_job(seed=320), "timing": mapped_timing(322, edges=40)}
        before["timing"]["transit"]["counts"] = {str(b): [7] + [0] * 39 for b in range(8)}  # the cell lies before the missing edge
        self.assert_stricter(before, rows, "transit-edges")
        longer = {**support.base_job(seed=320), "timing": mapped_timing(323, edges=42)}
        self.assert_stricter(longer, rows, "transit-edges")
        one_row = {**support.base_job(seed=320), "timing": mapped_timing(324)}
        one_row["timing"]["transit"]["counts"]["3"] = [1] * 39
        self.assert_stricter(one_row, rows, "transit-edges")

    def test_non_canonical_bin_keys_are_rejected(self):
        rows = [(0, 3, b, 0.3, 0.01, 4) for b in range(4)]
        for wrong in ("01", "1x", " 1", "+1"):
            job = support.base_job(seed=330)
            job["efficiencies"][wrong] = job["efficiencies"].pop("1")
            self.assert_both_fail(job, rows, "bin-key")
        for extra in ("-0", "007", str(2 ** 63)):  # Python never reads them; the canonical job refuses them
            job = support.base_job(seed=331)
            job["efficiencies"][extra] = job["efficiencies"]["0"]
            self.assert_stricter(job, rows, "bin-key")
        timed = {**support.base_job(seed=332), "timing": mapped_timing(333)}
        timed["timing"]["transit"]["counts"]["1x"] = timed["timing"]["transit"]["counts"].pop("1")
        self.assert_both_fail(timed, rows, "bin-key")
        timed = {**support.base_job(seed=332), "timing": mapped_timing(333)}
        timed["timing"]["transit"]["counts"]["01"] = timed["timing"]["transit"]["counts"].pop("1")  # Python orders it as bin 1
        self.assert_stricter(timed, rows, "bin-key")

    def test_a_non_finite_gaussian_photon_draw_is_rejected(self):
        rows = [(0, 3, 1, 10.0, 0.0, 4)]
        self.assert_both_fail(support.base_job(seed=340, light_yield_per_MeV=1e308), rows, "photon-draw")
        nan_mean = support.base_job(seed=341, light_yield_per_MeV=float("inf"))
        self.assert_both_fail(nan_mean, [(0, 3, 1, 0.0, 0.0, 4)], "photon-draw")

    def test_a_negative_photon_draw_far_below_int64_is_clamped_to_zero(self):
        job = support.base_job(seed=350, resolution_scale=1e20)  # widths of about 3e20: half the draws lie below -2^63
        clamped = 0
        for event in range(16):
            rows = [(event, 3, 1, 0.11, 0.0, 0)]
            expected = support.reference(job, rows)
            if expected[0] == "ok" and all(row[3] == 0 for row in expected[1]):
                clamped += 1
                self.assert_same(job, rows)
        self.assertGreater(clamped, 0)

    def test_a_nan_yield_width_fails_in_both(self):
        rows = [(0, 3, 1, 0.3, 0.01, 4)]
        error = self.assert_both_fail(support.base_job(seed=360, yield_relative_width=float("nan")), rows, "sub-stream-exhausted")
        self.assertEqual(getattr(error, "code", None), "sub-stream-exhausted")
        self.assert_both_fail(support.base_job(seed=361, yield_relative_width=1e200), rows, "square-range")
        self.assert_both_fail(support.base_job(seed=362, yield_relative_width=1e-170), rows, "square-range")

    def test_a_resolution_scale_whose_square_overflows_in_both_branches(self):
        poisson, gaussian = [(0, 3, 1, 0.001, 0.0, 4)], [(0, 3, 1, 0.5, 0.0, 4)]
        for scale in (1e155, -1e155, 2e154):
            for rows in (poisson, gaussian):
                error = self.assert_both_fail(support.base_job(seed=370, resolution_scale=scale), rows, "square-range")
                self.assertIsInstance(error, OverflowError)
        self.assert_same(support.base_job(seed=371, resolution_scale=float("inf")), poisson)  # inf ** 2 does not raise; unused by Poisson


    # BTPE beyond k = 3.04e9 (rule 13, S1)
    def test_btpe_at_photon_numbers_from_6e18_to_2_63(self):
        events = 1200 if SLOW else 400
        for mean, efficiencies in ((8e18, [0.3, 0.7]), (9e18, [0.5, 0.5]), (6.00001e18, [0.2, 0.8]), (9.2e18, [0.45, 0.55])):
            job = support.base_job(seed=400, channels=2, light_yield_per_MeV=1e6, resolution_scale=0.5)
            job["efficiencies"] = {"0": efficiencies}
            job["sensor"] = {**job["sensor"], "dark_rate_per_ns": 0.0}
            rows = [(event, 3, 0, mean / 1e6, 0.0, 1) for event in range(events)]
            expected = self.assert_same(job, rows)
            self.assertTrue(all(6e18 <= row[3] + other[3] < 2 ** 63 for row, other in zip(expected[::2], expected[1::2])))


    # integer ranges (rule 13, S1): class (b) where Python gives a value
    def test_a_photon_draw_of_2_63_or_more_exits_2(self):
        job = support.base_job(seed=500, channels=1, light_yield_per_MeV=1e6)
        job["efficiencies"] = {"0": [1.0]}
        rows = [(0, 3, 0, 1e14, 0.0, 1)]  # N_b about 1e20
        self.assert_stricter(job, rows, "int64-range")
        self.assertGreater(support.reference(job, rows)[1][0][3], 2 ** 63)

    def test_photoelectron_sums_beyond_int64_exit_2(self):
        job = support.base_job(seed=510, channels=1, light_yield_per_MeV=1e6)
        job["efficiencies"] = {str(b): [1.0] for b in range(3)}
        job["sensor"] = {**job["sensor"], "dark_rate_per_ns": 0.0}
        rows = [(0, 3, b, 7e12, 0.0, 1) for b in range(3)]  # three times 7e18: the int64 sum wraps to about 2.6e18, positive
        self.assert_stricter(job, rows, "int64-range")
        self.assertGreater(support.reference(job, rows)[1][0][3], 2 ** 64)

    def test_photoelectrons_plus_dark_counts_beyond_int64_exit_2(self):
        job = support.base_job(seed=520, channels=1, light_yield_per_MeV=1.0, resolution_scale=0.0)
        job["efficiencies"] = {"0": [1.0]}
        job["sensor"] = {**job["sensor"], "dark_rate_per_ns": 1e10}  # a dark-count mean of 1e12, the largest that is drawn
        rows = [(0, 3, 0, float(2 ** 63 - 2 ** 39), 0.0, 0)]  # photoelectrons 5.5e11 below 2^63
        self.assert_stricter(job, rows, "photoelectrons plus dark counts leaves int64")

    def test_an_accepted_poisson_dark_count_outside_int64_exits_2(self):
        """No job reaches such a mean any more (both sides refuse it, dark-counts); the sampler alone still never casts the count."""
        job = support.base_job(seed=530, channels=1)
        job["sensor"] = {**job["sensor"], "dark_rate_per_ns": 1e17}  # a dark-count mean of 1e19
        refused = self.assert_both_fail(job, [(0, 3, 0, 0.01, 0.0, 1)], "dark-counts")
        self.assertEqual(refused.code, "dark-counts")
        expected, done = self.poisson_both(1e19, [(0.3, 0.2)])
        self.assertGreaterEqual(expected, 2 ** 63)
        self.assertEqual(done.returncode, 2)
        self.assertIn("a PTRS count leaves int64", done.stderr)

    def test_dark_counts_above_the_limit_never_reach_the_sampler(self):
        """The limit is in digitize.check_job: Python and the evaluator's path to g4sim_digi refuse the job alike, before any draw."""
        job, rows = support.base_job(seed=535, channels=1), [(0, 3, 0, 0.3, 0.01, 4)]
        job["sensor"] = {**job["sensor"], "dark_rate_per_ns": 1e10}  # the limit itself, 1e12: identical rows
        self.assert_same(job, rows)
        job["sensor"] = {**job["sensor"], "dark_rate_per_ns": math.nextafter(1e10, math.inf)}
        python = support.reference(job, rows)[1]
        for coupling in ("g4sim", "quantile"):
            with self.assertRaises(digitize.DigiError) as caught:  # the program does not exist: it is never called
                evaluator.digitize_with_g4sim_digi(job, rows, coupling, str(self.folder / "absent"))
            self.assertEqual((caught.exception.code, str(caught.exception)), ("dark-counts", str(python)))

    def started_by_hand(self, job: dict, rows: list) -> list:
        """(exit code, stderr, names of the files written) of g4sim_digi in each of its modes, on a job no Python check has seen."""
        type(self).count += 1
        folder = self.folder / f"hand{self.count}"
        folder.mkdir()
        (folder / "job.json").write_text(json.dumps(support.keyed(job)), encoding="utf-8")
        support.write_bins(folder / "bins.csv", rows)
        pairs = len({row[:2] for row in rows})
        photoelectrons = struct.pack(f"<{pairs * len(job['channels'])}q", *[7] * (pairs * len(job["channels"])))
        (folder / "pe.bin").write_bytes(photoelectrons)
        (folder / "pe.json").write_text(json.dumps({"schema": "g4sim-digi-quantile-pe/1", "pairs": pairs, "channels": len(job["channels"]),
                                                    "bytes": len(photoelectrons)}), encoding="utf-8")
        given = set(folder.iterdir())
        found = []
        for options, last in (([], ["channels.csv"]), (["--no-times"], ["channels.csv"]), (["--quantile-draws"], ["header.json", "photons.bin", "uniforms.bin"]),
                              (["--quantile-channels"], ["pe.json", "pe.bin", "channels.csv"])):
            done = subprocess.run([str(self.program), *options, "job.json", "bins.csv", *last], cwd=folder, capture_output=True, text=True, timeout=60, check=False)
            written = sorted(set(folder.iterdir()) - given)
            found.append((done.returncode, done.stderr, [path.name for path in written]))
            for path in written:
                path.unlink()
        return found

    def test_the_program_itself_refuses_dark_counts_above_the_limit(self):
        """A job sent to g4sim_digi by hand, which digitize.check_job never saw: above rng.POISSON_MEAN_LIMIT every mode exits 2 with Python's
        text and writes no file (the C++ prints the mean with 6 digits, Python with more where 6 would show the limit itself), also without a bin; at the limit and one step below it every mode runs, with Python's rows."""
        some = [(0, 3, 0, 0.3, 0.01, 4), (1, 3, 0, 0.2, 0.01, 2)]
        for rate, gate in ((math.nextafter(1e10, math.inf), 100.0), (1e12 + 1, 1), (2e10, 100), (0.05, 2 ** 53), (1e17, 100.0), (1e300, 1e300), (-2e10, -100.0)):
            for rows in (some, []):
                with self.subTest(rate=rate, gate=gate, bins=len(rows)):
                    job = support.base_job(seed=536, channels=2)
                    job["sensor"] = {**job["sensor"], "dark_rate_per_ns": rate, "gate_ns": gate}
                    with self.assertRaises(digitize.DigiError) as python:
                        digitize.check_job(job)
                    self.assertEqual(python.exception.code, "dark-counts")
                    text, replaced = re.subn(r"(?<=a Poisson mean of )\S+", lambda shown: f"{float(shown[0]):.6g}", str(python.exception))
                    self.assertEqual(replaced, 1)
                    self.assertEqual(self.started_by_hand(job, rows), [(2, f"g4sim_digi: dark-counts: {text}\n", [])] * 4)
        for rate, gate in ((1e10, 100.0), (math.nextafter(1e10, 0.0), 100.0), (10 ** 10, 100), (10 ** 12, 1)):
            with self.subTest(rate=rate, gate=gate):
                job = support.base_job(seed=536, channels=2)
                job["sensor"] = {**job["sensor"], "dark_rate_per_ns": rate, "gate_ns": gate}
                self.assertEqual(self.started_by_hand(job, some), [(0, "", ["channels.csv"])] * 2 + [(0, "", ["header.json", "photons.bin", "uniforms.bin"])] +
                                 [(0, "", ["channels.csv"])])
                self.assert_same(job, some)

    def test_a_code_below_minus_2_63_exits_2(self):
        job = support.base_job(seed=540, channels=1)
        job["electronics"] = {**job["electronics"], "noise_sigma": 1e300, "threshold": -float("inf"), "lsb": 1.0}
        found = 0
        for event in range(8):
            rows = [(event, 3, 0, 0.1, 0.0, 1)]
            expected = support.reference(job, rows)
            if expected[0] == "ok" and expected[1][0][5] < -2 ** 63:
                found += 1
                self.assert_stricter(job, rows, "int64-range")
        self.assertGreater(found, 0)

    def test_a_transit_count_above_2_53_exits_2(self):
        rows = [(0, 3, b, 0.3, 0.01, 4) for b in range(4)]
        for count in (10 ** 19, 2 ** 53 + 2):
            job = {**support.base_job(seed=550), "timing": mapped_timing(551)}
            job["timing"]["transit"]["counts"]["2"][5] = count
            self.assert_stricter(job, rows, "int64-range")
        wide = {**support.base_job(seed=552), "timing": {"decay_ns": 40.0, "transit": {"kind": "mapped", "edges_ns": [0.01 * k for k in range(1101)],
                                                                                         "counts": {str(b): [2 ** 53] * 1100 for b in range(8)}}}}
        self.assert_stricter(wide, rows, "a bin's transit counts leaves int64")  # a total of 1100 * 2^53 > 2^63

    def poisson_both(self, mean: float, pairs: list):
        """(Python's count or exception, C++'s exit code and output) for one PTRS draw on injected output groups."""
        try:
            expected = rng._poisson_ptrs(InjectedStream(pairs), mean)
        except StopIteration:
            expected = StopIteration
        done = subprocess.run([str(self.hooked), "--test-poisson", mean.hex(), *(value.hex() for pair in pairs for value in pair)],
                              capture_output=True, text=True, timeout=60, check=False)
        return expected, done

    def test_poisson_candidates_outside_int64_are_rejected_as_in_python(self):
        mean = 1e9
        b = 0.931 + 2.53 * mean ** 0.5
        a = -0.059 + 0.02483 * b
        for first, v in ((TOP, 0.5), (BOTTOM, 0.5), (TOP, BOTTOM), (TOP, 0.001)):
            u = first - 0.5
            us = 0.5 - abs(u)
            candidate = (2.0 * a / us + b) * u + mean + 0.43
            self.assertFalse(-2 ** 63 <= candidate < 2 ** 63)
            for accepted in ((0.3, 0.2), (0.61, 0.5), (0.05, 0.01)):
                expected, done = self.poisson_both(mean, [(first, v), accepted])
                self.assertIsInstance(expected, int)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(int(done.stdout), expected)
        expected, done = self.poisson_both(9.3e18, [(0.3, 0.2)])  # accepted through us >= 0.07 outside int64
        self.assertGreaterEqual(expected, 2 ** 63)
        self.assertEqual(done.returncode, 2)
        self.assertIn("int64-range", done.stderr)

    def test_the_dark_counts_that_differed_on_macos_agree(self):
        """The streams of fuzz seed 3417218870 (sensor.gate_ns = 2**53), where macOS Python accepted another count than C++; the draw
        alone (such a mean is refused today), then a digitization at the limit. tests/core/test_simulation_rng.py shows what a fused lgamma does to the same draws."""
        mean = 0.05 * 2 ** 53
        for run_seed, replica, channels, event, identity, count in ((1898696127, 3, 4, 1, 3, 450360028509164), (1378529153, 0, 3, 2, 2, 450359968169994),
                                                                    (1378529153, 0, 3, 2, 4, 450360019642439), (1378529153, 0, 3, 2, 5, 450359915876092)):
            with self.subTest(run_seed=run_seed, identity=identity):
                stream = rng.SubStream(rng.channel_key(run_seed, "bar", "sensor", replica), event, identity)
                expected, done = self.poisson_both(mean, [stream.group() for _ in range(6)])
                self.assertEqual((expected, done.returncode, done.stdout.strip()), (count, 0, str(count)), done.stderr)
        job = support.base_job(seed=7, channels=1)  # at the largest mean that is drawn, streams where a fused log Gamma gives another count
        job["sensor"] = {**job["sensor"], "excess_noise": 0.0, "dark_rate_per_ns": 1e10}
        rows = self.assert_same(job, [(event, 0, 0, 0.3, 0.01, 4) for event in (3597, 4358, 9846)])
        self.assertEqual([int(row[4]) - row[3] for row in rows], [1000000717515, 999999531299, 1000000496096])

    @unittest.skipUnless(support.equivalence_runs_here(), f"validated only on Linux x86_64 ({support.ANY_HOST_ENV}=1 runs this anyway)")
    def test_poisson_on_injected_uniforms_matches_python(self):
        chooser = random.Random(560)
        for _ in range(200):
            mean = 10 ** chooser.uniform(1.5, 18.9)
            pairs = [((2 * chooser.getrandbits(52) + 1) * 2.0 ** -53, (2 * chooser.getrandbits(52) + 1) * 2.0 ** -53) for _ in range(30)]
            expected, done = self.poisson_both(mean, pairs)
            if expected is StopIteration:
                self.assertEqual(done.returncode, 2)
                self.assertIn("injected", done.stderr)
            elif expected >= 2 ** 63:
                self.assertEqual(done.returncode, 2)
            else:
                self.assertEqual((done.returncode, int(done.stdout)), (0, expected), done.stderr)

    def test_uniforms_arguments_are_canonical_decimals_within_their_words(self):
        """The --uniforms gate entry (C++ review g4sim-digi-cxx-r2, suggested obligation): its six decimal arguments are read
        exactly or refused (exit 2, uniforms-argument), never wrapped by std::stoul or narrowed to uint32; the stream itself
        still refuses an event of 2^32 or more and a sub-index of 2^16 or more."""
        def run(*args):
            return subprocess.run([str(self.program), "--uniforms", *map(str, args)], capture_output=True, text=True, timeout=60, check=False)
        good = run(2 ** 32 - 1, 0, 2 ** 32 - 1, 2 ** 64 - 1, 2 ** 16 - 1, 3)
        self.assertEqual(good.returncode, 0, good.stderr)
        stream = rng.SubStream((2 ** 32 - 1, 0), 2 ** 32 - 1, 2 ** 64 - 1, 2 ** 16 - 1)
        self.assertEqual([tuple(float.fromhex(x) for x in line.split(",")) for line in good.stdout.split()], [stream.group() for _ in range(3)])
        self.assertEqual(run(1, 2, 0, 0, 0, 0).stdout, "")
        base = ["1", "2", "7", "5", "3", "1"]
        self.assertEqual(run(1, 2 ** 32 - 1, 0, 0, 0, 1).returncode, 0)
        for at, bad in ((0, str(2 ** 32)), (1, str(2 ** 32)), (2, str(2 ** 64)), (5, str(2 ** 63)), (1, "-1"), (2, " 7"), (3, "+5"), (4, str(2 ** 32 + 3)), (5, "1x"), (0, "01"), (3, str(2 ** 64)),
                        (5, "-1"), (2, ""), (4, "3.0")):
            args = list(base)
            args[at] = bad
            done = run(*args)
            self.assertEqual(done.returncode, 2, (at, bad, done.stdout[:80]))
            self.assertIn("uniforms-argument", done.stderr, (at, bad))
        for args, code in (((1, 2, 2 ** 32, 0, 0, 1), "event-range"), ((1, 2, 0, 0, 2 ** 16, 1), "sub-index")):
            done = run(*args)
            self.assertEqual(done.returncode, 2)
            self.assertIn(code, done.stderr)

    def binomial_both(self, trials: int, probability: float, pairs: list):
        """(Python's count or exception, C++'s exit code and output) for one BTPE draw on injected output groups."""
        try:
            expected = rng._binomial_btpe(InjectedStream(pairs), trials, probability)
        except (StopIteration, ValueError) as err:
            expected = type(err)
        done = subprocess.run([str(self.hooked), "--test-binomial", str(trials), probability.hex(),
                               *(value.hex() for pair in pairs for value in pair)], capture_output=True, text=True, timeout=60, check=False)
        return expected, done

    def test_btpe_log_of_a_non_positive_v_exits_2_where_python_raises(self):
        """Review finding (g4sim-digi C++ R2, O3 F1): in BTPE's p2 region rounding of x can take v to 0 or below; Python's math.log
        then raises ValueError, so C++ refuses (exit 2) instead of going on with NaN or -inf. The pair is the first u of the 2^-52
        grid past p1 with the smallest v, for N = 2^60 and N = 2^53 (inside the canonical bound)."""
        for trials in (2 ** 60, 2 ** 53):
            r, q = 0.5, 0.5
            m = math.floor(trials * r + r)
            p1 = math.floor(2.195 * math.sqrt(trials * r * q) - 4.6 * q) + 0.5
            c = 0.134 + 20.5 / (15.3 + m)
            xm = m + 0.5
            xl, xr, fm = xm - p1, xm + p1, trials * r + r
            a = (fm - xl) / (fm - xl * r)
            left = a * (1.0 + a / 2.0)
            a = (xr - fm) / (xr * q)
            right = a * (1.0 + a / 2.0)
            p2 = p1 * (1.0 + 2.0 * c)
            p4 = p2 + c / left + c / right
            v = 2.0 ** -53
            k = int(p1 / p4 * 2 ** 52) - 5
            while not (p1 < (k + 0.5) * 2.0 ** -52 * p4 and v * c + 1.0 - abs(m - (xl + ((k + 0.5) * 2.0 ** -52 * p4 - p1) / c) + 0.5) / p1 <= 0.0):
                k += 1
                self.assertLess(k, int(p1 / p4 * 2 ** 52) + 10 ** 6, trials)
            u = (k + 0.5) * 2.0 ** -52
            self.assertLessEqual(u * p4, p2)
            expected, done = self.binomial_both(trials, r, [(u, v), (0.3, 0.2)])
            self.assertIs(expected, ValueError, trials)
            self.assertEqual(done.returncode, 2, done.stdout)
            self.assertIn("btpe-log-domain", done.stderr)

    def test_btpe_on_injected_uniforms_matches_python(self):
        chooser = random.Random(561)
        for _ in range(200):
            trials = int(10 ** chooser.uniform(3.5, 18.0))
            probability = chooser.uniform(0.01, 0.5)
            pairs = [((2 * chooser.getrandbits(52) + 1) * 2.0 ** -53, (2 * chooser.getrandbits(52) + 1) * 2.0 ** -53) for _ in range(30)]
            expected, done = self.binomial_both(trials, probability, pairs)
            if expected is StopIteration:
                self.assertEqual(done.returncode, 2)
                self.assertIn("injected", done.stderr)
            else:
                self.assertEqual((done.returncode, int(done.stdout)), (0, expected), done.stderr)

    # squares through libm pow (rule 13, S1)
    def test_squares_give_the_variance_and_shape_bits_of_python(self):
        if SQUARE_LITERAL ** 2 == SQUARE_LITERAL * SQUARE_LITERAL:
            self.skipTest(f"x ** 2 == x * x for the literal on this C library ({platform.libc_ver()}): no square to compare")
        found = squares_unlike_products()
        if platform.libc_ver()[0] == "glibc":
            self.assertGreater(len(found), 0, "the search found no square besides the literal")
        chooser = random.Random(600)
        cases = []
        for x in [SQUARE_LITERAL, *found]:
            cases.append((x, 1.0, 1.0, 0.0, 0, x))  # the variance is x ** 2 itself
            cases.append((-x, 10 ** chooser.uniform(0, 4), chooser.uniform(0, 2), chooser.uniform(0, 0.1), chooser.randint(0, 60), x))
        text = "".join(f"{scale.hex()} {yield_.hex()} {large.hex()} {small.hex()} {steps} {width.hex()}\n"
                       for scale, yield_, large, small, steps, width in cases)
        done = subprocess.run([str(self.hooked), "--test-moments"], input=text, capture_output=True, text=True, timeout=600, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = [tuple(line.split()) for line in done.stdout.splitlines()]
        expected = [(bits(response.photon_moments(yield_, scale, large, small, steps)[1]), bits(1.0 / width ** 2))
                    for scale, yield_, large, small, steps, width in cases]
        self.assertEqual(len(got), len(expected))
        self.assertEqual([at for at, (a, b) in enumerate(zip(got, expected)) if a != b], [])

    def test_the_source_has_no_foldable_square(self):
        for name in ("g4sim_digi.cc", "Samplers.hh"):
            text = re.sub(r"//[^\n]*", "", (support.ASSETS / "g4sim_digi" / name).read_text(encoding="utf-8"))  # code, not comments
            self.assertEqual(re.findall(r"pow\s*\([^;]*?,\s*2(?:\.0*)?\s*\)", text), [], name)
            self.assertNotRegex(text, r"(resolutionScale|yieldWidth|[wW]idth)\s*\*\s*\1\b")

    def test_cmake_never_builds_the_test_hooks(self):
        self.assertNotIn(HOOKS, (support.ASSETS / "g4sim_digi/CMakeLists.txt").read_text(encoding="utf-8"))
        done = subprocess.run([str(self.program), "--test-moments"], input="", capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(done.returncode, 2)


if __name__ == "__main__":
    unittest.main()
