"""cherenkov_ring_reconstruction.py check-discrete and check-velocity: the closure checks and negative controls of the
Tool hooks of skills/hep-detector/references/cherenkov-ring-reconstruction.md, on seeded synthetic samples drawn by
the independent forward ray trace of test_cherenkov_ring_reconstruction.py (uniform emission depth, Gaussian angle
spread, pixel efficiency, random background), never by the tool.

Expected outcomes (fixed before the first run):
- a correct model passes check-discrete; its m_h/m_true momentum-scaled controls give median Delta ln L <= 0 where
  they apply, and pairs where they do not apply are listed, not counted;
- negative control: the same sample reconstructed with a wrong refractive index (1.06 for a sample drawn at 1.05)
  fails;
- too few tracks per bin is inconclusive; qualifying bins that miss the momentum range in use are inconclusive;
- a correct velocity sample passes check-velocity, with the momentum and N_0 controls failing as required where
  they apply;
- negative control: momenta mis-scaled by 5 % fail;
- a missing threshold (fixed before the run) and an N_0 factor whose Z^2 shift is within the peak margin are exit 2.
All inputs are SYNTHETIC; outputs carry status_label synthetic.
"""
import copy
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.skills.hep_detector.test_cherenkov_ring_reconstruction import generate, proximity_input

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills/hep-detector/scripts/cherenkov_ring_reconstruction.py"
TIMEOUT = 300
DISCRETE = {"momentum_edges_gev": [2.0, 3.0, 4.0], "min_tracks": 10, "separation_threshold": 3.0, "median_margin": 1.0,
            "working_point_cut": 0.0, "misid_margin": 0.1, "control_min_widths": 2.0,
            "momentum_range_in_use_gev": [2.0, 4.0], "measured_width_rad": 0.006}
VELOCITY = {"momentum_edges_gev": [4.0, 8.0, 12.0], "min_tracks": 20, "pull_mean_margin": 0.4, "pull_width_margin": 0.4,
            "reference_error_fraction": 0.5, "z2_peak_margin": 0.3, "z2_width_max": 0.8, "momentum_scale_factor": 0.9,
            "control_min_spreads": 1.5, "n0_scale_factor": 0.5, "momentum_range_in_use_gev": [4.0, 12.0]}


def base(hyps=("e", "mu", "pi", "K", "p")):
    doc = proximity_input(thickness=20.0, n0=12.0, sigma=0.018, grid=(16, 16, 8.0, 7.0), background=0.002, hyps=hyps)
    doc["pixels"]["subdivisions"] = 2
    return doc


def discrete_sample():
    doc = base()
    rng = random.Random(4)
    tracks = []
    for sp in ("pi", "K", "p"):
        for k in range(30):
            tracks.append((sp, 2.0 + (k % 2) + rng.random(), rng.uniform(-3, 3), rng.uniform(-3, 3),
                           rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03)))
    doc["events"] = generate(doc, tracks, seed=4)
    doc["check_discrete"] = dict(DISCRETE)
    return doc


def velocity_sample():
    doc = base(("pi", "K", "p"))
    doc["reference_hypothesis"] = "p"
    rng = random.Random(8)
    tracks = [("p", 4.0 + 4.0 * (k % 2) + 4.0 * rng.random(), rng.uniform(-3, 3), rng.uniform(-3, 3), 0.0, 0.0)
              for k in range(60)]
    doc["events"] = generate(doc, tracks, seed=8)
    for ev in doc["events"]:
        for t in ev["tracks"]:
            del t["true_species"]
            t["reference"] = {"mass_gev": 0.93827208816, "charge": 1, "momentum_relative_error": 0.005}
    doc["check_velocity"] = dict(VELOCITY)
    return doc


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.discrete = discrete_sample()
        cls.velocity = velocity_sample()

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def run_check(self, command, doc, name):
        path = Path(self.scratch.name) / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", str(SCRIPT), command, "--input", str(path)],
                              capture_output=True, text=True, timeout=TIMEOUT, check=False)
        return done.returncode, json.loads(done.stdout)

    def test_a_correct_discrete_model_passes_and_its_controls_fail(self):
        code, out = self.run_check("check-discrete", self.discrete, "d_ok.json")
        self.assertEqual((code, out["check_status"]), (0, "passed"), out.get("reason"))
        self.assertEqual(out["status_label"], "synthetic")
        self.assertEqual(out["fixed_in_advance"]["median_margin"], 1.0)
        controls = [c for b in out["bins"] for c in b["controls"]]
        self.assertTrue(controls)
        self.assertTrue(all(c["control_failed_as_required"] and c["median_delta_ln_likelihood"] <= 0 for c in controls))
        self.assertTrue(any(b["controls_not_applicable"] for b in out["bins"]))
        self.assertEqual(len(out["bins"]), 6)

    def test_negative_control_a_wrong_index_fails(self):
        doc = copy.deepcopy(self.discrete)
        doc["radiators"][0]["tiles"][0]["index"] = 1.06
        code, out = self.run_check("check-discrete", doc, "d_index.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        self.assertIn("failed", [b["bin_status"] for b in out["bins"]])

    def test_too_few_tracks_or_a_missed_range_is_inconclusive(self):
        doc = copy.deepcopy(self.discrete)
        doc["check_discrete"]["min_tracks"] = 1000
        code, out = self.run_check("check-discrete", doc, "d_few.json")
        self.assertEqual((code, out["status"], out["check_status"]), (3, "incomplete", "inconclusive"))
        doc = copy.deepcopy(self.discrete)
        doc["check_discrete"]["momentum_range_in_use_gev"] = [2.0, 6.0]
        code, out = self.run_check("check-discrete", doc, "d_range.json")
        self.assertEqual((code, out["check_status"]), (3, "inconclusive"))
        self.assertIn("range", out["reason"])

    def test_thresholds_must_be_given_before_the_run(self):
        doc = copy.deepcopy(self.discrete)
        del doc["check_discrete"]["median_margin"]
        code, out = self.run_check("check-discrete", doc, "d_missing.json")
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("median_margin", out["error"])

    def test_a_correct_velocity_sample_passes_and_its_controls_fail(self):
        code, out = self.run_check("check-velocity", self.velocity, "v_ok.json")
        self.assertEqual((code, out["check_status"]), (0, "passed"), out.get("reason"))
        controls = [c for b in out["bins"] for c in b["controls"]]
        self.assertIn("momentum", [c["control"] for c in controls])
        self.assertIn("N0", [c["control"] for c in controls])
        self.assertTrue(all(c["control_failed_as_required"] for c in controls))

    def test_negative_control_mis_scaled_momenta_fail(self):
        doc = copy.deepcopy(self.velocity)
        for ev in doc["events"]:
            for t in ev["tracks"]:
                t["momentum_gev"] *= 1.05
        code, out = self.run_check("check-velocity", doc, "v_scaled.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))

    def test_an_n0_factor_too_small_to_move_z2_is_rejected(self):
        doc = copy.deepcopy(self.velocity)
        doc["check_velocity"]["n0_scale_factor"] = 0.9
        code, out = self.run_check("check-velocity", doc, "v_n0.json")
        self.assertEqual((code, out["status"]), (2, "rejected"))


if __name__ == "__main__":
    unittest.main()
