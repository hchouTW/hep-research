"""T-ECALPOS: calorimeter_cluster_shapes.py shapes, per-cluster variables and statuses on hand-made clusters.

Expected values are computed here by a second plain-Python coding of the page's Relations
(skills/hep-detector/references/calorimeter-cluster-reconstruction.md): the linear centroid (arXiv:hep-ex/0209055 sec. 8,
eq. 2), log weights w_i = max(0, W0 + ln(E_i / E)) with each normalising energy (arXiv:physics/0505127 sec. 3.1, eqs. 2-3),
sigma_uu over a fixed array in cell units (arXiv:2012.06888 sec. 7.1, eq. 7), the per-layer linear RMS in mm
(arXiv:1711.10981 Methods, eq. 1) and pointing from two depths (arXiv:physics/0505127 sec. 3.2, eqs. 7-8). The oracle never
imports the script and no expectation is copied from its output. Tolerances were fixed before the first run. Each status is
driven by one input and checked absent without it; out-of-range is the negative control (never a corrected position).
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "hep-detector" / "scripts" / "calorimeter_cluster_shapes.py"
TOL = 1e-9


def run(args, timeout=120):
    res = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True, timeout=timeout)
    return res.returncode, (json.loads(res.stdout) if res.stdout.strip() else None), res.stderr


def cell(ix, iy, e, layer=0, noise=0.01, size=10.0, z=None, frac=1.0, sat=False, x=None, y=None):
    return {"id": f"{layer}-{ix}-{iy}", "layer": layer, "ix": ix, "iy": iy,
            "x": ix * size if x is None else x, "y": iy * size if y is None else y,
            "z": (100.0 * layer if z is None else z), "energy": e, "noise": noise, "fraction": frac, "saturated": sat}


def doc(clusters, grid=None):
    d = {"format": "calo-cluster-cells/1", "energy_unit": "GeV", "length_unit": "mm", "clusters": clusters}
    if grid is not None:
        d["grid"] = grid
    return d


# --- the oracle: a second coding of the Relations ----------------------------------------------------------------------

def o_linear(cells, key):
    w = [max(c["energy"] * c["fraction"], 0.0) for c in cells]
    return sum(c[key] * wi for c, wi in zip(cells, w)) / sum(w)


def o_log(cells, key, w0, norm):
    w = []
    for c in cells:
        e = c["energy"] * c["fraction"]
        w.append(max(0.0, w0 + math.log(e / norm)) if e > 0 else 0.0)
    return sum(c[key] * wi for c, wi in zip(cells, w)) / sum(w)


def o_sigma(cells, key, w0, norm):
    w = [max(0.0, w0 + math.log(c["energy"] / norm)) if c["energy"] > 0 else 0.0 for c in cells]
    mean = sum(c[key] * wi for c, wi in zip(cells, w)) / sum(w)
    return math.sqrt(sum(wi * (c[key] - mean) ** 2 for c, wi in zip(cells, w)) / sum(w))


def o_rms(cells, key):
    m = o_linear(cells, key)
    w = [c["energy"] for c in cells]
    return math.sqrt(sum(wi * (c[key] - m) ** 2 for c, wi in zip(cells, w)) / sum(w))


def shower(cx, cy, layer=0, amp=1.0, half=3, scale=0.35, noise=0.01):
    """A hand-made shower: E = amp * exp(-(|dx| + |dy|) / scale) on a (2 half + 1)^2 array around (cx, cy)."""
    return [cell(cx + a, cy + b, amp * math.exp(-(abs(a) + abs(b)) / scale), layer=layer, noise=noise)
            for a in range(-half, half + 1) for b in range(-half, half + 1)]


class Base(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(self.scratch.cleanup)

    def write(self, name, payload):
        p = Path(self.scratch.name) / name
        p.write_text(json.dumps(payload), encoding="utf-8")
        return str(p)

    def shapes(self, d, *extra, code=0):
        path = self.write("c.json", d)
        rc, out, err = run(["shapes", "--clusters", path, "--seed-threshold", "4", "--status", "synthetic", *extra])
        self.assertEqual(rc, code, f"{out} {err[-300:]}")
        return out

    def close(self, a, b, tol=TOL):
        self.assertLessEqual(abs(a - b), tol * max(1.0, abs(a), abs(b)), f"{a!r} != {b!r}")


class Positions(Base):
    def test_linear_and_log_with_each_normalising_energy(self):
        # two layers; the shower is off-centre (asymmetric amplitudes) so weights matter
        cells = shower(10, 10, layer=0) + shower(10, 10, layer=1, amp=2.0)
        cells[0]["energy"] *= 3.0                         # break the symmetry of layer 0
        cells[30]["energy"] *= 0.5
        d = doc([{"id": "a", "cells": cells}])
        lay0 = [c for c in cells if c["layer"] == 0]
        lay1 = [c for c in cells if c["layer"] == 1]
        total = sum(c["energy"] for c in cells)
        for norm in ("cluster", "layer", "array"):
            with self.subTest(norm=norm):
                out = self.shapes(d, "--w0", "4.0", "--log-norm", norm, "--array-size", "3")
                cl = out["clusters"][0]
                self.assertEqual(out["log_weights"]["normalising_energy"], norm)
                self.assertEqual(cl["position"]["depth_layer"], 1)        # the larger-energy layer by default
                self.close(cl["position"]["linear"]["x"], o_linear(lay1, "x"))
                self.close(cl["position"]["linear"]["y"], o_linear(lay1, "y"))
                for layer, lc in ((0, lay0), (1, lay1)):
                    if norm == "cluster":
                        use, e = lc, total
                    elif norm == "layer":
                        use, e = lc, sum(c["energy"] for c in lc)
                    else:
                        seed = max(lc, key=lambda c: c["energy"])
                        use = [c for c in lc if abs(c["ix"] - seed["ix"]) <= 1 and abs(c["iy"] - seed["iy"]) <= 1]
                        e = sum(c["energy"] for c in use)
                    got = cl["per_layer"][layer]["log"]
                    self.close(got["x"], o_log(use, "x", 4.0, e))
                    self.close(got["y"], o_log(use, "y", 4.0, e))

    def test_log_cut_off_at_exp_minus_w0(self):
        w0 = 3.0
        a, b = math.exp(-w0) * 1.01, math.exp(-w0) * 0.99     # fractions of E just above and just below the cut-off
        e_tot = 1.0 / (1.0 - a - b)
        cells = [cell(5, 0, 1.0), cell(6, 0, a * e_tot), cell(4, 0, b * e_tot)]
        base = self.shapes(doc([{"id": "c", "cells": cells}]), "--w0", str(w0), "--log-norm", "cluster")
        x = base["clusters"][0]["position"]["log"]["x"]
        w_above = math.log(1.01)
        w_centre = w0 + math.log(1.0 / e_tot)
        self.close(x, (50.0 * w_centre + 60.0 * w_above) / (w_centre + w_above))
        # the cell below the cut-off has weight 0: moving it changes nothing; the one above moves the position
        moved = [dict(c) for c in cells]
        moved[2]["x"] = -500.0
        self.close(self.shapes(doc([{"id": "c", "cells": moved}]), "--w0", str(w0), "--log-norm", "cluster")
                   ["clusters"][0]["position"]["log"]["x"], x)
        moved = [dict(c) for c in cells]
        moved[1]["x"] = 500.0
        self.assertGreater(self.shapes(doc([{"id": "c", "cells": moved}]), "--w0", str(w0), "--log-norm", "cluster")
                           ["clusters"][0]["position"]["log"]["x"], x + 1.0)

    def test_pointing_from_two_depths_on_an_exact_line(self):
        z0, slope = -250.0, 0.4                               # R = slope * (z - z0): a line from (z0, R = 0)
        pts = [(1000.0, 0), (1300.0, 1)]
        cells = []
        for z, layer in pts:
            r = slope * (z - z0)
            cells.append(cell(layer, 0, 5.0 + layer, layer=layer, x=r * 0.6, y=r * 0.8, z=z))
        out = self.shapes(doc([{"id": "p", "cells": cells}]), "--w0", "4", "--log-norm", "layer")
        p = out["clusters"][0]["pointing"]
        self.close(p["z_vertex_mm"], z0, 1e-9)
        d = [cells[1][k] - cells[0][k] for k in ("x", "y", "z")]
        n = math.sqrt(sum(v * v for v in d))
        for got, want in zip(p["direction"], d):
            self.close(got, want / n)

    def test_deposited_energy_kept_apart_from_corrected(self):
        cells = [cell(0, 0, 2.0, frac=0.25), cell(1, 0, 1.0), cell(0, 1, 0.5, frac=0.5)]
        out = self.shapes(doc([{"id": "d", "cells": cells}, {"id": "e", "cells": cells, "energy_corrected": 4.2}]),
                          "--w0", "4", "--log-norm", "cluster")
        a, b = out["clusters"]
        self.close(a["energy_deposited"], 2.0 * 0.25 + 1.0 + 0.5 * 0.5)
        self.assertIsNone(a["energy_corrected"])
        self.close(b["energy_deposited"], a["energy_deposited"])
        self.assertEqual(b["energy_corrected"], 4.2)
        self.assertEqual(a["sharing_fractions"], [["0-0-0", 0.25], ["0-1-0", 1.0], ["0-0-1", 0.5]])
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["status_label"], "synthetic")


class Moments(Base):
    def test_lateral_moment_layer_spread_and_core_fractions(self):
        cells = shower(20, 20, half=3)
        cells[26]["energy"] *= 1.7                        # (a, b) = (0, 2): asymmetric in v
        cells[17]["energy"] *= 0.6                        # (a, b) = (-1, 0): asymmetric in u
        out = self.shapes(doc([{"id": "m", "cells": cells}]), "--w0", "4.7", "--log-norm", "cluster", "--array-size", "5")
        cl = out["clusters"][0]
        arr = [c for c in cells if abs(c["ix"] - 20) <= 2 and abs(c["iy"] - 20) <= 2]
        e5 = sum(c["energy"] for c in arr)
        self.close(cl["moments"]["sigma_uu"], o_sigma(arr, "ix", 4.7, e5))
        self.close(cl["moments"]["sigma_vv"], o_sigma(arr, "iy", 4.7, e5))
        self.assertEqual(cl["moments"]["unit"], "cell")
        self.close(cl["per_layer"][0]["rms_mm"]["x"], o_rms(cells, "x"))
        self.close(cl["per_layer"][0]["rms_mm"]["y"], o_rms(cells, "y"))
        e_all = sum(c["energy"] for c in cells)
        e3 = sum(c["energy"] for c in cells if abs(c["ix"] - 20) <= 1 and abs(c["iy"] - 20) <= 1)
        seed = max(c["energy"] for c in cells)
        self.close(cl["core_fractions"]["1x1"], seed / e_all)
        self.close(cl["core_fractions"]["3x3"], e3 / e_all)
        self.close(cl["core_fractions"]["5x5"], e5 / e_all)
        # the cell-unit moment does not change with the cell size; the mm RMS scales with it
        big = [dict(c, x=c["x"] * 2, y=c["y"] * 2) for c in cells]
        cl2 = self.shapes(doc([{"id": "m", "cells": big}]), "--w0", "4.7", "--log-norm", "cluster")["clusters"][0]
        self.close(cl2["moments"]["sigma_uu"], cl["moments"]["sigma_uu"])
        self.close(cl2["per_layer"][0]["rms_mm"]["x"], 2 * cl["per_layer"][0]["rms_mm"]["x"])


class Statuses(Base):
    def flags(self, clusters, grid=None, *extra):
        out = self.shapes(doc(clusters, grid), "--w0", "4", "--log-norm", "cluster", *extra)
        return [c["statuses"] for c in out["clusters"]], out

    def test_ok_without_any_cause(self):
        s, out = self.flags([{"id": 1, "cells": shower(10, 10)}], {"0": {"nx": 40, "ny": 40}})
        self.assertEqual(s, [["ok"]])
        self.assertEqual(out["clusters"][0]["local_maxima"], 1)

    def test_split_two_maxima(self):
        two = shower(10, 10) + [dict(c) for c in shower(18, 10, amp=0.8)]
        s, out = self.flags([{"id": 1, "cells": two}])
        self.assertEqual(out["clusters"][0]["local_maxima"], 2)
        self.assertIn("split", s[0])
        # a second peak below the seed threshold (4 noise units) is not a maximum
        weak = shower(10, 10) + [dict(c) for c in shower(18, 10, amp=0.03)]
        s, _ = self.flags([{"id": 1, "cells": weak}])
        self.assertNotIn("split", s[0])

    def test_ambiguous_needs_both_track_and_conversion(self):
        base = shower(10, 10)
        s, _ = self.flags([{"id": 1, "cells": base, "associations": {"track": True, "conversion": True}},
                           {"id": 2, "cells": base, "associations": {"track": True}},
                           {"id": 3, "cells": base, "associations": {"conversion": True}}])
        self.assertEqual([("ambiguous" in x) for x in s], [True, False, False])

    def test_edge_at_border_and_crack(self):
        grid = {"0": {"nx": 40, "ny": 40, "cracks_ix": [20]}}
        s, _ = self.flags([{"id": "border", "cells": shower(0, 10)}, {"id": "crack", "cells": shower(19, 10)},
                           {"id": "crack2", "cells": shower(20, 10)}, {"id": "inside", "cells": shower(10, 10)}], grid)
        self.assertEqual([("edge" in x) for x in s], [True, True, True, False])
        s, out = self.flags([{"id": "border", "cells": shower(0, 10)}])       # no grid: not evaluated
        self.assertNotIn("edge", s[0])
        self.assertFalse(out["clusters"][0]["edge_checked"])

    def test_edge_on_a_one_dimensional_grid(self):
        # a grid without ny (strip layer, 1D scan): only the x border counts; iy = 0 is not a border
        def strip(cx):
            return [cell(cx + a, 0, math.exp(-abs(a) / 0.35)) for a in range(-3, 4)]
        s, out = self.flags([{"id": "middle", "cells": strip(20)}, {"id": "end", "cells": strip(0)}], {"0": {"nx": 40}})
        self.assertEqual([("edge" in x) for x in s], [False, True])
        self.assertTrue(out["clusters"][0]["edge_checked"])
        s, _ = self.flags([{"id": "end-y", "cells": [cell(5, b, math.exp(-abs(b) / 0.35)) for b in range(0, 4)]}],
                          {"0": {"nx": 1, "ny": 30}})
        self.assertEqual(["edge" in x for x in s], [True])        # along y the border still counts

    def test_example_document_runs_through_shapes(self):
        path = Path(self.scratch.name) / "example.json"
        rc, out, err = run(["example", "--out", str(path)])
        self.assertEqual(rc, 0, err)
        self.assertEqual((out["status"], out["status_label"]), ("written", "synthetic"))
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), out["document"])
        self.assertEqual(out["document"]["status"], "synthetic")
        written = json.loads(path.read_text(encoding="utf-8"))              # the written file read back
        self.assertEqual((written["status_label"], written["status_labels"], written["not_observed"]),
                         ("synthetic", ["synthetic"], True))
        rc, res, err = run(["shapes", "--clusters", str(path), "--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster"])
        self.assertEqual(rc, 0, err)
        self.assertEqual((res["status_label"], res["status_labels"]), ("synthetic", ["synthetic"]))   # no --status given
        cells = [dict(c, fraction=1.0) for c in out["document"]["clusters"][0]["cells"]]
        self.assertAlmostEqual(res["clusters"][0]["position"]["linear"]["x"], o_linear(cells, "x"), places=9)
        self.assertEqual(res["clusters"][0]["statuses"], ["ok"])

    def test_saturated(self):
        cells = shower(10, 10)
        sat = [dict(c) for c in cells]
        sat[24]["saturated"] = True
        unshared = [dict(c) for c in cells]
        unshared[0]["saturated"], unshared[0]["fraction"] = True, 0.0          # a saturated cell this cluster does not own
        s, _ = self.flags([{"id": 1, "cells": sat}, {"id": 2, "cells": unshared}])
        self.assertEqual([("saturated" in x) for x in s], [True, False])

    def test_insufficient_cells(self):
        s, out = self.flags([{"id": 1, "cells": [cell(3, 3, 1.0)]}, {"id": 2, "cells": [cell(3, 3, 1.0), cell(4, 3, 0.2)]}])
        self.assertEqual([("insufficient-cells" in x) for x in s], [True, False])
        self.assertIsNone(out["clusters"][0]["moments"])
        self.assertIsNone(out["clusters"][0]["position"]["log"])

    def test_out_of_range_never_gives_a_corrected_position(self):
        table = {"format": "calo-scurve-table/1", "sample_id": "derive-1", "coordinate": "x", "cell_size_mm": 10.0,
                 "cell_origin_mm": -5.0, "bins": 2, "entries": [
                     {"energy": 10.0, "angle_deg": 0.0, "energy_range": [5.0, 15.0], "angle_range_deg": [-1.0, 1.0],
                      "correction_mm": [0.3, -0.3]}]}
        tpath = self.write("t.json", table)
        cells = [cell(0, 0, 8.0, x=1.0), cell(1, 0, 2.0, x=11.0)]               # deposited 10 GeV
        clusters = [{"id": "in", "cells": cells, "angle_deg": 0.0},
                    {"id": "energy", "cells": cells, "angle_deg": 0.0, "energy_corrected": 30.0},
                    {"id": "angle", "cells": cells, "angle_deg": 5.0},
                    {"id": "no-angle", "cells": cells}]
        s, out = self.flags(clusters, None, "--scurve", tpath)
        self.assertEqual([("out-of-range" in x) for x in s], [False, True, True, True])
        inside = out["clusters"][0]["position"]
        xl = o_linear(cells, "x")                                               # 3.0 mm: in-cell u = 0.8, bin centres 0.25 and 0.75
        self.close(xl, 3.0)
        self.close(inside["corrected"]["x"], xl - 0.3)
        for c in out["clusters"][1:]:
            self.assertIsNone(c["position"]["corrected"])


class StickyLabels(Base):
    """The Stage D input-label rule (contracts/validate.py STICKY_STATUSES, core/status.py artifact_labels): an input's
    sticky label survives into the output and every file written; --status adds and never removes; an upgrading --status
    on a sticky input is refused (exit 2); run statuses in status carry artifact_labels(s, ())."""

    def labelled_doc(self, status):
        d = doc([{"id": 1, "cells": shower(5, 5)}])
        if status is not None:
            d["status"] = status
        return d

    def shapes_labels(self, status, *extra, code=0):
        path = self.write("c.json", self.labelled_doc(status))
        rc, out, err = run(["shapes", "--clusters", path, "--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster", *extra])
        self.assertEqual(rc, code, f"{out} {err[-300:]}")
        return out

    def test_synthetic_input_without_status_stays_synthetic(self):
        out = self.shapes_labels("synthetic")
        self.assertEqual((out["status_label"], out["status_labels"]), ("synthetic", ["synthetic"]))

    def test_non_upgrading_status_keeps_synthetic(self):
        out = self.shapes_labels("synthetic", "--status", "unvalidated")
        self.assertEqual((out["status_label"], out["status_labels"]), ("synthetic", ["synthetic", "unvalidated"]))
        out = self.shapes_labels(["synthetic", "preliminary"], "--status", "projection")
        self.assertEqual(out["status_label"], "synthetic")
        self.assertEqual(set(out["status_labels"]), {"synthetic", "preliminary", "projection"})

    def test_upgrading_status_on_a_sticky_input_is_refused(self):
        for given in ("observed", "validated-in-scope"):
            with self.subTest(given=given):
                out = self.shapes_labels("synthetic", "--status", given, code=2)
                self.assertEqual((out["status"], out["error_kind"]), ("rejected", "invalid-input"))
                self.assertEqual(out["status_label"], "synthetic")
        out = self.shapes_labels("synthetic", "--stat", "observed", code=2)     # an abbreviated --status counts as given
        self.assertEqual(out["status"], "rejected")

    def test_observed_input_label_is_not_adopted(self):
        for status in ("observed", "validated-in-scope", "Observed"):
            with self.subTest(status=status):
                out = self.shapes_labels(status)
                self.assertEqual((out["status_label"], out["status_labels"]), ("unvalidated", ["unvalidated"]))
                self.assertFalse(out["not_observed"])

    def test_declared_labels_are_split_into_tokens(self):
        for status, want in (("synthetic, unvalidated", ["synthetic", "unvalidated"]), ("Synthetic", ["synthetic"]),
                             ("SYNTHETIC preliminary", ["synthetic", "preliminary"]),
                             (["Asimov", "unvalidated, user-supplied"], ["asimov", "unvalidated", "user-supplied"])):
            with self.subTest(status=status):
                out = self.shapes_labels(status)
                self.assertEqual(set(out["status_labels"]), set(want))
                self.assertEqual(out["status_label"], want[0])
        out = self.shapes_labels("synthetic, unvalidated", "--status", "observed", code=2)   # still an upgrade
        self.assertEqual(out["status"], "rejected")

    def test_unknown_label_token_is_rejected_not_dropped(self):
        for status in ("Synthetic toy", "bogus", "synthetic, simulated", ["synthetic", 3], 7):
            with self.subTest(status=status):
                out = self.shapes_labels(status, code=2)
                self.assertEqual((out["status"], out["error_kind"]), ("rejected", "invalid-input"))
        d = self.labelled_doc(None)
        d["status_label"] = "ok"                     # status_label holds labels only: a run status there is refused
        rc, out, err = run(["shapes", "--clusters", self.write("c.json", d), "--seed-threshold", "4", "--w0", "4",
                            "--log-norm", "cluster"])
        self.assertEqual((rc, out["status"]), (2, "rejected"))

    def test_run_status_in_status_is_skipped_not_a_label(self):
        # an input's status may be the run status s of the tool that wrote it: it carries core.status.artifact_labels(s, ())
        for status in ("ok", "written", "converged", "Passed", "pass"):
            with self.subTest(status=status):
                out = self.shapes_labels(status)
                self.assertEqual((out["status_label"], out["status_labels"]), ("unvalidated", ["unvalidated"]))
                out = self.shapes_labels(status, "--status", "observed")            # nothing sticky carried
                self.assertEqual(out["status_label"], "observed")
        out = self.shapes_labels("failed")                                         # failed is a run status and a label
        self.assertEqual(out["status_labels"], ["failed"])
        self.shapes_labels("failed", "--status", "observed", code=2)
        out = self.shapes_labels("written, synthetic")
        self.assertEqual(out["status_labels"], ["synthetic"])

    def test_negative_run_status_carries_failed(self):
        for status in ("fail", "invalid", "not-converged", "rerun-required"):
            with self.subTest(status=status):
                out = self.shapes_labels(status)
                self.assertEqual((out["status_label"], out["status_labels"]), ("failed", ["failed"]))
                out = self.shapes_labels(status, "--status", "observed", code=2)
                self.assertEqual((out["status"], out["status_labels"]), ("rejected", ["failed"]))

    def test_incomplete_run_status_carries_unvalidated(self):
        out = self.shapes_labels("incomplete")
        self.assertEqual(out["status_labels"], ["unvalidated"])
        out = self.shapes_labels("incomplete", "--status", "observed", code=2)   # unvalidated is carried: no upgrade
        self.assertEqual(out["status"], "rejected")

    def test_no_artifact_run_status_is_rejected(self):
        for status in ("rejected", "refused", "error", "missing-dependency", "not-run", "bogus"):
            with self.subTest(status=status):
                out = self.shapes_labels(status, code=2)
                self.assertEqual((out["status"], out["error_kind"]), ("rejected", "invalid-input"))
                self.assertEqual((out["status_label"], out["status_labels"], out["not_observed"]),
                                 ("unvalidated", ["unvalidated"], False))

    def test_sticky_label_only_in_status_labels(self):
        d = self.labelled_doc(None)
        d["status_labels"] = ["synthetic"]
        path = self.write("c.json", d)
        args = ["shapes", "--clusters", path, "--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster"]
        rc, out, err = run(args)
        self.assertEqual(rc, 0, err)
        self.assertEqual((out["status_label"], out["status_labels"], out["not_observed"]), ("synthetic", ["synthetic"], True))
        rc, out, err = run(args + ["--status", "observed"])
        self.assertEqual((rc, out["status"], out["status_labels"], out["not_observed"]), (2, "rejected", ["synthetic"], True))
        d = self.labelled_doc(None)
        d["status_labels"] = "ok"                     # a run status is not a label
        rc, out, err = run(["shapes", "--clusters", self.write("c.json", d), *args[3:]])
        self.assertEqual((rc, out["status"]), (2, "rejected"))

    def test_key_names_case_insensitive_and_semicolons_split(self):
        d = self.labelled_doc(None)
        d["Status_Label"] = "Preliminary; asimov"
        rc, out, err = run(["shapes", "--clusters", self.write("c.json", d), "--seed-threshold", "4", "--w0", "4",
                            "--log-norm", "cluster"])
        self.assertEqual(rc, 0, err)
        self.assertEqual((out["status_label"], out["status_labels"]), ("asimov", ["asimov", "preliminary"]))

    def test_null_label_value_is_rejected(self):
        out = self.shapes_labels(None)
        self.assertEqual(out["status_label"], "unvalidated")
        d = self.labelled_doc(None)
        d["status_label"] = None
        rc, out, err = run(["shapes", "--clusters", self.write("c.json", d), "--seed-threshold", "4", "--w0", "4",
                            "--log-norm", "cluster"])
        self.assertEqual((rc, out["status"]), (2, "rejected"))

    def test_projection_status_with_and_without_a_sticky_input(self):
        out = self.shapes_labels(None, "--status", "projection")
        self.assertEqual((out["status_label"], out["status_labels"], out["not_observed"]), ("projection", ["projection"], False))
        out = self.shapes_labels("synthetic", "--status", "projection")
        self.assertEqual((out["status_label"], out["status_labels"]), ("synthetic", ["synthetic", "projection"]))
        out = self.shapes_labels("synthetic", "--status", "outside-validated-range")
        self.assertEqual(out["status_labels"], ["synthetic", "outside-validated-range"])

    def test_rejection_reports_the_labels_carried_so_far(self):
        d = self.labelled_doc("synthetic")
        d["energy_unit"] = "MeV"                      # invalid after the labels were read
        rc, out, err = run(["shapes", "--clusters", self.write("c.json", d), "--seed-threshold", "4", "--w0", "4",
                            "--log-norm", "cluster"])
        self.assertEqual(rc, 2)
        self.assertEqual((out["status"], out["status_label"], out["status_labels"], out["not_observed"]),
                         ("rejected", "synthetic", ["synthetic"], True))
        self.assertIn("error", out)
        self.assertNotIn("Traceback", err)

    def test_asimov_is_carried_and_marked_not_observed_like_synthetic(self):
        for status in ("asimov", "synthetic"):
            with self.subTest(status=status):
                out = self.shapes_labels(status, "--status", "unvalidated")
                self.assertEqual(out["status_label"], status)
                self.assertEqual(out["status_labels"], [status, "unvalidated"])
                self.assertTrue(out["not_observed"])
                out = self.shapes_labels(status, "--status", "observed", code=2)
                self.assertEqual(out["status_label"], status)
        self.assertFalse(self.shapes_labels(None)["not_observed"])        # negative control: unlabelled input

    def test_unlabelled_input_accepts_an_upgrading_status(self):
        # negative control of the refusal: without a sticky input label, --status observed is used as given
        out = self.shapes_labels(None, "--status", "observed")
        self.assertEqual((out["status_label"], out["status_labels"]), ("observed", ["observed"]))
        out = self.shapes_labels(None)
        self.assertEqual(out["status_label"], "unvalidated")

    def test_status_label_key_and_side_inputs_carry(self):
        d = self.labelled_doc(None)
        d["status_label"] = "asimov"
        path = self.write("c.json", d)
        table = {"format": "calo-scurve-table/1", "status": "synthetic", "sample_id": "derive-1", "coordinate": "x",
                 "cell_size_mm": 10.0, "cell_origin_mm": -5.0, "bins": 2, "entries": []}
        tpath = self.write("t.json", table)
        rc, out, err = run(["shapes", "--clusters", path, "--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster",
                            "--scurve", tpath])
        self.assertEqual(rc, 0, err)
        self.assertEqual(out["status_label"], "synthetic")
        self.assertEqual(set(out["status_labels"]), {"asimov", "synthetic"})

    def scan_doc(self, status):
        events = [{"energy": 10.0, "impact_mm": u, "cells": [[0.0, 10.0 - u], [10.0, u]]} for u in (1.0, 2.0, 3.0, 6.0, 7.0, 8.0)]
        d = {"format": "calo-position-scan/1", "sample_id": "scan-1", "coordinate": "x", "cell_size_mm": 10.0,
             "cell_origin_mm": 0.0, "events": events}
        if status is not None:
            d["status"] = status
        return d

    def test_written_table_carries_the_scan_label(self):
        spath = self.write("s.json", self.scan_doc("synthetic"))
        tpath = Path(self.scratch.name) / "table.json"
        args = ["derive-scurve", "--scan", spath, "--bins", "2", "--min-events-per-bin", "1", "--out", str(tpath)]
        rc, out, err = run(args + ["--status", "unvalidated"])
        self.assertEqual(rc, 0, err)
        written = json.loads(tpath.read_text(encoding="utf-8"))
        self.assertEqual((written["status"], written["status_labels"]), ("synthetic", ["synthetic", "unvalidated"]))
        self.assertEqual(written["status_label"], "synthetic")
        self.assertTrue(written["not_observed"])
        self.assertEqual(out["status_label"], "synthetic")
        tpath.unlink()
        rc, out, err = run(args + ["--status", "observed"])
        self.assertEqual((rc, out["status"]), (2, "rejected"))
        self.assertFalse(tpath.exists())                                       # nothing written
        spath = self.write("s.json", self.scan_doc(None))
        rc, out, err = run(args + ["--status", "observed"])                     # negative control: unlabelled scan
        self.assertEqual(rc, 0, err)
        written = json.loads(tpath.read_text(encoding="utf-8"))
        self.assertEqual((written["status"], written["status_labels"], written["not_observed"]), ("observed", ["observed"], False))
        tpath.unlink()
        spath = self.write("s.json", self.scan_doc(["asimov", "Preliminary, unvalidated"]))
        rc, out, err = run(args)                                                # all carried labels reach the file written
        self.assertEqual(rc, 0, err)
        written = json.loads(tpath.read_text(encoding="utf-8"))
        self.assertEqual((written["status"], written["status_labels"], written["not_observed"]),
                         ("asimov", ["asimov", "preliminary", "unvalidated"], True))
        tpath.unlink()
        spath = self.write("s.json", self.scan_doc("synthetic toy"))
        rc, out, err = run(args)                                                # unknown token: rejected, nothing written
        self.assertEqual((rc, out["status"]), (2, "rejected"))
        self.assertFalse(tpath.exists())


def strict(text):
    """Strict JSON: NaN and Infinity are refused (json.loads alone accepts them)."""
    def refuse(name):
        raise ValueError(f"non-strict JSON constant {name}")
    return json.loads(text, parse_constant=refuse)


def run_raw(args, timeout=120):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True, timeout=timeout)


class NonFinite(Base):
    """Non-finite numbers (T-LABELS): every float option refuses NaN, inf and 1e309 with exit 2 and strict JSON before
    anything is read or written; NaN, Infinity and overflowing literals in an input JSON are refused; a finite option whose
    result overflows is refused, never a traceback; a failed derive-scurve leaves no --out file and no temporary file."""

    def rejected(self, args, labels=("unvalidated",)):
        proc = run_raw(args)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr[-300:])
        self.assertNotIn("Traceback", proc.stderr)
        out = strict(proc.stdout)
        self.assertEqual((out["status"], out["error_kind"]), ("rejected", "invalid-input"))
        self.assertEqual(out["status_labels"], list(labels))
        return out

    def test_shapes_float_options_refuse_non_finite_values(self):
        path = self.write("c.json", doc([{"id": 1, "cells": shower(5, 5)}]))
        base = {"--seed-threshold": "4", "--w0": "4", "--cell-size-mm": "10", "--moment-w0": "4"}
        for option in base:
            for bad in ("nan", "inf", "-inf", "1e309"):
                with self.subTest(option=option, value=bad):
                    args = dict(base, **{option: bad})
                    out = self.rejected(["shapes", "--clusters", path, "--log-norm", "cluster"]
                                        + [f"{k}={v}" for k, v in args.items()])           # --w0=-inf: not an option
                    self.assertIn("not a finite number", out["error"])
        proc = run_raw(["shapes", "--clusters", path, "--log-norm", "cluster"] + [x for kv in base.items() for x in kv])
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])      # negative control: the same run with finite values
        strict(proc.stdout)

    def test_non_finite_numbers_in_an_input_are_refused(self):
        good = json.dumps(doc([{"id": 1, "cells": shower(5, 5)}]))
        energy = '"energy": %r' % shower(5, 5)[0]["energy"]
        self.assertIn(energy, good)
        for literal in ("NaN", "Infinity", "-Infinity", "1e400"):
            with self.subTest(literal=literal):
                p = Path(self.scratch.name) / "bad.json"
                p.write_text(good.replace(energy, '"energy": ' + literal, 1), encoding="utf-8")
                out = self.rejected(["shapes", "--clusters", str(p), "--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster"])
                self.assertIn("finite", out["error"])

    def test_finite_option_with_an_overflowing_result_is_refused_with_its_labels(self):
        d = dict(doc([{"id": 1, "cells": shower(5, 5)}]), status="synthetic")
        path = self.write("c.json", d)
        out = self.rejected(["shapes", "--clusters", path, "--seed-threshold", "4", "--w0", "1e308", "--log-norm", "cluster"],
                            labels=("synthetic",))
        self.assertIn("not a finite number", out["error"])

    def scan_path(self):
        events = [{"energy": 10.0, "impact_mm": u, "cells": [[0.0, 10.0 - u], [10.0, u]]} for u in (1.0, 2.0, 3.0, 6.0, 7.0, 8.0)]
        return self.write("s.json", {"format": "calo-position-scan/1", "sample_id": "scan-1", "coordinate": "x",
                                     "cell_size_mm": 10.0, "cell_origin_mm": 0.0, "events": events})

    def test_failed_derive_scurve_leaves_no_out_file(self):
        spath = self.scan_path()
        folder = Path(self.scratch.name) / "tables"
        folder.mkdir()
        tpath = folder / "table.json"
        base = ["derive-scurve", "--scan", spath, "--bins", "2", "--min-events-per-bin", "1", "--out", str(tpath)]
        for option, bad in (("--energy-tolerance", "nan"), ("--energy-tolerance", "inf"), ("--angle-tolerance-deg", "inf"),
                            ("--angle-tolerance-deg", "nan"), ("--energy-tolerance", "-0.1")):
            with self.subTest(option=option, value=bad):
                self.rejected(base + [f"{option}={bad}"])
                self.assertEqual(list(folder.iterdir()), [])             # no table, no temporary file
        proc = run_raw(base + ["--min-events-per-bin", "5"])            # too few events per bin: failed, nothing written
        self.assertEqual(proc.returncode, 1, proc.stderr[-300:])
        self.assertEqual(strict(proc.stdout)["status"], "failed")
        self.assertEqual(list(folder.iterdir()), [])
        proc = run_raw(base + ["--energy-tolerance", "0.2", "--angle-tolerance-deg", "1"])   # negative control: written
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        self.assertEqual(strict(proc.stdout)["status"], "written")
        self.assertEqual([p.name for p in folder.iterdir()], ["table.json"])
        self.assertEqual(strict(tpath.read_text(encoding="utf-8"))["entries"][0]["energy_range"], [8.0, 12.0])

    def test_existing_out_file_is_kept_when_the_run_is_refused(self):
        spath = self.write("s.json", dict(strict(Path(self.scan_path()).read_text(encoding="utf-8")), status="synthetic"))
        tpath = Path(self.scratch.name) / "kept.json"
        tpath.write_text("old\n", encoding="utf-8")
        self.rejected(["derive-scurve", "--scan", spath, "--bins", "2", "--min-events-per-bin", "1", "--out", str(tpath),
                       "--status", "observed"], labels=("synthetic",))
        self.assertEqual(tpath.read_text(encoding="utf-8"), "old\n")


    def test_integer_literal_above_the_float_maximum_is_refused(self):
        huge = "1" + "0" * 400                                           # an integer literal no float can hold
        good = json.dumps(doc([{"id": 1, "cells": shower(5, 5)}]))
        energy = '"energy": %r' % shower(5, 5)[0]["energy"]
        shapes = ["shapes", "--clusters", None, "--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster"]
        p = Path(self.scratch.name) / "bad.json"
        for literal in (huge, "-" + huge):
            with self.subTest(where="shapes cell energy", literal=literal[:3]):
                p.write_text(good.replace(energy, '"energy": ' + literal, 1), encoding="utf-8")
                out = self.rejected([str(p) if a is None else a for a in shapes])
                self.assertIn("more than the float maximum", out["error"])
        p.write_text(good.replace(energy, '"energy": 1', 1), encoding="utf-8")   # negative control: a plain integer runs
        proc = run_raw([str(p) if a is None else a for a in shapes])
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        strict(proc.stdout)
        folder = Path(self.scratch.name) / "tables"
        folder.mkdir()
        tpath = folder / "table.json"

        def scan(energy, value):
            events = [{"energy": 10, "impact_mm": u, "cells": [[0.0, 10.0 - u], [10.0, u]]} for u in (1.0, 2.0, 3.0, 6.0, 7.0, 8.0)]
            text = json.dumps({"format": "calo-position-scan/1", "sample_id": "scan-1", "coordinate": "x", "cell_size_mm": 10.0,
                               "cell_origin_mm": 0.0, "events": events})
            text = text.replace('"energy": 10', '"energy": ' + energy, 1).replace("[10.0, 1.0]", "[10.0, %s]" % value, 1)
            sp = Path(self.scratch.name) / "scan.json"
            sp.write_text(text, encoding="utf-8")
            return ["derive-scurve", "--scan", str(sp), "--bins", "2", "--min-events-per-bin", "1", "--out", str(tpath)]

        for where, args in (("scan energy", scan(huge, "1.0")), ("scan cell value", scan("10", huge))):
            with self.subTest(where=where):
                out = self.rejected(args)
                self.assertIn("more than the float maximum", out["error"])
                self.assertEqual(list(folder.iterdir()), [])             # nothing written, no staging file
        proc = run_raw(scan("10", "1"))                                  # negative control: integers in range are written
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        self.assertEqual(strict(proc.stdout)["status"], "written")
        self.assertEqual([q.name for q in folder.iterdir()], ["table.json"])

    def test_write_failing_after_staging_leaves_no_staging_file(self):
        spath = self.scan_path()
        folder = Path(self.scratch.name) / "w"
        folder.mkdir()
        target = folder / "existing-dir"                                 # --out names an existing directory
        target.mkdir()
        for args in (["derive-scurve", "--scan", spath, "--bins", "2", "--min-events-per-bin", "1", "--out", str(target)],
                     ["example", "--out", str(target)]):
            with self.subTest(subcommand=args[0]):
                out = self.rejected(args)                               # no input label carried: unvalidated
                self.assertIn("cannot be written", out["error"])
                self.assertEqual([q.name for q in folder.iterdir()], ["existing-dir"])   # no staging file left
                self.assertTrue(target.is_dir())
                self.assertEqual(list(target.iterdir()), [])
        # An existing --out file and os.replace failing after the staging file is written: the old file is unchanged.
        old = folder / "old.json"
        old.write_text("old\n", encoding="utf-8")
        code = ("import os, runpy, sys\n"
                "def refuse(src, dst):\n"
                "    assert os.path.getsize(src) > 0\n"
                "    raise PermissionError(13, 'Permission denied')\n"
                "os.replace = refuse\n"
                "sys.argv = [sys.argv[1]] + sys.argv[2:]\n"
                "runpy.run_path(sys.argv[0], run_name='__main__')\n")
        for args in (["derive-scurve", "--scan", spath, "--bins", "2", "--min-events-per-bin", "1", "--out", str(old)],
                     ["example", "--out", str(old)]):
            with self.subTest(subcommand=args[0], case="replace fails"):
                proc = subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPT), *args], capture_output=True, text=True,
                                      timeout=120)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr[-300:])
                self.assertNotIn("Traceback", proc.stderr)
                self.assertIn("cannot be written", strict(proc.stdout)["error"])
                self.assertEqual(old.read_text(encoding="utf-8"), "old\n")
                self.assertEqual(sorted(q.name for q in folder.iterdir()), ["existing-dir", "old.json"])
        proc = run_raw(["example", "--out", str(old)])                   # negative control: the write succeeds
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        self.assertEqual(strict(old.read_text(encoding="utf-8"))["status"], "synthetic")
        self.assertEqual(sorted(q.name for q in folder.iterdir()), ["existing-dir", "old.json"])


class Overflow(Base):
    """Finite inputs whose intermediates overflow (rework 2, R/1): a labelled rejection (exit 2, strict JSON, the labels
    carried so far, nothing written), never a traceback; the same documents with ordinary values run (negative controls).
    A written file gets the umask default or the replaced file's mode (R/2)."""

    rejected = NonFinite.rejected
    scan_path = NonFinite.scan_path

    def test_shapes_cells_of_1e308_are_refused_with_their_labels(self):
        two = lambda e: [cell(0, 0, e), cell(1, 0, e)]                  # noqa: E731
        args = ["--seed-threshold", "4", "--w0", "4"]
        for norm in ("cluster", "layer", "array"):
            with self.subTest(log_norm=norm):
                path = self.write("big.json", dict(doc([{"id": 1, "cells": two(1e308)}]), status="synthetic"))
                out = self.rejected(["shapes", "--clusters", path, "--log-norm", norm] + args, labels=("synthetic",))
                self.assertIn("not a finite number", out["error"])
                path = self.write("ok.json", dict(doc([{"id": 1, "cells": two(1.0)}]), status="synthetic"))
                proc = run_raw(["shapes", "--clusters", path, "--log-norm", norm] + args)   # negative control
                self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
                self.assertEqual(strict(proc.stdout)["status_labels"], ["synthetic"])
        # positions of 1e200 mm: the squared deviation of the layer RMS overflows (float ** would raise OverflowError)
        far = [cell(0, 0, 1.0, x=-1e200), cell(1, 0, 1.0, x=1e200)]
        out = self.rejected(["shapes", "--clusters", self.write("far.json", doc([{"id": 1, "cells": far}])),
                             "--log-norm", "cluster"] + args)
        self.assertIn("not a finite number", out["error"])

    def big_scan(self, value, status=None):
        """Two cells of `value` GeV per event; value None gives the ordinary profile [10 - u, u] (both bins filled)."""
        events = [{"energy": 10.0, "impact_mm": u,
                   "cells": [[0.0, 10.0 - u], [10.0, u]] if value is None else [[0.0, value], [10.0, value]]}
                  for u in (1.0, 2.0, 6.0, 7.0)]
        d = {"format": "calo-position-scan/1", "sample_id": "scan-big", "coordinate": "x", "cell_size_mm": 10.0,
             "cell_origin_mm": 0.0, "events": events}
        if status:
            d["status"] = status
        return self.write("scan-big.json", d)

    def test_derive_scurve_on_cells_of_1e308_is_refused_and_writes_nothing(self):
        folder = Path(self.scratch.name) / "tables"
        folder.mkdir()
        tpath = folder / "table.json"
        base = ["derive-scurve", "--bins", "2", "--min-events-per-bin", "1", "--out", str(tpath)]
        out = self.rejected(base + ["--scan", self.big_scan(1e308, "synthetic")], labels=("synthetic",))
        self.assertIn("not a finite number", out["error"])
        self.assertEqual(list(folder.iterdir()), [])                     # no table, no staging file
        proc = run_raw(base + ["--scan", self.big_scan(None, "synthetic")])  # negative control: written
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        self.assertEqual([q.name for q in folder.iterdir()], ["table.json"])

    def test_backstop_turns_overflow_and_nan_conversion_into_a_rejection(self):
        # a numeric error not caught where it was computed (a patched handler): rejected; any other ValueError is a bug
        code = ("import runpy, sys\n"
                "kind = sys.argv.pop(1)\n"
                "g = runpy.run_path(sys.argv[1], run_name='calorimeter_cluster_shapes')\n"
                "def boom(a):\n"
                "    g['carry_labels']({'status': 'synthetic'}, 'patched')\n"
                "    if kind == 'overflow':\n"
                "        raise OverflowError(34, 'Numerical result out of range')\n"
                "    if kind == 'nan':\n"
                "        int(float('nan'))\n"
                "    if kind == 'domain':\n"
                "        __import__('math').log(0.0)\n"
                "    raise ValueError('an unrelated bug')\n"
                "g['main'].__globals__['cmd_example'] = boom\n"
                "sys.exit(g['main'](sys.argv[2:]))\n")
        for kind in ("overflow", "nan", "domain"):
            with self.subTest(kind=kind):
                proc = subprocess.run([sys.executable, "-B", "-c", code, kind, str(SCRIPT), "example"], capture_output=True,
                                      text=True, timeout=120)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr[-300:])
                self.assertNotIn("Traceback", proc.stderr)
                out = strict(proc.stdout)
                self.assertEqual((out["status"], out["status_labels"]), ("rejected", ["synthetic"]))
                self.assertIn("not a finite number", out["error"])
        proc = subprocess.run([sys.executable, "-B", "-c", code, "other", str(SCRIPT), "example"], capture_output=True,
                              text=True, timeout=120)
        self.assertEqual(proc.returncode, 1)                             # negative control: an unrelated error is not hidden
        self.assertIn("an unrelated bug", proc.stderr)

    def test_written_file_mode_is_the_umask_default_or_the_replaced_files(self):
        mask = os.umask(0)
        os.umask(mask)
        fresh = Path(self.scratch.name) / "fresh.json"
        proc = run_raw(["example", "--out", str(fresh)])
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        self.assertEqual(fresh.stat().st_mode & 0o777, 0o666 & ~mask)     # mkstemp alone gives 0600
        os.chmod(str(fresh), 0o640)
        proc = run_raw(["example", "--out", str(fresh)])
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        self.assertEqual(fresh.stat().st_mode & 0o777, 0o640)             # the replaced file's mode is kept
        table = Path(self.scratch.name) / "table.json"
        proc = run_raw(["derive-scurve", "--scan", self.scan_path(), "--bins", "2", "--min-events-per-bin", "1",
                        "--out", str(table)])
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        self.assertEqual(table.stat().st_mode & 0o777, 0o666 & ~mask)


