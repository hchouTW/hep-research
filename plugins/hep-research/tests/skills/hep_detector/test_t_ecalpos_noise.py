"""T-ECALPOS: calorimeter_cluster_shapes.py noise-check, random-trigger events against the conditions sigma_noise.

Samples are Gaussian cell readings from seeded random.Random generators, in two regions. The Clopper-Pearson interval is
recomputed here from the binomial sum (math.lgamma) and bisection for S and N, never from the script or core; the Gaussian reference
2 [1 - Phi(T)] from math.erf. Fixed before the first run: RMS tolerance 0.10 (relative), thresholds S = 3, N = 2, P = 1 in
noise units, CL 0.999 for the passing case (six rate checks), minimum expected count 10.

Negative controls: a stale sigma_noise (the generated RMS 20% above the conditions value) must give failed; a sample with
non-Gaussian tails (0.2% of readings at 4 sigma), whose RMS still passes, must fail the rate check; a threshold whose expected
count is below the minimum gives inconclusive, never passed; a reference with the tested sample's id is refused (exit 2).
"""
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "hep-detector" / "scripts" / "calorimeter_cluster_shapes.py"
REGIONS = [("barrel", 0.010)] * 30 + [("endcap", 0.020)] * 20
TOLERANCE, S, N, P, CL, MIN_EXPECTED = 0.10, 3.0, 2.0, 1.0, 0.999, 10


def run(args, timeout=300):
    res = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True, timeout=timeout)
    return res.returncode, (json.loads(res.stdout) if res.stdout.strip() else None), res.stderr


def sample(sample_id, seed, events, scale=1.0, tail=0.0, regions=REGIONS):
    """Readings N(0, scale * sigma); a fraction `tail` replaced by +-4 sigma (sign random). Conditions sigma listed unscaled."""
    rng = random.Random(seed)
    rows = []
    for _ in range(events):
        row = []
        for _, sigma in regions:
            if tail and rng.random() < tail:
                row.append(4.0 * sigma * (1 if rng.random() < 0.5 else -1))
            else:
                row.append(rng.gauss(0.0, scale * sigma))
        rows.append(row)
    return {"format": "calo-random-trigger/1", "sample_id": sample_id, "energy_unit": "GeV",
            "cells": [{"id": f"c{j}", "region": r, "sigma_noise": s} for j, (r, s) in enumerate(regions)], "events": rows}


def binom_cdf(k, n, p):
    """P(X <= k) for X ~ Binomial(n, p), summed in log space."""
    if p <= 0:
        return 1.0
    if p >= 1:
        return 1.0 if k >= n else 0.0
    lp, lq = math.log(p), math.log1p(-p)
    return sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq)
               for i in range(0, k + 1))


def cp_interval(k, n, cl):
    a = (1 - cl) / 2

    def bisect(f):
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if f(mid):
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
    lower = 0.0 if k == 0 else bisect(lambda p: 1 - binom_cdf(k - 1, n, p) < a)     # P(X >= k | p) = a/2
    upper = 1.0 if k == n else bisect(lambda p: binom_cdf(k, n, p) > a)             # P(X <= k | p) = a/2
    return lower, upper


