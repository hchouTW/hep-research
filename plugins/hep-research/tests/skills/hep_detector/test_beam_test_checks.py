"""beam_test_checks.py. Oracles: hand-derived closed forms (straight-line fit without material, two planes around a
scattering device, exact momentum scan, zero-failure counts 299 and 2995), independent simulation of tracks with
scattering, mapped Clopper-Pearson intervals, and seeded toys whose thresholds were registered before the tool was
written. Each negative control has a mutation test that breaks the logic and must fail the same check. The full toy
counts of the slowest check run with HEP_SLOW_TESTS=1. All inputs are SYNTHETIC."""
import contextlib
import copy
import importlib.util
import io
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import stats

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-detector" / "scripts"
SCRIPT = SCRIPTS / "beam_test_checks.py"
ASSET = PLUGIN / "skills" / "hep-detector" / "assets" / "beam-test-checks.example.json"
sys.path.insert(0, str(PLUGIN))
from core.stats.tail_estimation import clopper_pearson  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


beam_checks = load("beam_test_checks")


def cli(command, doc, *extra):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "input.json"
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", str(SCRIPT), command, "--input", str(path), *extra],
                           capture_output=True, text=True, timeout=300)
    return p.returncode, json.loads(p.stdout)


def telescope(material=0.001, dut_material=0.005, momentum=3.0):
    """six planes, 3 um, around a device at 400 mm"""
    return {"momentum_gev": momentum, "beta": 1.0,
            "planes": [{"z_mm": z, "resolution_um": 3.0, "x_over_x0": material} for z in (0, 150, 300, 500, 650, 800)],
            "dut": {"z_mm": 400, "x_over_x0": dut_material, "resolution_um": 8.0}}


def simulate(doc, n, rng, dut_resolution=8.0):
    """independent track simulation: kinks at every element, straight-line fit without the device; residual (um)"""
    items = sorted(doc["planes"] + [doc["dut"]], key=lambda e: e["z_mm"])
    total = sum(e["x_over_x0"] for e in items)
    log = 1 + 0.038 * math.log(total)
    x, slope, z0 = np.zeros(n), np.zeros(n), items[0]["z_mm"]
    hits, zs, truth = [], [], None
    for e in items:
        x = x + slope * (e["z_mm"] - z0) * 1000.0
        z0 = e["z_mm"]
        if e is doc["dut"]:
            truth = x.copy()
        else:
            hits.append(x + rng.normal(0, e["resolution_um"], n))
            zs.append(e["z_mm"])
        slope = slope + rng.normal(0, 0.0136 / doc["momentum_gev"] * math.sqrt(e["x_over_x0"]) * log, n)
    a = np.vander(np.array(zs, float), 2)
    coef = np.linalg.lstsq(a, np.array(hits), rcond=None)[0]
    return truth + rng.normal(0, dut_resolution, n) - (coef[0] * doc["dut"]["z_mm"] + coef[1])


