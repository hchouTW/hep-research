"""beam_test_checks.py, second part: conditions found by the independent review. Oracles: own simulations (regression of
the true position on simulated hits, coverage toys, injected slips with missing triggers), hand calculations for the
terms that a single mutation could drop. Thresholds and seeds were registered before the code. The full
counts for signals on a grid and for lost or excluded data run with HEP_SLOW_TESTS=1. SYNTHETIC inputs."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
from core.stats.tail_estimation import clopper_pearson  # noqa: E402
from tests.skills.hep_detector.test_beam_test_checks import SLOW, beam_checks, streams, telescope  # noqa: E402


def layout():
    """unequal planes, passive material, slow ions"""
    return {"momentum_gev": 12.0, "beta": 0.7, "charge": 6,
            "planes": [{"z_mm": z, "resolution_um": s, "x_over_x0": x} for z, s, x in
                       ((0, 4.0, 0.002), (200, 6.0, 0.004), (500, 3.0, 0.001), (900, 5.0, 0.003))],
            "dut": {"z_mm": 350, "x_over_x0": 0.01, "resolution_um": 20.0},
            "passive": [{"z_mm": 100, "x_over_x0": 0.005}, {"z_mm": 700, "x_over_x0": 0.008}]}


def tracks(doc, n, rng):
    """hits (um) of the planes and of the device, and the true position at the device, by stepping through the material"""
    items = sorted([("plane", e) for e in doc["planes"]] + [("dut", doc["dut"])] +
                   [("passive", e) for e in doc.get("passive", [])], key=lambda e: e[1]["z_mm"])
    total = sum(e["x_over_x0"] for _, e in items)
    charge, beta = doc.get("charge", 1), doc["beta"]
    unit = 0.0136 * charge / (beta * doc["momentum_gev"]) * (1 + 0.038 * math.log(total * charge ** 2 / beta ** 2))
    x, slope, z0, hits = rng.normal(0, 3000, n), rng.normal(0, 3e-3, n), items[0][1]["z_mm"], []
    for kind, e in items:
        x = x + slope * (e["z_mm"] - z0) * 1000.0
        z0 = e["z_mm"]
        if kind == "plane":
            hits.append(x + rng.normal(0, e["resolution_um"], n))
        elif kind == "dut":
            truth, measured = x.copy(), x + rng.normal(0, e["resolution_um"], n)
        slope = slope + rng.normal(0, unit * math.sqrt(e["x_over_x0"]), n)
    return np.array(hits), measured, truth


def width_check(case, values, want):
    width = float(np.std(values, ddof=1))
    case.assertLess(abs(width - want), 3.5 * width / math.sqrt(2 * (len(values) - 1)))


class PoorlyKnownWidths(unittest.TestCase):
    def test_warning_above_ten_percent(self):
        for u, expected in ((0.9, False), (1.1, True)):
            doc = {"sigma_measured": 10.0, "u_measured": u, "sigma_beam": 3.0, "u_beam": 0.1, "gaussian": True}
            self.assertEqual(any("10 %" in w for w in beam_checks.beam_spread(doc)[1]), expected)


class Pointing(unittest.TestCase):
    def test_optimal_error_equals_a_regression_on_simulated_hits(self):
        def check(seed=20261324):
            for doc in (telescope(), layout()):
                hits, _, truth = tracks(doc, 20000, np.random.default_rng(seed))
                a = np.column_stack([hits.T, np.ones(hits.shape[1])])
                res = truth - a @ np.linalg.lstsq(a, truth, rcond=None)[0]
                width_check(self, res, beam_checks.pointing(doc)[0]["sigma_point_optimal_um"])
        check()
        with mock.patch.object(beam_checks, "highland", lambda *a: 0.0), self.assertRaises(AssertionError):
            check()

    def test_both_residuals_with_passive_material_and_ions(self):
        doc = layout()
        hits, measured, _ = tracks(doc, 20000, np.random.default_rng(31))
        z, s = (np.array([e[k] for e in doc["planes"]], float) for k in ("z_mm", "resolution_um"))
        out, warn = beam_checks.pointing(doc)
        for name, zz, ss, yy in (("unbiased_residual_um", z, s, hits),
                                 ("biased_residual_um", np.append(z, 350.0), np.append(s, 20.0), np.vstack([hits, measured]))):
            a = np.vander(zz - 350.0, 2) / ss[:, None]
            fit = np.linalg.lstsq(a, yy / ss[:, None], rcond=None)[0][1]
            width_check(self, measured - fit, out[name])
        bare = beam_checks.pointing({k: v for k, v in doc.items() if k != "passive"})[0]
        self.assertGreater(out["biased_residual_um"], 1.03 * bare["biased_residual_um"])
        self.assertTrue(any("scattering matters" in w for w in warn))
        self.assertAlmostEqual(beam_checks.pointing(telescope(0.0, 0.0))[0]["sigma_point_optimal_um"], math.sqrt(1.5), places=9)


class MomentumScan(unittest.TestCase):
    def test_beta_enters_and_the_warnings_match_the_errors(self):
        points = [{"momentum_gev": p, "beta": v, "sigma": math.sqrt(20 + 300 / (p * v) ** 2), "u_sigma": 0.05}
                  for p, v in ((1.0, 0.7), (2.0, 0.9), (3.0, 0.95), (5.0, 1.0))]
        out, _ = beam_checks.momentum_scan({"points": points})
        self.assertAlmostEqual(out["A"], 20.0, places=7)
        self.assertAlmostEqual(out["B"], 300.0, places=6)

        def scan(a, u, momenta):
            return beam_checks.momentum_scan({"points": [{"momentum_gev": p, "beta": 1.0, "sigma": math.sqrt(a + 300 / p ** 2),
                                                          "u_sigma": u} for p in momenta]})[1]
        self.assertTrue(any("compatible with zero" in w for w in scan(-0.1, 0.5, (1, 2, 3, 5))))
        self.assertTrue(any("wrong model" in w for w in scan(-8.0, 0.01, (1, 2, 3, 5))))
        self.assertTrue(any("less than 20 %" in w for w in scan(20.0, 0.05, (1.0, 1.05, 1.1))))


class UpperLimit(unittest.TestCase):
    @staticmethod
    def coverage(limit, seed, toys=10000):
        rng, low = np.random.default_rng(seed), 1.0
        for rel in (0.01, 0.05, 0.10):
            for det2 in (0.0, 0.05, 0.25, 1.0, 4.0, 100.0):
                total = math.sqrt(1 + det2)
                m, b = total * rng.normal(1, rel, toys), rng.normal(1, rel, toys)
                low = min(low, sum(limit(mi, rel * mi, bi, rel * bi) >= det2 for mi, bi in zip(m.tolist(), b.tolist())) / toys)
        return low

    def test_coverage_up_to_ten_percent_errors(self):
        def tool(*a):
            return beam_checks.subtract(*a, 0.95)["upper_limit_squared"]

        def first_order(t, ut, b, ub):
            return max(t * t - b * b + 1.6448536 * math.hypot(2 * t * ut, 2 * b * ub), 0.0)
        self.assertGreaterEqual(self.coverage(tool, 20261321), 0.940)
        self.assertLess(self.coverage(first_order, 3, 4000), 0.930)

    def test_a_width_known_too_poorly_is_refused(self):
        with self.assertRaises(beam_checks.Refused):
            beam_checks.subtract(1.0, 0.7, 0.5, 0.01, 0.95)


def lose(doc, k, rng, first=0.0, second=0.0):
    """slip the second stream by one of its own rows from row k on, after each stream lost a fraction of its triggers"""
    for s, part in zip(doc["streams"], (first, second)):
        keep = rng.random(len(s["trigger"])) >= part
        for key in ("trigger", "observable"):
            s[key] = [v for v, ok in zip(s[key], keep) if ok]
    y = doc["streams"][1]["observable"]
    doc["streams"][1]["observable"] = y[:k] + y[k - 1:-1]
    return doc


class Synchronization(unittest.TestCase):
    CASES = ((0.05, 0.0), (0.0, 0.05), (0.05, 0.05))  # fraction of triggers missing in the first and the second stream

    @staticmethod
    def slipped(seed, case, runs):
        """results for a slip of one own row at row 600 of the second stream, both streams with missing triggers"""
        for i in range(runs):
            rng = np.random.default_rng([seed, case, 1, i])
            yield beam_checks.sync(lose(streams(1200, [seed, case, 0, i]), 600, rng, *Synchronization.CASES[case]))[0]

    @staticmethod
    def matched_rows(rows, offset, size):
        """the first version of the tool: offsets counted in matched events, wrong if the first stream misses triggers"""
        place = np.arange(len(rows)) + offset
        ok = (place >= 0) & (place < len(rows))
        return np.where(ok, rows[np.clip(place, 0, len(rows) - 1)], -1)

    def test_offset_with_missing_triggers(self):
        def right(case, seed, runs):
            found = [out["repairs"] for out in self.slipped(seed, case, runs)]
            return sum(len(r) == 1 and r[0]["offset_rows"] == 1 and abs(r[0]["first"]["row"]["dut"] - 600) <= 3 for r in found)
        for case, missing in enumerate(self.CASES):
            with self.subTest(missing=missing):
                self.assertGreaterEqual(right(case, 20261328, 100), 99)
        with mock.patch.object(beam_checks, "shifted", self.matched_rows):
            self.assertLess(right(0, 5, 100), 99)

    def test_data_excluded_by_chance(self):
        def excluded(case, seed, runs):
            return sum(bool(out["excluded_segments"]) for out in self.slipped(seed, case, runs)) / runs
        runs, limit = (2000, 0.065) if SLOW else (200, 0.10)
        for case, missing in enumerate(self.CASES):
            with self.subTest(missing=missing):
                self.assertLessEqual(excluded(case, 20261349, runs), limit)
        with mock.patch.object(beam_checks.multiplicity, "adjust", lambda p, method: list(p)):
            self.assertGreater(excluded(0, 6, 200), 0.10)
        with mock.patch.object(beam_checks, "shifted", self.matched_rows):
            self.assertGreater(excluded(0, 5, 50), 0.10)

    @staticmethod
    def half_lost(rho, length, seed):
        rng = np.random.default_rng(seed)
        n = 20 * length
        x = rng.normal(size=n)
        y = rho * x + math.sqrt(1 - rho ** 2) * rng.normal(size=n)
        y[n // 2:] = rng.normal(size=n // 2)
        keys = list(range(n))
        return {"counter_bits": 16, "segment_length": length, "false_alarm_rate": 0.05, "streams": [
            {"name": "a", "trigger": keys, "observable": x.tolist()}, {"name": "b", "trigger": keys, "observable": y.tolist()}]}

    def test_reported_power(self):
        def rates(rho, length, code, runs=200):
            seen, told, refused = [], [], 0
            for i in range(runs):
                try:
                    out, warn = beam_checks.sync(self.half_lost(rho, length, [20261323, code, i]), repair=False)
                except beam_checks.Refused:
                    refused += 1
                    continue
                seen.append(sum(s >= 10 for s in out["flagged_segments"]) / 10)
                told.append(out["detection_power"])
                self.assertEqual(out["detection_power"] < 0.9, any("can be missed" in w for w in warn))
            return (np.mean(seen) if seen else 0, np.mean(told) if told else 1, refused / runs)
        for code, (rho, length) in enumerate(((0.4, 100), (0.5, 100), (0.4, 200))):
            with self.subTest(rho=rho, length=length):
                seen, told, _ = rates(rho, length, code)
                self.assertGreaterEqual(seen, told - 0.05)
        self.assertGreaterEqual(rates(0.3, 50, 9)[2], 0.95)

    def test_range_of_the_start(self):
        def inside(noise, seed, best_only=False, runs=100):
            n = 0
            for i in range(runs):
                rng = np.random.default_rng([seed, int(10 * noise), i])
                k = int(rng.integers(450, 900))
                doc = streams(1500, [seed, int(10 * noise), i, 1], noise=noise)
                y = doc["streams"][1]["observable"]
                doc["streams"][1]["observable"] = y[:k] + y[k - 1:-1]
                r = beam_checks.sync(doc)[0]["repairs"]
                if r:
                    lo, hi = [r[0]["from_event"]] * 2 if best_only else r[0]["from_event_range"]
                    n += lo <= k <= hi
            return n / runs
        for noise in (0.1, 0.5, 0.8):
            with self.subTest(noise=noise):
                self.assertGreaterEqual(inside(noise, 20261326), 0.90)
        self.assertLess(inside(0.8, 3, best_only=True, runs=60), 0.90)

    def test_lost_data_are_not_repaired(self):
        def rates(rho, length, code, runs):
            repaired, accepted, power, used = 0, 0.0, [], 0
            for i in range(runs):
                try:
                    out, _ = beam_checks.sync(self.half_lost(rho, length, [20261331, code, i]))
                except beam_checks.Refused:
                    continue
                used += 1
                repaired += bool(out["repairs"])
                accepted += 1 - sum(k >= 10 for k in out["excluded_segments"]) / 10
                power.append(out["detection_power"])
            return repaired / used, accepted / used, float(np.mean(power))
        runs, limit = (1000, 0.065) if SLOW else (100, 0.12)
        for code, (rho, length) in enumerate(((0.4, 100), (0.5, 100), (0.6, 100), (0.4, 200))):
            with self.subTest(rho=rho, length=length):
                repaired, accepted, power = rates(rho, length, code, runs)
                self.assertLessEqual(repaired, limit)
                self.assertLessEqual(accepted, 1 - power + 0.05)
        with mock.patch.object(beam_checks, "evidence_needed", lambda *a: -math.inf):  # the correlation test alone
            self.assertGreater(rates(0.4, 100, 9, 20)[0], 0.5)

    def test_slip_at_a_moderate_correlation(self):
        def right(rho, seed, runs):
            n = 0
            for i in range(runs):
                rng = np.random.default_rng([seed, int(100 * rho), 1, i])
                doc = lose(streams(1200, [seed, int(100 * rho), 0, i], noise=math.sqrt(1 / rho - 1)), 600, rng, 0.05, 0.05)
                offsets = {r["offset_rows"] for r in beam_checks.sync(doc)[0]["repairs"]}
                n += offsets == {1}
            return n
        for rho in (0.5, 0.6):
            with self.subTest(rho=rho):
                self.assertGreaterEqual(right(rho, 20261332, 100), 90)
        real = beam_checks.evidence_needed
        with mock.patch.object(beam_checks, "evidence_needed", lambda *a: 10 * real(*a)):
            self.assertLess(right(0.5, 5, 20), 18)

    def test_two_slips(self):
        n, seed = 0, 20261343
        for i in range(100):
            doc = streams(1500, [seed, i])
            y = doc["streams"][1]["observable"]
            doc["streams"][1]["observable"] = y[:600] + y[599:999] + y[998:-2]
            r = beam_checks.sync(doc)[0]["repairs"]
            n += [e["offset_rows"] for e in r] == [1, 2] and abs(r[0]["from_event"] - 600) <= 3 and abs(r[1]["from_event"] - 1000) <= 3
        self.assertGreaterEqual(n, 95)

    def test_places_and_counts_in_the_output(self):
        doc = streams(1200, 46)
        y = doc["streams"][1]["observable"]
        doc["streams"][1]["observable"] = y[:500] + y[499:799] + y[800:]  # one row too many, then one lost: slipped in between
        for key in ("trigger", "observable"):
            del doc["streams"][0][key][100:103], doc["streams"][1][key][1190:1195]
        out, warn = beam_checks.sync(doc)
        self.assertEqual(out["unmatched"], {"telescope": 5, "dut": 3})
        r, = out["repairs"]
        self.assertLessEqual(abs(r["first"]["row"]["dut"] - 500), 2)
        self.assertLessEqual(abs(r["last"]["row"]["dut"] - 799), 2)
        self.assertEqual(r["to_event"], r["last"]["event"] + 1)
        self.assertEqual(out["excluded_segments"], [])
        self.assertFalse(any("other order" in w for w in warn))

    def test_slip_of_the_first_stream(self):
        doc = streams(1200, 45)
        doc["streams"].reverse()
        doc = lose(doc, 600, np.random.default_rng(2), 0.05, 0.05)
        self.assertEqual(beam_checks.sync(doc)[0]["excluded_segments"], [])
        doc["streams"].reverse()
        out, warn = beam_checks.sync(doc)
        self.assertGreater(out["excluded_fraction"], 0.2)
        self.assertTrue(any("other order" in w for w in warn))

    def test_start_a_wrap_apart_and_time_check(self):
        doc = streams(1000, 41, start=250)  # 8 bits: the second stream starts after the wrap
        for key in ("trigger", "observable"):
            doc["streams"][1][key] = doc["streams"][1][key][10:]
        out, _ = beam_checks.sync(doc)
        self.assertEqual((out["matched_events"], out["flagged_segments"]), (990, []))
        doc = streams(600, 42)
        for s in doc["streams"]:
            s["timestamp"] = [10.0 * i for i in range(600)]
        doc["streams"][1]["timestamp"][300:] = [10.0 * i + 5 for i in range(300, 600)]
        self.assertTrue(any("300 events" in w for w in beam_checks.sync({**doc, "time_window": 1.0})[1]))
        self.assertFalse(any("differ in time" in w for w in beam_checks.sync({**doc, "time_window": 6.0})[1]))

    def test_negative_correlation(self):
        doc = lose(streams(1200, 43), 600, np.random.default_rng(1))
        doc["streams"][1]["observable"] = [-v for v in doc["streams"][1]["observable"]]
        out, _ = beam_checks.sync(doc)
        self.assertLess(out["reference_correlation"], -0.9)
        self.assertEqual((len(out["repairs"]), out["excluded_segments"]), (1, []))

    def test_a_narrowing_beam_gives_a_warning(self):
        def warned(last, runs):
            n = 0
            for i in range(runs):
                rng = np.random.default_rng([45, i])
                x = rng.normal(size=1000) * np.linspace(1, last, 1000)
                doc = streams(1000, 1)
                for s in doc["streams"]:
                    s["observable"] = (x + rng.normal(0, 0.1, 1000)).tolist()
                n += any("spread of the observable" in w for w in beam_checks.sync(doc, repair=False)[1])
            return n / runs
        self.assertGreaterEqual(warned(0.7, 40), 0.8)
        self.assertLessEqual(warned(1.0, 150), 0.08)


class IntegerSignals(unittest.TestCase):
    @staticmethod
    def doc(width, seed, slope=10.13):
        rng = np.random.default_rng(seed)
        return {"model": "linear", "resamples": 100, "groups": [
            {"Z": z, "signals": np.rint(rng.normal(slope * z ** 2, width, 1000)).astype(int).tolist()} for z in (1, 2, 4, 6, 8, 12)]}

    def test_adc_counts(self):
        runs, least = (100, 90) if SLOW else (20, 16)  # the registered count in the slow tier
        for width in (1, 3, 5):
            n = 0
            for i in range(runs):
                lo, hi = beam_checks.charge_scale(self.doc(width, [20261325, width, i]), seed=i)[0]["parameters"]["a"]["interval"]
                n += lo <= 10.13 <= hi
            self.assertGreaterEqual(n, least, width)
        self.assertTrue(any("coarse grid" in w for w in beam_checks.charge_scale(self.doc(3, 1), seed=1)[1]))
        with mock.patch.object(beam_checks, "signal_grid", lambda x: (0.0, True)), self.assertRaises(beam_checks.InputError):
            beam_checks.charge_scale(self.doc(1, 1), seed=1)

    def test_grid(self):
        grid = beam_checks.signal_grid
        self.assertEqual(grid([1, 1, 2, 2, 2, 3, 3, 4, 4, 4, 5, 5]), (1, True))
        step, usable = grid([0.1 * 3, 0.3, 0.3, 0.4, 0.4, 0.4, 0.4, 0.3, 0.5, 0.5, 0.6])
        self.assertAlmostEqual(step, 0.1, places=9)
        self.assertTrue(usable)
        self.assertEqual(grid([2.0] * 9), (0.0, True))
        fine = np.round(np.random.default_rng(1).normal(0, 1, 1000), 3)
        self.assertEqual(grid(fine), (0.0, True))  # a grid much finer than the error of the median
        self.assertEqual(grid([0, 0, 0.3, 0.3, 1, 1, 1.3, 1.3, 2, 2, 2.3, 2.3]), (0.0, False))
        self.assertEqual(grid([1, 1, 2, 2, 2, 2.001, 2.001, 3, 3, 3, 4, 4]), (0.0, False))  # step 0.001 fits, but fills nothing
        lumps = np.repeat(np.arange(10.0), 100) + np.random.default_rng(1).normal(0, 0.001, 1000)  # no value repeated
        self.assertEqual(grid(lumps), (0.0, False))

    @staticmethod
    def pedestals(width, close, seed, declared=False):
        rng = np.random.default_rng(seed)
        doc = {"model": "linear", "resamples": 100, "groups": []}
        for z in (1, 2, 4, 6, 8, 12):
            pedestal = rng.uniform(0, 0.011 if close else 1, 4)[rng.integers(0, 4, 1000)]
            doc["groups"].append({"Z": z, "signals": (np.rint(rng.normal(10.13 * z ** 2, width, 1000) + pedestal) - pedestal).tolist()})
        return {**doc, "signal_step": 1.0} if declared else doc

    def test_several_pedestals(self):
        def count(width, close, declared, runs, seed=20261334):
            wrong = refused = 0
            for i in range(runs):
                try:
                    lo, hi = beam_checks.charge_scale(self.pedestals(width, close, [seed, width, int(close), i], declared),
                                                      seed=i)[0]["parameters"]["a"]["interval"]
                    wrong += not lo <= 10.13 <= hi
                except beam_checks.Refused:
                    refused += 1
            return wrong, refused
        runs, most = (100, 12) if SLOW else (20, 5)
        for width in (3, 8):
            for close in (False, True):
                with self.subTest(width=width, close=close):
                    self.assertLessEqual(count(width, close, False, runs)[0], most)
                    wrong, refused = count(width, close, True, runs)
                    self.assertEqual(refused, 0)
                    self.assertLessEqual(wrong, most)
        with mock.patch.object(beam_checks, "signal_grid", lambda x: (0.0, True)):  # no smoothing, no refusal
            self.assertGreater(count(3, True, False, 20, seed=7)[0], 5)

    def test_one_odd_value(self):
        for width in (1, 3):
            doc = self.doc(width, [20261334, 99, width])
            clean = [g["u_peak"] for g in beam_checks.charge_scale(doc, seed=1)[0]["groups"]]
            for g in doc["groups"]:
                g["signals"][0] += 0.001
            odd = [g["u_peak"] for g in beam_checks.charge_scale(doc, seed=1)[0]["groups"]]
            for a, b in zip(clean, odd):
                self.assertTrue(1 / 1.5 < b / a < 1.5, (width, a, b))

    def test_integers_in_small_samples(self):
        runs, most, least = (100, 3, 84) if SLOW else (30, 2, 22)
        for width, n in ((2, 50), (20, 50), (30, 100), (100, 100), (3, 150), (1000, 300)):
            with self.subTest(width=width, events=n):
                covered = refused = 0
                for i in range(runs):
                    rng = np.random.default_rng([20261346, width, n, i])
                    doc = {"model": "linear", "resamples": 100, "groups": [
                        {"Z": z, "signals": np.rint(rng.normal(10.13 * z ** 2, width, n)).astype(int).tolist()} for z in (1, 2, 4, 6, 8, 12)]}
                    try:
                        lo, hi = beam_checks.charge_scale(doc, seed=i)[0]["parameters"]["a"]["interval"]
                        covered += lo <= 10.13 <= hi
                    except beam_checks.Refused:
                        refused += 1
                self.assertLessEqual(refused, most)
                self.assertGreaterEqual(covered, least)

    def test_continuous_signals_are_accepted(self):
        rng = np.random.default_rng(20261335)
        for name in ("normal", "gumbel", "laplace", "exponential"):
            for n in (50, 150, 1000):
                with self.subTest(shape=name, events=n):
                    self.assertLessEqual(sum(not beam_checks.signal_grid(getattr(rng, name)(size=n))[1] for _ in range(1000)), 2)

    def test_narrow_and_full_scale_signals(self):
        with self.assertRaises(beam_checks.Refused):
            beam_checks.charge_scale(self.doc(0.5, 3), seed=1)
        doc = self.doc(5, 4)
        self.assertFalse(any("full scale" in w for w in beam_checks.charge_scale(doc, seed=1)[1]))
        doc["groups"][3]["signals"] = [min(v, 370) for v in doc["groups"][3]["signals"]]
        self.assertTrue(any("Z = 6" in w and "full scale" in w for w in beam_checks.charge_scale(doc, seed=1)[1]))
        doc = {**self.doc(0.5, 3), "peak": "mean"}
        self.assertEqual(len(beam_checks.charge_scale(doc, seed=1)[0]["groups"]), 6)


class Efficiency(unittest.TestCase):
    def test_corners(self):
        out = beam_checks.efficiency_interval(290, 300, 20, 100, None, 0.95)
        (low, high), (p_low, p_high) = clopper_pearson(290, 300, 0.975), clopper_pearson(20, 100, 0.975)
        self.assertAlmostEqual(out["low"], (low - p_high) / (1 - p_high), places=12)
        self.assertAlmostEqual(out["high"], (high - p_low) / (1 - p_low), places=12)

    def test_coverage_with_few_off_track_windows(self):
        def coverage(known, seed=20261327, toys=10000):
            rng, eff, p = np.random.default_rng(seed), 0.95, 0.2
            k, m = rng.binomial(300, eff + (1 - eff) * p, toys).tolist(), rng.binomial(100, p, toys).tolist()
            hit = 0
            for ki, mi in zip(k, m):
                e = beam_checks.efficiency_interval(ki, 300, mi, 100, mi / 100 if known else None, 0.95)
                hit += e["low"] <= eff <= e["high"]
            return hit / toys
        self.assertGreaterEqual(coverage(False), 0.94)
        self.assertLess(coverage(True), coverage(False) - 0.01)

    def test_more_off_track_windows_than_events(self):
        doc = {"on_track_hits": 980, "on_track_windows": 1000, "off_track_hits": 500, "off_track_windows": 50000,
               "confidence_level": 0.95}
        self.assertTrue(any("clustered" in w for w in beam_checks.efficiency(doc)[1]))


if __name__ == "__main__":
    unittest.main()
