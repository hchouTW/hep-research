"""coincidence_logic.py, fast tier: the exact clauses of gate C2, every wrong implementation registered for it, and the other
commands against closed forms and brute force. The simulation is tested in test_coincidence_logic_simulation.py and the exact
pulse-overlap rate in test_coincidence_logic_exact_rate.py, both with the helpers of this module. The statistical part of C2 is in test_coincidence_logic_gate_*.py (slow
tier); the runs with few hits here are smoke versions of it, not the gate. All inputs are SYNTHETIC.

Independent references: docs/dev/trigger-selection/evidence/ (registered in registrations.md, C2). The wrong analytic formulas are
compared with the committed run of the reference simulator at the statistics of the gate (results/accidental_rate_checks.json,
seed 46), so they need no new simulation."""
import contextlib
import copy
import io
import itertools
import json
import math
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import stats

PLUGIN = Path(__file__).resolve().parents[3]
EVIDENCE = PLUGIN / "docs" / "dev" / "trigger-selection" / "evidence"
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "coincidence_logic.py"
sys.path[:0] = [str(EVIDENCE), str(SCRIPT.parent), str(PLUGIN / "tests" / "contracts")]
import accidental_coincidence_simulator as reference  # noqa: E402
import accidental_rate_checks as registered  # noqa: E402
import coincidence_logic as tool  # noqa: E402
from k_of_n_efficiency_reference import exact_efficiency, simulate_common_mode  # noqa: E402
import trigger_design_fixtures as designs  # noqa: E402
from contracts.trigger_design import PROJECT_CHECK  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402

PULSE, FIRST = tool.CONVENTIONS
REFERENCE_NAME = {PULSE: "pulse-overlap", FIRST: "first-hit-window"}
BUSY = "busy fast channel"


# ------------------------------------------------------------------------------------ the registered C2 design
def grid(convention):
    """[(name, rates, widths, k)]: the 32 points of registrations.md for one convention."""
    name = REFERENCE_NAME[convention]
    points = []
    for k, sizes, validities in ((2, (2, 4, 8, 16, 32), (0.01, 0.02, 0.05, 0.1)), (3, (3, 4, 16), (0.05, 0.1))):
        points += [(f"{k}-of-{n} at {v}", *reference.equal_channels(n, v), k) for n in sizes for v in validities]
    points += [(f"2-of-2 unequal, widths {w}", *registered.scaled_to_validity((1.0, 10.0), w, name, 0.01), 2) for w in ((10.0, 1.0), (1.0, 10.0))]
    points += [(f"3-of-4 unequal, opposite order, at {v}", *registered.scaled_to_validity(registered.SPREAD_RATES, registered.SPREAD_WIDTHS, name, v), 3)
               for v in (0.05, 0.1)]
    points.append(("3-of-4 unequal, same order, at 0.1", *registered.scaled_to_validity(registered.SPREAD_RATES, registered.SPREAD_WIDTHS[::-1], name, 0.1), 3))
    points.append((BUSY, np.array(registered.BUSY_RATES), np.array(registered.BUSY_WIDTHS), 2))
    return points


def report(command, keys, *options):
    """(exit code, JSON report) of the command line, run in this process."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "input.json"
        path.write_text(json.dumps(tool.plain(keys)))
        return run(command, "--input", str(path), *options)


def run(*arguments):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = tool.main(list(arguments))
        except SystemExit as stop:
            code = stop.code
    return code, json.loads(out.getvalue())


def accidental_report(rates, widths, k, convention, *options):
    return report("accidentals", {"rates_hz": rates, "widths_s": widths, "required_channels": k, "window_convention": convention}, *options)


def accuracy_problem(leading, reference_rate, sigma):
    """The accidental-rate clause at one point: |delta| <= the reported bound 2 v + 3 sigma_sim. None when it holds."""
    delta = reference_rate / leading["rate_hz"] - 1.0
    bound = leading["relative_bound"] + 3.0 * sigma
    return None if abs(delta) <= bound else f"delta {delta:.4g}, bound {bound:.4g}"


def flag_problem(leading, rates, widths, convention):
    """The flag and bound clause: flag right at v = 0.01, bound 2 v to 1e-12."""
    v = reference.validity_variable(rates, widths, REFERENCE_NAME[convention])
    right = v <= 0.01 * (1 + 1e-9)
    if leading["within_validity"] != right:
        return f"flag {leading['within_validity']} at v = {v:.4g}"
    return None if abs(leading["relative_bound"] / (2 * v) - 1) <= 1e-12 else "bound"


def simulation_problem(rate, reference_rate, sigma):
    return None if rate and abs(rate / reference_rate - 1.0) <= 4.0 * sigma else f"{rate} against {reference_rate}, sigma {sigma:.3g}"


def command_problems(out, convention, expected, exact, sigma):
    """What is wrong with the two rates in the report of `accidentals`: that of the simulation and the one given as the result."""
    problems = [simulation_problem(out["simulation"]["rate_hz"], expected, sigma), simulation_problem(out["rate_hz"], expected, sigma)]
    if convention == PULSE and abs(out["rate_hz"] / exact - 1) > 1e-9:
        problems.append(f"{out['rate_hz']} is not the exact rate {exact}")
    if out["treatment"] != ("exact" if convention == PULSE else "simulated"):
        problems.append(out["treatment"])
    return [p for p in problems if p]


def committed_points(convention):
    """[(point of grid(), reference rate, sigma_sim)] of the committed reference run."""
    rows = [p for p in json.loads((EVIDENCE / "results" / "accidental_rate_checks.json").read_text())["gate_grid"]
            if p["convention"] == REFERENCE_NAME[convention] and p["counting"] != "fixed-window"]
    out = []
    for point in grid(convention):
        match = [p for p in rows if p["k"] == point[3] and p["n"] == point[1].size and np.allclose(p["rates"], point[1], rtol=1e-12)
                 and np.allclose(p["widths"], point[2], rtol=1e-12)]
        assert len(match) == 1, (point[0], len(match))
        out.append((point, match[0]["rate_hz"], match[0]["sigma_sim"]))
    assert len(rows) == len(out) == 32
    return out


def formula_failures(convention):
    """Names of the grid points at which the tool's formula, bound or flag fails (reference: the committed run)."""
    accuracy, flags = [], []
    for (name, rates, widths, k), rate, sigma in committed_points(convention):
        size, _ = tool.validity(rates, widths, convention)
        leading = {"rate_hz": tool.leading_order(rates, widths, k, convention), "relative_bound": 2 * size,
                   "within_validity": size <= tool.VALIDITY_LIMIT * (1 + tool.VALIDITY_ROUNDING)}
        if not (name == BUSY and convention == FIRST) and accuracy_problem(leading, rate, sigma):
            accuracy.append(name)
        if flag_problem(leading, rates, widths, convention):
            flags.append(name)
    return accuracy, flags