class Pointing(unittest.TestCase):
    def test_no_material_gives_the_straight_line_result(self):
        doc = telescope(0.0, 0.0)
        z = np.array([p["z_mm"] for p in doc["planes"]], float)
        want = 3.0 * math.sqrt(1 / 6 + (400 - z.mean()) ** 2 / ((z - z.mean()) ** 2).sum())
        out, _ = beam_checks.pointing(doc)
        self.assertAlmostEqual(out["sigma_point_um"], want, places=9)
        self.assertAlmostEqual(out["unbiased_residual_um"], math.hypot(8.0, want), places=9)
        # biased: sigma_res^2 = sigma_DUT^2 - sigma_point,incl^2 for the correctly weighted fit
        w = np.array([1 / 9.0] * 6 + [1 / 64.0])
        zz = np.append(z, 400.0)
        a = np.vander(zz - 400.0, 2)
        incl = np.linalg.inv(a.T @ (w[:, None] * a))[1, 1]
        self.assertAlmostEqual(out["biased_residual_um"], math.sqrt(64.0 - incl), places=9)

    def test_two_planes_around_a_scattering_device(self):
        # planes at -L and +L, all material in the device: sigma^2 = sigma_hit^2/2 + (theta L/2)^2
        L, x = 200.0, 0.02
        doc = {"momentum_gev": 2.0, "beta": 1.0,
               "planes": [{"z_mm": s * L, "resolution_um": 4.0, "x_over_x0": 0.0} for s in (-1, 1)],
               "dut": {"z_mm": 0.0, "x_over_x0": x, "resolution_um": 10.0}}
        theta = 0.0136 / 2.0 * math.sqrt(x) * (1 + 0.038 * math.log(x))
        out, _ = beam_checks.pointing(doc)
        self.assertAlmostEqual(out["sigma_point_um"], math.sqrt(8.0 + (theta * L * 1000 / 2) ** 2), places=9)

    def test_angle_agrees_with_multiple_scattering(self):
        ms = load("multiple_scattering")
        for p, beta, x, z in ((3.0, 1.0, 0.011, 1), (0.8, 0.9, 0.03, 1), (20.0, 0.99, 0.2, 6)):
            self.assertAlmostEqual(beam_checks.highland(p, beta, x, z) / ms.highland_angle(p / z, x, beta, z), 1.0, places=12)

    def test_validity_flags(self):
        out, warn = beam_checks.pointing(telescope(1e-6, 1e-6))
        self.assertFalse(out["highland_validity"]["inside"])
        self.assertTrue(any("Highland" in w for w in warn))
        _, warn = beam_checks.pointing(telescope(0.01, 0.5, momentum=0.05))
        self.assertTrue(any("small-angle" in w for w in warn))
        self.assertTrue(beam_checks.pointing(telescope())[0]["highland_validity"]["inside"])

    def test_registered_simulation_and_recovery_of_the_device_resolution(self):
        doc, n = telescope(), 20000
        res = simulate(doc, n, np.random.default_rng(20261308))
        width = float(np.std(res, ddof=1))
        err = width / math.sqrt(2 * (n - 1))

        def check():
            out, _ = beam_checks.pointing(doc)
            self.assertLess(abs(out["unbiased_residual_um"] - width), 3.5 * err)
            est, _ = beam_checks.dut_resolution({"sigma_residual": width, "u_residual": err,
                                        "sigma_point": out["sigma_point_um"], "u_point": 0.0})
            self.assertLess(abs(est["sigma"] - 8.0), 3.5 * est["u_sigma"])
        check()
        with mock.patch.object(beam_checks, "highland", lambda *a: 0.0), self.assertRaises(AssertionError):
            check()

    def test_bad_layouts(self):
        doc = telescope()
        for change in ({"momentum_gev": 0}, {"planes": doc["planes"][:1]}, {"beta": 1.2},
                       {"planes": [doc["planes"][0], doc["planes"][0]]}):
            with self.subTest(change=str(change)[:40]), self.assertRaises(beam_checks.InputError):
                beam_checks.pointing({**doc, **change})


class MomentumScan(unittest.TestCase):
    @staticmethod
    def scan(a, b, momenta=(1.0, 2.0, 3.0, 5.0)):
        return {"points": [{"momentum_gev": p, "beta": 1.0, "sigma": math.sqrt(a + b / p ** 2), "u_sigma": 0.05}
                           for p in momenta]}

    def test_exact_input(self):
        out, _ = beam_checks.momentum_scan(self.scan(20.0, 300.0))
        self.assertAlmostEqual(out["A"], 20.0, places=8)
        self.assertAlmostEqual(out["B"], 300.0, places=7)
        self.assertGreater(out["p_value"], 0.999)

    def test_too_few_momenta_and_negative_terms(self):
        with self.assertRaises(beam_checks.InputError):
            beam_checks.momentum_scan(self.scan(20.0, 300.0, (1.0, 2.0, 2.0)))
        out, warn = beam_checks.momentum_scan(self.scan(-2.0, 300.0))
        self.assertLess(out["A"], 0)
        self.assertEqual(out["flags"], ["A_negative"])
        self.assertTrue(any("negative" in w for w in warn))
        self.assertEqual(beam_checks.momentum_scan(self.scan(400.0, -300.0))[0]["flags"], ["B_negative"])

    def test_slow_particles_are_flagged(self):
        doc = self.scan(20.0, 300.0)
        doc["points"][0].update(momentum_gev=0.3, beta=0.6)
        self.assertTrue(any("beta" in w for w in beam_checks.momentum_scan(doc)[1]))


