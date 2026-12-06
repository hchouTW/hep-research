"""software_compensation.py: local software-compensation weights (HC3 of hadronic-calorimeter-reconstruction.md).

Oracles (none copied from the tool's output; the module is imported only to test the control decision logic):
- closed form: hand-built two-component events written by this test (dense cells hold the electromagnetic part at
  response 1, sparse cells the hadronic part at h/e = 1/1.3, an unweighted ECAL track and tail catcher, e/pi = 1.1)
  are reproduced exactly by w_dense = 1 and w_sparse = e/h = 1.3 in every energy range, so the least-squares optimum is
  that pair (relative tolerance 1e-9) and the corrected test energies equal the reference (1e-9);
- the same relation on the tool's generated positive sample (e/h = 1.3, exact density separation, no cell-level
  fluctuation): w_sparse / w_dense within 0.03 of 1.3 and w_dense within 0.03 of 1, and the corrected mean response
  within 0.01 of 1;
- the three-term resolution fit is delegated: the reported fit equals calorimeter_resolution.py --fit (run as a
  separate process) on the reported points (relative 1e-9).

Negative control (Tool hooks): a generated e/h = 1 sample without cell-level fluctuations gives weights flat within
their errors and no resolution gain, with errors no larger than a positive control of the same size and binning;
discriminating checks: the flatness check detects the positive control (so it is not vacuous), a claimed e/h of 1.01
with 500 events is not detected and the fit fails with control-not-detected, and an empty bin, an unconstrained weight
and test energies outside the trained ranges each give status failed (outside-validated-range only when forced). A
train/test overlap is invalid input (exit 2). Hardening (verifier V-T-SWCOMP-tool-1): each negative-control
criterion (flatness, no gain, errors not larger) failing alone fails the control (decision logic checked in-process on
crafted fit results, the one place the module is imported) and the run (CLI); a test event with E_raw inside but E_ref
outside the trained ranges, and the converse, fail; the weight set is selected by E_raw, not E_ref. Statuses: synthetic, unvalidated, validated-in-scope on synthetic
events relabelled as data in a temporary folder (the rule, not a physics claim): the generated files carry their synthetic
label, so only copies with the label comment lines removed by hand reach validated-in-scope (input-label rule,
test_t_lbl_swcomp_labels.py).

Tolerances were fixed before the first run. Every subprocess has a timeout; outputs go to a temporary folder.
Run from the plugin root: python3 -m unittest tests.skills.hep_detector.test_software_compensation -v
"""
from __future__ import annotations

import csv
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "hep-detector" / "scripts"
SCRIPT = SCRIPTS / "software_compensation.py"
RESOLUTION = SCRIPTS / "calorimeter_resolution.py"
EXAMPLE = ROOT / "skills" / "hep-detector" / "assets" / "software-compensation.example.json"
TIMEOUT = 120

E_OVER_H = 1.3
E_OVER_PI = 1.1
ECAL, TAIL = 0.5, 0.2
ENERGIES = (10.0, 20.0, 40.0, 80.0)
RANGES = [[5.0, 15.0], [15.0, 30.0], [30.0, 60.0], [60.0, 120.0]]


def run(*args):
    proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          timeout=TIMEOUT)
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        payload = None
    return proc.returncode, payload, proc.stderr


def base_config(**changes):
    cfg = {
        "e_over_pi": 1.0, "volume_definition": "cell",
        "density_edges_gev_per_cm3": [0.0, 0.01, 0.02, 0.04, 0.08, 0.16],
        "energy_ranges_gev": RANGES, "split_train": ["train"], "split_test": ["test"],
        "input_kind": "synthetic", "reference_kind": "beam", "reference_description": "generated beam energy",
        "claimed_e_over_h": 1.15, "claimed_e_over_h_basis": "test value", "min_cells_per_bin": 10,
        "min_pivot_ratio": 1e-8,
        "control": {"flat_alpha": 0.01, "detection_p": 0.00135, "no_gain_z": 3.0, "seed": 1},
        "generator": {"energies_gev": list(ENERGIES), "events_per_energy": 150, "test_fraction": 0.5,
                      "ecal_track_gev": 0.3, "event_stochastic": 0.15, "cell_volume_cm3": 10.0,
                      "cell_fluctuation": 0.1, "seed": 7},
    }
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(cfg.get(key), dict):
            cfg[key] = dict(cfg[key], **value)
        else:
            cfg[key] = value
    return cfg