class NoiseCheck(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(self.scratch.cleanup)

    def write(self, payload):
        p = Path(self.scratch.name) / f"{payload['sample_id']}.json"
        p.write_text(json.dumps(payload), encoding="utf-8")
        return str(p)

    def check(self, rt, ref, *extra, s=S, n=N, p=P, cl=CL, code=None):
        rc, out, err = run(["noise-check", "--random-trigger", self.write(rt), "--reference", self.write(ref),
                            "--seed-threshold", str(s), "--growth-threshold", str(n), "--boundary-threshold", str(p),
                            "--rms-tolerance", str(TOLERANCE), "--cl", str(cl), "--min-expected", str(MIN_EXPECTED),
                            "--status", "synthetic", *extra])
        if code is not None:
            self.assertEqual(rc, code, f"{out} {err[-300:]}")
        return out

    def test_matching_sigma_passes_and_intervals_match_the_oracle(self):
        rt, ref = sample("rt-1", 101, 2000), sample("ref-1", 202, 2000)
        out = self.check(rt, ref, code=0)
        self.assertEqual(out["check_status"], "passed")
        self.assertEqual(out["status"], "passed")
        self.assertEqual(out["status_label"], "synthetic")
        for region in out["regions"]:
            self.assertEqual(region["rms_check"], "passed")
            idx = [j for j, (r, _) in enumerate(REGIONS) if r == region["region"]]
            for row in region["rates"]:
                if row["threshold"] == "P":      # tens of thousands of counts: too slow for this summed oracle
                    continue
                t = row["value"]
                k_rt = sum(1 for ev in rt["events"] for j in idx if abs(ev[j]) / REGIONS[j][1] > t)
                k_ref = sum(1 for ev in ref["events"] for j in idx if abs(ev[j]) / REGIONS[j][1] > t)
                self.assertEqual((row["count"], row["reference_count"]), (k_rt, k_ref))
                lo, hi = cp_interval(k_rt, k_rt + k_ref, CL)
                scale = row["reference_trials"] / row["trials"]
                self.assertAlmostEqual(row["rate_ratio_interval"][0], lo / (1 - lo) * scale, places=6)
                self.assertAlmostEqual(row["rate_ratio_interval"][1], hi / (1 - hi) * scale, places=6)
                share = row["trials"] / (row["trials"] + row["reference_trials"])
                self.assertEqual(row["check_status"], "passed" if lo <= share <= hi else "failed")
                self.assertNotIn("gaussian_rate", row)

    def test_stale_sigma_noise_fails(self):
        # the generated noise is 20% above the conditions sigma_noise; the reference comes from the same noise
        out = self.check(sample("rt-stale", 303, 2000, scale=1.2), sample("ref-stale", 404, 2000, scale=1.2), code=1)
        self.assertEqual(out["check_status"], "failed")
        for region in out["regions"]:
            self.assertEqual(region["rms_check"], "failed")
            self.assertGreater(region["worst_relative_deviation"], TOLERANCE)

    def test_non_gaussian_tails_fail_the_rate_check(self):
        out = self.check(sample("rt-tail", 505, 2000, tail=0.002), sample("ref-gauss", 606, 2000), code=1)
        self.assertEqual(out["check_status"], "failed")
        for region in out["regions"]:
            self.assertEqual(region["rms_check"], "passed")
            self.assertEqual([r["check_status"] for r in region["rates"] if r["threshold"] == "S"], ["failed"])

    def test_low_expected_count_is_inconclusive(self):
        out = self.check(sample("rt-small", 707, 2000), sample("ref-small", 808, 2000), s=4.5, code=0)
        self.assertEqual(out["check_status"], "inconclusive")
        for region in out["regions"]:
            row = [r for r in region["rates"] if r["threshold"] == "S"][0]
            self.assertEqual(row["check_status"], "inconclusive")
            self.assertLess(row["expected_count"], MIN_EXPECTED)

    def test_gaussian_reference_only_when_asked_and_labelled(self):
        out = self.check(sample("rt-g", 909, 500), sample("ref-g", 910, 500), "--gaussian-reference")
        for region in out["regions"]:
            for row in region["rates"]:
                t = row["value"]
                self.assertAlmostEqual(row["gaussian_rate"]["value"], 2 * (1 - 0.5 * (1 + math.erf(t / math.sqrt(2)))), places=12)
                self.assertIn("Gaussian", row["gaussian_rate"]["label"])

    def test_non_finite_options_are_refused(self):
        rt, ref = self.write(sample("rt-nf", 11, 50)), self.write(sample("ref-nf", 12, 50))
        base = {"--seed-threshold": "3", "--growth-threshold": "2", "--boundary-threshold": "1", "--rms-tolerance": "0.5",
                "--cl": "0.95", "--min-expected": "1"}
        for option, bad in (("--seed-threshold", "1e309"), ("--seed-threshold", "inf"), ("--rms-tolerance", "nan"),
                            ("--min-expected", "nan"), ("--cl", "nan"), ("--boundary-threshold", "-inf")):
            with self.subTest(option=option, value=bad):
                args = dict(base, **{option: bad})
                proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "noise-check", "--random-trigger", rt,
                                       "--reference", ref, *[f"{k}={v}" for k, v in args.items()]],
                                      capture_output=True, text=True, timeout=300)
                self.assertEqual(proc.returncode, 2, proc.stderr[-300:])
                self.assertNotIn("Traceback", proc.stderr)
                out = json.loads(proc.stdout, parse_constant=lambda c: self.fail(f"non-strict JSON {c}"))
                self.assertEqual((out["status"], out["error_kind"]), ("rejected", "invalid-input"))
                self.assertIn("not a finite number", out["error"])
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "noise-check", "--random-trigger", rt, "--reference", ref,
                               *[x for kv in base.items() for x in kv]], capture_output=True, text=True, timeout=300)
        self.assertNotEqual(proc.returncode, 2, proc.stdout[-300:])           # negative control: finite values run
        json.loads(proc.stdout, parse_constant=lambda c: self.fail(f"non-strict JSON {c}"))

    def test_refusals(self):
        rt = sample("same", 1, 50)
        out = self.check(rt, dict(sample("same", 2, 50)), code=2)
        self.assertIn("disjoint", out["error"])
        self.check(sample("a", 1, 50), sample("b", 2, 50), s=2.0, n=3.0, code=2)        # S > N violated
        other = sample("c", 3, 50, regions=REGIONS[:10])
        self.check(sample("a", 1, 50), other, code=2)                                    # different cells

    def test_event_value_of_1e300_is_refused_with_its_labels(self):
        # a finite reading whose squared deviation overflows in the RMS (rework 2, R/1): exit 2, strict JSON, no traceback
        rt, ref = dict(sample("rt-big", 21, 50), status="synthetic"), sample("ref-big", 22, 50)
        rt["events"][0][0] = 1e300
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "noise-check", "--random-trigger", self.write(rt),
                               "--reference", self.write(ref), "--seed-threshold", "3", "--growth-threshold", "2",
                               "--boundary-threshold", "1", "--rms-tolerance", "0.5", "--min-expected", "1"],
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr[-300:])
        self.assertNotIn("Traceback", proc.stderr)
        out = json.loads(proc.stdout, parse_constant=lambda c: self.fail(f"non-strict JSON {c}"))
        self.assertEqual((out["status"], out["error_kind"], out["status_labels"]), ("rejected", "invalid-input", ["synthetic"]))
        self.assertIn("not a finite number", out["error"])
        rt["events"][0][0] = 0.0                                                         # negative control: it runs
        out = self.check(rt, ref)
        self.assertNotEqual(out["status"], "rejected")
        self.assertEqual(out["status_labels"], ["synthetic"])


if __name__ == "__main__":
    unittest.main()
