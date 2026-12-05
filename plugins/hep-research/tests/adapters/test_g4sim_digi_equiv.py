"""g4sim_digi against core/simulation/digitize.py, the normative reference, on a fixed grid of jobs (simcal task g4sim-digi, WP1a): identical
channel rows where Python gives a value, and exit 2 wherever Python raises. Builds the binary into a temporary folder; skipped where no C++17
compiler is found. Larger cases run with HEP_SLOW_TESTS=1."""
from __future__ import annotations

import os
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import g4sim_digi_support as support  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"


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


if __name__ == "__main__":
    unittest.main()
