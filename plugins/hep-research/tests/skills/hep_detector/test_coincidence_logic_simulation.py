"""coincidence_logic.py, fast tier: the simulation of accidental rates, hit by hit against a loop, with its uncertainty, and every wrong
simulation registered for gate C2. Smoke versions with few hits; the gate is test_coincidence_logic_gate_simulation.py. Helpers and
references: test_coincidence_logic.py. All inputs are SYNTHETIC."""
import itertools
import json
import math
import types
import unittest
from unittest import mock

import numpy as np

from tests.skills.hep_detector.test_coincidence_logic import (BUSY, EVIDENCE, FIRST, PULSE, REFERENCE_NAME, SCRIPT, accidental_report, command_problems,
                                                              reference, registered, tool)


class Simulation(unittest.TestCase):
    """Smoke version of the simulation clause, with fewer hits; the counting itself is compared hit by hit."""

    def test_counts_equal_a_loop_over_the_hits(self):
        generator = np.random.default_rng(71)
        for _ in range(150):
            n = int(generator.integers(2, 8))
            k = int(generator.integers(2, n + 1))
            rates, widths = generator.uniform(0.2, 2, n), generator.uniform(0.05, 1.5, n)
            times = np.sort(generator.uniform(0, 100, 150))
            channels = generator.choice(n, 150, p=rates / rates.sum())
            for found, name, counting in ((tool.gate_crossings, "pulse-overlap", None), (tool.window_completions, "first-hit-window", "sliding-reset")):
                expected = reference._brute_force_count(times, channels, widths, k, name, counting)
                self.assertEqual(found(times, channels, widths, k).size, expected, (name, n, k))

    def test_no_hit_and_one_channel(self):
        for find in (tool.gate_crossings, tool.window_completions):
            self.assertEqual(find(np.empty(0), np.empty(0, dtype=int), np.ones(3), 2).size, 0)
            self.assertEqual(find(np.arange(5.0) / 10, np.zeros(5, dtype=int), np.ones(3), 2).size, 0)

    def compare(self, point, convention, hits, seed):
        rates, widths, k, _ = registered.simulation_points()[point]
        exact = reference.exact_rate(rates, widths, k, REFERENCE_NAME[convention])
        committed = next(p for p in json.loads((EVIDENCE / "results" / "accidental_rate_checks.json").read_text())["wrong_simulations"]
                         if p["point"] == point and p["convention"] == REFERENCE_NAME[convention] and p["counting"] == "sliding-reset")
        sigma = committed["tool_error"] * math.sqrt(committed["hits"] / hits)
        extra = 0.0 if exact else committed["tool_error"]
        out = accidental_report(rates, widths, k, convention, "--simulate", "--seed", str(seed), "--hits", str(hits))[1]
        return command_problems(out, convention, exact or committed["reference_rate_hz"], exact, math.hypot(sigma, extra))

    def test_simulated_rates_with_few_hits(self):
        for number, (point, convention) in enumerate(itertools.product(registered.simulation_points(), tool.CONVENTIONS)):
            with self.subTest(point=point, convention=convention):
                self.assertEqual(self.compare(point, convention, 3_000_000, 7100 + number), [])

    def test_automatic_switch_gives_the_numbers_of_simulate(self):
        for point, convention in itertools.product(registered.simulation_points(), tool.CONVENTIONS):
            rates, widths, k, _ = registered.simulation_points()[point]
            asked, switched = (accidental_report(rates, widths, k, convention, *option, "--seed", "7110", "--hits", "1e6")[1] for option in (["--simulate"], []))
            with self.subTest(point=point, convention=convention):
                if switched["leading_order"]["within_validity"]:
                    self.assertEqual((point, convention, switched["simulation"]), (BUSY, PULSE, None))
                    continue
                self.assertEqual((switched["switched_to_simulation"], asked["switched_to_simulation"]), (True, False))
                for key in ("rate_hz", "treatment", "relative_bound", "exact", "simulation", "contract"):
                    self.assertEqual(asked[key], switched[key], key)
                if convention == FIRST:
                    self.assertEqual(asked["relative_bound"], 3 * asked["simulation"]["relative_uncertainty"])

    def test_wrong_simulations_are_caught(self):
        crossings, windows, simulate = tool.gate_crossings, tool.window_completions, tool._run_hits
        busiest, spread = "2-of-16 at 0.1", "3-of-4 spread 10, same order, at 0.1"

        def fixed_window(times, channels, widths, k):
            completion = reference.completion_index(times, channels, widths, k)
            return np.array(reference._fixed_window(times, channels, widths, completion), dtype=np.int64)

        def any_channel(times, channels, widths, k):
            by = np.full(times.size, times.size)
            inside = np.flatnonzero(times[k - 1:] <= times[:1 - k] + widths[channels[:1 - k]])
            by[inside] = inside + k - 1
            return tool.consume(by)

        right, exact = tool.simulate_accidentals, tool.exact_overlap_rate
        other = {PULSE: FIRST, FIRST: PULSE}

        def leading(rates, widths, k, convention, **options):
            return right(rates, widths, k, convention, **options) | {"rate_hz": tool.leading_order(rates, widths, k, convention)}

        def level(values):
            return np.full(values.size, values.mean())
        cases = [("other convention", "gate_crossings", windows, PULSE, spread, 5_000_000),
                 ("other convention", "window_completions", crossings, FIRST, spread, 5_000_000),
                 ("other counting rule", "window_completions", fixed_window, FIRST, busiest, 12_000_000),
                 ("hits not consumed", "consume", lambda by: by[by < by.size], FIRST, busiest, 3_000_000),
                 ("hits of one channel as distinct", "window_completions", any_channel, FIRST, busiest, 3_000_000),
                 ("mean width", "_run_hits", lambda r, w, *rest: simulate(r, np.full(w.size, w.mean()), *rest), PULSE, "busy fast channel", 5_000_000),
                 ("mean width", "_run_hits", lambda r, w, *rest: simulate(r, np.full(w.size, w.mean()), *rest), FIRST, spread, 5_000_000),
                 ("leading order returned", "simulate_accidentals", leading, PULSE, busiest, 5_000_000),
                 ("leading order returned", "simulate_accidentals", leading, FIRST, busiest, 5_000_000)]
        for convention in tool.CONVENTIONS:  # wrong arguments between the command and the simulation
            cases += [("other convention", "simulate_accidentals", lambda r, w, k, c, **o: right(r, w, k, other[c], **o), convention, spread, 5_000_000),
                      ("reversed widths", "simulate_accidentals", lambda r, w, k, c, **o: right(r, w[::-1], k, c, **o), convention, spread, 5_000_000),
                      ("mean width", "simulate_accidentals", lambda r, w, k, c, **o: right(r, level(w), k, c, **o), convention,
                       BUSY if convention == PULSE else spread, 5_000_000),
                      ("mean rate", "simulate_accidentals", lambda r, w, k, c, **o: right(level(r), w, k, c, **o), convention, spread, 5_000_000)]
        cases += [("leading order as the exact rate", "exact_overlap_rate", lambda r, w, k: tool.leading_order(r, w, k, PULSE), PULSE, BUSY, 1_000_000),
                  ("reversed widths in the exact rate", "exact_overlap_rate", lambda r, w, k: exact(r, w[::-1], k), PULSE, spread, 1_000_000)]
        for number, (name, target, wrong, convention, point, hits) in enumerate(cases):
            with self.subTest(name=name, convention=convention), mock.patch.object(tool, target, wrong):
                self.assertNotEqual(self.compare(point, convention, hits, 7120 + number), [])

    def test_a_command_that_reports_the_formula_fails(self):
        source = SCRIPT.read_text()
        for convention, right, wrong in ((PULSE, 'treatment, rate, bound, notes = "exact", exact,', 'treatment, rate, bound, notes = "exact", formula,'),
                                         (FIRST, 'treatment, rate = "simulated", simulated["rate_hz"]', 'treatment, rate = "simulated", formula')):
            self.assertEqual(source.count(right), 1)
            broken = types.ModuleType("coincidence_logic_returning_the_formula")
            broken.__file__ = str(SCRIPT)
            exec(compile(source.replace(right, wrong), str(SCRIPT), "exec"), broken.__dict__)
            with mock.patch.object(tool, "main", broken.main):
                self.assertEqual(len(self.compare("2-of-16 at 0.1", convention, 3_000_000, 7150)), 2 if convention == PULSE else 1)

    def test_stated_uncertainty_holds_for_clustered_coincidences(self):
        """busy fast channel, pulse-overlap: about 30 coincidences share one slow gate, so 1/sqrt(count) is 5.6 times too small"""
        rates, widths = np.array(registered.BUSY_RATES), np.array(registered.BUSY_WIDTHS)
        exact = reference.exact_rate(rates, widths, 2, "pulse-overlap")
        runs = [tool.simulate_accidentals(rates, widths, 2, PULSE, seed=s, hits=400_000) for s in range(7200, 7260)]
        pulls = [(r["rate_hz"] / exact - 1) / r["relative_uncertainty"] for r in runs]
        self.assertTrue(0.7 < np.std(pulls) < 1.4, np.std(pulls))
        self.assertGreater(runs[0]["relative_uncertainty"] * math.sqrt(runs[0]["coincidences"]), 3)

    def test_same_seed_same_result_and_pilot_run_reaches_the_target(self):
        rates, widths = reference.equal_channels(8, 0.1)
        first = tool.simulate_accidentals(rates, widths, 2, FIRST, seed=4)
        self.assertEqual(first, tool.simulate_accidentals(rates, widths, 2, FIRST, seed=4))
        self.assertNotEqual(first["coincidences"], tool.simulate_accidentals(rates, widths, 2, FIRST, seed=5)["coincidences"])
        self.assertLess(first["relative_uncertainty"], 0.012)

    def test_no_coincidence_gives_an_upper_limit(self):
        code, out = accidental_report([1.0] * 3, [1e-9] * 3, 3, FIRST, "--simulate", "--hits", "1e5")
        self.assertEqual((code, out["ok"], out["rate_hz"], out["status"]), (3, False, None, "incomplete"))
        self.assertAlmostEqual(out["simulation"]["mean_hits"], 1e5)
        self.assertAlmostEqual(out["simulation"]["live_time_s"], 1e5 / 3, places=6)  # hits over the sum of the rates
        self.assertAlmostEqual(out["simulation"]["upper_limit_95_hz"], -math.log(0.05) * 3 / 1e5, places=12)
        self.assertEqual(out["contract"]["accidentals"]["rate_hz"], "unknown")
        code, out = accidental_report([1.0] * 3, [1e-9] * 3, 3, PULSE, "--simulate", "--hits", "1e5")
        self.assertEqual((code, out["treatment"], out["simulation"]["agrees_with_exact"]), (0, "exact", None))
        self.assertAlmostEqual(out["rate_hz"] / 3e-18, 1, places=8)

    def test_live_time_of_a_run_in_chunks(self):
        rates, widths = np.array([2.0, 3.0, 0.0]), np.full(3, 1e-3)
        for convention in tool.CONVENTIONS:
            out = tool.simulate_accidentals(rates, widths, 2, convention, seed=8, hits=2_300_000)
            self.assertAlmostEqual(out["live_time_s"] / (2_300_000 / 5.0), 1, places=12)
            self.assertAlmostEqual(out["rate_hz"] * out["live_time_s"] / out["coincidences"], 1, places=12)

    def test_chunks_start_before_their_counting_time(self):
        """windows as long as a chunk: without the lead-in every chunk starts with no gate up and an unused search"""
        for convention, name in REFERENCE_NAME.items():
            rates, widths = np.array([1.0, 1.0, 1.0]), np.array([0.3, 0.3, 0.3])
            exact = reference.exact_rate(rates, widths, 2, name)
            with mock.patch.object(tool, "CHUNK_HITS", 1), mock.patch.object(tool, "BLOCKS", 400):
                counts, block = tool._run_hits(rates, widths, 2, convention, np.random.default_rng(88), 40_000)
            found = counts.sum() / (counts.size * block) * 3.0
            self.assertEqual(counts.size, 40_000)  # one block per chunk of one mean spacing of the hits
            self.assertLess(abs(found / exact - 1), 5 * counts.std() * math.sqrt(counts.size) / counts.sum(), convention)

    def test_more_than_64_channels_and_windows_full_of_hits(self):
        rates, widths = reference.equal_channels(100, 0.1)
        found = tool.simulate_accidentals(rates, widths, 2, FIRST, seed=6, hits=1_000_000)
        exact = reference.exact_rate(rates[:64], widths[:64], 2, "first-hit-window")  # 64 channels at a lower total: only an order of magnitude
        self.assertGreater(found["rate_hz"], exact)
        rates, widths = reference.equal_channels(3, 50.0)
        found = tool.simulate_accidentals(rates, widths, 2, FIRST, seed=6, hits=400_000)
        self.assertLess(abs(found["rate_hz"] / reference.exact_rate(rates, widths, 2, "first-hit-window") - 1), 4 * found["relative_uncertainty"])
        with self.assertRaises(tool.Refusal):
            tool.simulate_accidentals(*reference.equal_channels(3, 1e5), 2, FIRST, seed=6)


if __name__ == "__main__":
    unittest.main()