class Refusals(Base):
    def test_invalid_inputs_exit_2(self):
        good = doc([{"id": 1, "cells": shower(5, 5)}])
        for bad, extra in ((dict(good, format="other/1"), []), (dict(good, energy_unit="MeV"), []),
                           (doc([{"id": 1, "cells": []}]), []), (good, ["--array-size", "4"])):
            with self.subTest(bad=bad.get("format"), extra=extra):
                out = self.shapes(bad, "--w0", "4", "--log-norm", "cluster", *extra, code=2)
                self.assertEqual(out["status"], "rejected")
                self.assertEqual(out["error_kind"], "invalid-input")


class ScurveTableFields(Base):
    """F-ECALPOS item 3: read_scurve checks every number of an S-curve table (cell_origin_mm, bins an integer in
    [1, 10000], each entry's energy_range, angle_range_deg and correction_mm finite numbers): a malformed table is a labelled
    exit-2 rejection, never a TypeError traceback. The valid table is the negative control (it runs)."""

    rejected = NonFinite.rejected

    def table(self, **changes):
        t = {"format": "calo-scurve-table/1", "sample_id": "derive-1", "coordinate": "x", "cell_size_mm": 10.0,
             "cell_origin_mm": -5.0, "bins": 2, "entries": [
                 {"energy": 10.0, "angle_deg": 0.0, "energy_range": [5.0, 15.0], "angle_range_deg": [-1.0, 1.0],
                  "correction_mm": [0.3, -0.3]}]}
        entry = changes.pop("entry", None)
        if entry is not None:
            t["entries"] = [dict(t["entries"][0], **entry)]
        t.update(changes)
        return self.write("t.json", t)

    def run_with(self, tpath):
        cells = [cell(0, 0, 8.0, x=1.0), cell(1, 0, 2.0, x=11.0)]
        path = self.write("c.json", dict(doc([{"id": 1, "cells": cells, "angle_deg": 0.0}]), status="synthetic"))
        return ["shapes", "--clusters", path, "--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster",
                "--scurve", tpath]

    def test_malformed_table_fields_are_refused_with_their_labels(self):
        cases = {"origin string": {"cell_origin_mm": "abc"}, "origin null": {"cell_origin_mm": None},
                 "bins 0": {"bins": 0, "entries": []}, "bins string": {"bins": "2"}, "bins float": {"bins": 2.0},
                 "bins bool": {"bins": True}, "bins too many": {"bins": 10001},
                 "bins too many with a correction per bin": {"bins": 10001, "entry": {"correction_mm": [0.0] * 10001}},
                 "entries null": {"entries": None},
                 "entries not a list": {"entries": {"a": 1}}, "entry not an object": {"entries": [7]},
                 "energy_range string": {"entry": {"energy_range": "5-15"}},
                 "energy_range one value": {"entry": {"energy_range": [5.0]}},
                 "energy_range string value": {"entry": {"energy_range": ["5", 15.0]}},
                 "angle_range_deg null": {"entry": {"angle_range_deg": None}},
                 "angle_range_deg bool": {"entry": {"angle_range_deg": [False, 1.0]}},
                 "correction string": {"entry": {"correction_mm": ["a", -0.3]}},
                 "correction null": {"entry": {"correction_mm": [None, -0.3]}},
                 "correction not a list": {"entry": {"correction_mm": "0.3"}}}
        for name, changes in cases.items():
            with self.subTest(case=name):
                out = self.rejected(self.run_with(self.table(**changes)), labels=("synthetic",))
                self.assertIn("S-curve table", out["error"])
        proc = run_raw(self.run_with(self.table()))                     # negative control: the valid table corrects
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        out = strict(proc.stdout)
        self.assertIsNotNone(out["clusters"][0]["position"]["corrected"])
        proc = run_raw(self.run_with(self.table(bins=1, entry={"correction_mm": [0.1]})))   # bins 1 is allowed
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        proc = run_raw(self.run_with(self.table(bins=10000, entry={"correction_mm": [0.0] * 10000})))   # the maximum
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])