class BeamSpread(unittest.TestCase):
    def test_exact_arithmetic_and_propagation(self):
        out, warn = beam_checks.beam_spread({"sigma_measured": 5.0, "u_measured": 0.1, "sigma_beam": 3.0, "u_beam": 0.2,
                                    "gaussian": True})
        self.assertAlmostEqual(out["sigma"], 4.0, places=12)
        ud = math.hypot(2 * 5 * 0.1, 2 * 3 * 0.2)
        self.assertAlmostEqual(out["u_sigma"], ud / 8.0, places=12)
        self.assertAlmostEqual(out["upper_limit_sigma"], math.sqrt(16 + math.hypot(
            (5 / (1 - 1.6448536269514722 * 0.02)) ** 2 - 25, 9 - (3 / (1 + 1.6448536269514722 * 0.2 / 3)) ** 2)), places=9)
        self.assertEqual(warn, [])

    def test_warnings_and_limit_only(self):
        out, warn = beam_checks.beam_spread({"sigma_measured": 5.0, "u_measured": 0.1, "sigma_beam": 4.0, "u_beam": 0.1,
                                    "gaussian": False})
        self.assertTrue(any("fraction" in w for w in warn) and any("folded" in w for w in warn))
        rc, out = cli("beam-spread", {"sigma_measured": 3.0, "u_measured": 0.1, "sigma_beam": 3.1, "u_beam": 0.1,
                                      "gaussian": True})
        self.assertEqual((rc, out["status"], out["result_kind"], out["sigma"]), (0, "ok", "upper_limit", None))
        out, _ = beam_checks.beam_spread({"sigma_measured": 3.0, "u_measured": 0.01, "sigma_beam": 4.0, "u_beam": 0.01,
                                 "gaussian": True})
        self.assertEqual((out["upper_limit_sigma"], out["at_boundary"]), (0.0, True))

    def test_registered_coverage_of_the_limit(self):
        def coverage(drop_beam=False):
            rng, low = np.random.default_rng(20261302), 1.0
            for det2 in (0.0, 0.01, 0.05, 0.25, 1.0):
                total = math.sqrt(1 + det2)
                m, b = rng.normal(total, 0.01 * total, 10000), rng.normal(1.0, 0.01, 10000)
                ok = [beam_checks.subtract(mi, 0.01 * total, bi, 0.0 if drop_beam else 0.01, 0.95)["upper_limit_squared"] >= det2
                      for mi, bi in zip(m.tolist(), b.tolist())]
                low = min(low, sum(ok) / 10000)
            return low
        self.assertGreaterEqual(coverage(), 0.940)
        self.assertLess(coverage(drop_beam=True), 0.940)


def streams(n, seed, shape="gauss", noise=0.1, bits=8, start=200):
    rng = np.random.default_rng(seed)
    x = {"gauss": rng.normal, "laplace": rng.laplace, "uniform": lambda size: rng.uniform(-1.7, 1.7, size)}[shape](size=n)
    keys = [(start + i) % 2 ** bits for i in range(n)]
    return {"counter_bits": bits, "segment_length": 100, "false_alarm_rate": 0.05,
            "streams": [{"name": "telescope", "trigger": keys, "observable": (x + rng.normal(0, noise, n)).tolist()},
                        {"name": "dut", "trigger": list(keys), "observable": (x + rng.normal(0, noise, n)).tolist()}]}


def slip(doc, k, offset=1):
    """from event k on, the second stream's data belong to the event `offset` rows earlier (keys stay consecutive)"""
    y = doc["streams"][1]["observable"]
    doc["streams"][1]["observable"] = y[:k] + y[k - offset:len(y) - offset]
    return doc