def accidental_rate_gate(case, convention, seed, target=20_000, cap=50_000_000):
    """The accidental-rate, flag and bound clauses at the 32 points of one convention. The slow modules run it with the
    registered statistics; with fewer hits it is a smoke version."""
    for number, (name, rates, widths, k) in enumerate(grid(convention)):
        leading = accidental_report(rates, widths, k, convention, "--hits", "1000")[1]["leading_order"]
        busy = name == BUSY
        run = reference.simulate(rates, widths, k, REFERENCE_NAME[convention], seed=seed * 1000 + number,
                                 target_coincidences=1e9 if busy else target, max_hits=cap)
        if cap >= 50_000_000:
            print(f"C2 {convention} {name}: delta {run['rate_hz'] / leading['rate_hz'] - 1:+.5f}, bound {leading['relative_bound']:.4g} "
                  f"+ 3 x {run['sigma_sim']:.5f}, {run['coincidences']} coincidences, {run['hits']} hits")
        with case.subTest(point=name):
            case.assertIsNone(flag_problem(leading, rates, widths, convention))
            if not (busy and convention == FIRST):  # there the bound says nothing, only the flag is tested
                case.assertGreater(run["coincidences"], 0)
                case.assertIsNone(accuracy_problem(leading, run["rate_hz"], run["sigma_sim"]))


class AccidentalFormula(unittest.TestCase):
    def test_accidental_rate_with_few_hits(self):
        """smoke version of the slow gate modules"""
        for number, convention in enumerate(tool.CONVENTIONS):
            accidental_rate_gate(self, convention, 7190 + number, target=2_000, cap=1_000_000)

    def test_reference_simulator_agrees_with_itself(self):
        self.assertEqual(reference.self_test()["loop_cases_equal"], 180)

    def test_grid_passes_against_the_committed_reference_run(self):
        for convention in tool.CONVENTIONS:
            self.assertEqual(formula_failures(convention), ([], []), convention)

    def test_report_states_formula_bound_flag_and_rule_at_every_grid_point(self):
        for convention in tool.CONVENTIONS:
            for name, rates, widths, k in grid(convention):
                with self.subTest(point=name, convention=convention):
                    code, out = accidental_report(rates, widths, k, convention, "--hits", "1000")  # raised to the smallest run
                    leading = out["leading_order"]
                    self.assertIsNone(flag_problem(leading, rates, widths, convention))
                    self.assertAlmostEqual(leading["rate_hz"] / reference.leading_order_rate(rates, widths, k, REFERENCE_NAME[convention]), 1, delta=1e-12)
                    inside = leading["within_validity"]
                    self.assertEqual(out["treatment"], "leading-order-formula" if inside else "exact" if convention == PULSE else "simulated")
                    if inside:
                        self.assertEqual((out["rate_hz"], out["relative_bound"]), (leading["rate_hz"], leading["relative_bound"]))
                    elif convention == PULSE:
                        self.assertAlmostEqual(out["rate_hz"] / reference.exact_rate(rates, widths, k, "pulse-overlap"), 1, delta=1e-9)
                    self.assertEqual(out["switched_to_simulation"], not inside)
                    self.assertEqual(any("switched to simulation" in w for w in out["warnings"]), not inside)
                    self.assertEqual(out["counting_rule"], tool.COUNTING_RULES[convention])
                    self.assertEqual(code, 0 if out["rate_hz"] else 3)

    def test_busy_fast_channel(self):
        """valid under pulse-overlap (0.004), caught under first hit: v = 30, and the formula is 30 times too high"""
        rates, widths = registered.BUSY_RATES, registered.BUSY_WIDTHS
        self.assertTrue(accidental_report(rates, widths, 2, PULSE)[1]["leading_order"]["within_validity"])
        out = accidental_report(rates, widths, 2, FIRST, "--hits", "2e6")[1]
        self.assertFalse(out["leading_order"]["within_validity"])
        self.assertAlmostEqual(out["leading_order"]["validity_variable"], 30.003, places=9)
        self.assertAlmostEqual(out["leading_order"]["rate_hz"] / reference.exact_rate(rates, widths, 2, "first-hit-window"), 30, delta=0.5)

    def test_textbook_values(self):
        rates, widths = np.full(4, 100.0), np.full(4, 1e-6)
        for convention in tool.CONVENTIONS:
            self.assertAlmostEqual(tool.leading_order(rates, widths, 3, convention) / (4 * 3 * 1e-12 * 1e6), 1, delta=1e-13)
        rates, widths = np.array([3.0, 5.0, 7.0]), np.array([0.01, 0.02, 0.05])
        self.assertAlmostEqual(tool.leading_order(rates, widths, 3, PULSE), 105 * 1e-5 * (100 + 50 + 20), delta=1e-12)
        self.assertAlmostEqual(tool.leading_order(rates, widths, 3, FIRST), 105 * (1e-4 + 4e-4 + 25e-4), delta=1e-12)

    def test_many_channels(self):
        rates, widths = np.full(1000, 1e-3), np.full(1000, 1e-3)
        for convention in tool.CONVENTIONS:
            self.assertAlmostEqual(tool.leading_order(rates, widths, 3, convention) / (math.comb(1000, 3) * 3 * 1e-15), 1, delta=1e-10)


class WrongFormulas(unittest.TestCase):
    """Each wrong implementation registered for C2 fails the clause that is registered to catch it."""

    def failures(self, name, replacement, convention):
        with mock.patch.object(tool, name, replacement):
            return formula_failures(convention)

    def test_wrong_rates(self):
        right = tool.leading_order

        def level(statistic):
            return lambda v: np.full(v.size, statistic(v))
        same, mean, largest = (lambda v: v), level(np.mean), level(np.max)
        other = {PULSE: FIRST, FIRST: PULSE}
        wrong = {
            "no C(n,k)": (lambda r, w, k, c: right(r, w, k, c) / math.comb(r.size, k), 23),  # every point with n > k
            "ordered subsets": (lambda r, w, k, c: right(r, w, k, c) * math.factorial(k), 31),
            "no factor k": (lambda r, w, k, c: right(r, w, k, c) / k, 31),
            "other window convention": (lambda r, w, k, c: right(r, w, k, other[c]), 3),
            "widths in the wrong channel order": (lambda r, w, k, c: right(r, w[::-1], k, c), 3),
            "largest width for every channel": (lambda r, w, k, c: right(same(r), largest(w), k, c), 1),
            "mean rate for every channel": (lambda r, w, k, c: right(mean(r), w, k, c), 1),
            "mean width for every channel": (lambda r, w, k, c: right(r, mean(w), k, c), 1)}
        for (name, (function, least)), convention in itertools.product(wrong.items(), tool.CONVENTIONS):
            with self.subTest(name=name, convention=convention):
                self.assertGreaterEqual(len(self.failures("leading_order", function, convention)[0]), least)

    def test_mean_width_needs_the_point_in_the_same_order(self):
        wrong = tool.leading_order
        failed = self.failures("leading_order", lambda r, w, k, c: wrong(r, np.full(w.size, w.mean()), k, c), FIRST)[0]
        self.assertEqual(failed, ["3-of-4 unequal, same order, at 0.1"])

    def test_wrong_flags(self):
        right = tool.validity
        other = {PULSE: FIRST, FIRST: PULSE}
        for convention in tool.CONVENTIONS:
            self.assertGreaterEqual(len(self.failures("validity", lambda r, w, c: right(r, w, other[c]), convention)[1]), 1)
            self.assertGreaterEqual(len(self.failures("VALIDITY_LIMIT", 0.02, convention)[1]), 5)
            flags = []
            for (name, rates, widths, k), _, _ in committed_points(convention):
                size = right(rates, widths, convention)[0]
                if (size * k / rates.size <= 0.01 * (1 + 1e-9)) != (size <= 0.01 * (1 + 1e-9)):
                    flags.append(name)
            self.assertGreaterEqual(len(flags), 8)  # k instead of n in the validity variable

    def test_a_script_without_the_combinations_fails(self):
        """the fixture of the task: C(n,k) left out in a copy of the script, a factor 4 for 3-of-4"""
        source = SCRIPT.read_text()
        call = "formula = leading_order(rates, widths, k, convention)"
        self.assertEqual(source.count(call), 1)
        broken = types.ModuleType("coincidence_logic_without_combinations")
        broken.__file__ = str(SCRIPT)
        exec(compile(source.replace(call, call + " / math.comb(rates.size, k)"), str(SCRIPT), "exec"), broken.__dict__)
        (_, rates, widths, k), rate, sigma = next(p for p in committed_points(PULSE) if p[0][0] == "3-of-4 at 0.05")
        keys = {"rates_hz": rates.tolist(), "widths_s": widths.tolist(), "required_channels": k, "window_convention": PULSE}
        for module, fails in ((tool, False), (broken, True)):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                module.main(["accidentals", "--hits", "1000", *itertools.chain(*(("--set", f"{a}={json.dumps(b)}") for a, b in keys.items()))])
            self.assertEqual(accuracy_problem(json.loads(out.getvalue())["leading_order"], rate, sigma) is not None, fails)