def write_json(path, document):
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def hand_built(folder, constant_fem=None, n_per_energy=40, seed=3, e_over_h=None, extra=(), name="hand"):
    """Exact two-component events: E_ref = ECAL + e/pi (S_dense + e/h S_sparse + TAIL).

    e_over_h maps a beam energy to its e/h (default E_OVER_H for all); extra lists additional test events
    (event_id, E_ref, f_em, e/h used to build the cells)."""
    rng = random.Random(seed)
    cells_path, events_path = folder / f"{name}_cells.csv", folder / f"{name}_events.csv"

    def write_event(cw, ew, eid, energy, f_em, eh, split):
        deposit = energy - ECAL - E_OVER_PI * TAIL
        dense = f_em * deposit / E_OVER_PI
        sparse = (1.0 - f_em) * deposit / (E_OVER_PI * eh)
        ew.writerow([eid, energy, ECAL, TAIL, split, 1])
        for _ in range(5):  # density 0.1 GeV/cm^3: the dense bin
            cw.writerow([eid, repr(dense / 5), repr(dense / 5 / 0.1), repr(dense / 5)])
        for _ in range(20):  # density 0.01 GeV/cm^3: the sparse bin
            cw.writerow([eid, repr(sparse / 20), repr(sparse / 20 / 0.01), repr(sparse / 20 * eh)])

    with open(cells_path, "w", newline="") as cf, open(events_path, "w", newline="") as ef:
        cw, ew = csv.writer(cf), csv.writer(ef)
        cw.writerow(["event_id", "cell_energy_gev", "cell_volume_cm3", "true_deposit_gev"])
        ew.writerow(["event_id", "e_reference_gev", "e_ecal_track_gev", "e_tail_gev", "split", "selected"])
        n = 0
        for energy in ENERGIES:
            for i in range(n_per_energy):
                f_em = constant_fem if constant_fem is not None else rng.uniform(0.3, 0.7)
                eh = E_OVER_H if e_over_h is None else e_over_h[energy]
                write_event(cw, ew, f"h{n}", energy, f_em, eh, "test" if i % 2 else "train")
                n += 1
        for eid, energy, f_em, eh in extra:
            write_event(cw, ew, eid, energy, f_em, eh, "test")
    return cells_path, events_path