class Synchronization(unittest.TestCase):
    def test_identical_streams_through_wraps(self):
        def check():
            doc = streams(1000, 1)
            doc["streams"][1]["observable"] = list(doc["streams"][0]["observable"])
            out, _ = beam_checks.sync(doc)
            self.assertEqual((out["matched_events"], out["flagged_segments"], out["excluded_fraction"]), (1000, [], 0.0))
        check()
        real = beam_checks.match
        with mock.patch.object(beam_checks, "match", lambda a, b: [(i, j) for (i, _), (_, j) in zip(real(a, b), real(a, b)[1:])]):
            with self.assertRaises((AssertionError, beam_checks.Refused)):
                check()

    def test_missing_triggers_are_matched_by_key(self):
        doc = streams(1000, 2)
        for key in ("trigger", "observable"):
            doc["streams"][1][key] = [v for i, v in enumerate(doc["streams"][1][key]) if i % 7]
        out, _ = beam_checks.sync(doc)
        self.assertEqual(out["matched_events"], len(doc["streams"][1]["trigger"]))
        self.assertEqual(out["flagged_segments"], [])

    def test_timestamps(self):
        doc = streams(600, 3)
        for s, shift in zip(doc["streams"], (0.0, 0.2)):
            del s["trigger"]
            s["timestamp"] = [10.0 * i + shift for i in range(600)]
        doc.pop("counter_bits")
        doc["time_window"] = 1.0
        out, _ = beam_checks.sync(doc)
        self.assertEqual((out["matched_events"], out["flagged_segments"]), (600, []))

    @staticmethod
    def false_alarms(shape, code, runs):
        return sum(bool(beam_checks.sync(streams(1000, [20261315, code, i], shape), repair=False)[0]["flagged_segments"])
                   for i in range(runs)) / runs

    def test_registered_false_alarm_rate(self):
        runs, limit = (2000, 0.065) if SLOW else (500, 0.085)  # the registered count in the slow tier
        for code, shape in enumerate(("gauss", "uniform", "laplace")):
            with self.subTest(shape=shape):
                self.assertLessEqual(self.false_alarms(shape, code, runs), limit)
        with mock.patch.object(beam_checks.multiplicity, "adjust", lambda p, method: list(p)):
            self.assertGreater(self.false_alarms("gauss", 5, 300), 0.065)
        # the Gaussian variance of Fisher's z on normal scores of a uniform observable: the first version of the tool
        with mock.patch.object(beam_checks, "z_variance", lambda a, b: 1.0), mock.patch.object(beam_checks, "_clipped", beam_checks._scores):
            self.assertGreater(self.false_alarms("uniform", 6, 300), 0.065)

    def test_registered_location_of_an_offset(self):
        def good(runs):
            rng, n = random.Random(20261306), 0
            for i in range(runs):
                k = rng.randrange(350, 900)
                out, _ = beam_checks.sync(slip(streams(1200, [20261306, i]), k))
                r = out["repairs"]
                n += len(r) == 1 and r[0]["offset_rows"] == 1 and abs(r[0]["from_event"] - k) <= 2
            return n
        self.assertGreaterEqual(good(100), 95)
        real = beam_checks.shifted
        with mock.patch.object(beam_checks, "shifted", lambda rows, o, size: real(rows, -o, size)):
            self.assertLess(good(10), 9)

    def test_repaired_or_excluded(self):
        out, _ = beam_checks.sync(slip(streams(1200, 11), 500))
        self.assertEqual(out["excluded_segments"], [])
        doc = streams(1200, 12)
        rng = np.random.default_rng(5)
        doc["streams"][1]["observable"][700:900] = rng.normal(size=200).tolist()
        out, warn = beam_checks.sync(doc)
        self.assertEqual(out["excluded_segments"], [7, 8])
        self.assertAlmostEqual(out["excluded_fraction"], 200 / 1200)
        self.assertTrue(warn)

    def test_bad_keys_and_uncorrelated_observables(self):
        doc = streams(1000, 4)
        doc["streams"][1]["trigger"][50] = doc["streams"][1]["trigger"][49]
        self.assertEqual(cli("sync", doc)[0], 2)
        doc = streams(1000, 4)
        doc["streams"][1]["trigger"][50] = doc["streams"][1]["trigger"][47]
        with self.assertRaises(beam_checks.InputError):
            beam_checks.sync(doc)
        doc = streams(1000, 4)
        doc["streams"][1]["observable"] = np.random.default_rng(9).normal(size=1000).tolist()
        rc, out = cli("sync", doc)
        self.assertEqual((rc, out["status"]), (1, "refused"))