# ------------------------------------------------------------------------------------------- k-of-n efficiency
UNEQUAL = (0.99, 0.95, 0.9, 0.8)
EFFICIENCY_CASES = [([0.95] * 4, 3), (UNEQUAL, 3), ([0.6] * 32, 16), ([0.999] * 64, 60), (np.linspace(0.05, 0.99, 100), 40), ([0.5], 1),
                    ([1.0, 0.0, 0.3], 1), ([1.0, 0.0, 0.3], 3), (UNEQUAL, 1), (UNEQUAL, 4), ([0.9] * 128, 115)]


def efficiency_failures():
    """The exact clause of C2: independent channels within 1e-12 of exact rationals."""
    return [i for i, (e, k) in enumerate(EFFICIENCY_CASES)
            if abs(report("efficiency", {"efficiencies": e, "required_channels": k, "correlation_model": "independent"})[1]["efficiency"]
                   - float(exact_efficiency(list(map(float, e)), k))) > 1e-12]


class Efficiency(unittest.TestCase):
    def test_exact_for_independent_channels(self):
        self.assertEqual(efficiency_failures(), [])
        out = report("efficiency", {"efficiencies": UNEQUAL, "required_channels": 3, "correlation_model": "independent"})[1]
        self.assertAlmostEqual(out["efficiency"], 0.96417, places=5)
        self.assertAlmostEqual(out["efficiency"] + out["inefficiency"], 1, places=14)

    def test_small_inefficiency_keeps_its_precision(self):
        self.assertAlmostEqual(tool.at_least([1 - 2**-20] * 3, 1)[1] / 2**-60, 1, places=12)

    def test_wrong_efficiencies_are_caught(self):
        right = tool.at_least

        def exactly(p, k):
            return right(p, k)[0] - (right(p, k + 1)[0] if k < len(p) else 0.0), 0.0
        for name, wrong in (("exactly k", exactly), ("mean efficiency", lambda p, k: right([float(np.mean(p))] * len(p), k))):
            with self.subTest(name=name), mock.patch.object(tool, "at_least", wrong):
                self.assertIn(1, efficiency_failures())

    def test_common_loss(self):
        keys = {"efficiencies": UNEQUAL, "required_channels": 3, "correlation_model": "common-loss", "common_loss": 0.01}
        out = report("efficiency", {**keys, "efficiency_meaning": "without-common-loss"})[1]
        exact = float(exact_efficiency(UNEQUAL, 3))
        self.assertAlmostEqual(out["efficiency"], 0.99 * exact, places=13)
        simulated, sigma = simulate_common_mode(UNEQUAL, 3, 0.01, 200_000, 7198)  # smoke version of the slow comparison
        self.assertLess(abs(out["efficiency"] - simulated), 4 * sigma)
        self.assertGreater(abs(out["efficiency_if_independent"] - simulated), 4 * sigma)  # correlation ignored
        self.assertAlmostEqual(out["efficiency_if_independent"], exact, places=13)
        out = report("efficiency", {**keys, "efficiency_meaning": "marginal"})[1]
        self.assertAlmostEqual(out["efficiency"], 0.99 * float(exact_efficiency([e / 0.99 for e in UNEQUAL], 3)), places=13)
        self.assertEqual(report("efficiency", {**keys, "common_loss": 0.02, "efficiency_meaning": "marginal"})[0], 2)  # 0.99 > 1 - 0.02


