"""T-PDF: multisample_pid.py build-pdfs builds the per-layer reference PDFs that likelihood reads.

Oracles are written here from counts and closed forms, never from the tool and never importing it:
- counts: an exhaustive 3-layer x 4-bin grid of control tracks (every combination of bins once) plus a few
  hand-placed tracks; the expected contents are 16 per bin plus the hand count, exact;
- n_eff = (sum w)^2 / sum w^2 of the weights in the test;
- round trip (positive control): LLR = sum_l ln[(n_s,l / N_s,l / width) / (n_b,l / N_b,l / width)] from the test's own
  counts, to 1e-12 relative; swap control (--signal-value 0 flips every sign); identical species give LLR = 0;
- negative controls: fully correlated layers (one draw copied into every layer) fail the n-layer independence test,
  while independent layers with the same marginals pass it; a value outside the edges fails the build and writes no
  file, also when it lies only in the held-out half.
Tolerances, seeds and sample sizes are fixed before the first run. All inputs are SYNTHETIC.
"""
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "skills" / "hep-detector" / "scripts" / "multisample_pid.py"
LAYERS = ("a", "b", "c")
EDGES = [0.0, 1.0, 3.0, 4.0, 8.0]  # unequal widths: the width must cancel in the LLR
CENTRES = [0.5, 2.0, 3.5, 6.0]
SEED = 20261123  # the tool's split and shuffle seed
DATA_SEED = 314159  # the generator of the synthetic sample, kept apart from SEED
TRACKS = 4000
REL = 1e-12


def run(*args):
    res = subprocess.run([sys.executable, "-B", str(TOOL), *map(str, args)], capture_output=True, text=True,
                         timeout=120)
    return res.returncode, json.loads(res.stdout)


def grid_tracks():
    return [(CENTRES[i], CENTRES[j], CENTRES[k]) for i in range(4) for j in range(4) for k in range(4)]


# hand-placed extra tracks, as bin indices per layer; 3.0 sits on an interior edge and belongs to bin 2
SIGNAL_EXTRA = [(3.0, 6.0, 6.0), (7.9, 6.0, 0.5)]   # bins (2, 3, 3), (3, 3, 0)
BACKGROUND_EXTRA = [(0.0, 0.5, 2.0)]                 # bins (0, 0, 1)
SIGNAL_COUNTS = {"a": [16, 16, 17, 17], "b": [16, 16, 16, 18], "c": [17, 16, 16, 17]}
BACKGROUND_COUNTS = {"a": [17, 16, 16, 16], "b": [17, 16, 16, 16], "c": [16, 17, 16, 16]}


def bin_of(x):
    for i in range(4):
        if EDGES[i] <= x < EDGES[i + 1]:
            return i
    raise AssertionError(x)


class Base(unittest.TestCase):
    def setUp(self):
        self.workdir = tempfile.TemporaryDirectory()
        self.d = Path(self.workdir.name)
        self.edges = self.write_json("edges.json", {"edges": EDGES})

    def tearDown(self):
        self.workdir.cleanup()

    def write_json(self, name, doc):
        path = self.d / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path

    def write_csv(self, name, header, rows):
        path = self.d / name
        lines = [",".join(header)] + [",".join(str(v) for v in r) for r in rows]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def control(self, name="control.csv", signal=None, background=None):
        signal = grid_tracks() + SIGNAL_EXTRA if signal is None else signal
        background = grid_tracks() + BACKGROUND_EXTRA if background is None else background
        rows = [list(t) + [1] for t in signal] + [list(t) + [0] for t in background]
        return self.write_csv(name, list(LAYERS) + ["y"], rows)

    def build(self, control, out="pdfs.json", *extra, edges=None):
        return run("build-pdfs", control, "--layers", ",".join(LAYERS), "--label-column", "y", "--edges",
                   edges or self.edges, "--out", self.d / out, "--status", "synthetic", *extra)

    def log_ratio(self, pdfs, event):
        path = self.write_csv("one.csv", list(LAYERS), [event])
        code, out = run("likelihood", path, "--layers", ",".join(LAYERS), "--pdfs", pdfs)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["events"], 1)
        return out["llr_summary"]["mean"]