class GridFields(Base):
    """F-ECALPOS session 2: the --clusters grid refuses nx or ny below 1 (labelled exit 2), as the product grid does; a
    1x1 grid is the negative control."""

    rejected = NonFinite.rejected

    def test_grid_without_cells_along_an_axis_is_refused(self):
        cells = shower(5, 5, half=1)
        args = ["--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster"]
        for grid in ({"nx": 0, "ny": 11}, {"nx": 11, "ny": 0}, {"nx": -2}, {"nx": 11, "ny": -1},
                     # session 3: a crack list that is not a list of integers in [0, n] gave a TypeError traceback
                     {"nx": 11, "cracks_ix": 5}, {"nx": 11, "cracks_ix": None}, {"nx": 11, "ny": 11, "cracks_iy": 1.5},
                     {"nx": 11, "cracks_ix": [2.5]}, {"nx": 11, "cracks_ix": [True]}, {"nx": 11, "cracks_ix": [12]},
                     {"nx": 11, "ny": 11, "cracks_iy": [-1]}, {"nx": 11, "cracks_ix": {"a": 3}}):
            with self.subTest(grid=grid):
                path = self.write("g.json", dict(doc([{"id": 1, "cells": cells}], grid={"0": grid}), status="synthetic"))
                out = self.rejected(["shapes", "--clusters", path] + args, labels=("synthetic",))
                self.assertIn("grid", out["error"])
        path = self.write("g1.json", dict(doc([{"id": 1, "cells": cells}], grid={"0": {"nx": 1}}), status="synthetic"))
        proc = run_raw(["shapes", "--clusters", path] + args)          # negative control: nx 1 (ny default 1) runs
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        self.assertEqual(strict(proc.stdout)["status_labels"], ["synthetic"])
        # negative control: cracks at the bounds 0 and n (and inside) run
        path = self.write("g2.json", dict(doc([{"id": 1, "cells": cells}],
                                              grid={"0": {"nx": 11, "ny": 11, "cracks_ix": [0, 5, 11], "cracks_iy": [11]}}),
                                          status="synthetic"))
        proc = run_raw(["shapes", "--clusters", path] + args)
        self.assertEqual(proc.returncode, 0, proc.stderr[-300:])
        self.assertTrue(strict(proc.stdout)["clusters"][0]["edge_checked"])