# --------------------------------------------------------------------------------------- vetoes and dead time
class VetoAndDeadTime(unittest.TestCase):
    def test_random_and_self_veto(self):
        keys = {"veto_rate_hz": 1e4, "veto_width_s": 1e-6, "veto_channels": 10, "veto_required_channels": 1}
        code, out = report("veto", {**keys, "self_veto_probability": 0.02})
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["random_veto_loss"], -math.expm1(-0.1), places=14)
        self.assertAlmostEqual(out["signal_kept"], 0.98 * math.exp(-0.1), places=14)
        self.assertIn("sum of the veto width and the coincidence width", out["veto_width_definition"])
        code, out = report("veto", {**keys, "self_veto_probability": "unknown"})
        self.assertEqual((code, out["ok"], out["signal_kept"], out["unresolved_inputs"]), (3, False, "unknown", ["self_veto_probability"]))
        self.assertAlmostEqual(out["contract"]["random_veto_loss"], -math.expm1(-0.1), places=14)

    def test_one_self_veto_number_gives_an_upper_limit(self):
        """found in review: with two required channels the signal can complete a veto that random hits began"""
        keys = {"veto_rate_hz": 1e5, "veto_width_s": 1e-6, "veto_channels": 4, "veto_required_channels": 2}
        for chance in (0.0, 0.2, 0.7):
            value = report("veto", {**keys, "self_veto_channel_probabilities": [chance] * 4})[1]
            self.assertEqual((value["signal_kept_is_upper_limit"], value["signal_kept_range"]), (False, None))
            out = report("veto", {**keys, "self_veto_probability": value["self_veto_loss"]})[1]
            self.assertTrue(out["signal_kept_is_upper_limit"])
            self.assertEqual(out["signal_kept_range"][1], out["signal_kept"])
            self.assertTrue(out["signal_kept_range"][0] <= value["signal_kept"] <= out["signal_kept"] + 1e-15)
            self.assertTrue(any("signal_kept is an upper limit" in w for w in out["warnings"]))
        out = report("veto", {**keys, "veto_required_channels": 1, "self_veto_probability": 0.2})[1]
        self.assertEqual((out["signal_kept_is_upper_limit"], out["warnings"]), (False, []))

    def test_two_veto_channels_fired_by_signal_and_noise(self):
        rates, widths, own = [1e5, 2e5, 3e5], [1e-6, 1e-6, 2e-6], [0.1, 0.05, 0.2]
        out = report("veto", {"veto_rates_hz": rates, "veto_widths_s": widths, "veto_required_channels": 2, "self_veto_channel_probabilities": own})[1]
        raised = -np.expm1(-np.multiply(rates, widths))
        for name, chance in (("random_veto_loss", raised), ("self_veto_loss", np.array(own))):
            self.assertAlmostEqual(out[name], float(exact_efficiency(chance.tolist(), 2)), places=13)
        generator = np.random.default_rng(72)
        fired = (generator.random((1_000_000, 3)) < raised) | (generator.random((1_000_000, 3)) < own)
        kept = np.mean(fired.sum(axis=1) < 2)
        self.assertLess(abs(out["signal_kept"] - kept), 5 * math.sqrt(kept * (1 - kept) / 1e6))

    def live(self, model, rates, *options, **keys):
        code, out = report("dead-time", {"dead_time_model": model, "input_rates_hz": rates, **keys}, *options)
        self.assertEqual(code, 0, out)
        return out

    def test_closed_forms_and_time_weighting(self):
        out = self.live("non-paralyzable", [1e3, 9e4], dead_time_s=1e-5, durations_s=[3.0, 1.0])
        self.assertAlmostEqual(out["bins"][1]["live_fraction"], 1 / 1.9, places=14)
        self.assertAlmostEqual(out["time_weighted_live_fraction"], (3 / 1.01 + 1 / 1.9) / 4, places=14)
        self.assertNotAlmostEqual(out["time_weighted_live_fraction"], 1 / (1 + (3e3 + 9e4) / 4 * 1e-5), places=2)  # at the mean rate
        self.assertAlmostEqual(self.live("paralyzable", [5e4], dead_time_s=1e-5)["bins"][0]["recorded_rate_hz"], 5e4 * math.exp(-0.5), places=8)
        self.assertIsNone(self.live("paralyzable", [1.0, 2.0], dead_time_s=1e-5)["time_weighted_live_fraction"])

    def test_simulated_dead_time_against_queues(self):
        """no buffer: non-paralyzable; dead time only: the same; exponential read-out into K places: Erlang's M/M/1/K loss"""
        def check(expected, rate, seed, **keys):
            row = self.live("simulated", [rate], "--seed", str(seed), "--hits", "1e6", **keys)["bins"][0]
            self.assertLess(abs(row["live_fraction"] / expected - 1), 5 * row["relative_uncertainty"] + 1e-12, keys)
        check(1 / 1.5, 1000.0, 73, dead_time_s=0.0, buffer_depth=1, readout_time_s=5e-4, readout_distribution="fixed")
        check(1 / 1.5, 1000.0, 74, dead_time_s=5e-4, buffer_depth=8, readout_time_s=0.0, readout_distribution="fixed")
        for load, depth, seed in ((0.7, 3, 75), (1.0, 4, 76), (1.6, 2, 77)):
            lost = 1 / (depth + 1) if load == 1 else (1 - load) * load**depth / (1 - load**(depth + 1))
            check(1 - lost, 1000.0, seed, dead_time_s=0.0, buffer_depth=depth, readout_time_s=load / 1000, readout_distribution="exponential")

    def test_simulated_dead_time_over_the_whole_range(self):
        """found in review: 2 % to 40 % too low with uncertainty 0, then a crash. 1e-3 to 1e5 (and 1e10) arrivals per dead or read-out time;
        the value and the stated uncertainty against 1/(1 + n tau), M/M/1/K and, for a fixed read-out into two places, M/D/1/2"""
        loads = [1e-3, 1e-2, 0.1, 1.0, 10.0, 300.0, 1e3, 3e3, 1e4, 1e5, 1e10]
        pulls = []

        def check(lost, seed, dead=0.0, depth=1, readout=0.0, distribution="fixed"):
            """lost: arrivals lost per accepted event, from each load"""
            out = self.live("simulated", [1e6 * x for x in loads], "--seed", str(seed), "--hits", "4e5", dead_time_s=dead, buffer_depth=depth,
                            readout_time_s=readout, readout_distribution=distribution)
            for load, row in zip(loads, out["bins"]):
                live, loss = 1 / (1 + lost(load)), lost(load) / (1 + lost(load))
                with self.subTest(load=load, dead=dead, depth=depth, distribution=distribution):
                    error = row["relative_uncertainty"]
                    self.assertLessEqual(abs(row["live_fraction"] / live - 1), 5 * error + 1e-12)
                    self.assertLess(error, 0.01)
                    if "lost_fraction_upper_limit_95" in row:
                        self.assertGreater(row["lost_fraction_upper_limit_95"], loss)
                    elif error > 1e-9 and row["accepted_events_followed_by_a_full_buffer"] >= 20:
                        pulls.append((row["live_fraction"] / live - 1) / error)

        def erlang(depth):
            return lambda x: 1 / sum(x**-i for i in range(1, depth + 1))
        check(lambda x: x, 7401, dead=1e-6, depth=8)
        check(lambda x: x, 7402, readout=1e-6)
        for number, depth in enumerate((1, 2, 4, 8)):
            check(erlang(depth), 7403 + number, depth=depth, readout=1e-6, distribution="exponential")
        check(lambda x: math.expm1(-x) + x if x > 0.01 else x * x / 2 - x**3 / 6, 7407, depth=2, readout=1e-6)
        self.assertGreater(len(pulls), 30)
        self.assertTrue(0.6 < np.sqrt(np.mean(np.square(pulls))) < 1.4, pulls)

    def test_dead_time_and_buffer_together_against_a_loop(self):
        """arrival by arrival: accepted if the dead time has passed and fewer than depth events are held"""
        generator = np.random.default_rng(7440)
        for load, dead, depth, distribution in ((1.5, 0.4, 2, "fixed"), (0.8, 1.0, 3, "exponential"), (5.0, 0.1, 4, "fixed")):
            arrivals = np.cumsum(generator.exponential(1 / load, 200_000))
            ends, last, accepted = [], -np.inf, np.zeros(arrivals.size)
            for number, now in enumerate(arrivals.tolist()):
                ends = [end for end in ends if end > now]
                if now >= last + dead and len(ends) < depth:
                    accepted[number], last = 1, now
                    ends.append((ends[-1] if ends else now) + (1.0 if distribution == "fixed" else generator.exponential()))
            blocks = accepted.reshape(100, -1).mean(axis=1)
            row = self.live("simulated", [load], "--seed", "7441", dead_time_s=dead, buffer_depth=depth, readout_time_s=1.0, readout_distribution=distribution)["bins"][0]
            error = math.hypot(blocks.std(ddof=1) / 10, row["relative_uncertainty"] * row["live_fraction"])
            self.assertLess(abs(row["live_fraction"] - blocks.mean()), 4 * error, (load, depth))
            self.assertLess(error, 0.01)

    def test_dead_time_run_forgets_its_start(self):
        """short runs of a deep buffer near full load: the mean is right, and the start is not left in the uncertainty"""
        load, depth = 0.95, 16
        exact = 1 / sum(load**-i for i in range(1, depth + 1))
        runs = [tool.simulate_live_fraction(load, 0.0, depth, 1.0, True, np.random.default_rng(seed), 40_000)[:2] for seed in range(7410, 7430)]
        lost, errors = np.array(runs).T
        self.assertLess(abs(lost.mean() - exact), 4 * lost.std(ddof=1) / math.sqrt(len(runs)))
        self.assertLess(errors.mean(), 0.25 * exact)  # without the warm-up the two starts differ by more than the loss itself

    def test_limit_uses_the_load_after_the_dead_time(self):
        """found in review: input load 1.2, but the dead time keeps the read-out at 57 % and the buffer never fills"""
        row = self.live("simulated", [1e5], dead_time_s=1.1e-5, buffer_depth=8, readout_time_s=1.2e-5, readout_distribution="fixed")["bins"][0]
        self.assertAlmostEqual(row["live_fraction"], 1 / 2.1, places=6)
        self.assertLess(row["relative_uncertainty"], 1e-5)
        self.assertTrue(0 < row["lost_fraction_upper_limit_95"] - 1.1 / 2.1 < 1e-5)

    def test_few_full_buffers_give_an_upper_limit_that_covers(self):
        """found in review: with 1 to 19 full buffers the loss could be low by hundreds of its stated uncertainties. Exact loss: M/M/1/K. The
        limit may miss it in 5 % of the runs, those without a full buffer included; more than 20 of 200 have a chance of 0.1 %"""
        load, depth, runs = 0.2, 7, 200
        exact = 1 / (1 + sum(load**-i for i in range(1, depth + 1)))
        keys = {"dead_time_s": 0.0, "buffer_depth": depth, "readout_time_s": 1.0, "readout_distribution": "exponential"}
        below, outside, few = 0, 0, 0  # about 3.3 groups of full buffers per run
        for seed in range(7500, 7500 + runs):
            out = self.live("simulated", [load], "--seed", str(seed), "--hits", "8e4", **keys)
            row = out["bins"][0]
            blocked = row["accepted_events_followed_by_a_full_buffer"]
            below += row["lost_fraction_upper_limit_95"] < exact
            self.assertGreaterEqual(row["lost_fraction_upper_limit_95"], row["lost_fraction"])
            if blocked:
                few += blocked < 20
                pull = abs(row["live_fraction"] / (1 - exact) - 1) / row["relative_uncertainty"]
                outside += pull > 1
                self.assertLess(pull, 4)
                self.assertTrue(any("fewer than 20 separate periods" in w for w in out["warnings"]))
        self.assertGreater(few, 150)
        self.assertLessEqual(below, 20)
        self.assertLessEqual(outside, 20)

    def test_full_buffers_are_counted_in_groups(self):
        """the limit assumes groups of 1/(1 - load) full buffers: a random walk from the full buffer comes back that often before the buffer is empty"""
        for load, depth in ((0.3, 6), (0.7, 14)):
            blocked, groups = tool.simulate_live_fraction(load, 0.0, depth, 1.0, True, np.random.default_rng(7490), 3_000_000)[3:]
            self.assertGreater(groups, 1000)
            self.assertLess(abs(blocked / groups * (1 - load) - 1), 0.08)

    def test_limit_with_a_few_full_buffers_and_a_dead_time(self):
        """the Poisson limit is added to the loss from the dead time alone, 3.0 groups for none seen and 4.7 for one, however many full buffers they hold"""
        for blocked, groups, mean in ((0, 0, 2.995732), (1, 1, 4.743865), (5, 1, 4.743865), (40, 19, 27.879239)):
            with mock.patch.object(tool, "simulate_live_fraction", lambda *a: (0.25 + groups * 1e-6, 1e-9, 100_000, blocked, groups)):
                row = self.live("simulated", [1.0], dead_time_s=0.25, buffer_depth=3, readout_time_s=0.5, readout_distribution="exponential")["bins"][0]
            load = 0.5 / (1.25 + groups * 1e-6)
            self.assertAlmostEqual(row["lost_fraction_upper_limit_95"], 0.2 + mean * 1e-5 * load / (1 - load), places=9)
            self.assertAlmostEqual(row["relative_uncertainty"], row["lost_fraction_upper_limit_95"] - row["lost_fraction"], places=8)
        with mock.patch.object(tool, "simulate_live_fraction", lambda *a: (0.25, 1e-3, 100_000, 25, 20)):
            row = self.live("simulated", [1.0], dead_time_s=0.25, buffer_depth=3, readout_time_s=0.5, readout_distribution="exponential")["bins"][0]
        self.assertNotIn("lost_fraction_upper_limit_95", row)

    def test_no_loss_gives_an_upper_limit(self):
        """no full buffer in the run: the limit is added to the loss that is known, that of the dead time"""
        rare = {"buffer_depth": 4, "readout_time_s": 1e-3, "readout_distribution": "exponential"}
        row = self.live("simulated", [1.0], "--hits", "1e5", dead_time_s=1e-3, **rare)["bins"][0]
        self.assertGreater(row["lost_fraction_upper_limit_95"], row["lost_fraction"])
        self.assertAlmostEqual(row["lost_fraction"], 1e-3 / 1.001, places=12)
        row = self.live("simulated", [1.0], "--hits", "1e5", dead_time_s=0.0, **rare)["bins"][0]
        self.assertGreater(row["lost_fraction_upper_limit_95"], 0)
        self.assertEqual(row["relative_uncertainty"], row["lost_fraction_upper_limit_95"])
        self.assertEqual(self.live("simulated", [0.0], dead_time_s=1.0, buffer_depth=2, readout_time_s=1.0, readout_distribution="fixed")["bins"][0]["live_fraction"], 1)