class Counts(Base):
    def test_contents_equal_the_hand_counts(self):
        code, out = self.build(self.control())
        self.assertEqual(code, 0, out)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["status_label"], "synthetic")
        self.assertEqual(out["label"], "[General method]")
        written = json.loads((self.d / "pdfs.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(written["layers"]), sorted(LAYERS))
        for c in LAYERS:
            self.assertEqual(written["layers"][c]["edges"], EDGES)
            self.assertEqual(written["layers"][c]["signal"], SIGNAL_COUNTS[c])
            self.assertEqual(written["layers"][c]["background"], BACKGROUND_COUNTS[c])
            rep = out["pdf_layers"][c]
            self.assertEqual(rep["signal"]["entries_per_bin"], SIGNAL_COUNTS[c])
            self.assertEqual(rep["signal"]["entries_total"], 66)
            self.assertEqual(rep["background"]["entries_total"], 65)
            self.assertEqual(rep["signal"]["n_eff"], 66.0)  # unit weights: n_eff = N
            self.assertEqual(rep["signal"]["out_of_edges"], {"below": 0, "above": 0})
        self.assertIn("independence assumed", out["correlations"])
        self.assertIn("--min-entries", out["defaults_used"])

    def test_weights_and_n_eff(self):
        # signal: the grid with weight 1 plus two tracks of weight 2.5 and 0.5; background: the grid with weight 2
        sig = [list(t) + [1, 1.0] for t in grid_tracks()] + [[0.5, 0.5, 0.5, 1, 2.5], [6.0, 6.0, 6.0, 1, 0.5]]
        bkg = [list(t) + [0, 2.0] for t in grid_tracks()]
        path = self.write_csv("weighted.csv", list(LAYERS) + ["y", "w"], sig + bkg)
        code, out = self.build(path, "pdfs.json", "--weight-column", "w")
        self.assertEqual(code, 0, out)
        sw = 64 * 1.0 + 2.5 + 0.5
        sw2 = 64 * 1.0 + 2.5 ** 2 + 0.5 ** 2
        for c in LAYERS:
            rep = out["pdf_layers"][c]
            self.assertEqual(rep["signal"]["contents"], [16 + 2.5, 16.0, 16.0, 16 + 0.5])
            self.assertEqual(rep["signal"]["entries_per_bin"], [17, 16, 16, 17])
            self.assertAlmostEqual(rep["signal"]["n_eff"], sw * sw / sw2, delta=REL * sw)
            self.assertEqual(rep["background"]["contents"], [32.0] * 4)
            self.assertAlmostEqual(rep["background"]["n_eff"], 64.0, delta=REL * 64)

    def test_thin_and_empty_bins_are_reported(self):
        sig = [(0.5, 0.5, 0.5)] * 12 + [(2.0, 2.0, 2.0)] * 3
        bkg = [(0.5, 2.0, 3.5)] * 12 + [(6.0, 6.0, 6.0)] * 12
        code, out = self.build(self.control(signal=sig, background=bkg))
        self.assertEqual(code, 0, out)
        rep = out["pdf_layers"]["a"]["signal"]
        self.assertEqual(rep["empty_bins"], [2, 3])
        self.assertEqual(rep["thin_bins"], [1])  # 3 entries < 10
        self.assertTrue(any("thin tails" in w for w in out["warnings"]), out["warnings"])
        self.assertTrue(any("empty bin" in w for w in out["warnings"]), out["warnings"])


class RoundTrip(Base):
    EVENTS = [(0.5, 2.0, 6.0), (3.0, 3.5, 0.5), (6.0, 6.0, 6.0), (0.0, 7.99, 1.0), (2.0, 0.5, 3.9)]

    def expected(self, event, sig_counts, bkg_counts):
        total = 0.0
        for c, x in zip(LAYERS, event):
            i = bin_of(x)
            width = EDGES[i + 1] - EDGES[i]
            ps = sig_counts[c][i] / sum(sig_counts[c]) / width
            pb = bkg_counts[c][i] / sum(bkg_counts[c]) / width
            total += math.log(ps / pb)
        return total

    def test_likelihood_reads_the_built_file(self):
        code, out = self.build(self.control())
        self.assertEqual(code, 0, out)
        pdfs = self.d / "pdfs.json"
        for event in self.EVENTS:
            want = self.expected(event, SIGNAL_COUNTS, BACKGROUND_COUNTS)
            got = self.log_ratio(pdfs, event)
            self.assertNotEqual(want, 0.0)
            self.assertAlmostEqual(got, want, delta=REL * max(1.0, abs(want)))

    def test_swap_flips_every_sign(self):
        control = self.control()
        self.assertEqual(self.build(control, "pdfs.json")[0], 0)
        code, out = self.build(control, "swapped.json", "--signal-value", "0")
        self.assertEqual(code, 0, out)
        for event in self.EVENTS:
            a = self.log_ratio(self.d / "pdfs.json", event)
            b = self.log_ratio(self.d / "swapped.json", event)
            self.assertAlmostEqual(a, -b, delta=REL * max(1.0, abs(a)))

    def test_identical_species_give_zero(self):
        same = grid_tracks() + SIGNAL_EXTRA
        code, out = self.build(self.control(signal=same, background=same))
        self.assertEqual(code, 0, out)
        for event in self.EVENTS:
            self.assertEqual(self.log_ratio(self.d / "pdfs.json", event), 0.0)


class Pooled(Base):
    def test_pooled_counts_are_the_sum_of_the_layers(self):
        code, out = self.build(self.control(), "pooled.json", "--pooled")
        self.assertEqual(code, 0, out)
        self.assertIn("layer-averaged PDF (a stated simplification)", out["pdf_mode"])
        written = json.loads((self.d / "pooled.json").read_text(encoding="utf-8"))
        self.assertIn("layer-averaged PDF (a stated simplification)", written["pdf_mode"])
        want_s = [sum(SIGNAL_COUNTS[c][i] for c in LAYERS) for i in range(4)]
        want_b = [sum(BACKGROUND_COUNTS[c][i] for c in LAYERS) for i in range(4)]
        for c in LAYERS:
            self.assertEqual(written["layers"][c]["signal"], want_s)
            self.assertEqual(written["layers"][c]["background"], want_b)

    def test_pooled_needs_one_set_of_edges(self):
        edges = self.write_json("per.json", {"layers": {"a": {"edges": EDGES}, "b": {"edges": EDGES},
                                                        "c": {"edges": [0.0, 2.0, 8.0]}}})
        code, out = self.build(self.control(), "pooled.json", "--pooled", edges=edges)
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "rejected")


def gaussian_sample(correlated):
    """Signal N(1, 1), background N(0, 1) per layer, 4 layers; correlated: one draw copied into every layer."""
    rng = random.Random(DATA_SEED)
    rows = []
    for label, mean in ((1, 1.0), (0, 0.0)):
        for _ in range(TRACKS):
            if correlated:
                x = rng.gauss(mean, 1.0)
                rows.append([x] * 4 + [label])
            else:
                rows.append([rng.gauss(mean, 1.0) for _ in range(4)] + [label])
    return rows


class IndependenceNegativeControl(Base):
    def check(self, correlated):
        path = self.write_csv("gauss.csv", ["l1", "l2", "l3", "l4", "y"], gaussian_sample(correlated))
        edges = self.write_json("gauss_edges.json", {"edges": [-8.0 + 0.5 * k for k in range(35)]})
        out_file = self.d / "gauss_pdfs.json"
        code, out = run("build-pdfs", path, "--layers", "l1,l2,l3,l4", "--label-column", "y", "--edges", edges,
                        "--out", out_file, "--independence-check", "--holdout-fraction", "0.5", "--seed", SEED,
                        "--status", "synthetic")
        return code, out, out_file

    def test_correlated_layers_fail(self):
        code, out, out_file = self.check(correlated=True)
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        block = out["independence_check"]
        self.assertEqual(block["verdict"], "inconsistent")
        self.assertEqual(block["n_layers"], 4)
        # identical copies: the measured misid is the single-layer one, far above the independent prediction
        self.assertGreater(block["measured"]["misid"], block["predicted"]["misid"])
        self.assertGreater(block["measured"]["misid_interval_verdict_cl"][0],
                           block["predicted"]["misid_interval_verdict_cl"][1])
        self.assertFalse(out_file.exists())
        self.assertIsNone(out["pdf_file"])

    def test_independent_layers_pass(self):
        code, out, out_file = self.check(correlated=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["independence_check"]["verdict"], "consistent")
        self.assertIn("precision", out["independence_check"]["meaning"])
        self.assertTrue(out_file.exists())
        self.assertIn("--efficiency", out["defaults_used"])


class CoverageNegativeControl(Base):
    def test_value_above_the_last_edge_fails(self):
        bkg = grid_tracks() + [(0.5, 9.0, 0.5)]
        code, out = self.build(self.control(background=bkg))
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(out["pdf_layers"]["b"]["background"]["out_of_edges"], {"below": 0, "above": 1})
        self.assertEqual(out["pdf_layers"]["a"]["background"]["out_of_edges"], {"below": 0, "above": 0})
        self.assertFalse((self.d / "pdfs.json").exists())
        edges = self.write_json("wide.json", {"edges": EDGES[:-1] + [10.0]})
        code, out = self.build(self.control(background=bkg), edges=edges)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.d / "pdfs.json").exists())

    def test_value_on_the_last_edge_is_outside(self):
        code, out = self.build(self.control(signal=grid_tracks() + [(8.0, 0.5, 0.5)]))
        self.assertEqual(code, 1, out)
        self.assertEqual(out["pdf_layers"]["a"]["signal"]["out_of_edges"]["above"], 1)

    def test_held_out_value_outside_the_edges_fails(self):
        # one background track above the last edge; over the seeds tried it lands either in the build half or in the
        # held-out half, and both must give failed (exit 1, no file), never rejected
        bkg = grid_tracks() + [(0.5, 9.0, 0.5)]
        control = self.control(background=bkg)
        held_out_seen = False
        for seed in range(1, 13):
            code, out = self.build(control, "pdfs.json", "--independence-check", "--holdout-fraction", "0.8",
                                   "--seed", seed)
            self.assertEqual(code, 1, out)
            self.assertEqual(out["status"], "failed")
            self.assertFalse((self.d / "pdfs.json").exists())
            rep = out["pdf_layers"]["b"]["background"]
            self.assertEqual(rep["out_of_edges"]["above"] + rep["out_of_edges_holdout"]["above"], 1)
            if rep["out_of_edges_holdout"]["above"] == 1:
                held_out_seen = True
                self.assertEqual(rep["out_of_edges"], {"below": 0, "above": 0})
                self.assertIn("(held out)", out["error"])
        self.assertTrue(held_out_seen, "no seed put the out-of-edge track in the held-out half")

    def test_negative_summed_bin_fails(self):
        sig = [list(t) + [1, 1.0] for t in grid_tracks()] + [[0.5, 0.5, 0.5, 1, -20.0]]
        bkg = [list(t) + [0, 1.0] for t in grid_tracks()]
        path = self.write_csv("neg.csv", list(LAYERS) + ["y", "w"], sig + bkg)
        code, out = self.build(path, "pdfs.json", "--weight-column", "w")
        self.assertEqual(code, 1, out)
        self.assertIn("negative summed weight in bin(s) [0]", out["error"])
        self.assertFalse((self.d / "pdfs.json").exists())


