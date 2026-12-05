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


if __name__ == "__main__":
    unittest.main()