# ---------------------------------------------------------------------------------------------------- bursts
def loop_bursts(times, m, window, reset):
    """Per-hit loop for a sliding window: number of bursts."""
    count, first, before = 0, 0, 0
    for j, time in enumerate(times):
        inside = sum(1 for t in times[first if reset else 0:j + 1] if time - t < window)
        if reset and inside >= m:
            count, first = count + 1, j + 1
        elif not reset:
            before = sum(1 for t in times[:j] if time - t < window)
            count += before < m <= inside
    return count


class Bursts(unittest.TestCase):
    BASE = {"window_s": 1.0, "minimum_multiplicity": 10, "background_model": "poisson", "background_rate_hz": 2.0}

    def test_counting_equals_a_loop(self):
        generator = np.random.default_rng(78)
        for _ in range(60):
            times = np.sort(generator.uniform(0, 40, 120))
            m = int(generator.integers(2, 8))
            for reset in (False, True):
                self.assertEqual(tool.burst_ends(times, m, 1.0, reset).size, loop_bursts(times, m, 1.0, reset), (m, reset))

    def test_sliding_window_is_not_a_fixed_bin(self):
        """the task's case, mean 2 and m = 10: the fixed bin underestimates the reset rate 6.5 times, the rate of up-crossings 8.2 times"""
        fixed = report("burst", {**self.BASE, "window_type": "fixed"})[1]["fake_burst_rate"]["rate_hz"]
        self.assertAlmostEqual(fixed / stats.poisson.sf(9, 2.0), 1, places=12)
        out = report("burst", {**self.BASE, "window_type": "sliding", "burst_counting": "up-crossing"})[1]
        self.assertAlmostEqual(out["fake_burst_rate"]["rate_hz"] / (2 * stats.poisson.pmf(9, 2.0)), 1, places=12)
        self.assertEqual(out["fixed_bins_rate_hz"], fixed)
        committed = json.loads((EVIDENCE / "results" / "burst_window_rate.json").read_text())["sliding_over_fixed"]
        self.assertAlmostEqual(out["fake_burst_rate"]["rate_hz"] / fixed, committed["up_crossing"]["ratio"], delta=5 * committed["up_crossing"]["error"])
        out = report("burst", {**self.BASE, "window_type": "sliding", "burst_counting": "reset"})[1]["fake_burst_rate"]
        error = math.hypot(out["relative_uncertainty"] * out["rate_hz"] / fixed, committed["reset"]["error"])
        self.assertLess(abs(out["rate_hz"] / fixed - committed["reset"]["ratio"]), 4 * error)

    def test_a_condition_that_is_met_most_of_the_time_is_named(self):
        """found in review: 50 hits per window against m = 8 have almost no up-crossings, because the condition is always met"""
        for keys in ({"window_type": "sliding", "burst_counting": "up-crossing"}, {"window_type": "fixed"}):
            out = report("burst", {**self.BASE, "minimum_multiplicity": 8, "background_rate_hz": 50.0, **keys})[1]
            self.assertAlmostEqual(out["share_of_windows_above_threshold"], stats.poisson.sf(7, 50.0), places=12)
            self.assertTrue(any("much of the time" in w for w in out["warnings"]))
            out = report("burst", {**self.BASE, **keys})[1]
            self.assertAlmostEqual(out["share_of_windows_above_threshold"] / stats.poisson.sf(9, 2.0), 1, places=12)
            self.assertFalse(any("much of the time" in w for w in out["warnings"]))

    def test_a_burst_of_background_alone_is_not_an_efficiency(self):
        """toy 0: five background hits, the signal hit far away; toy 1: four background hits and one signal hit"""
        times = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 5.5, 0.1, 0.2, 0.3, 0.4, 0.5])
        toy, signal = np.repeat([0, 1], (6, 5)), np.array([0] * 5 + [1] + [0] * 4 + [1])
        for phase in (None, np.zeros(2)):
            self.assertEqual(tool.burst_passes(times, toy, signal, 5, 1.0, phase).tolist(), [1])

    def test_clusters_against_simulation(self):
        sizes, chances = [1, 3, 5], [0.7, 0.2, 0.1]
        keys = {**self.BASE, "background_model": "clusters", "cluster_sizes": sizes, "cluster_probabilities": chances, "background_rate_hz": 1.0}
        exact = {kind: report("burst", {**keys, "window_type": kind, "burst_counting": "up-crossing"} if kind == "sliding" else {**keys, "window_type": kind})
                 [1]["fake_burst_rate"]["rate_hz"] for kind in ("sliding", "fixed")}
        generator = np.random.default_rng(79)
        live = 1_000_000.0
        moments = np.sort(generator.uniform(0, live, generator.poisson(live)))
        times = np.repeat(moments, generator.choice(sizes, moments.size, p=chances))
        for kind, count in (("sliding", tool.burst_ends(times, 10, 1.0, False).size), ("fixed", np.count_nonzero(np.bincount(times.astype(int)) >= 10))):
            self.assertLess(abs(count / live / exact[kind] - 1), 5 / math.sqrt(count / 2), kind)

    def test_recorded_times(self):
        times = np.array([0.0, 0.1, 0.2, 5.0, 5.9, 6.0, 6.1, 9.0])
        keys = {"window_s": 1.0, "minimum_multiplicity": 3, "background_model": "recorded-times", "background_times_s": times, "live_time_s": 10.0}
        out = report("burst", {**keys, "window_type": "sliding", "burst_counting": "up-crossing"})[1]["fake_burst_rate"]
        self.assertEqual((out["bursts"], out["rate_hz"]), (2, 0.2))  # 5.0, 5.9 and 6.0 span a full second: not in one window
        self.assertAlmostEqual(out["interval_hz"][1], stats.chi2.isf(0.025, 6) / 20)
        for last, bursts in ((1.0, 0), (0.875, 1)):  # first and last hit exactly one window apart: no burst under either counting
            for counting in ("up-crossing", "reset"):
                out = report("burst", {**keys, "background_times_s": [0.0, 0.5, last], "window_type": "sliding", "burst_counting": counting})[1]["fake_burst_rate"]
                self.assertEqual(out["bursts"], bursts, (last, counting))
        self.assertEqual(report("burst", {**keys, "window_type": "fixed"})[1]["fake_burst_rate"]["bursts"], 1)
        code, out = report("burst", {**keys, "window_type": "fixed", "minimum_multiplicity": 5})
        self.assertEqual((code, out["ok"], out["fake_burst_rate"]["rate_hz"]), (3, False, None))

    def test_absolute_times_too_coarse_for_the_window(self):
        """found in review: seconds since 1970 are 2.4e-7 s apart as floating-point numbers"""
        times = np.sort(np.random.default_rng(90).uniform(0, 10, 20_000))
        keys = {"window_s": 1e-6, "minimum_multiplicity": 2, "background_model": "recorded-times", "live_time_s": 10.0, "window_type": "sliding", "burst_counting": "up-crossing"}
        self.assertEqual(report("burst", {**keys, "background_times_s": times})[0], 0)
        for sign in (1, -1):
            code, out = report("burst", {**keys, "background_times_s": times + sign * 1.7e9})
            self.assertEqual((code, out["status"]), (1, "refused"))
            self.assertIn("Subtract a start time", out["error"])
        first, second = (report("burst", {**keys, "window_s": 1e-3, "minimum_multiplicity": 7, "background_times_s": times + shift})[1]["fake_burst_rate"]["bursts"] for shift in (0, 1.7e9))
        self.assertEqual(first, second)
        shape = {"shape": "table", "times_s": [1.7e9, 1.7e9 + 1], "cumulative_fraction": [0, 1]}
        self.assertEqual(report("burst", {**self.BASE, "window_s": 1e-6, "window_type": "fixed", "expected_signal_hits": [5.0], "signal_time_profile": shape})[0], 1)

    def test_long_signals_and_short_windows(self):
        """5000 toys of 1000 s with a window of 1 us: pairs of hits 0.9 and 1.1 windows apart are told apart in every toy"""
        toys, window = 5000, 1e-6
        start = np.random.default_rng(91).uniform(0, 1000, toys)
        times = np.concatenate([start, start + np.where(np.arange(toys) % 2, 1.1, 0.9) * window])
        passed = tool.burst_passes(times, np.tile(np.arange(toys), 2), np.ones(2 * toys, dtype=int), 2, window)
        self.assertEqual(passed.tolist(), list(range(0, toys, 2)))

    def test_efficiency_against_distance(self):
        """all signal hits at once and no background worth counting: a Poisson tail at the inverse-square multiplicity"""
        keys = {**self.BASE, "background_rate_hz": 1e-6, "window_type": "sliding", "burst_counting": "up-crossing", "distances": [5.0, 10.0, 20.0],
                "reference_distance": 10.0, "signal_hits_at_reference": 12.0, "signal_time_profile": {"shape": "instantaneous"}}
        points = report("burst", keys)[1]["efficiency"]["points"]
        for point, mean in zip(points, (48.0, 12.0, 3.0)):
            p = stats.poisson.sf(9, mean)
            self.assertAlmostEqual(point["expected_signal_hits"], mean)
            self.assertLess(abs(point["efficiency"] - p), 5 * math.sqrt(p * (1 - p) / 20000) + 1e-3)

    def test_efficiency_against_a_loop(self):
        """extended signal over a background: every toy searched hit by hit; the fixed bins split some bursts and find fewer"""
        shape = {"shape": "table", "times_s": [0.0, 0.5, 2.0], "cumulative_fraction": [0.0, 0.6, 1.0]}
        keys = {"window_s": 1.0, "minimum_multiplicity": 5, "background_model": "poisson", "background_rate_hz": 1.0, "burst_counting": "reset",
                "expected_signal_hits": [6.0], "signal_time_profile": shape}
        generator = np.random.default_rng(80)
        toys, passed = 4000, {"sliding": 0, "fixed": 0}
        for _ in range(toys):
            signal = np.interp(generator.random(generator.poisson(6.0)), shape["cumulative_fraction"], shape["times_s"])
            times = np.concatenate([signal, generator.uniform(-3, 5, generator.poisson(8.0))])
            passed["sliding"] += any(np.count_nonzero((times <= t) & (t - times < 1)) >= 5 and np.any((signal <= t) & (t - signal < 1)) for t in times)
            phase = generator.random()
            passed["fixed"] += any(np.count_nonzero(np.floor(times + phase) == b) >= 5 for b in set(np.floor(signal + phase)))
        found = {}
        for kind in passed:
            settings = {k: v for k, v in keys.items() if kind == "sliding" or k != "burst_counting"}
            found[kind] = report("burst", {**settings, "window_type": kind}, "--hits", "1e5")[1]["efficiency"]["points"][0]["efficiency"]
            expected = passed[kind] / toys
            self.assertLess(abs(found[kind] - expected), 5 * math.sqrt(expected * (1 - expected) * (1 / toys + 1 / 20000)), kind)
        self.assertGreater(found["sliding"], found["fixed"] + 0.05)


