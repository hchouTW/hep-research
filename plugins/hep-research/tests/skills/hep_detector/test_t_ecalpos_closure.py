"""T-ECALPOS: calorimeter_cluster_shapes.py derive-scurve and closure, the page's closure test and its negative control.

Synthetic scans: a lateral profile dE/dx = E exp(-|x - x0| / lambda) / (2 lambda), integrated over each cell in closed form
here, impact points x0 drawn uniformly across one cell (seeded random.Random), two energies at normal incidence. The steep
fixture (lambda = 2 mm, 10 mm cells, 7 cells) is the S-curve regime; the wide one (lambda = 30 mm, 81 cells) is not. W0 is
tuned here, with this file's own coding of the log-weighted centroid, on a tuning sample separate from every scan.

Fixed before the first run: resolution 1.0 mm, allowed fraction 0.2 (limit 0.2 mm), 10 bins of the true in-cell position,
at least 10 events per bin. Expected outcomes (the page's Tool hooks): the uncorrected linear centroid fails on the steep scan
(the negative control); log weighting and an S-curve derived on an independent scan pass; on the wide scan the linear centroid
passes too, so the closure is inconclusive, never passed; a scan equal to the tuning or derivation sample is refused (exit 2).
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
CELL, ORIGIN = 10.0, -5.0
RESOLUTION, FRACTION, BINS, MIN_EVENTS = 1.0, 0.2, 10, 10
ENERGIES = (10.0, 40.0)


def run(args, timeout=300):
    res = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True, timeout=timeout)
    return res.returncode, (json.loads(res.stdout) if res.stdout.strip() else None), res.stderr


def cdf(t, x0, lam):
    """Integral of exp(-|x - x0| / lam) / (2 lam) from -infinity to t (closed form)."""
    return 0.5 * math.exp((t - x0) / lam) if t < x0 else 1.0 - 0.5 * math.exp(-(t - x0) / lam)


def event_cells(x0, energy, lam, half):
    return [[k * CELL, energy * (cdf((k + 0.5) * CELL, x0, lam) - cdf((k - 0.5) * CELL, x0, lam))]
            for k in range(-half, half + 1)]


def scan(sample_id, seed, lam, half, n=300, angle=0.0):
    rng = random.Random(seed)
    events = []
    for energy in ENERGIES:
        for _ in range(n):
            x0 = ORIGIN + CELL * rng.random()
            events.append({"energy": energy, "angle_deg": angle, "impact_mm": x0, "cells": event_cells(x0, energy, lam, half)})
    return {"format": "calo-position-scan/1", "sample_id": sample_id, "coordinate": "x", "cell_size_mm": CELL,
            "cell_origin_mm": ORIGIN, "events": events}


# --- this file's own coding of the centroids and the binned residual ----------------------------------------------------

def o_linear(cells):
    s = sum(e for _, e in cells if e > 0)
    return sum(x * e for x, e in cells if e > 0) / s


def o_log(cells, w0):
    s = sum(e for _, e in cells if e > 0)
    w = [(x, max(0.0, w0 + math.log(e / s))) for x, e in cells if e > 0]
    tot = sum(v for _, v in w)
    return sum(x * v for x, v in w) / tot if tot > 0 else None


def u_of(x):
    u = (x - ORIGIN) / CELL
    return u - math.floor(u)


def o_max_residual(events, positions):
    sums, counts = [0.0] * BINS, [0] * BINS
    for ev, x in zip(events, positions):
        b = min(int(u_of(ev["impact_mm"]) * BINS), BINS - 1)
        sums[b] += x - ev["impact_mm"]
        counts[b] += 1
    return max(abs(s / n) for s, n in zip(sums, counts) if n)


def tune_w0(sample):
    best = None
    for i in range(10, 400):
        w0 = i * 0.1
        pos = [o_log(ev["cells"], w0) for ev in sample["events"]]
        if any(p is None for p in pos):
            continue
        r = o_max_residual(sample["events"], pos)
        if best is None or r < best[0]:
            best = (r, w0)
    return best[1]


class Closure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        d = Path(cls.scratch.name)
        cls.tune = scan("tune-steep", 11, 2.0, 3)
        cls.a = scan("scan-a", 12, 2.0, 3, n=1500)   # measured positions crowd the cell centre: more events
        cls.b = scan("scan-b", 13, 2.0, 3)
        cls.wide = scan("scan-wide", 14, 30.0, 40)
        cls.tilted = scan("scan-tilted", 15, 2.0, 3, angle=10.0)
        cls.paths = {}
        for name in ("tune", "a", "b", "wide", "tilted"):
            p = d / f"{name}.json"
            p.write_text(json.dumps(getattr(cls, name)), encoding="utf-8")
            cls.paths[name] = str(p)
        cls.w0 = tune_w0(cls.tune)
        cls.table = str(d / "scurve-a.json")
        rc, out, err = run(["derive-scurve", "--scan", cls.paths["a"], "--bins", "20", "--out", cls.table, "--status", "synthetic"])
        assert rc == 0, (out, err)
        cls.derived = out

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def closure(self, scan_name, *extra, code=None):
        rc, out, err = run(["closure", "--scan", self.paths[scan_name], "--resolution-mm", str(RESOLUTION),
                            "--max-fraction", str(FRACTION), "--bins", str(BINS), "--min-events-per-bin", str(MIN_EVENTS),
                            "--status", "synthetic", *extra])
        if code is not None:
            self.assertEqual(rc, code, f"{out} {err[-300:]}")
        return rc, out

    def test_fixture_is_in_the_s_curve_regime(self):
        # the oracle's own numbers: the linear centroid is distorted far beyond the limit, the tuned log weights are not
        lin = o_max_residual(self.b["events"], [o_linear(ev["cells"]) for ev in self.b["events"]])
        log = o_max_residual(self.b["events"], [o_log(ev["cells"], self.w0) for ev in self.b["events"]])
        self.assertGreater(lin, 3 * RESOLUTION * FRACTION)
        self.assertLess(log, RESOLUTION * FRACTION / 2)

    def test_negative_control_linear_centroid_fails(self):
        rc, out = self.closure("b", "--method", "linear", code=1)
        self.assertEqual(out["check_status"], "failed")
        self.assertEqual([g["check_status"] for g in out["groups"]], ["failed", "failed"])
        self.assertTrue(out["negative_control"]["failed_somewhere"])
        lin = [o_linear(ev["cells"]) for ev in self.b["events"]]
        for g, energy in zip(out["groups"], ENERGIES):
            evs = [ev for ev in self.b["events"] if ev["energy"] == energy]
            want = o_max_residual(evs, [x for x, ev in zip(lin, self.b["events"]) if ev["energy"] == energy])
            self.assertAlmostEqual(g["max_abs_mean_residual_mm"], want, places=9)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(out["status_label"], "synthetic")

    def test_log_weights_tuned_on_a_separate_sample_pass(self):
        rc, out = self.closure("b", "--method", "log", "--w0", repr(self.w0), "--w0-sample", "tune-steep", code=0)
        self.assertEqual((out["check_status"], out["status"]), ("passed", "passed"))
        self.assertEqual([(g["energy"], g["angle_deg"], g["check_status"]) for g in out["groups"]],
                         [(10.0, 0.0, "passed"), (40.0, 0.0, "passed")])
        self.assertEqual(out["w0_sample"], "tune-steep")

    def test_scurve_derived_on_an_independent_scan_passes(self):
        table = json.loads(Path(self.table).read_text(encoding="utf-8"))
        self.assertEqual(table["sample_id"], "scan-a")
        # the table against this file's own binning of the same scan (measured in-cell position, impact minus centroid)
        for entry, energy in zip(table["entries"], ENERGIES):
            sums, counts = [0.0] * 20, [0] * 20
            for ev in self.a["events"]:
                if ev["energy"] != energy:
                    continue
                xc = o_linear(ev["cells"])
                b = min(int(u_of(xc) * 20), 19)
                sums[b] += ev["impact_mm"] - xc
                counts[b] += 1
            self.assertEqual(entry["events_per_bin"], counts)
            for got, s, n in zip(entry["correction_mm"], sums, counts):
                self.assertAlmostEqual(got, s / n, places=9)
            self.assertEqual(entry["energy_range"], [energy * 0.9, energy * 1.1])
        rc, out = self.closure("b", "--method", "scurve", "--scurve", self.table, code=0)
        self.assertEqual(out["check_status"], "passed")
        self.assertEqual(out["scurve_sample"], "scan-a")

    def test_wide_profile_is_inconclusive_never_passed(self):
        for extra in (["--method", "linear"], ["--method", "log", "--w0", repr(tune_w0(scan("tune-wide", 16, 30.0, 40, n=150))),
                                                "--w0-sample", "tune-wide"]):
            with self.subTest(method=extra[1]):
                rc, out = self.closure("wide", *extra, code=0)
                self.assertEqual(out["check_status"], "inconclusive")
                self.assertEqual(out["status"], "ok")                 # run status: inconclusive is never passed
                self.assertFalse(out["negative_control"]["failed_somewhere"])
                for g in out["groups"]:
                    self.assertEqual(g["check_status"], "inconclusive")

    def test_scurve_outside_its_angle_domain_is_not_passed(self):
        rc, out = self.closure("tilted", "--method", "scurve", "--scurve", self.table, code=0)
        self.assertEqual(out["check_status"], "inconclusive")
        self.assertTrue(all("out-of-range" in g["reason"] for g in out["groups"]))

    def test_same_sample_is_refused(self):
        rc, out = self.closure("b", "--method", "log", "--w0", repr(self.w0), "--w0-sample", "scan-b", code=2)
        self.assertEqual(out["error_kind"], "invalid-input")
        self.assertEqual(out["status"], "rejected")
        rc, out = self.closure("a", "--method", "scurve", "--scurve", self.table, code=2)
        self.assertIn("derivation sample", out["error"])
        rc, out = self.closure("b", "--method", "log", "--w0", "4", code=2)          # no tuning sample named

    def test_non_finite_resolution_is_refused_before_the_scan_is_read(self):
        for bad in ("nan", "inf", "1e309"):
            for option in ("--resolution-mm", "--max-fraction"):
                with self.subTest(option=option, value=bad):
                    args = {"--resolution-mm": "1", "--max-fraction": "0.2", option: bad}
                    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "closure", "--scan", self.paths["b"],
                                           "--method", "linear", *[x for kv in args.items() for x in kv]],
                                          capture_output=True, text=True, timeout=300)
                    self.assertEqual(proc.returncode, 2, proc.stderr[-300:])
                    self.assertNotIn("Traceback", proc.stderr)
                    out = json.loads(proc.stdout, parse_constant=lambda c: self.fail(f"non-strict JSON {c}"))
                    self.assertEqual(out["status"], "rejected")
                    self.assertIn("not a finite number", out["error"])
                    self.assertEqual(out["status_labels"], ["unvalidated"])   # nothing read yet: no label carried
        rc, out = self.closure("b", "--method", "linear", code=1)              # negative control: finite values run

    def test_log_closure_on_cells_of_1e308_is_refused_with_its_labels(self):
        # finite cells whose sum overflows (rework 2, R/1): exit 2, strict JSON, the scan's label, no traceback
        def big(value):
            events = [{"energy": 10.0, "impact_mm": u, "cells": [[0.0, value], [10.0, value]]} for u in (1.0, 2.0, 6.0, 7.0)]
            p = Path(self.scratch.name) / "big.json"
            p.write_text(json.dumps({"format": "calo-position-scan/1", "sample_id": "scan-big", "coordinate": "x",
                                     "status": "synthetic", "cell_size_mm": 10.0, "cell_origin_mm": 0.0, "events": events}),
                         encoding="utf-8")
            return [sys.executable, "-B", str(SCRIPT), "closure", "--scan", str(p), "--method", "log", "--w0", "4",
                    "--w0-sample", "tune-steep", "--resolution-mm", "1", "--max-fraction", "0.2", "--bins", "2",
                    "--min-events-per-bin", "1"]
        proc = subprocess.run(big(1e308), capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr[-300:])
        self.assertNotIn("Traceback", proc.stderr)
        out = json.loads(proc.stdout, parse_constant=lambda c: self.fail(f"non-strict JSON {c}"))
        self.assertEqual((out["status"], out["error_kind"], out["status_labels"]), ("rejected", "invalid-input", ["synthetic"]))
        self.assertIn("not a finite number", out["error"])
        proc = subprocess.run(big(1.0), capture_output=True, text=True, timeout=300)   # negative control: it runs
        self.assertIn(proc.returncode, (0, 1), proc.stderr[-300:])
        self.assertEqual(json.loads(proc.stdout)["status_labels"], ["synthetic"])

    def test_bins_above_the_stated_maximum_are_refused(self):
        # F-ECALPOS item 4: --bins 10^12 gave a MemoryError traceback and 10^22 the misleading 'not a finite number'
        for bins in ("10001", "1000000000000", "10000000000000000000000"):
            with self.subTest(bins=bins):
                proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "closure", "--scan", self.paths["b"],
                                       "--method", "linear", "--resolution-mm", "1", "--max-fraction", "0.2",
                                       "--bins", bins], capture_output=True, text=True, timeout=300)
                self.assertEqual(proc.returncode, 2, proc.stderr[-300:])
                self.assertNotIn("Traceback", proc.stderr)
                out = json.loads(proc.stdout, parse_constant=lambda c: self.fail(f"non-strict JSON {c}"))
                self.assertEqual((out["status"], out["error_kind"]), ("rejected", "invalid-input"))
                self.assertIn("option too large", out["error"])
                self.assertNotIn("not a finite number", out["error"])
                out_table = Path(self.scratch.name) / "never-bins.json"
                rc, out, err = run(["derive-scurve", "--scan", self.paths["b"], "--bins", bins, "--out", str(out_table)])
                self.assertEqual(rc, 2, err[-300:])
                self.assertNotIn("Traceback", err)
                self.assertIn("option too large", out["error"])
                self.assertFalse(out_table.exists())
        # negative control: the stated maximum itself runs (too few events per bin: inconclusive, not refused)
        rc, out, err = run(["closure", "--scan", self.paths["b"], "--method", "linear", "--resolution-mm", "1",
                            "--max-fraction", "0.2", "--bins", "10000", "--min-events-per-bin", "1"])
        self.assertIn(rc, (0, 1), err[-300:])
        self.assertEqual(out["bins"], 10000)

    def test_derive_refuses_sparse_bins(self):
        sparse = Path(self.scratch.name) / "sparse.json"
        sparse.write_text(json.dumps(scan("sparse", 17, 2.0, 3, n=30)), encoding="utf-8")
        out_table = Path(self.scratch.name) / "never.json"
        rc, out, err = run(["derive-scurve", "--scan", str(sparse), "--bins", "20", "--out", str(out_table)])
        self.assertEqual(rc, 1, err)
        self.assertEqual(out["status"], "failed")
        self.assertFalse(out_table.exists())


if __name__ == "__main__":
    unittest.main()