class WeightedMeanFinite(Base):
    """F-ECALPOS item 5: weighted_mean refuses a sum of weights or a weighted sum that overflows where it is computed, so
    the rejection names it (dropping its _finite checks would leave only the later, unnamed 'a result is not a finite
    number'). Ordinary cells are the negative control."""

    rejected = NonFinite.rejected

    def closure(self, cells):
        events = [{"energy": 10.0, "impact_mm": u, "cells": cells} for u in (1.0, 2.0, 6.0, 7.0)]
        path = self.write("s.json", {"format": "calo-position-scan/1", "sample_id": "s", "status": "synthetic",
                                     "cell_size_mm": 10.0, "cell_origin_mm": 0.0, "events": events})
        return ["closure", "--scan", path, "--method", "linear", "--resolution-mm", "1", "--max-fraction", "0.2",
                "--bins", "2", "--min-events-per-bin", "1"]

    def test_overflowing_sums_are_named_where_they_are_computed(self):
        out = self.rejected(self.closure([[0.0, 1e308], [10.0, 1e308]]), labels=("synthetic",))
        self.assertIn("a sum of weights is not a finite number", out["error"])
        out = self.rejected(self.closure([[1e300, 1e10], [1e300, 1e10]]), labels=("synthetic",))
        self.assertIn("a weighted mean is not a finite number", out["error"])
        proc = run_raw(self.closure([[0.0, 1.0], [10.0, 1.0]]))         # negative control: ordinary cells run
        self.assertIn(proc.returncode, (0, 1), proc.stderr[-300:])
        self.assertEqual(strict(proc.stdout)["status_labels"], ["synthetic"])


if __name__ == "__main__":
    unittest.main()