# --------------------------------------------------------------------------------------- contract and inputs
class ContractBlock(unittest.TestCase):
    def design(self, rates, widths, k, convention, *options, own_test=True, unknown=()):
        out = accidental_report(rates, widths, k, convention, *options)[1]

        def edit(_doc, ext):
            logic = designs.path(ext, "hw_coincidence")["logic"]
            logic.update(k=k, n=len(rates), accidentals=out["contract"]["accidentals"])
            logic["window_s"] = widths[0] if len(set(widths)) == 1 else list(widths)
            if not own_test:
                logic["channel_independence"] = out["contract"]["channel_independence"]
        listed = [f"{key}: $.extension.paths[1].logic.{key}" for key in unknown]
        found = validate_artifact(designs.trigger_design(edit, unresolved=listed)).findings
        return tuple({f.code for f in found if f.severity == severity} for severity in ("error", "unresolved", "warning"))

    def test_reported_accidentals_fit_the_trigger_design(self):
        """same names of the conventions, the validity variable, its limit and its bound: rule TD7 finds nothing"""
        for convention in tool.CONVENTIONS:
            for rate, options in ((100.0, ()), (1e5, ("--hits", "1e6")), (100.0, ("--simulate", "--hits", "1e6"))):
                with self.subTest(convention=convention, rate=rate, options=options):
                    self.assertEqual(self.design([rate] * 8, [1e-6] * 8, 2, convention, *options), (set(), set(), {PROJECT_CHECK}))

    def test_what_the_tool_does_not_know_stays_unknown(self):
        """the independence is not tested here: listed as unresolved, no error; unequal widths are given by channel"""
        independence = ("channel_independence.test.method", "channel_independence.test.result")
        for last_width in (1e-6, 2e-6):
            arguments = ([100.0] * 8, [1e-6] * 7 + [last_width], 2, PULSE)
            self.assertEqual(self.design(*arguments, own_test=False, unknown=independence)[0], set())
            self.assertEqual(self.design(*arguments, own_test=False)[0], {"trigger_design.unresolved_not_listed"})
            for convention in tool.CONVENTIONS:
                block = accidental_report(*arguments[:3], convention)[1]["contract"]["accidentals"]
                self.assertEqual(block["window_s"], 1e-6 if last_width == 1e-6 else arguments[1])

    def test_schema_names(self):
        schema = json.loads((PLUGIN / "contracts" / "schemas" / "ext_trigger_design.json").read_text())["$defs"]
        fields = schema["accidentals"]["properties"]
        # a sliding window counts hits and is no coincidence of channels, which is what the tool computes
        self.assertEqual(set(tool.CONVENTIONS) | {"unknown", "sliding-window"}, set(fields["window_convention"]["enum"]))
        for keys in ({"rate_hz": 1.0}, {"rate_hz": "unknown"}):
            out = report("accidentals", {**keys, "width_s": 1e-6, "channels": 4, "required_channels": 2, "window_convention": PULSE})[1]
            self.assertLessEqual(set(out["contract"]["accidentals"]), set(fields))
            self.assertIn(out["contract"]["accidentals"]["treatment"], fields["treatment"]["enum"])
        self.assertLessEqual({"non-paralyzable", "paralyzable", "simulated"}, set(schema["dead_time"]["properties"]["model"]["enum"]))