def charge_doc(c, seed, n=150, charges=(1, 2, 4, 6, 8, 12, 16), model="quenching"):
    rng = np.random.default_rng(seed)
    return {"model": model, "resamples": 200, "groups": [
        {"Z": z, "signals": (10 * z * z / (1 + c * z * z) * (1 + rng.normal(0, 0.08, n))).tolist()} for z in charges]}


def refused_and_covered(docs):
    """runs refused, and runs whose slope interval holds the truth"""
    refused = covered = 0
    for i, doc in enumerate(docs):
        try:
            lo, hi = beam_checks.charge_scale(doc, seed=i)[0]["parameters"]["a"]["interval"]
            covered += lo <= 10.13 <= hi
        except beam_checks.Refused:
            refused += 1
    return refused, covered


class ChargeScale(unittest.TestCase):
    def test_linear_data(self):
        out, _ = beam_checks.charge_scale(charge_doc(0.0, 21), seed=1)
        lo, hi = out["parameters"]["c"]["interval"]
        self.assertTrue(lo <= 0 <= hi)
        out, _ = beam_checks.charge_scale(charge_doc(0.0, 21, model="linear"), seed=1)
        lo, hi = out["parameters"]["a"]["interval"]
        self.assertTrue(lo <= 10 <= hi)

    def test_registered_recovery_and_the_wrong_model(self):
        for c in (0.0, 0.002):
            n = 0
            for i in range(200):
                doc = charge_doc(c, [20261304, i, int(c > 0)])
                doc["resamples"] = 60
                lo, hi = beam_checks.charge_scale(doc, seed=i)[0]["parameters"]["c"]["interval"]
                n += lo <= c <= hi
            self.assertGreaterEqual(n, 180, c)
        self.assertLess(beam_checks.charge_scale(charge_doc(0.002, 3, model="linear"), seed=1)[0]["p_value"], 1e-3)

    def test_registered_bootstrap_coverage(self):
        toys, tol = (2000, (0.03, 0.04)) if SLOW else (200, (0.08, 0.13))
        truth = {"gauss": 0.0, "gumbel": -math.log(math.log(2.0))}
        for k, shape in enumerate(truth):
            rng, hit, half = np.random.default_rng([20261303, k]), [0, 0], 0
            for i in range(toys):
                x = (rng.normal(size=150) if shape == "gauss" else rng.gumbel(size=150)).tolist()
                est, reps = beam_checks.peak(x, "median", 300, random.Random(i))
                for j, cl in enumerate((0.95, 0.6827)):
                    lo, hi = beam_checks.resample.percentile_interval(reps, cl)
                    hit[j] += lo <= truth[shape] <= hi
                    if j == 0:
                        half += est - (est - lo) / 2 <= truth[shape] <= est + (hi - est) / 2
            self.assertGreaterEqual(hit[0] / toys, 0.95 - tol[0], shape)
            self.assertGreaterEqual(hit[1] / toys, 0.6827 - tol[1], shape)
            self.assertLess(half / toys, 0.95 - tol[0], shape)

    def test_limits_of_the_model(self):
        for charges in ((1, 2), ()):
            with self.assertRaises(beam_checks.InputError):
                beam_checks.charge_scale(charge_doc(0.0, 1, charges=charges), seed=1)
        doc = charge_doc(0.0, 1)
        doc["evaluate_z"] = [10]
        self.assertAlmostEqual(beam_checks.charge_scale(doc, seed=1)[0]["evaluated"][0]["signal"] / 1000, 1.0, delta=0.05)
        doc["evaluate_z"] = [26]
        rc, out = cli("charge-scale", doc)
        self.assertEqual((rc, out["status"]), (1, "refused"))

    def test_long_tails(self):
        runs, most, least = (100, 3, 88) if SLOW else (20, 1, 15)
        for code, (shape, scale) in enumerate(((stats.landau, 5), (stats.moyal, 4))):
            def doc(i):
                rng = np.random.default_rng([20261397, code, i])
                return {"model": "linear", "resamples": 100, "signal_step": 1.0, "groups": [
                    {"Z": z, "signals": np.rint(10.13 * z ** 2 + scale * (shape.rvs(size=1000, random_state=rng) - shape.median())).tolist()}
                    for z in (1, 2, 4, 6, 8, 12)]}
            with self.subTest(shape=shape.name):
                refused, covered = refused_and_covered(doc(i) for i in range(runs))
                self.assertLessEqual(refused, most)
                self.assertGreaterEqual(covered, least)