class Rejected(Base):
    def assert_rejected(self, code, out):
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "rejected")
        self.assertFalse((self.d / "pdfs.json").exists())

    def test_non_finite_cell(self):
        path = self.write_csv("nan.csv", list(LAYERS) + ["y"], [[0.5, "nan", 0.5, 1], [0.5, 0.5, 0.5, 0]])
        self.assert_rejected(*self.build(path))

    def test_bad_label(self):
        path = self.write_csv("lab.csv", list(LAYERS) + ["y"], [[0.5, 0.5, 0.5, 2], [0.5, 0.5, 0.5, 0]])
        self.assert_rejected(*self.build(path))

    def test_missing_species(self):
        path = self.write_csv("one.csv", list(LAYERS) + ["y"], [[0.5, 0.5, 0.5, 1]])
        self.assert_rejected(*self.build(path))

    def test_edges_not_increasing(self):
        edges = self.write_json("bad.json", {"edges": [0.0, 2.0, 2.0, 8.0]})
        self.assert_rejected(*self.build(self.control(), edges=edges))

    def test_layer_without_edges(self):
        edges = self.write_json("part.json", {"layers": {"a": {"edges": EDGES}}})
        self.assert_rejected(*self.build(self.control(), edges=edges))

    def test_check_without_seed(self):
        self.assert_rejected(*self.build(self.control(), "pdfs.json", "--independence-check",
                                         "--holdout-fraction", "0.5"))

    def test_missing_control_file(self):
        code, out = self.build(self.d / "absent.csv")
        self.assert_rejected(code, out)
        self.assertIn("cannot read", out["error"])


if __name__ == "__main__":
    unittest.main()