def edit_event(events_path, out_path, eid, column, value):
    """Copy an events CSV with one field of one event replaced."""
    with open(events_path, newline="") as handle:
        rows = list(csv.DictReader(handle))
    hits = [row for row in rows if row["event_id"] == eid]
    assert len(hits) == 1, eid
    hits[0][column] = value
    with open(out_path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return out_path


def load_module():
    """The decision logic of the controls only (evaluate_controls with crafted fit results); every number-producing
    test above runs the CLI."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("software_compensation_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SoftwareCompensationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        cls.cfg_path = write_json(cls.tmp / "config.json", base_config())
        cls.samples = {}
        for kind in ("negative", "positive"):
            cells, events = cls.tmp / f"{kind}_cells.csv", cls.tmp / f"{kind}_events.csv"
            code, payload, err = run("generate", "--config", cls.cfg_path, "--kind", kind, "--cells-out", cells,
                                     "--events-out", events)
            assert code == 0, err
            assert payload["status_label"] == "synthetic"
            code, fit, err = run("fit", "--cells", cells, "--events", events, "--config", cls.cfg_path)
            cls.samples[kind] = (cells, events, code, fit, err)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    # ------------------------------------------------------------------ closed-form oracle
    def test_hand_built_events_recover_the_closed_form_weights(self):
        cells, events = hand_built(self.tmp)
        cfg = write_json(self.tmp / "hand.json", base_config(e_over_pi=E_OVER_PI,
                                                             density_edges_gev_per_cm3=[0.0, 0.05, 0.2]))
        code, out, err = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual(code, 0, err)
        self.assertEqual(out["status_label"], "synthetic")
        for wset in out["weight_sets"]:
            sparse, dense = wset["weights"]
            self.assertTrue(math.isclose(dense, 1.0, rel_tol=1e-9), wset)
            self.assertTrue(math.isclose(sparse, E_OVER_H, rel_tol=1e-9), wset)
        for entry in out["linearity_and_resolution"]:
            self.assertTrue(math.isclose(entry["after"]["mean_response"], 1.0, rel_tol=1e-9), entry)
            self.assertLess(entry["after"]["sigma_over_e"], 1e-9)

    def test_generated_positive_sample_follows_e_over_h(self):
        cfg = write_json(self.tmp / "sep.json", base_config(
            density_edges_gev_per_cm3=[0.0, 0.02, 0.16], claimed_e_over_h=E_OVER_H,
            generator={"cell_fluctuation": 0.0, "event_stochastic": 0.05}))
        cells, events = self.tmp / "sep_cells.csv", self.tmp / "sep_events.csv"
        code, _, err = run("generate", "--config", cfg, "--kind", "positive", "--cells-out", cells,
                           "--events-out", events)
        self.assertEqual(code, 0, err)
        code, out, err = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual(code, 0, err)
        for wset in out["weight_sets"]:
            sparse, dense = wset["weights"]
            self.assertLess(abs(sparse / dense - E_OVER_H), 0.03, wset)
            self.assertLess(abs(dense - 1.0), 0.03, wset)
        for entry in out["linearity_and_resolution"]:
            self.assertLess(abs(entry["after"]["mean_response"] - 1.0), 0.01, entry)

    # ------------------------------------------------------------------ negative and positive controls
    def test_negative_control_sample_is_flat_with_no_gain(self):
        _, _, code, out, err = self.samples["negative"]
        self.assertEqual(code, 0, err)
        self.assertGreater(out["weights_flatness"]["p_value"], 0.01)
        for entry in out["linearity_and_resolution"]:
            ratio, error = entry["resolution_ratio_after_over_before"], entry["resolution_ratio_error"]
            self.assertLessEqual(abs(ratio - 1.0), 3.0 * error, entry)
        pos = self.samples["positive"][3]
        for wn, wp in zip(out["weight_sets"], pos["weight_sets"]):
            ndof = wn["training_events"] - len(wn["weights"])
            self.assertLessEqual(max(wn["weight_errors"]),
                                 max(wp["weight_errors"]) * (1.0 + 3.0 / math.sqrt(2.0 * ndof)))

    def test_flatness_check_detects_the_positive_control(self):
        _, _, code, out, err = self.samples["positive"]
        self.assertEqual(code, 0, err)
        self.assertLess(out["weights_flatness"]["p_value"], 0.00135)
        self.assertTrue(out["controls"]["positive"]["detected"])
        self.assertTrue(out["controls"]["negative"]["passed"])
        self.assertEqual(out["status_label"], "synthetic")
        gains = [e["resolution_ratio_after_over_before"] for e in out["linearity_and_resolution"]]
        self.assertLess(gains[-1], 1.0)

    def test_claimed_e_over_h_too_close_to_one_fails(self):
        cfg = write_json(self.tmp / "weak.json", base_config(claimed_e_over_h=1.01,
                                                             generator={"events_per_energy": 125}))
        cells, events = self.tmp / "weak_cells.csv", self.tmp / "weak_events.csv"
        code, gen, err = run("generate", "--config", cfg, "--kind", "positive", "--cells-out", cells,
                             "--events-out", events)
        self.assertEqual((code, gen["events"]), (0, 500), err)
        code, out, err = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual(code, 1, err)
        self.assertEqual((out["status"], out["status_label"], out["ok"]), ("failed", "failed", False))
        self.assertIn("control-not-detected", out["failure_reasons"])
        self.assertFalse(out["controls"]["positive"]["detected"])

    # ------------------------------------------------------------------ failure statuses
    def test_empty_bin_fails(self):
        cells, events = hand_built(self.tmp)
        cfg = write_json(self.tmp / "empty.json", base_config(density_edges_gev_per_cm3=[0.0, 0.05, 0.2, 1.0]))
        code, out, _ = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual((code, out["status_label"]), (1, "failed"))
        self.assertIn("empty-bin", out["failure_reasons"])

    def test_unconstrained_weight_fails(self):
        cells, events = hand_built(self.tmp, constant_fem=0.5)
        cfg = write_json(self.tmp / "collinear.json", base_config(e_over_pi=E_OVER_PI,
                                                                  density_edges_gev_per_cm3=[0.0, 0.05, 0.2]))
        code, out, _ = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual((code, out["status_label"]), (1, "failed"))
        self.assertIn("unconstrained-weight", out["failure_reasons"])

    def test_outside_trained_range_fails_unless_forced(self):
        cells, events = self.samples["positive"][:2]
        cfg = write_json(self.tmp / "narrow.json", base_config(energy_ranges_gev=RANGES[:3]))
        code, out, _ = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual((code, out["status_label"]), (1, "failed"))
        self.assertEqual(out["failure_reasons"], ["outside-trained-range"])
        code, out, err = run("fit", "--cells", cells, "--events", events, "--config", cfg,
                             "--allow-outside-validated-range")
        self.assertEqual((code, out["status_label"]), (0, "outside-validated-range"), err)

    def test_train_test_overlap_is_invalid_input(self):
        cells, events = hand_built(self.tmp)
        lines = events.read_text().splitlines()
        first = lines[1].split(",")
        first[4] = "test" if first[4] == "train" else "train"
        overlap = self.tmp / "overlap_events.csv"
        overlap.write_text("\n".join(lines + [",".join(first)]) + "\n")
        code, out, _ = run("fit", "--cells", cells, "--events", overlap, "--config", self.cfg_path)
        self.assertEqual((code, out["status"], out["error_kind"]), (2, "rejected", "invalid-input"))
        self.assertIn("overlap", out["error"])
        cfg = write_json(self.tmp / "same_split.json", base_config(split_test=["train"]))
        code, out, _ = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual((code, out["error_kind"]), (2, "invalid-input"))

    def test_test_event_with_reference_outside_but_raw_inside_fails(self):
        # h1 is a 10 GeV test event: its E_raw stays inside [5, 15) while its reference moves out of every range
        cells, events = hand_built(self.tmp)
        cfg = write_json(self.tmp / "hand.json", base_config(e_over_pi=E_OVER_PI,
                                                             density_edges_gev_per_cm3=[0.0, 0.05, 0.2]))
        moved = edit_event(events, self.tmp / "ref_out_events.csv", "h1", "e_reference_gev", "130.0")
        code, out, err = run("fit", "--cells", cells, "--events", moved, "--config", cfg)
        self.assertEqual((code, out["status"], out["status_label"]), (1, "failed", "failed"), err)
        self.assertEqual(out["failure_reasons"], ["outside-trained-range"])
        self.assertEqual(out["failures"][0]["first_ids"], ["h1"])
        code, out, err = run("fit", "--cells", cells, "--events", moved, "--config", cfg,
                             "--allow-outside-validated-range")
        self.assertEqual((code, out["status_label"]), (0, "outside-validated-range"), err)
        # the converse: E_ref inside, E_raw pushed out by a 200 GeV ECAL-track energy
        pushed = edit_event(events, self.tmp / "raw_out_events.csv", "h1", "e_ecal_track_gev", "200.0")
        code, out, err = run("fit", "--cells", cells, "--events", pushed, "--config", cfg)
        self.assertEqual((code, out["status_label"]), (1, "failed"), err)
        self.assertEqual(out["failure_reasons"], ["outside-trained-range"])

    def test_raw_energy_selects_the_weight_set(self):
        # ranges [5, 15) and [15, 30) get different exact weights (e/h 1.3 and 2.0); two test events at E_ref = 16 GeV
        # (range [15, 30)) are built with e/h 1.3, so their E_raw (about 14.2 GeV) lies in [5, 15). Corrected with the
        # [5, 15) set they come out at 16 GeV exactly; with the [15, 30) set they would be about 25 % high.
        eh = {10.0: 1.3, 20.0: 2.0, 40.0: 1.3, 80.0: 1.3}
        extra = [("x0", 16.0, 0.4, 1.3), ("x1", 16.0, 0.6, 1.3)]
        cells, events = hand_built(self.tmp, e_over_h=eh, extra=extra, name="select")
        cfg = write_json(self.tmp / "select.json", base_config(e_over_pi=E_OVER_PI,
                                                               density_edges_gev_per_cm3=[0.0, 0.05, 0.2]))
        code, out, err = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual(code, 0, err)
        sets = {tuple(w["energy_range_gev"]): w["weights"] for w in out["weight_sets"]}
        self.assertTrue(math.isclose(sets[(5.0, 15.0)][0], 1.3, rel_tol=1e-9), sets)
        self.assertTrue(math.isclose(sets[(15.0, 30.0)][0], 2.0, rel_tol=1e-9), sets)
        entry = [e for e in out["linearity_and_resolution"] if e["e_reference_gev"] == 16.0]
        self.assertEqual(len(entry), 1, out["linearity_and_resolution"])
        self.assertEqual(entry[0]["events"], 2)
        self.assertLess(entry[0]["before"]["mean_response"], 15.0 / 16.0)  # E_raw below 15 GeV
        self.assertTrue(math.isclose(entry[0]["after"]["mean_response"], 1.0, rel_tol=1e-9), entry)
        self.assertLess(entry[0]["after"]["sigma_over_e"], 1e-9)

    # ------------------------------------------------------------------ control criteria
    def test_each_failing_negative_control_criterion_fails_the_run(self):
        module = load_module()
        cfg = module.load_config(str(EXAMPLE))
        cfg["ranges"] = [(5.0, 15.0)]

        def result(p_value, ratio, error):
            return {"failures": [], "weights_flatness": {"chi2": 1.0, "ndf": 4, "p_value": p_value},
                    "fits": [{"training_events": 200, "weights": [1.0] * 5, "weight_errors": [error] * 5}],
                    "per_energy": [{"e_reference_gev": 10.0, "resolution_ratio_after_over_before": ratio,
                                    "resolution_ratio_error": 0.01}]}

        cases = [((0.5, 1.0, 0.01), []),
                 ((1e-4, 1.0, 0.01), ["negative-control-not-flat"]),
                 ((0.5, 1.1, 0.01), ["negative-control-resolution-gain"]),
                 ((0.5, 0.9, 0.01), ["negative-control-resolution-gain"]),
                 ((0.5, 1.0, 0.02), ["negative-control-errors-larger"])]
        original = (module.analyse, module.control_events)
        try:
            for negative, expected in cases:
                with self.subTest(negative=negative):
                    fake = {"negative": result(*negative), "positive": result(1e-10, 0.9, 0.01)}
                    module.control_events = lambda cfg, template, kind, seed: kind
                    module.analyse = lambda kind, cfg, allow: fake[kind]
                    controls, reasons = module.evaluate_controls([], cfg, False)
                    self.assertEqual(reasons, expected)
                    self.assertEqual(controls["negative"]["passed"], not expected)
                    self.assertTrue(controls["positive"]["detected"])
        finally:
            module.analyse, module.control_events = original

    def test_negative_control_failure_gives_status_failed(self):
        # a flatness threshold of 0.999 makes the (flat) negative control fail its flatness criterion
        cells, events = self.samples["negative"][:2]
        cfg = write_json(self.tmp / "strict_flat.json", base_config(control={"flat_alpha": 0.999}))
        code, out, err = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual((code, out["status"], out["status_label"], out["ok"]), (1, "failed", "failed", False), err)
        self.assertIn("negative-control-not-flat", out["failure_reasons"])
        self.assertFalse(out["controls"]["negative"]["passed"])
        # a no-gain tolerance of 1e-9 standard errors makes the no-gain criterion fail
        cfg = write_json(self.tmp / "strict_gain.json", base_config(control={"no_gain_z": 1e-9}))
        code, out, err = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual((code, out["status_label"]), (1, "failed"), err)
        self.assertIn("negative-control-resolution-gain", out["failure_reasons"])

    # ------------------------------------------------------------------ statuses
    def test_status_rules(self):
        # the generated CSVs carry their synthetic label (input-label rule): a config claiming data cannot upgrade them
        cells, events = self.samples["positive"][:2]
        cfg = write_json(self.tmp / "status_syn.json", base_config(input_kind="data", reference_kind="beam"))
        code, out, err = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual((code, out["status_label"], out["not_observed"]), (0, "synthetic", True), err)
        # the rule itself, on copies with the label comment lines removed by hand (relabelled as data; not a claim)
        stripped = []
        for path in (cells, events):
            copy = self.tmp / f"unlabelled_{path.name}"
            copy.write_text("".join(line for line in path.read_text().splitlines(True) if not line.startswith("#")))
            stripped.append(copy)
        cells, events = stripped
        cases = [({"input_kind": "data", "reference_kind": "beam"}, "validated-in-scope"),
                 ({"input_kind": "data", "reference_kind": "proxy", "reference_description": "track momentum"},
                  "validated-in-scope"),
                 ({"input_kind": "data", "reference_kind": "truth"}, "unvalidated"),
                 ({"input_kind": "simulation", "reference_kind": "truth"}, "unvalidated")]
        for changes, expected in cases:
            with self.subTest(changes=changes):
                cfg = write_json(self.tmp / "status.json", base_config(**changes))
                code, out, err = run("fit", "--cells", cells, "--events", events, "--config", cfg)
                self.assertEqual((code, out["status_label"]), (0, expected), err)
        cfg = write_json(self.tmp / "proxy.json", base_config(input_kind="data", reference_kind="proxy",
                                                              reference_description=""))
        code, out, _ = run("fit", "--cells", cells, "--events", events, "--config", cfg)
        self.assertEqual(code, 2)

    def test_bin_on_true(self):
        cells, events = self.samples["negative"][:2]
        code, out, err = run("fit", "--cells", cells, "--events", events, "--config", self.cfg_path, "--bin-on-true")
        self.assertEqual(code, 0, err)
        self.assertEqual(out["density_basis"], "true_deposit_gev / volume")
        self.assertGreater(out["weights_flatness"]["p_value"], 0.01)
        bare = self.tmp / "bare_cells.csv"
        rows = cells.read_text().splitlines()
        bare.write_text("\n".join(",".join(r.split(",")[:3]) for r in rows) + "\n")
        code, out, _ = run("fit", "--cells", bare, "--events", events, "--config", self.cfg_path, "--bin-on-true")
        self.assertEqual((code, out["error_kind"]), (2, "invalid-input"))

    # ------------------------------------------------------------------ delegation of the resolution fit
    def test_resolution_fit_is_calorimeter_resolution(self):
        out = self.samples["positive"][3]
        for label in ("before", "after"):
            points = [[e["e_reference_gev"], e[label]["sigma_over_e"], e[label]["sigma_over_e_error"]]
                      for e in out["linearity_and_resolution"]]
            path = write_json(self.tmp / f"points_{label}.json", {"points": points, "status": "synthetic"})
            proc = subprocess.run([sys.executable, "-I", "-B", str(RESOLUTION), "--fit", str(path)],
                                  capture_output=True, text=True, timeout=TIMEOUT)
            reference = json.loads(proc.stdout)
            reported = out["resolution_fit"][label]
            self.assertTrue(reported["fitted"])
            for key in ("stochastic_squared", "noise_squared", "constant_squared"):
                self.assertTrue(math.isclose(reported[key], reference[key], rel_tol=1e-9, abs_tol=1e-15), key)

    # ------------------------------------------------------------------ CLI
    def test_cli_errors(self):
        proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--help"], capture_output=True, text=True,
                              timeout=TIMEOUT)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("software_compensation.py", proc.stdout)
        missing = self.tmp / "does-not-exist.csv"
        code, out, err = run("fit", "--cells", missing, "--events", missing, "--config", missing)
        self.assertEqual((code, out["error_kind"]), (2, "invalid-input"))
        self.assertNotIn("Traceback", err)
        cells, events = hand_built(self.tmp)
        bad = self.tmp / "bad_events.csv"
        bad.write_text("event_id,energy\nh0,10\n")
        code, out, _ = run("fit", "--cells", cells, "--events", bad, "--config", self.cfg_path)
        self.assertEqual((code, out["error_kind"]), (2, "invalid-input"))
        nan = self.tmp / "nan_events.csv"
        text = events.read_text().splitlines()
        text[1] = text[1].replace(",10.0,", ",nan,", 1)
        nan.write_text("\n".join(text) + "\n")
        code, out, _ = run("fit", "--cells", cells, "--events", nan, "--config", self.cfg_path)
        self.assertEqual((code, out["error_kind"]), (2, "invalid-input"))
        self.assertIn("non-finite", out["error"])

    def test_example_config_runs(self):
        cells, events = self.tmp / "ex_cells.csv", self.tmp / "ex_events.csv"
        code, out, err = run("generate", "--config", EXAMPLE, "--kind", "negative", "--cells-out", cells,
                             "--events-out", events, "--events-per-energy", "60")
        self.assertEqual((code, out["status_label"], out["events"]), (0, "synthetic", 240), err)


if __name__ == "__main__":
    unittest.main()