class Plan(unittest.TestCase):
    def test_zero_failure_counts(self):
        for eff0, want in ((0.99, 299), (0.999, 2995)):
            n = beam_checks.zero_failure_count(eff0, 0.05)
            self.assertEqual(n, want)
            self.assertTrue(eff0 ** n <= 0.05 < eff0 ** (n - 1))

    def test_registered_probability_and_the_normal_approximation(self):
        def fraction(n, eff, delta, rng):
            ks, counts = np.unique(rng.binomial(n, eff, 10000), return_counts=True)
            ok = [(lambda lo, hi: (hi - lo) / 2 <= delta)(*clopper_pearson(int(k), n, 0.6827)) for k in ks]
            return float(counts[ok].sum()) / 10000
        rng = np.random.default_rng(20261307)
        for eff, delta, limit in ((0.9, 0.02, 2000), (0.99, 0.004, 4000), (0.999, 0.0005, 12000)):
            n = beam_checks.tracks_for_half_width(eff, delta, 0.6827, 0.9, limit)
            self.assertGreaterEqual(fraction(n, eff, delta, rng), 0.89, (eff, n))
        self.assertLess(fraction(math.ceil(eff * (1 - eff) / delta ** 2), eff, delta, rng), 0.89)

    def test_triggers_and_unreachable_target(self):
        doc = {"efficiency": 0.99, "half_width": 0.004, "confidence_level": 0.6827, "probability": 0.9,
               "search_limit": 5000, "fractions": {"region": 0.2, "track_quality": 0.5, "live": 0.8}}
        out, _ = beam_checks.plan(doc)
        self.assertEqual(out["triggers"], math.ceil(out["tracks"] / 0.08))
        rc, out = cli("plan", {**doc, "search_limit": 100})
        self.assertEqual((rc, out["status"]), (1, "refused"))


class Efficiency(unittest.TestCase):
    def test_registered_coverage(self):
        rng = np.random.default_rng(20261301)
        for cl, tol in ((0.95, 0.010), (0.6827, 0.015)):
            for eff in (0.99, 0.999, 1.0):
                k = rng.binomial(3000, eff + (1 - eff) * 0.01, 10000)
                m = rng.binomial(3000, 0.01, 10000)
                n = 0
                for ki, mi in zip(k.tolist(), m.tolist()):
                    r = beam_checks.efficiency_interval(ki, 3000, mi, 3000, None, cl)
                    n += r["low"] <= eff <= r["high"]
                self.assertGreaterEqual(n / 10000, cl - tol, (cl, eff))

    def test_central_value_is_unbiased_and_plain_subtraction_is_not(self):
        rng, eff, p, n = np.random.default_rng(31), 0.98, 0.05, 2000
        ks = rng.binomial(n, eff + (1 - eff) * p, 4000)
        ms = rng.binomial(n, p, 4000)

        def mean():
            v = [beam_checks.corrected(k / n, m / n) for k, m in zip(ks.tolist(), ms.tolist())]
            return float(np.mean(v)), float(np.std(v)) / math.sqrt(4000)
        got, err = mean()
        self.assertLess(abs(got - eff), 4 * err)
        with mock.patch.object(beam_checks, "corrected", lambda e, q: e - q):
            got, err = mean()
        self.assertAlmostEqual(got - eff, -eff * p, delta=4 * err)

    def test_known_p_maps_the_clopper_pearson_interval(self):
        r = beam_checks.efficiency_interval(2990, 3000, None, None, 0.01, 0.95)
        lo, hi = clopper_pearson(2990, 3000, 0.95)
        self.assertAlmostEqual(r["low"], (lo - 0.01) / 0.99, places=12)
        self.assertAlmostEqual(r["high"], (hi - 0.01) / 0.99, places=12)

    def test_edges(self):
        base = {"on_track_hits": 3000, "on_track_windows": 3000, "off_track_hits": 30, "off_track_windows": 3000,
                "confidence_level": 0.95}
        rc, out = cli("efficiency", base)
        self.assertEqual((rc, out["efficiency"], out["high"], out["at_boundary"]), (0, 1.0, 1.0, ["high"]))
        self.assertLess(out["low"], 1.0)
        for change, want in (({"off_track_windows": 0, "off_track_hits": 0}, 2), ({"on_track_hits": 3001}, 2),
                             ({"off_track_hits": 3001}, 2), ({"off_track_hits": 3000}, 1), ({"clustered": True}, 1)):
            with self.subTest(change=change):
                self.assertEqual(cli("efficiency", {**base, **change})[0], want)


