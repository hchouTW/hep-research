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
- negative control: RICH errors doubled in the model (pull width near 1/2, reference error below the stated
  fraction) fail on the pull width alone;
- a pair whose median Delta ln L is above 0 but below median_margin (set just above the weakest pair of the passing
  run), with the fraction test passing, fails its bin;
- a momentum control engineered to pass (reference error far above the RICH error, factor 0.8) fails its bin; a
  factor of 0.99, whose beta shift (recomputed here from the bin's median momentum) is within control_min_spreads
  spreads, is listed, not applied;
- a control engineered to pass makes its bin failed: a model index of 1.04 for a sample drawn at 1.05, with the pair
  margins opened so that only the m_h/m_true control can fail the kaon bins; and an N_0 halved in the model with an
  N_0 control factor of 2, which brings Z^2 back to 1 so that the N_0 control passes;
- the separation in measured widths and the expected fraction below the working-point cut, 1 - Phi((S^2/2 - cut) / S),
  recomputed here from the inputs (median momentum of the bin, the drawn index, the measured width) to 1e-9, at
  cut 0 and at cut 1 with pairs near 3 widths (where the wrong sign of the cut would differ by more than 0.01);
- the median reference error equals the median of beta (Delta p / p) / gamma^2 computed here, to 1e-12;
- a Z = 2 nucleus sample (yield Z^2 N_0 L sin^2 theta_c in the generator) passes check-velocity, its Z^2 peak at 4;
- a missing threshold (fixed before the run) and an N_0 factor whose Z^2 shift is within the peak margin are exit 2;
- a pair whose median passes median_margin but whose fraction below the working-point cut (a cut just below its
  median) exceeds the expected fraction plus misid_margin fails its bin;
- the control_min_widths gate: pairs whose scaled and unscaled predictions (recomputed here) differ by at most
  control_min_widths measured widths are listed, not rerun; the others are rerun;
- a discrete control whose median Delta ln L lies in (0, median_margin] passes (the rule is <= 0) and fails its bin;
- a failed bin together with an inconclusive (below min_tracks) bin makes the check failed (worst bin decides);
- with an independent velocity reference whose error is 1.5 times the RICH error, the bin pull mean and width equal
  their recomputation here with the combined error hypot(sigma_RICH, sigma_ref), to 1e-9, and pass (normalised by
  the RICH error alone the width would fail);
- negative control: a z2_width_max below the sample's Z^2 width (1.4826 MAD, recomputed here) fails on the Z^2 width
  alone;
- the momentum-control gate: factors giving the first bin a beta shift of 1.2 and 1.8 spreads (control_min_spreads
  1.5) are listed and applied respectively.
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

import math
import statistics

from tests.skills.hep_detector.test_cherenkov_ring_reconstruction import MASS, generate, proximity_input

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


def velocity_sample(species="p", low=4.0, step=4.0, seed=8):
    doc = base(("pi", "K", "p"))
    doc["reference_hypothesis"] = "p"
    rng = random.Random(seed)
    tracks = [(species, low + step * (k % 2) + step * rng.random(), rng.uniform(-3, 3), rng.uniform(-3, 3), 0.0, 0.0)
              for k in range(60)]
    doc["events"] = generate(doc, tracks, seed=seed)
    for ev in doc["events"]:
        for t in ev["tracks"]:
            del t["true_species"]
            t["reference"] = {"mass_gev": MASS[species], "charge": 2 if species == "Z2" else 1,
                              "momentum_relative_error": 0.005}
    doc["check_velocity"] = dict(VELOCITY, momentum_edges_gev=[low, low + step, low + 2 * step],
                                 momentum_range_in_use_gev=[low, low + 2 * step])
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


    def test_separation_and_expected_misid_fraction_are_those_of_the_measured_width(self):
        self.expected_fraction_case({}, "d_expect.json", expect_code=0)

    def test_the_expected_misid_fraction_at_a_nonzero_cut_and_three_widths(self):
        # S near 3 and cut = 1: 1 - Phi((S^2/2 - cut)/S) and the wrong-sign 1 - Phi((S^2/2 + cut)/S) differ by ~0.09
        got = self.expected_fraction_case({"working_point_cut": 1.0, "measured_width_rad": 0.02,
                                           "separation_threshold": 2.5}, "d_expect_cut.json")
        near = [(sep, frac) for sep, frac in got if sep < 4.0]
        self.assertTrue(near)
        for sep, frac in near:
            wrong = 1 - 0.5 * (1 + math.erf((sep * sep / 2 + 1.0) / sep / math.sqrt(2)))
            self.assertGreater(abs(frac - wrong), 0.01)  # negative control: the sign of the cut is seen

    def expected_fraction_case(self, overrides, name, expect_code=None):
        doc = copy.deepcopy(self.discrete)
        # the masses of this module given as hypothesis objects, so that the tool and the recomputation share them
        doc["hypotheses"] = [{"name": h, "mass_gev": MASS[h], "charge": 1} for h in doc["hypotheses"]]
        doc["check_discrete"].update(overrides)
        code, out = self.run_check("check-discrete", doc, name)
        if expect_code is not None:
            self.assertEqual(code, expect_code, out.get("reason"))
        self.assertIn(code, (0, 1), out.get("error"))
        cfg = doc["check_discrete"]
        width, cut, n = cfg["measured_width_rad"], cfg["working_point_cut"], 1.05
        tracks = [t for ev in doc["events"] for t in ev["tracks"]]

        def angle(p, m):
            c = math.sqrt(p * p + m * m) / (n * p)
            return math.acos(c) if c < 1 else 0.0

        checked = []
        for b in out["bins"]:
            momenta = [t["momentum_gev"] for t in tracks if t["true_species"] == b["species"]
                       and b["bin"][0] <= t["momentum_gev"] < b["bin"][1]]
            self.assertEqual(b["tracks"], len(momenta))
            p_med = statistics.median(momenta)
            for pair in b["tested_pairs"]:
                sep = abs(angle(p_med, MASS[b["species"]]) - angle(p_med, MASS[pair["hypothesis"]])) / width
                want = 1 - 0.5 * (1 + math.erf((sep * sep / 2 - cut) / sep / math.sqrt(2)))
                self.assertAlmostEqual(pair["separation_widths"], sep, delta=1e-9)
                self.assertAlmostEqual(pair["expected_fraction_below_cut"], want, delta=1e-9)
                checked.append((sep, pair["expected_fraction_below_cut"]))
        self.assertGreater(len(checked), 3)
        return checked

    def test_a_discrete_control_engineered_to_pass_fails_its_bin(self):
        doc = copy.deepcopy(self.discrete)
        doc["radiators"][0]["tiles"][0]["index"] = 1.04  # drawn at 1.05: the scaled-momentum rerun now prefers the true species
        doc["check_discrete"].update(median_margin=-1e9, misid_margin=1.0)  # no pair can fail: only a control can
        code, out = self.run_check("check-discrete", doc, "d_ctrl_pass.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        passing = [(b["species"], c) for b in out["bins"] for c in b["controls"] if not c["control_failed_as_required"]]
        self.assertTrue(passing)
        self.assertTrue(all(c["median_delta_ln_likelihood"] > 0 for _, c in passing))
        for b in out["bins"]:
            self.assertTrue(all(pair["passed"] for pair in b.get("tested_pairs", [])))
            if any(not c["control_failed_as_required"] for c in b.get("controls", [])):
                self.assertEqual(b["bin_status"], "failed")
                self.assertIn("passed", b["reason"])

    def test_the_reference_error_is_momentum_error_over_gamma_squared(self):
        code, out = self.run_check("check-velocity", self.velocity, "v_ref.json")
        self.assertEqual(code, 0, out.get("reason"))
        tracks = [t for ev in self.velocity["events"] for t in ev["tracks"]]
        m = MASS["p"]
        for b in out["bins"]:
            errors = []
            for t in tracks:
                p = t["momentum_gev"]
                if b["bin"][0] <= p < b["bin"][1]:
                    beta = p / math.sqrt(p * p + m * m)
                    errors.append(beta * t["reference"]["momentum_relative_error"] * (1 - beta * beta))
            self.assertEqual(b["tracks"], len(errors))
            self.assertAlmostEqual(b["median_reference_error"], statistics.median(errors), delta=1e-12)

    def test_an_n0_control_engineered_to_pass_fails_its_bin(self):
        doc = copy.deepcopy(self.velocity)
        doc["radiators"][0]["photons_per_mm"] /= 2  # Z^2 near 2 ...
        doc["check_velocity"]["n0_scale_factor"] = 2.0  # ... and back near 1 under the control
        code, out = self.run_check("check-velocity", doc, "v_n0_pass.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        for b in out["bins"]:
            n0 = next(c for c in b["controls"] if c["control"] == "N0")
            self.assertFalse(n0["control_failed_as_required"])
            self.assertLess(abs(n0["z2_median"] - 1.0), doc["check_velocity"]["z2_peak_margin"])
            self.assertIn("N0 control passed", b["reason"])

    def test_a_charge_two_sample_passes_check_velocity(self):
        doc = velocity_sample("Z2", low=20.0, step=10.0, seed=9)
        code, out = self.run_check("check-velocity", doc, "v_z2.json")
        self.assertEqual((code, out["check_status"]), (0, "passed"), out.get("reason"))
        for b in out["bins"]:
            self.assertEqual(b["expected_z2"], 4.0)
            self.assertLess(abs(b["z2_median"] - 4.0), doc["check_velocity"]["z2_peak_margin"])
            n0 = next(c for c in b["controls"] if c["control"] == "N0")
            self.assertTrue(n0["control_failed_as_required"])

    def test_a_pair_above_zero_but_below_the_median_margin_fails(self):
        code, out = self.run_check("check-discrete", self.discrete, "d_margin_ref.json")
        self.assertEqual(code, 0, out.get("reason"))
        pairs = [(b["species"], p) for b in out["bins"] for p in b["tested_pairs"]]
        weakest = min(p["median_delta_ln_likelihood"] for _, p in pairs)
        doc = copy.deepcopy(self.discrete)
        doc["check_discrete"]["median_margin"] = weakest + 1.0  # fixed before this run: just above the weakest pair
        code, out = self.run_check("check-discrete", doc, "d_margin.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        below = [(b, p) for b in out["bins"] for p in b["tested_pairs"] if not p["passed"]]
        self.assertTrue(below)
        for b, p in below:
            self.assertGreater(p["median_delta_ln_likelihood"], 0.0)  # Delta ln L > 0 ...
            self.assertLess(p["median_delta_ln_likelihood"], weakest + 1.0)  # ... but below the margin
            self.assertLessEqual(p["fraction_below_cut"], p["expected_fraction_below_cut"] + DISCRETE["misid_margin"])
            self.assertEqual(b["bin_status"], "failed")
            self.assertIn(f"pair {b['species']}-{p['hypothesis']}", b["reason"])

    def test_a_momentum_control_engineered_to_pass_fails_its_bin(self):
        doc = copy.deepcopy(self.velocity)
        for ev in doc["events"]:
            for t in ev["tracks"]:
                # a reference error far above the RICH error: the pulls of the scaled momenta stay small although the
                # beta shift exceeds control_min_spreads spreads of the measured beta about the reference
                t["reference"]["momentum_relative_error"] = 5.0
        doc["check_velocity"]["momentum_scale_factor"] = 0.8
        code, out = self.run_check("check-velocity", doc, "v_p_pass.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        passing = [b for b in out["bins"] for c in b["controls"]
                   if c["control"] == "momentum" and not c["control_failed_as_required"]]
        self.assertTrue(passing)
        for b in passing:
            c = next(c for c in b["controls"] if c["control"] == "momentum")
            self.assertLessEqual(abs(c["pull_mean"]), VELOCITY["pull_mean_margin"])
            self.assertEqual((b["bin_status"], b["reason"]), ("failed", "momentum control passed"))

    def test_a_momentum_control_below_the_spread_gate_is_listed_not_applied(self):
        doc = copy.deepcopy(self.velocity)
        doc["check_velocity"]["momentum_scale_factor"] = 0.99
        code, out = self.run_check("check-velocity", doc, "v_p_listed.json")
        self.assertEqual((code, out["check_status"]), (0, "passed"), out.get("reason"))
        tracks = [t for ev in doc["events"] for t in ev["tracks"]]
        m = MASS["p"]
        for b in out["bins"]:
            self.assertNotIn("momentum", [c["control"] for c in b["controls"]])
            listed = next(c for c in b["controls_not_applicable"] if c["control"] == "momentum")
            p_med = statistics.median(t["momentum_gev"] for t in tracks if b["bin"][0] <= t["momentum_gev"] < b["bin"][1])
            shift = abs(0.99 * p_med / math.hypot(0.99 * p_med, m) - p_med / math.hypot(p_med, m))
            self.assertAlmostEqual(listed["beta_shift"], shift, delta=1e-12)
            self.assertLessEqual(shift, VELOCITY["control_min_spreads"] * b["beta_spread"])

    def test_negative_control_a_wrong_pull_width_fails(self):
        doc = copy.deepcopy(self.velocity)
        doc["radiators"][0]["single_photon_sigma_rad"] *= 2  # RICH errors doubled: pull width near 1/2
        code, out = self.run_check("check-velocity", doc, "v_width.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        for b in out["bins"]:
            self.assertTrue(b["pull_width_tested"])
            self.assertLess(b["median_reference_error"], VELOCITY["reference_error_fraction"] * b["median_rich_error"])
            self.assertGreater(abs(b["pull_width"] - 1.0), VELOCITY["pull_width_margin"])
            self.assertLessEqual(abs(b["pull_mean"]), VELOCITY["pull_mean_margin"])
            self.assertEqual((b["bin_status"], b["reason"]), ("failed", "pull width"))


    def test_a_pair_passing_the_median_margin_fails_on_its_misidentification_fraction(self):
        code, out = self.run_check("check-discrete", self.discrete, "d_misid_ref.json")
        self.assertEqual(code, 0, out.get("reason"))
        weakest = min(p["median_delta_ln_likelihood"] for b in out["bins"] for p in b["tested_pairs"])
        doc = copy.deepcopy(self.discrete)
        # fixed before this run: a cut just below the weakest pair's median, so that about half its tracks fall below
        # the cut while its median stays above median_margin; its separation (tens of widths) expects almost none
        cut = weakest - 0.01
        doc["check_discrete"]["working_point_cut"] = cut
        code, out = self.run_check("check-discrete", doc, "d_misid.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        rows = [(b, p) for b in out["bins"] for p in b["tested_pairs"] if p["median_delta_ln_likelihood"] == weakest]
        self.assertEqual(len(rows), 1)
        b, p = rows[0]
        sep = p["separation_widths"]
        expected = 1 - 0.5 * (1 + math.erf((sep * sep / 2 - cut) / sep / math.sqrt(2)))
        self.assertAlmostEqual(p["expected_fraction_below_cut"], expected, delta=1e-9)
        self.assertGreater(p["median_delta_ln_likelihood"], DISCRETE["median_margin"])  # the median passes ...
        self.assertGreater(p["fraction_below_cut"], 0.3)
        self.assertGreater(p["fraction_below_cut"], expected + DISCRETE["misid_margin"])  # ... the fraction does not
        self.assertFalse(p["passed"])
        self.assertEqual(b["bin_status"], "failed")
        self.assertIn(f"pair {b['species']}-{p['hypothesis']}", b["reason"])

    def test_discrete_controls_within_control_min_widths_are_listed_and_the_others_applied(self):
        doc = copy.deepcopy(self.discrete)
        doc["hypotheses"] = [{"name": h, "mass_gev": MASS[h], "charge": 1} for h in doc["hypotheses"]]
        code, out = self.run_check("check-discrete", doc, "d_gate.json")
        self.assertEqual(code, 0, out.get("reason"))
        cfg, n = doc["check_discrete"], 1.05
        tracks = [t for ev in doc["events"] for t in ev["tracks"]]

        def angle(p, m):
            c = math.sqrt(p * p + m * m) / (n * p)
            return math.acos(c) if c < 1 else None

        within = applied = 0
        for b in out["bins"]:
            p_med = statistics.median(t["momentum_gev"] for t in tracks if t["true_species"] == b["species"]
                                      and b["bin"][0] <= t["momentum_gev"] < b["bin"][1])
            ctrl = [c["hypothesis"] for c in b["controls"]]
            listed = {c["hypothesis"]: c["reason"] for c in b["controls_not_applicable"]}
            m_true = MASS[b["species"]]
            for pair in b["tested_pairs"]:
                h = pair["hypothesis"]
                th_true, th_scaled = angle(p_med, m_true), angle(p_med * MASS[h] / m_true, m_true)
                if th_true is None or th_scaled is None:
                    self.assertNotIn(h, ctrl)
                    continue
                shift = abs(th_scaled - th_true) / cfg["measured_width_rad"]
                if shift <= cfg["control_min_widths"]:
                    self.assertNotIn(h, ctrl)
                    self.assertEqual(listed[h], "scaled and unscaled predictions within control_min_widths")
                    if shift > 0.25:
                        within += 1
                else:
                    self.assertIn(h, ctrl)
                    self.assertNotIn(h, listed)
                    applied += 1
        self.assertGreaterEqual(within, 2)  # pairs that would radiate and be rerun without the gate
        self.assertGreaterEqual(applied, 2)

    def test_a_discrete_control_above_zero_but_within_the_median_margin_passes_and_fails_its_bin(self):
        doc = copy.deepcopy(self.discrete)
        doc["radiators"][0]["tiles"][0]["index"] = 1.0455  # drawn at 1.05: one control's median just above 0
        doc["check_discrete"]["misid_margin"] = 1.0  # the fraction test opened; median_margin stays 1.0
        code, out = self.run_check("check-discrete", doc, "d_ctrl_margin.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        rows = [(b, c) for b in out["bins"] for c in b["controls"]
                if 0 < c["median_delta_ln_likelihood"] <= DISCRETE["median_margin"]]
        self.assertTrue(rows)
        for b, c in rows:
            self.assertFalse(c["control_failed_as_required"])  # the rule is <= 0, not <= median_margin
            self.assertEqual(b["bin_status"], "failed")
            self.assertEqual(b["reason"], f"control {c['hypothesis']} passed")  # every pair of the bin passes
            self.assertTrue(all(p["passed"] for p in b["tested_pairs"]))

    def test_a_failed_bin_with_an_inconclusive_bin_makes_the_check_failed(self):
        doc = copy.deepcopy(self.discrete)
        doc["radiators"][0]["tiles"][0]["index"] = 1.04  # the kaon bins fail (their controls pass)
        doc["check_discrete"].update(median_margin=-1e9, misid_margin=1.0)
        kept, dropped = [], 0
        for ev in doc["events"]:
            t = ev["tracks"][0]
            if t["true_species"] == "pi" and 2.0 <= t["momentum_gev"] < 3.0 and dropped < 10:
                dropped += 1  # 15 -> 5 pions in [2, 3): below min_tracks, inconclusive
                continue
            kept.append(ev)
        doc["events"] = kept
        code, out = self.run_check("check-discrete", doc, "d_worst.json")
        states = {(b["species"], b["bin"][0]): b["bin_status"] for b in out["bins"]}
        self.assertEqual(states[("pi", 2.0)], "inconclusive")
        self.assertIn("failed", states.values())
        self.assertEqual((code, out["check_status"], out["reason"]), (1, "failed", "a bin failed"))

    def reconstruct(self, doc, name):
        path = Path(self.scratch.name) / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", str(SCRIPT), "reconstruct", "--input", str(path)],
                              capture_output=True, text=True, timeout=TIMEOUT, check=False)
        self.assertEqual(done.returncode, 0, done.stdout[-500:])
        out = json.loads(done.stdout)
        return [(t, r["radiators"][0]) for ev, oev in zip(doc["events"], out["events"])
                for t, r in zip(ev["tracks"], oev["tracks"])]

    def test_the_pull_uses_the_combined_rich_and_reference_error(self):
        doc = copy.deepcopy(self.velocity)
        rows = self.reconstruct(doc, "v_rec.json")
        s_ref = 1.5 * statistics.median(blk["beta_sigma"] for _, blk in rows)  # comparable to the RICH error
        rng, m = random.Random(17), MASS["p"]
        for t, _ in rows:
            p = t["momentum_gev"]
            # an independent velocity measurement, drawn here about the true beta with its stated error
            t["reference"] = {"beta": p / math.hypot(p, m) + rng.gauss(0.0, s_ref), "beta_sigma": s_ref, "charge": 1}
        doc["check_velocity"]["reference_error_fraction"] = 2.0  # fixed before the run: the pull width is tested
        code, out = self.run_check("check-velocity", doc, "v_combined.json")
        self.assertEqual((code, out["check_status"]), (0, "passed"), out.get("reason"))
        for b in out["bins"]:
            pulls = [(blk["beta"] - t["reference"]["beta"]) / math.hypot(blk["beta_sigma"], s_ref)
                     for t, blk in rows if b["bin"][0] <= t["momentum_gev"] < b["bin"][1]]
            rich_only = [(blk["beta"] - t["reference"]["beta"]) / blk["beta_sigma"]
                         for t, blk in rows if b["bin"][0] <= t["momentum_gev"] < b["bin"][1]]
            self.assertEqual(b["tracks"], len(pulls))
            self.assertTrue(b["pull_width_tested"])
            self.assertAlmostEqual(b["pull_mean"], statistics.fmean(pulls), delta=1e-9)
            self.assertAlmostEqual(b["pull_width"], statistics.stdev(pulls), delta=1e-9)
            self.assertLessEqual(abs(b["pull_width"] - 1.0), VELOCITY["pull_width_margin"])
            self.assertGreater(abs(statistics.stdev(rich_only) - 1.0), VELOCITY["pull_width_margin"])
            self.assertEqual(b["controls_not_applicable"][0]["reason"], "reference beta from an independent detector")

    def test_negative_control_a_z2_width_above_its_maximum_fails(self):
        rows = self.reconstruct(self.velocity, "v_rec_z2.json")
        doc = copy.deepcopy(self.velocity)
        zw = 0.2  # fixed before the run, below the Z^2 width of this sample
        doc["check_velocity"]["z2_width_max"] = zw
        code, out = self.run_check("check-velocity", doc, "v_z2w.json")
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        for b in out["bins"]:
            z2 = [blk["z_squared"] for t, blk in rows if b["bin"][0] <= t["momentum_gev"] < b["bin"][1]]
            med = statistics.median(z2)
            width = 1.4826 * statistics.median(abs(x - med) for x in z2)
            self.assertAlmostEqual(b["z2_width"], width, delta=1e-12)
            self.assertGreater(width, zw)
            self.assertLessEqual(abs(b["z2_median"] - 1.0), VELOCITY["z2_peak_margin"])  # the peak itself passes
            self.assertEqual((b["bin_status"], b["reason"]), ("failed", "Z^2 width"))

    def test_the_momentum_control_gate_is_control_min_spreads_spreads(self):
        code, out = self.run_check("check-velocity", self.velocity, "v_gate_ref.json")
        self.assertEqual(code, 0, out.get("reason"))
        first = out["bins"][0]
        spread, k, m = first["beta_spread"], VELOCITY["control_min_spreads"], MASS["p"]
        tracks = [t for ev in self.velocity["events"] for t in ev["tracks"]]
        p_med = {tuple(b["bin"]): statistics.median(t["momentum_gev"] for t in tracks
                                                    if b["bin"][0] <= t["momentum_gev"] < b["bin"][1])
                 for b in out["bins"]}

        def shift(f, p):
            return abs(f * p / math.hypot(f * p, m) - p / math.hypot(p, m))

        def factor(target):  # the factor below 1 giving the first bin a beta shift of target (bisection)
            lo, hi = 0.5, 1.0
            for _ in range(200):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if shift(mid, p_med[tuple(first["bin"])]) > target else (lo, mid)
            return (lo + hi) / 2

        for mult, applied in ((1.2, False), (1.8, True)):  # between 1 and k spreads: listed; above k: applied
            with self.subTest(spreads=mult):
                f = factor(mult * spread)
                doc = copy.deepcopy(self.velocity)
                doc["check_velocity"]["momentum_scale_factor"] = f
                code, out = self.run_check("check-velocity", doc, f"v_gate_{mult}.json")
                self.assertIn(code, (0, 1))
                for b in out["bins"]:
                    s = shift(f, p_med[tuple(b["bin"])])
                    names = [c["control"] for c in b["controls"]]
                    if s > k * b["beta_spread"]:
                        self.assertIn("momentum", names)
                    else:
                        self.assertNotIn("momentum", names)
                        listed = next(c for c in b["controls_not_applicable"] if c["control"] == "momentum")
                        self.assertAlmostEqual(listed["beta_shift"], s, delta=1e-12)
                b0 = out["bins"][0]
                self.assertAlmostEqual(b0["beta_spread"], spread, delta=1e-15)
                self.assertEqual("momentum" in [c["control"] for c in b0["controls"]], applied)
                if applied:
                    c = next(c for c in b0["controls"] if c["control"] == "momentum")
                    self.assertTrue(c["control_failed_as_required"])
                else:
                    self.assertEqual(b0["bin_status"], "passed")


if __name__ == "__main__":
    unittest.main()