class HostileInput(unittest.TestCase):
    ACCIDENTALS = {"rates_hz": [10.0, 20.0, 30.0], "widths_s": [1e-6, 1e-6, 1e-6], "required_channels": 2, "window_convention": PULSE}
    EFFICIENCY = {"efficiencies": [0.9, 0.8], "required_channels": 1, "correlation_model": "independent"}
    BURST = {"window_s": 1.0, "minimum_multiplicity": 3, "window_type": "fixed", "background_model": "poisson", "background_rate_hz": 0.1}
    VETO = {"veto_rates_hz": [1.0], "veto_widths_s": [1e-6], "veto_required_channels": 1, "self_veto_probability": 0.1}
    DEAD = {"dead_time_model": "simulated", "input_rates_hz": [10.0], "dead_time_s": 1e-3, "buffer_depth": 2, "readout_time_s": 1e-3, "readout_distribution": "fixed"}
    COMMANDS = {"accidentals": ACCIDENTALS, "efficiency": EFFICIENCY, "burst": BURST, "veto": VETO, "dead-time": DEAD}

    def rejected(self, command, keys):
        code, out = report(command, keys)
        self.assertEqual((code, out["ok"], out["status"]), (2, False, "rejected"), keys)
        self.assertTrue(out["error"])

    def test_every_key_is_needed_and_unknown_is_not_a_number(self):
        for command, keys in self.COMMANDS.items():
            self.assertEqual(report(command, keys)[0], 0)
            for key in keys:
                with self.subTest(command=command, key=key):
                    self.rejected(command, {k: v for k, v in keys.items() if k != key})
                    if key not in ("window_type", "background_model", "correlation_model", "dead_time_model"):
                        code, out = report(command, {**keys, key: "unknown"})
                        self.assertEqual((code, out["ok"], out["status"], out["unresolved_inputs"]), (3, False, "incomplete", [key]))

    def test_junk_values(self):
        for command, keys in self.COMMANDS.items():
            for key, junk in itertools.product(keys, (None, True, "", {}, [], [[1]], -1, [-1.0], 10**400, [None], "abc", [10**400])):
                with self.subTest(command=command, key=key, junk=str(junk)[:20]):
                    self.rejected(command, {**keys, key: junk})

    def test_bursts_too_large_to_simulate_are_refused(self):
        """refused before the hits are drawn"""
        shape = {"signal_time_profile": {"shape": "exponential", "decay_time_s": 1e6}}
        for keys in ({"expected_signal_hits": [1e7]}, {"expected_signal_hits": [5.0], "background_rate_hz": 100.0}):
            code, out = report("burst", {**self.BURST, **shape, **keys})
            self.assertEqual((code, out["ok"], out["status"]), (1, False, "refused"))
            self.assertIn("--toys", out["error"])

    def test_limits(self):
        for keys in ({"required_channels": 4}, {"required_channels": 1}, {"required_channels": 2.5}, {"widths_s": [1e-6, 0.0, 1e-6]}, {"widths_s": [1e-6] * 2},
                     {"window_convention": "first-hit-window"}, {"rate_hz": 1.0}, {"typo": 1}):
            with self.subTest(keys=keys):
                self.rejected("accidentals", {**self.ACCIDENTALS, **keys})
        self.rejected("efficiency", {**self.EFFICIENCY, "efficiencies": [0.9, 1.1]})
        self.rejected("efficiency", {**self.EFFICIENCY, "correlation_model": "common-loss"})
        self.rejected("efficiency", {**self.EFFICIENCY, "efficiencies": [0.5] * 1025})
        self.rejected("burst", {**self.BURST, "expected_signal_hits": [3.0]})
        self.rejected("burst", {**self.BURST, "background_model": "clusters", "cluster_sizes": [1, 2], "cluster_probabilities": [0.5, 0.4]})

    def test_not_a_number_in_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in (("nan.json", '{"rates_hz": [NaN]}'), ("twice.json", '{"rates_hz": [1], "rates_hz": [2]}'), ("list.json", "[1]"),
                               ("broken.json", "{"), ("deep.json", "[" * 100000), ("x.txt", "1"), ("a.csv", "rates_hz,rates_hz\n1,2\n"), ("b.csv", "a,b\n1\n"),
                               ("c.npz", "no archive"), ("d.root", "no tree")):
                path = Path(folder) / name
                path.write_text(text)
                code, out = run("accidentals", "--input", str(path))
                self.assertEqual((code, out["ok"]), (3 if name == "d.root" and "uproot" in out["error"] else 2, False), name)

    def test_channels_without_hits(self):
        self.assertEqual(accidental_report([0.0, 0.0, 5.0], [1.0] * 3, 2, FIRST)[1]["rate_hz"], 0.0)
        code, out = accidental_report([0.0, 1.0, 5.0], [1.0] * 3, 2, FIRST, "--hits", "1e5")
        self.assertEqual((code, out["treatment"]), (0, "simulated"))

    def test_sixty_four_channels_and_more(self):
        for n in (63, 64, 65, 200):
            code, out = accidental_report([1.0] * n, [1e-2] * n, 3, FIRST, "--hits", "1e6")
            self.assertEqual((code, out["channels"], out["treatment"]), (0, n, "simulated"))
            self.assertLess(abs(out["rate_hz"] / out["leading_order"]["rate_hz"] - 1), out["leading_order"]["relative_bound"])