class CommandLine(unittest.TestCase):
    def test_example_runs_every_command(self):
        doc = json.loads(ASSET.read_text(encoding="utf-8"))
        for command in ("pointing", "momentum-scan", "dut-resolution", "beam-spread", "sync", "charge-scale", "plan",
                        "efficiency"):
            with self.subTest(command=command):
                p = subprocess.run([sys.executable, "-B", str(SCRIPT), command, "--input", str(ASSET), "--status",
                                    "synthetic"], capture_output=True, text=True, timeout=300)
                out = json.loads(p.stdout)
                self.assertEqual((p.returncode, out["status"], out["status_label"]), (0, "ok", "synthetic"), out)
                self.assertIn(command, doc)
                self.assertIn("defaults_used", out)

    def test_bad_input(self):
        for text in ("{", "[]", "{}", '{"sigma_measured": "x"}', '{"sigma_measured": NaN}'):
            for command in ("beam-spread", "sync", "plan", "efficiency", "pointing"):
                with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as printed:
                    path = Path(d) / "input.json"
                    path.write_text(text, encoding="utf-8")
                    rc = beam_checks.main([command, "--input", str(path)])
                self.assertEqual((rc, json.loads(printed.getvalue())["status"]), (2, "rejected"), (command, text))

    def test_values_outside_the_numerical_range(self):
        example = json.loads(ASSET.read_text(encoding="utf-8"))
        cases = [("beam-spread", ("sigma_beam",), 1e308), ("beam-spread", ("u_measured",), 1e308),
                 ("dut-resolution", ("sigma_point",), 1e308), ("pointing", ("dut", "z_mm"), 1e308),
                 ("pointing", ("momentum_gev",), 1e-308), ("momentum-scan", ("points", 0, "u_sigma"), 1e-308),
                 ("plan", ("fractions", "live"), 1e-308), ("efficiency", ("on_track_windows",), 10 ** 400),
                 ("sync", ("counter_bits",), 10 ** 400), ("charge-scale", ("groups", 0, "Z"), 1e308)]
        for command, keys, value in cases:
            doc = copy.deepcopy(example[command])
            place = doc
            for key in keys[:-1]:
                place = place[key]
            place[keys[-1]] = value
            with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as printed:
                path = Path(d) / "input.json"
                path.write_text(json.dumps(doc), encoding="utf-8")
                rc = beam_checks.main([command, "--input", str(path)])
            out = json.loads(printed.getvalue(), parse_constant=self.fail)
            want = (1, "refused") if keys == ("u_measured",) else (2, "rejected")  # a width without a usable limit
            self.assertEqual((rc, out["status"]), want, (command, keys, out))
            self.assertIn("error", out)

    def test_help_isolated(self):
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), "--help"], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0)
        self.assertIn("Run:", p.stdout)


if __name__ == "__main__":
    unittest.main()