class Files(unittest.TestCase):
    def test_numbers_in_a_csv_file(self):
        """1_0 is a label, not ten"""
        for text, code in (("10", 0), ("1e1", 0), ("+10.0", 0), ("1_0", 2), ("１0", 2), ("nan", 2), ("inf", 2), ("010", 2), ("", 2)):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "a.csv"
                path.write_text(f"rates_hz,widths_s\n{text},1e-6\n20,1e-6\n")
                found, out = run("accidentals", "--input", str(path), "--set", "required_channels=2", "--set", f"window_convention={PULSE}")
                self.assertEqual((found, out.get("rate_hz")), (code, None if code else out["rate_hz"]), text)
                if not code:
                    self.assertAlmostEqual(out["rate_hz"] / 4e-4, 1, places=12)

    def test_same_answer_from_every_format(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "a.csv").write_text("rates_hz,widths_s\n10,1e-6\n20,2e-6\n30,3e-6\n")
            np.savez(folder / "a.npz", rates_hz=[10, 20, 30], widths_s=[1e-6, 2e-6, 3e-6])
            (folder / "a.json").write_text('{"rates_hz": [10, 20, 30], "widths_s": [1e-6, 2e-6, 3e-6], "status_label": "synthetic"}')
            settings = ["--set", "required_channels=2", "--set", "window_convention=first-hit-opens-window"]
            answers = {}
            for name in ("a.csv", "a.npz", "a.json"):
                code, out = run("accidentals", "--input", str(folder / name), *settings, *([] if name == "a.json" else ["--status", "synthetic"]))
                self.assertEqual((code, out["status_label"]), (0, "synthetic"))
                answers[name] = out["rate_hz"]
            self.assertEqual(len(set(answers.values())), 1)
            self.assertEqual(run("accidentals", "--input", str(folder / "a.csv"), *settings, "--set", "rates_hz=[1]")[0], 2)

    def test_defaults_are_reported(self):
        out = report("accidentals", HostileInput.ACCIDENTALS)[1]
        self.assertEqual(out["defaults_used"], {"seed": 1, "hits": None, "target_relative_error": 0.01})
        self.assertEqual(out["status_label"], "unvalidated")
        self.assertNotIn("seed", report("accidentals", HostileInput.ACCIDENTALS, "--seed=3")[1]["defaults_used"])

    def test_no_adapter_and_no_evidence_import(self):
        source = SCRIPT.read_text()
        for word in ("adapters", "evidence", "accidental_coincidence_simulator"):
            self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
