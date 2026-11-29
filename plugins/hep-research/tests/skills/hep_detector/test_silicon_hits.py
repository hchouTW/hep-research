"""T-SIHIT: silicon_hits.py (clustering, positions, charge, f(eta) closure, Lorentz and pull checks, T07 export).

Oracles never take the module's output as an expectation: every expected number is a hand evaluation of the page's
Relations (centre of gravity, eta, head-tail, end-pixel, template chi2, Lorentz shift, path length), a closed form
(Q(1/2, x/2) = erfc(sqrt(x/2)), Q(1, x/2) = exp(-x/2); an exact parabola), an exhaustive small case (the empirical
CDF of four values; pull widths of +-a patterns) or, for the export, the acts-tracking adapter's own reader and
defect check. The closure samples are SYNTHETIC: eta = g_w(t) for a uniform intercept t, with g_w a tanh charge
division whose dN/deta is non-flat (narrow w = 0.25, or a wider cloud w = 0.6 standing for another Z), or g(t) = t
(flat; intercepts stratified over the pitch). Their parameters, the 8 intercept bins, min_entries, fraction 0.3 and the 10 um expected resolution were
fixed before the first run. Negative controls: f(eta) from the wider cloud applied to the narrow sample must fail
(exit 1); the B = 0 scan with its minimum off zero must fail; a misscaled pull class must fail; the export refuses
differing sigmas and a plane outside 1..8. All inputs are SYNTHETIC; nothing here is validated against data.
"""
import importlib.util
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "silicon_hits.py"
T07_TOOLS = PLUGIN / "adapters" / "acts-tracking" / "assets" / "fixture_tools"
TIMEOUT = 120


def load_module():
    spec = importlib.util.spec_from_file_location("silicon_hits_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SH = load_module()


def run(*args, cwd=None):
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                       timeout=TIMEOUT, cwd=cwd)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip().startswith("{") else p.stdout + p.stderr)


def run_raw(*args, cwd=None):
    """(exit code, stdout parsed as strict JSON, stderr): a rejection must be strict JSON with no traceback."""
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                       timeout=TIMEOUT, cwd=cwd)
    return p.returncode, json.loads(p.stdout, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c))), p.stderr


LABEL_KEYS = ("status", "status_label", "status_labels", "carried_labels", "not_observed")


def plain(path):
    """A written template read back without its label keys (an unlabelled input)."""
    return {k: v for k, v in json.loads(Path(path).read_text()).items() if k not in LABEL_KEYS}


def strip_layout(**kw):
    lay = {"kind": "strip", "pitch_um": 100.0, "implant_pitch_um": 50.0, "n_channels": 16, "origin_um": 0.0,
           "thickness_um": 300.0, "noise": 1.0, "gain_e_per_adc": 1.0}
    lay.update(kw)
    return lay


def config(**kw):
    cfg = {"signal_unit": "electrons", "noise_unit": "electrons",
           "thresholds": {"unit": "noise", "seed": 4, "neighbour": 2, "cluster": 5, "split_valley": 3},
           "estimator": {"wide_width_pitches": 2.0, "wide_size_without_angle": 4, "cog_weighting": "signal"},
           "layouts": {"S": strip_layout()},
           "sensors": {"su": {"layout": "S", "plane": 1, "region": "r1", "view": "u"},
                       "sv": {"layout": "S", "plane": 1, "region": "r1", "view": "v"}},
           "uncertainty": [{"kind": "strip", "size": [1, 100], "sigma_um": 10.0, "scale": 1.2},
                           {"kind": "pixel", "size": [1, 100], "sigma_um": 8.0, "scale": 1.0}]}
    cfg.update(kw)
    return cfg


def strip_signals(values, start=5, n=16):
    s = [0.0] * n
    for i, v in enumerate(values):
        s[start + i] = float(v)
    return s


def reco(cfg, sensors_per_event):
    doc = {"events": [{"sensors": ev} for ev in sensors_per_event]}
    events, counts = SH.reconstruct(doc, SH.read_config(cfg, Path(".")), [])
    return events, counts


def one(cfg, entry):
    events, _ = reco(cfg, [[entry]])
    return events[0]["clusters"]


class StripClustering(unittest.TestCase):
    def test_centre_of_gravity_eta_and_charge(self):
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 0, "v": 0}})
        self.assertEqual(c["channels"], [5, 7])
        self.assertAlmostEqual(c["position_um"], (500 * 3 + 600 * 10 + 700 * 5) / 18, places=9)
        self.assertAlmostEqual(c["eta"], 5 / 15, places=12)
        self.assertEqual(c["estimator"], "cog-signal")
        self.assertEqual(c["status"], ["ok"])
        self.assertAlmostEqual(c["uncertainty_um"], 12.0, places=12)
        self.assertAlmostEqual(c["charge_path_corrected_e"], 18.0, places=12)

    def test_noise_weighted_centre_of_gravity(self):
        cfg = config(estimator={"wide_width_pitches": 2.0, "wide_size_without_angle": 4, "cog_weighting": "noise"})
        noise = [1.0] * 16
        noise[7] = 2.0
        cfg["layouts"]["S"] = strip_layout(noise=noise)
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 8]), "angle_deg": {"u": 0}})
        w = [3, 10, 4]
        self.assertAlmostEqual(c["position_um"], (500 * w[0] + 600 * w[1] + 700 * w[2]) / sum(w), places=9)

    def test_thresholds_seed_neighbour_cluster(self):
        self.assertEqual(one(config(), {"sensor": "su", "signals": strip_signals([3, 3.9, 3])}), [])  # no seed
        self.assertEqual(one(config(), {"sensor": "su", "signals": strip_signals([4.5])}), [])  # 4.5/1 below 5
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([1.9, 6, 1.9])})  # neighbours below 2
        self.assertEqual(c["size"], 1)
        self.assertIn("single-channel", c["status"])
        self.assertEqual(c["position_um"], 600.0)  # channel centre, no Lorentz shift for one strip
        # cluster noise is the quadrature sum: 3 channels of 2.9 -> 8.7 / sqrt(3) = 5.02 > 5 needs a seed > 4
        self.assertEqual(one(config(), {"sensor": "su", "signals": strip_signals([2.9, 2.9, 2.9])}), [])

    def test_binary_uncertainty_without_a_class(self):
        cfg = config(uncertainty=[{"kind": "strip", "size": [2, 100], "sigma_um": 10.0}])
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([6])})
        self.assertAlmostEqual(c["uncertainty_um"], 100 / math.sqrt(12), places=12)
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 0}})
        self.assertAlmostEqual(c["uncertainty_um"], 10.0, places=12)

    def test_no_uncertainty_class_is_out_of_range(self):
        cfg = config(uncertainty=[{"kind": "strip", "size": [5, 9], "sigma_um": 10.0}])
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 0}})
        self.assertIn("out-of-range", c["status"])
        self.assertIsNone(c["position_um"])

    def test_edges_and_masked_channels(self):
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([10, 3], start=0)})
        self.assertIn("edge", c["status"])
        cfg = config()
        cfg["layouts"]["S"] = strip_layout(dead=[7], noisy=[3])
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 100], start=5)})
        self.assertEqual(c["channels"], [5, 6])  # the dead channel's signal is not used
        self.assertIn("edge", c["status"])
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([3, 10, 5])})
        self.assertNotIn("edge", c["status"])

    def test_saturated_channels_give_the_geometric_centre(self):
        cfg = config(signal_unit="ADC", noise_unit="ADC")
        cfg["layouts"]["S"] = strip_layout(gain_e_per_adc=100.0, saturation_adc=50.0)
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([5, 50, 50, 5]), "angle_deg": {"u": 0}})
        self.assertIn("saturated", c["status"])
        self.assertEqual(c["position_um"], 650.0)
        self.assertAlmostEqual(c["charge_e"], 110 * 100.0, places=9)

    def test_valley_split(self):
        cs = one(config(), {"sensor": "su", "signals": strip_signals([10, 3, 10], start=4)})
        self.assertEqual([c["channels"] for c in cs], [[4, 5], [6, 6]])
        self.assertTrue(all("split" in c["status"] for c in cs))
        cfg = config(thresholds={"unit": "noise", "seed": 4, "neighbour": 2, "cluster": 5, "split_valley": None})
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([10, 3, 10], start=4)})
        self.assertEqual(c["channels"], [4, 6])
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([10, 8, 10], start=4)})  # valley 2 < 3
        self.assertNotIn("split", c["status"])

    def test_head_tail_chosen_by_expected_width(self):
        # tan 45 deg = 1: W = 300 um = 3 pitches > 2 -> head-tail, even though only 4 strips fire
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([8, 10, 10, 6], start=2), "angle_deg": {"u": 45}})
        self.assertIn("wide", c["status"])
        self.assertAlmostEqual(c["position_um"], 350 + 100 * (6 - 8) / (2 * 8.5), places=9)
        self.assertAlmostEqual(c["charge_path_corrected_e"], 34 * math.cos(math.radians(45)), places=9)
        # same signals at normal incidence: W = 0, not wide, whatever the observed size
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([8, 10, 10, 6], start=2), "angle_deg": {"u": 0}})
        self.assertNotIn("wide", c["status"])
        # no angle: observed size 4 >= wide_size_without_angle, said in the reasons
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([8, 10, 10, 6], start=2)})
        self.assertIn("wide", c["status"])
        self.assertTrue(any("observed size" in r for r in c["reasons"]))

    def test_path_length_uses_both_view_angles(self):
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 10, "v": 20}})
        t2 = math.tan(math.radians(10)) ** 2 + math.tan(math.radians(20)) ** 2
        self.assertAlmostEqual(c["charge_path_corrected_e"], 18 / math.sqrt(1 + t2), places=9)

    def test_lorentz_shift(self):
        cfg = config()
        cfg["sensors"]["su"].update(field_T=1.0, lorentz={"tan_theta_L": 0.1, "provenance": "synthetic"})
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 0}})
        self.assertAlmostEqual(c["lorentz_shift_um"], 15.0, places=12)
        self.assertAlmostEqual(c["position_um"], 11000 / 18 - 15.0, places=9)
        self.assertAlmostEqual(c["expected_width_um"], 30.0, places=9)
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([6], start=6)})
        self.assertEqual(c["position_um"], 600.0)
        bad = config()
        bad["sensors"]["su"]["field_T"] = 1.0
        with self.assertRaises(SH.InputError):
            reco(bad, [[{"sensor": "su", "signals": strip_signals([6])}]])
        cfg["sensors"]["su"]["lorentz"]["valid"] = {"fluence": [0, 1e14]}
        cfg["sensors"]["su"]["conditions"] = {"fluence": 5e14}
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 0}})
        self.assertIn("out-of-range", c["status"])
        self.assertIsNone(c["position_um"])

    def test_eta_with_feta_tables_and_validity(self):
        cfg = config(feta=[{"layout": "S", "valid": {"angle_deg": [-10, 10], "charge_e": [0, 1000]},
                            "eta": [0, 0.5, 1], "f": [0, 0.25, 1], "provenance": "synthetic"}])
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 0}})
        self.assertEqual(c["estimator"], "eta")
        self.assertAlmostEqual(c["position_um"], 600 + 100 * (0.25 * (1 / 3) / 0.5), places=9)
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 20}})
        self.assertIn("out-of-range", c["status"])
        self.assertIsNone(c["position_um"])
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5])})
        self.assertIn("out-of-range", c["status"])  # no angle: the f(eta) angle bin is unknown, never a silent estimate

    def test_charge_table_impact_correction(self):
        cfg = config(charge_tables=[{"layout": "S", "valid": {"charge_e": [0, 1000]}, "eta_edges": [0, 0.5, 1],
                                     "factor": [1.2, 0.8], "provenance": "synthetic"}])
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 0}})
        self.assertAlmostEqual(c["charge_corrected_e"], 18 * 1.2, places=9)
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([300, 1000, 500]), "angle_deg": {"u": 0}})
        self.assertIsNone(c["charge_corrected_e"])
        self.assertIn("out-of-range", c["status"])

    def test_angle_binned_charge_table_uses_the_cluster_view_angle(self):
        # D3/1: the table's valid range has angle_deg; the cluster's own view angle (u) selects it, v does not
        cfg = config(charge_tables=[{"layout": "S", "valid": {"angle_deg": [-10, 10]}, "eta_edges": [0, 0.5, 1],
                                     "factor": [1.2, 0.8], "provenance": "synthetic"}])
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 5, "v": 30}})
        cos = 1 / math.sqrt(1 + math.tan(math.radians(5)) ** 2 + math.tan(math.radians(30)) ** 2)
        self.assertAlmostEqual(c["charge_corrected_e"], 18 * cos * 1.2, places=9)  # eta 1/3 -> first bin
        self.assertEqual(c["status"], ["ok"])
        (c,) = one(cfg, {"sensor": "su", "signals": strip_signals([3, 10, 5]), "angle_deg": {"u": 20, "v": 0}})
        self.assertIsNone(c["charge_corrected_e"])
        self.assertIn("out-of-range", c["status"])
        self.assertTrue(any(r.startswith("charge table: angle_deg 20") for r in c["reasons"]))

    def test_unapplied_charge_table_null_is_explained(self):
        # D4/3: a strip cluster without its view angle has no path-length corrected charge, so the table is not
        # applied; the null comes with a reason (status stays ok). Control: without a table, no such reason.
        table = [{"layout": "S", "valid": {"angle_deg": [-10, 10]}, "eta_edges": [0, 0.5, 1], "factor": [1.2, 0.8],
                  "provenance": "synthetic"}]
        (c,) = one(config(charge_tables=table), {"sensor": "su", "signals": strip_signals([3, 10, 5])})
        self.assertIsNone(c["charge_corrected_e"])
        self.assertEqual(c["status"], ["ok"])
        self.assertTrue(any(r.startswith("charge table: not applied") for r in c["reasons"]), c["reasons"])
        (c,) = one(config(), {"sensor": "su", "signals": strip_signals([3, 10, 5])})
        self.assertFalse(any(r.startswith("charge table") for r in c["reasons"]), c["reasons"])

    def test_thresholds_in_electrons_need_noise_in_electrons(self):
        cfg = config(noise_unit="ADC", thresholds={"unit": "electrons", "seed": 4, "neighbour": 2, "cluster": 5})
        with self.assertRaises(SH.InputError):
            SH.read_config(cfg, Path("."))


def pixel_config(**kw):
    cfg = config(layouts={"P": {"kind": "pixel", "pitch_um": [50.0, 100.0], "n_channels": [20, 20],
                                "origin_um": [0.0, 0.0], "thickness_um": 200.0, "noise": 1.0}},
                 sensors={"px": {"layout": "P", "plane": 2, "region": "r2"}})
    cfg.update(kw)
    return cfg


class PixelClusters(unittest.TestCase):
    def test_end_pixel_estimator(self):
        (c,) = one(pixel_config(), {"sensor": "px", "pixels": [[5, 5, 10], [6, 5, 6]], "angle_deg": {"u": 10, "v": 0}})
        W = 200 * math.tan(math.radians(10))
        self.assertAlmostEqual(c["position_um"][0], 275 + (6 - 10) / (2 * 16) * W, places=9)
        self.assertEqual(c["position_um"][1], 500.0)
        self.assertEqual(c["estimator"], ["end-pixel", "channel-centre"])
        self.assertNotIn("wide", c["status"])

    def test_end_pixel_with_lorentz_and_inner_width(self):
        cfg = pixel_config()
        cfg["sensors"]["px"].update(field_T=3.8, lorentz={"tan_theta_L": {"u": 0.2, "v": 0.0}})
        (c,) = one(cfg, {"sensor": "px", "pixels": [[4, 5, 6], [5, 5, 10], [6, 5, 8]], "angle_deg": {"u": 20, "v": 0}})
        W = 200 * abs(math.tan(math.radians(20)) + 0.2)
        w_inner = 50.0
        self.assertAlmostEqual(c["position_um"][0], 250 + (8 - 6) / (2 * 14) * abs(W - w_inner) - 200 * 0.2 / 2,
                               places=9)

    def test_end_pixel_outside_its_width_range_is_out_of_range(self):
        (c,) = one(pixel_config(), {"sensor": "px", "pixels": [[5, 5, 10], [6, 5, 6]], "angle_deg": {"u": 60, "v": 0}})
        self.assertIn("out-of-range", c["status"])
        self.assertIsNone(c["position_um"][0])

    def test_sides_and_corners(self):
        self.assertEqual(len(one(pixel_config(), {"sensor": "px", "pixels": [[5, 5, 10], [6, 6, 10]],
                                                  "angle_deg": {"u": 0, "v": 0}})), 1)
        self.assertEqual(len(one(pixel_config(), {"sensor": "px", "pixels": [[5, 5, 10], [7, 5, 10]],
                                                  "angle_deg": {"u": 0, "v": 0}})), 2)

    def test_template_fit(self):
        cfg = pixel_config(templates=[{"layout": "P", "view": "u", "size": 2, "spread": [1, 1],
                                       "provenance": "synthetic templates",
                                       "bins": [{"position_um": 10, "profile": [0.8, 0.2]},
                                                {"position_um": 25, "profile": [0.5, 0.5]},
                                                {"position_um": 40, "profile": [0.2, 0.8]}]}])
        (c,) = one(cfg, {"sensor": "px", "pixels": [[5, 5, 10], [6, 5, 6]], "angle_deg": {"u": 10, "v": 0}})
        self.assertEqual(c["position_um"][0], 275.0)
        self.assertAlmostEqual(c["projections"]["u"]["chi2"], 8.0, places=9)

    def test_pixel_cluster_with_a_charge_table_explains_the_null(self):
        # D4/3: a pixel cluster has no eta, so a charge table for its layout is not applied; the reason says so
        table = [{"layout": "P", "eta_edges": [0, 1], "factor": [1.5], "provenance": "synthetic"}]
        entry = {"sensor": "px", "pixels": [[5, 5, 10], [6, 5, 6]], "angle_deg": {"u": 10, "v": 0}}
        (c,) = one(pixel_config(charge_tables=table), entry)
        self.assertIsNone(c["charge_corrected_e"])
        self.assertEqual(c["status"], ["ok"])
        self.assertIn("charge table: not applied to a pixel cluster (no eta)", c["reasons"])
        (c,) = one(pixel_config(), entry)
        self.assertFalse(any(r.startswith("charge table") for r in c["reasons"]), c["reasons"])

    def test_pixel_hit_is_2d(self):
        events, _ = reco(pixel_config(), [[{"sensor": "px", "pixels": [[5, 5, 10]], "angle_deg": {"u": 0, "v": 0}}]])
        (h,) = events[0]["hits"]
        self.assertEqual((h["kind"], h["status"], h["plane"]), ("2D", "ok", 2))
        self.assertEqual((h["loc0_mm"], h["loc1_mm"]), (0.25, 0.5))


class Hits(unittest.TestCase):
    def test_two_views_one_region(self):
        events, _ = reco(config(), [[{"sensor": "su", "signals": strip_signals([6], start=3)},
                                     {"sensor": "sv", "signals": strip_signals([6], start=9)}]])
        (h,) = events[0]["hits"]
        self.assertEqual((h["kind"], h["status"], h["u_um"], h["v_um"]), ("2D", "ok", 300.0, 900.0))
        self.assertEqual((h["loc0_mm"], h["loc1_mm"]), (0.3, 0.9))

    def test_ghost_combinations_are_ambiguous(self):
        u = strip_signals([6], start=3)
        u[10] = 6.0
        events, counts = reco(config(), [[{"sensor": "su", "signals": u},
                                          {"sensor": "sv", "signals": strip_signals([6], start=9)}]])
        self.assertEqual(len(events[0]["hits"]), 2)
        self.assertTrue(all(h["status"] == "ambiguous" for h in events[0]["hits"]))
        self.assertEqual(counts["ambiguous"], 2)

    def test_views_of_different_regions_are_not_combined(self):
        cfg = config()
        cfg["sensors"]["sv"]["region"] = "r9"
        events, _ = reco(cfg, [[{"sensor": "su", "signals": strip_signals([6], start=3)},
                                {"sensor": "sv", "signals": strip_signals([6], start=9)}]])
        self.assertEqual(sorted(h["kind"] for h in events[0]["hits"]), ["1D", "1D"])


# --------------------------------------------------------------------------------------------- f(eta) and closure

P_UM, IMPLANT_UM, NOISE_ETA = 100.0, 50.0, 0.002
SPEC_BIN = {"charge_e": [0, 1e9], "angle_deg": [0, 10], "expected_resolution_um": 10.0}
CLOSURE_SPEC = {"bins": [SPEC_BIN], "intercept_bins": 8, "min_entries": 200, "fraction": 0.3,
                "edge_axis": "angle_deg", "edge_width": 2.0, "flatness": {"bins": 20, "p_min": 0.01}}
BUILD_SPEC = {"bins": [{"charge_e": [0, 1e9], "angle_deg": [0, 10]}], "points": 401, "min_entries": 1000,
              "flatness": {"bins": 20, "p_min": 0.01}}


def g(t, w):
    if w is None:
        return t
    return 0.5 + 0.5 * math.tanh((t - 0.5) / w) / math.tanh(0.5 / w)


def sample(n, w, seed, sample_id, angle=(0.0, 10.0), w_low_edge=None):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        # flat (w None): intercepts stratified over the pitch, an exactly uniform illumination, so the flatness test
        # does not rest on one draw (seed 5 gave chi2 38.5 for 19 ndf, p = 0.005, with plain uniform draws)
        t = (i + rng.random()) / n if w is None else rng.random()
        a = rng.uniform(*angle)
        ww = w_low_edge if (w_low_edge is not None and a < angle[0] + 2.0) else w
        eta = min(1.0, max(0.0, g(t, ww) + rng.gauss(0.0, NOISE_ETA)))
        x_left = 1000.0 + rng.randrange(10) * P_UM
        rows.append({"eta": eta, "x_left_um": x_left, "cog_um": x_left + P_UM * eta, "true_um": x_left + t * P_UM,
                     "charge_e": rng.uniform(2e4, 3e4), "angle_deg": a})
    return {"sample_id": sample_id, "layout": "S", "pitch_um": P_UM, "implant_pitch_um": IMPLANT_UM,
            "origin_um": 1000.0, "clusters": rows}


def sha(doc):
    return SH.hashlib.sha256(json.dumps(doc).encode()).hexdigest()


def build(doc, spec=BUILD_SPEC):
    res, _ = SH.build_feta(doc, sha(doc), spec)
    return res


class FetaAndClosure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.narrow_build = sample(20000, 0.25, 1, "narrow-1")
        cls.narrow_test = sample(20000, 0.25, 2, "narrow-2")
        cls.wide_build = sample(20000, 0.6, 3, "wide-1")
        cls.feta_narrow = build(cls.narrow_build)
        cls.feta_wide = build(cls.wide_build)

    def test_empirical_cdf_exhaustive(self):
        doc = {"layout": "S", "clusters": [{"eta": e, "charge_e": 1.0, "angle_deg": 1.0} for e in (0.1, 0.2, 0.2, 0.9)]}
        spec = {"bins": [{"charge_e": [0, 2], "angle_deg": [0, 2]}], "points": 11, "min_entries": 4,
                "flatness": {"bins": 2, "p_min": 0.01}}
        (t,) = build(doc, spec)["tables"]
        self.assertEqual(t["f"], [0, 0.25, 0.75, 0.75, 0.75, 0.75, 0.75, 0.75, 0.75, 1.0, 1.0])
        self.assertEqual(t["provenance"]["entries"], 4)
        # 2 flatness bins: counts 3 and 1, chi2 = 2 * (1^2 / 2) = 1, ndf 1, p = erfc(sqrt(1/2))
        self.assertAlmostEqual(t["flatness"]["chi2"], 1.0, places=12)
        self.assertAlmostEqual(t["flatness"]["p"], math.erfc(math.sqrt(0.5)), places=10)

    def test_chi2_survival_closed_forms(self):
        for x in (0.1, 1.0, 3.7, 12.0, 40.0):
            self.assertAlmostEqual(SH.gammq(0.5, x / 2), math.erfc(math.sqrt(x / 2)), places=10)
            self.assertAlmostEqual(SH.gammq(1.0, x / 2), math.exp(-x / 2), places=10)

    def test_feta_inverts_a_known_charge_division(self):
        (t,) = self.feta_narrow["tables"]
        self.assertFalse(t["flat"])
        for tt in (0.1, 0.3, 0.5, 0.7, 0.9):
            self.assertAlmostEqual(SH.interp(t["eta"], t["f"], g(tt, 0.25)), tt, delta=0.02)

    def test_closure_passes_and_the_control_fails(self):
        res = SH.closure(self.narrow_test, sha(self.narrow_test), self.feta_narrow, CLOSURE_SPEC)
        self.assertEqual(res["check_status"], "passed")
        full = res["bins"][0]["samples"]["full"]
        self.assertLess(full["statistic_um"], 3.0)
        self.assertGreaterEqual(full["control_statistic_um"], 3.0)

    def test_negative_control_feta_from_another_charge_range_fails(self):
        res = SH.closure(self.narrow_test, sha(self.narrow_test), self.feta_wide, CLOSURE_SPEC)
        self.assertEqual(res["check_status"], "failed")
        self.assertGreaterEqual(res["bins"][0]["samples"]["full"]["statistic_um"], 3.0)

    def test_flat_layout_without_a_failing_control_is_inconclusive(self):
        flat_build, flat_test = sample(20000, None, 4, "flat-1"), sample(20000, None, 5, "flat-2")
        res = SH.closure(flat_test, sha(flat_test), build(flat_build), CLOSURE_SPEC)
        self.assertTrue(res["bins"][0]["flat"])
        self.assertEqual(res["check_status"], "inconclusive")

    def test_flat_bin_passes_when_the_control_failed_in_a_non_flat_bin(self):
        nb = sample(20000, 0.25, 6, "mix-build")
        fb = sample(20000, None, 7, "mix-build-flat", angle=(10.0, 20.0))
        nt = sample(20000, 0.25, 8, "mix-test")
        ft = sample(20000, None, 9, "mix-test-flat", angle=(10.0, 20.0))
        build_doc = dict(nb, clusters=nb["clusters"] + fb["clusters"], sample_id="mix-1")
        test_doc = dict(nt, clusters=nt["clusters"] + ft["clusters"], sample_id="mix-2")
        bspec = dict(BUILD_SPEC, bins=[{"charge_e": [0, 1e9], "angle_deg": [0, 10]},
                                       {"charge_e": [0, 1e9], "angle_deg": [10, 20]}])
        cspec = dict(CLOSURE_SPEC, bins=[SPEC_BIN, dict(SPEC_BIN, angle_deg=[10, 20])])
        res = SH.closure(test_doc, sha(test_doc), build(build_doc, bspec), cspec)
        self.assertEqual([b["flat"] for b in res["bins"]], [False, True])
        self.assertEqual([b["status"] for b in res["bins"]], ["passed", "passed"])
        self.assertEqual(res["check_status"], "passed")

    def test_short_intercept_bin_is_inconclusive(self):
        small = sample(300, 0.25, 10, "small")
        res = SH.closure(small, sha(small), self.feta_narrow, CLOSURE_SPEC)
        self.assertEqual(res["check_status"], "inconclusive")

    def test_a_bin_takes_the_worst_of_its_three_samples(self):
        mixed = sample(20000, 0.25, 11, "edge-mixed", w_low_edge=0.6)
        res = SH.closure(mixed, sha(mixed), self.feta_narrow, CLOSURE_SPEC)
        samples = res["bins"][0]["samples"]
        self.assertEqual(samples["low-edge"]["status"], "failed")
        self.assertEqual(samples["high-edge"]["status"], "passed")
        self.assertEqual(res["bins"][0]["status"], "failed")

    def test_refusals(self):
        with self.assertRaises(SH.InputError):  # the sample that built the table
            SH.closure(self.narrow_build, sha(self.narrow_build), self.feta_narrow, CLOSURE_SPEC)
        with self.assertRaises(SH.InputError):  # 3 intercept bins: fewer than two per implant pitch
            SH.closure(self.narrow_test, sha(self.narrow_test), self.feta_narrow, dict(CLOSURE_SPEC, intercept_bins=3))


def exact_closure_sample(d, d_cog, sample_id="exact-test"):
    """A hand-built closure sample whose statistics are exact: every eta = 0.5 (so with 2 flatness bins the bin is
    non-flat: chi2 = N, p = erfc(sqrt(N / 2))), true positions at phase 0.25 (intercept bin 0) and 0.75 (bin 1) of
    the pitch, f(eta) the identity, the corrected residual +d in bin 0 and -d in bin 1, the centre-of-gravity
    residual +d_cog and -d_cog. So statistic = d and control statistic = d_cog in the full, low- and high-edge
    sub-samples (angles 1, 5 and 9 deg; edge width 2 deg)."""
    rows = []
    for k, angle in enumerate((1.0, 5.0, 9.0)):
        for rep in range(4):
            for phase, sign in ((0.25, 1.0), (0.75, -1.0)):
                true = 1000.0 + (k * 4 + rep) * P_UM + phase * P_UM
                rows.append({"eta": 0.5, "x_left_um": true - 0.5 * P_UM + sign * d, "cog_um": true + sign * d_cog,
                             "true_um": true, "charge_e": 1.0, "angle_deg": angle})
    return {"sample_id": sample_id, "layout": "S", "pitch_um": P_UM, "implant_pitch_um": P_UM, "origin_um": 1000.0,
            "clusters": rows}


IDENTITY_FETA = {"tables": [{"layout": "S", "valid": {"charge_e": [0, 1e9], "angle_deg": [0, 10]}, "eta": [0, 1],
                             "f": [0, 1], "provenance": {"sample_id": "exact-build", "sample_sha256": "0" * 64}}]}
EXACT_SPEC = {"bins": [SPEC_BIN], "intercept_bins": 2, "min_entries": 1, "fraction": 0.3, "edge_axis": "angle_deg",
              "edge_width": 2.0, "flatness": {"bins": 2, "p_min": 0.01}}


class ClosureExactOracle(unittest.TestCase):
    """Cut = fraction x expected resolution = 0.3 x 10 um = 3 um, by hand; statistics fixed by construction."""

    def closure(self, d, d_cog):
        doc = exact_closure_sample(d, d_cog)
        return SH.closure(doc, sha(doc), IDENTITY_FETA, EXACT_SPEC)

    def test_statistic_and_cut_are_the_hand_values(self):
        res = self.closure(2.9, 5.0)
        (b,) = res["bins"]
        self.assertFalse(b["flat"])
        self.assertAlmostEqual(b["flatness"]["p"], math.erfc(math.sqrt(12.0)), places=12)  # N = 24
        for name in ("full", "low-edge", "high-edge"):
            s = b["samples"][name]
            self.assertEqual(s["cut_um"], 3.0)
            self.assertAlmostEqual(s["statistic_um"], 2.9, places=9)
            self.assertAlmostEqual(s["control_statistic_um"], 5.0, places=9)
            self.assertEqual(s["status"], "passed")
        self.assertEqual(res["check_status"], "passed")

    def test_the_cut_is_exactly_fraction_times_resolution(self):
        # M11: a scaled cut moves one of these two across it
        self.assertEqual(self.closure(2.99, 5.0)["check_status"], "passed")
        self.assertEqual(self.closure(3.01, 5.0)["check_status"], "failed")
        self.assertEqual(self.closure(2.0, 3.01)["check_status"], "passed")  # control just fails the cut

    def test_non_flat_bin_where_the_control_also_passes_is_inconclusive(self):
        # M1: f(eta) closes (2 um), but the uncorrected centre of gravity closes too (2.99 um < 3 um): the test
        # has not shown that f(eta) matters, so it is inconclusive, not passed
        res = self.closure(2.0, 2.99)
        self.assertEqual([s["status"] for s in res["bins"][0]["samples"].values()], ["inconclusive"] * 3)
        self.assertEqual(res["check_status"], "inconclusive")


# ------------------------------------------------------------------------------------------------ Lorentz and pulls

ANGLES = list(range(-20, 21, 4))


def scan_points(theta0):
    return [{"angle_deg": a, "mean_size": 1.2 + 0.002 * (a - theta0) ** 2} for a in ANGLES]


LSPEC = {"tolerance_deg": 1.0, "expected_theta_L_deg": 9.0}


class LorentzCheck(unittest.TestCase):
    def test_passed(self):
        res = SH.lorentz_check({"field_on": scan_points(-9.0), "field_off": scan_points(0.0)}, LSPEC)
        self.assertEqual(res["check_status"], "passed")
        self.assertAlmostEqual(res["theta_L_deg"], 9.0, places=7)

    def test_negative_control_field_off_minimum_off_zero_fails(self):
        res = SH.lorentz_check({"field_on": scan_points(-9.0), "field_off": scan_points(3.0)}, LSPEC)
        self.assertEqual(res["check_status"], "failed")

    def test_unbracketed_and_missing_field_off_are_inconclusive(self):
        res = SH.lorentz_check({"field_on": scan_points(-9.0), "field_off": scan_points(30.0)}, LSPEC)
        self.assertEqual(res["check_status"], "inconclusive")
        res = SH.lorentz_check({"field_on": scan_points(-9.0)}, LSPEC)
        self.assertEqual(res["check_status"], "inconclusive")

    def test_refusals(self):
        with self.assertRaises(SH.InputError):
            SH.lorentz_check({"field_on": scan_points(-9.0), "field_off": scan_points(0.0)},
                             {"tolerance_deg": 5.0, "expected_theta_L_deg": 9.0})
        with self.assertRaises(SH.InputError):
            SH.lorentz_check({"field_on": scan_points(-9.0), "field_off": scan_points(0.0)[:-1]}, LSPEC)


def pull_entries(n, a, s, cls, sub):
    return [{"class": cls, "residual_um": a if i % 2 == 0 else -a, "sigma_um": s, "subsample": sub} for i in range(n)]


PSPEC = {"tolerance": 0.05, "min_count": 100, "width": "rms"}


class PullCheck(unittest.TestCase):
    def check(self, entries):
        return SH.pull_check({"entries": entries}, PSPEC, [])

    def test_statuses_and_worst_class(self):
        ok = pull_entries(200, 2.0, 2.0, "s1", "A") + pull_entries(200, 2.0, 2.0, "s1", "B")
        res = self.check(ok)
        self.assertEqual(res["check_status"], "passed")
        self.assertEqual(res["classes"]["s1"]["pull_width_A"], 1.0)
        resc = pull_entries(200, 3.0, 2.0, "s2", "A") + pull_entries(200, 3.0, 2.0, "s2", "B")
        res = self.check(ok + resc)
        self.assertEqual(res["classes"]["s2"]["status"], "rescaled")
        self.assertAlmostEqual(res["classes"]["s2"]["scale_factor"], 1.5, places=12)
        self.assertEqual(res["check_status"], "rescaled")
        short = pull_entries(50, 2.0, 2.0, "s3", "A") + pull_entries(50, 2.0, 2.0, "s3", "B")
        self.assertEqual(self.check(ok + resc + short)["check_status"], "inconclusive")

    def test_negative_control_misscaled_recheck_fails(self):
        bad = pull_entries(200, 3.0, 2.0, "s4", "A") + pull_entries(200, 4.0, 2.0, "s4", "B")  # B: 2 / 1.5 = 1.33 after rescaling
        res = self.check(pull_entries(200, 2.0, 2.0, "s1", "A") + pull_entries(200, 2.0, 2.0, "s1", "B") + bad)
        self.assertEqual(res["classes"]["s4"]["status"], "failed")
        self.assertAlmostEqual(res["classes"]["s4"]["pull_width_B_rescaled"], 4.0 / 3.0, places=12)
        self.assertEqual(res["check_status"], "failed")

    def test_mad_width(self):
        self.assertAlmostEqual(SH.width([-1.0, 0.0, 1.0, 2.0, 10.0], "mad"), 1.482602218505602 * 1.0, places=12)


# ----------------------------------------------------------------------------------------------- T07 export and CLI

def two_event_product(sig_v=None):
    cfg = config()
    cfg["sensors"].update({"su2": {"layout": "S", "plane": 2, "region": "r1", "view": "u"},
                           "sv2": {"layout": "S", "plane": 2, "region": "r1", "view": "v"}})
    if sig_v is not None:
        cfg["uncertainty"] = [{"kind": "strip", "size": [1, 1], "sigma_um": 10.0, "scale": 1.2},
                              {"kind": "strip", "size": [2, 100], "sigma_um": sig_v}]
    ev0 = [{"sensor": "su2", "signals": strip_signals([6], start=2)},
           {"sensor": "sv2", "signals": strip_signals([6], start=4)},
           {"sensor": "su", "signals": strip_signals([6], start=7)},
           {"sensor": "sv", "signals": strip_signals([6] if sig_v is None else [3, 10], start=1)}]
    ev1 = [{"sensor": "su", "signals": strip_signals([6], start=11)},
           {"sensor": "sv", "signals": strip_signals([6], start=13)}]
    events, counts = reco(cfg, [ev0, ev1])
    return {"format": "silicon-hits/1", "events": events}


class ExportAndCli(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.dir = Path(self.scratch.name)

    def tearDown(self):
        self.scratch.cleanup()

    def put(self, name, record):
        p = self.dir / name
        p.write_text(json.dumps(record))
        return p

    def test_export_reads_back_with_the_adapter_reader(self):
        sys.path.insert(0, str(T07_TOOLS))
        try:
            import t07_fixture_files as t07
        finally:
            sys.path.remove(str(T07_TOOLS))
        hits = self.put("hits.json", two_event_product())
        out = self.dir / "hits.t07"
        code, res = run("export-acts", hits, "--out", out, "--ambiguous", "keep", "--status", "synthetic")
        self.assertEqual(code, 0, res)
        self.assertEqual((res["status"], res["status_label"]), ("written", "synthetic"))
        self.assertEqual(t07.data_file_defects(out), [])
        header = t07.read_data_header(out)
        self.assertEqual((header["event_count"], header["sigma_loc0_mm"]), (2, 0.012))
        events = [[(int(h["plane"]), float(h["loc0_mm"]), float(h["loc1_mm"])) for h in e["hits"]]
                  for e in t07.iter_data_events(out)]
        expect = [[(1, 0.7, 0.1), (2, 0.2, 0.4)], [(1, 1.1, 1.3)]]
        self.assertEqual(events, [[(p, float(t07.on_hit_grid(a)), float(t07.on_hit_grid(b))) for p, a, b in e]
                                  for e in expect])

    def test_export_refusals(self):
        out = self.dir / "x.t07"
        code, res = run("export-acts", self.put("d.json", two_event_product(sig_v=7.0)), "--out", out,
                        "--ambiguous", "keep")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        self.assertIn("one sigma", res["error"])
        prod = two_event_product()
        prod["events"][0]["hits"][0]["plane"] = 9
        code, res = run("export-acts", self.put("p.json", prod), "--out", out, "--ambiguous", "keep")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        prod = two_event_product()
        prod["events"][1]["hits"].append({"kind": "1D", "plane": 1, "status": "ok"})
        code, res = run("export-acts", self.put("o.json", prod), "--out", out, "--ambiguous", "keep")
        self.assertEqual(code, 2)
        code, res = run("export-acts", self.put("o.json", prod), "--out", out, "--ambiguous", "drop", "--drop-1d")
        self.assertEqual((code, res["dropped"]["1D"]), (0, 1))
        self.assertFalse(os.path.exists(str(out) + ".partial"))

    def test_cli_reconstruct_and_checks(self):
        ch = self.put("ch.json", {"events": [{"sensors": [{"sensor": "su", "signals": strip_signals([3, 10, 5]),
                                                           "angle_deg": {"u": 0}}]}]})
        cfg = self.put("cfg.json", config())
        code, res = run("reconstruct", ch, "--config", cfg, "--status", "synthetic", "--out", self.dir / "h.json")
        self.assertEqual((code, res["status"], res["status_label"], res["format"]), (0, "ok", "synthetic", "silicon-hits/1"))
        self.assertTrue((self.dir / "h.json").exists())
        code, res = run("reconstruct", ch, "--config", cfg)
        self.assertEqual(res["status_label"], "unvalidated")
        scan = self.put("scan.json", {"field_on": scan_points(-9.0), "field_off": scan_points(3.0)})
        code, res = run("lorentz-check", scan, "--spec", self.put("ls.json", LSPEC), "--status", "synthetic")
        self.assertEqual((code, res["status"], res["check_status"]), (1, "failed", "failed"))
        scan = self.put("scan2.json", {"field_on": scan_points(-9.0)})
        code, res = run("lorentz-check", scan, "--spec", self.put("ls.json", LSPEC))
        self.assertEqual((code, res["check_status"]), (3, "inconclusive"))
        resid = self.put("r.json", {"entries": pull_entries(200, 3.0, 2.0, "s", "A") + pull_entries(200, 3.0, 2.0, "s", "B")})
        code, res = run("pull-check", resid, "--spec", self.put("ps.json", PSPEC))
        self.assertEqual((code, res["status"], res["check_status"]), (0, "ok", "rescaled"))

    def test_cli_build_and_closure_negative_control(self):
        b = self.put("b.json", sample(20000, 0.6, 3, "wide-1"))
        code, res = run("build-feta", b, "--spec", self.put("bs.json", BUILD_SPEC), "--out", self.dir / "f.json",
                        "--status", "synthetic")
        self.assertEqual(code, 0, res)
        t = self.put("t.json", sample(20000, 0.25, 2, "narrow-2"))
        code, res = run("closure", t, "--feta", self.dir / "f.json", "--spec", self.put("cs.json", CLOSURE_SPEC),
                        "--status", "synthetic")
        self.assertEqual((code, res["status"], res["check_status"], res["status_label"]),
                         (1, "failed", "failed", "synthetic"))
        code, res = run("closure", b, "--feta", self.dir / "f.json", "--spec", self.dir / "cs.json")
        self.assertEqual((code, res["status"]), (2, "rejected"))

    def test_example_is_synthetic_and_its_inputs_reproduce_it(self):
        code, res = run("example", "--write-inputs", self.dir / "eg", "--out", self.dir / "eg.json")
        self.assertEqual((code, res["status"], res["status_label"], res["format"]), (0, "ok", "synthetic", "silicon-hits/1"))
        self.assertEqual(res["summary"]["clusters"], 3)
        su = res["events"][0]["clusters"][0]
        self.assertAlmostEqual(su["position_um"], (500 * 3 + 600 * 10 + 700 * 5) / 18, places=9)  # hand centre of gravity
        code, again = run("reconstruct", self.dir / "eg" / "channels.json", "--config", self.dir / "eg" / "config.json",
                          "--status", "synthetic")
        self.assertEqual(code, 0, again)
        self.assertEqual(again["events"], res["events"])
        self.assertTrue((self.dir / "eg.json").exists())

    def templates(self):
        code, _ = run("example", "--write-inputs", self.dir / "eg")
        self.assertEqual(code, 0)
        return self.dir / "eg" / "channels.json", self.dir / "eg" / "config.json"

    def test_a_synthetic_input_label_is_sticky(self):
        # S/1 (sticky labels, contracts/validate.py STICKY_STATUSES): the example templates carry status synthetic
        ch, cfg = self.templates()
        code, res = run("reconstruct", ch, "--config", cfg, "--out", self.dir / "h.json")
        self.assertEqual((code, res["status"], res["status_label"]), (0, "ok", "synthetic"))
        written = json.loads((self.dir / "h.json").read_text())
        self.assertEqual((written["status_label"], written["status_labels"]), ("synthetic", ["synthetic", "unvalidated"]))
        # a non-upgrading --status is added and never removes synthetic; an abbreviated option counts as given
        for opt in ("--status", "--stat"):
            code, res = run("reconstruct", ch, "--config", cfg, opt, "unvalidated")
            self.assertEqual((code, res["status_label"], res["status_labels"], res["defaults_used"]),
                             (0, "synthetic", ["synthetic", "unvalidated"], []), opt)
        code, res = run("reconstruct", ch, "--config", cfg, "--status", "preliminary")
        # the templates carry the example's labels synthetic and unvalidated (both sticky)
        self.assertEqual((res["status_label"], res["status_labels"]),
                         ("synthetic", ["synthetic", "preliminary", "unvalidated"]))

    def test_an_upgrading_status_on_a_sticky_input_is_rejected(self):
        ch, cfg = self.templates()
        for label in ("observed", "validated-in-scope"):
            out = self.dir / f"h-{label}.json"
            code, res = run("reconstruct", ch, "--config", cfg, "--stat", label, "--out", out)
            self.assertEqual((code, res["status"], res["status_label"]), (2, "rejected", "synthetic"), label)
            self.assertIn("sticky", res["error"])
            self.assertFalse(out.exists())
        code, res = run("example", "--out", self.dir / "e.json")  # example takes no --status; always synthetic
        self.assertEqual((code, res["status_label"]), (0, "synthetic"))
        hits = self.put("hits.json", dict(two_event_product(), status_label="synthetic"))
        out = self.dir / "x.t07"
        code, res = run("export-acts", hits, "--out", out, "--ambiguous", "keep", "--status", "observed")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        self.assertFalse(out.exists())
        code, res = run("export-acts", hits, "--out", out, "--ambiguous", "keep")
        self.assertEqual((code, res["status"], res["status_label"]), (0, "written", "synthetic"))
        resid = {"status_label": "synthetic",
                 "entries": pull_entries(200, 2.0, 2.0, "s", "A") + pull_entries(200, 2.0, 2.0, "s", "B")}
        code, res = run("pull-check", self.put("r.json", resid), "--spec", self.put("ps.json", PSPEC))
        self.assertEqual((code, res["check_status"], res["status_label"]), (0, "passed", "synthetic"))
        code, res = run("pull-check", self.dir / "r.json", "--spec", self.dir / "ps.json", "--status", "preliminary")
        self.assertEqual((res["status_label"], res["status_labels"]), ("synthetic", ["synthetic", "preliminary"]))
        code, res = run("pull-check", self.dir / "r.json", "--spec", self.dir / "ps.json", "--status", "observed")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        scan = {"status": "asimov", "field_on": scan_points(0.0), "field_off": scan_points(0.0)}
        code, res = run("lorentz-check", self.put("s.json", scan), "--spec", self.put("ls.json", LSPEC),
                        "--status", "validated-in-scope")
        self.assertEqual((code, res["status"], res["status_label"]), (2, "rejected", "asimov"))

    def test_a_non_sticky_input_label_is_not_adopted(self):
        # observed on an input is never adopted; negative control: an unlabelled input with --status observed
        ch, cfg = self.templates()
        plain_cfg = plain(cfg)
        plain_ch = plain(ch)
        plain_ch["status"] = "observed"
        code, res = run("reconstruct", self.put("ch_obs.json", plain_ch), "--config", self.put("cfg_plain.json", plain_cfg))
        self.assertEqual((code, res["status_label"], res["status_labels"]), (0, "unvalidated", ["unvalidated"]))
        plain_ch.pop("status")
        code, res = run("reconstruct", self.put("ch_plain.json", plain_ch), "--config", self.dir / "cfg_plain.json",
                        "--status", "observed", "--out", self.dir / "h.json")
        self.assertEqual((code, res["status"], res["status_label"], res["status_labels"]),
                         (0, "ok", "observed", ["observed"]))
        self.assertEqual(json.loads((self.dir / "h.json").read_text())["status_label"], "observed")

    def test_feta_files_carry_their_label(self):
        # S/2: build-feta --out writes the carried label; a config.feta file named by path passes its label on
        b = dict(sample(20000, 0.6, 3, "wide-1"), status="synthetic")
        code, res = run("build-feta", self.put("b.json", b), "--spec", self.put("bs.json", BUILD_SPEC),
                        "--out", self.dir / "f.json")
        self.assertEqual((code, res["status_label"]), (0, "synthetic"), res)
        table = json.loads((self.dir / "f.json").read_text())
        self.assertEqual((table["status_label"], table["status_labels"]), ("synthetic", ["synthetic", "unvalidated"]))
        code, res = run("build-feta", self.dir / "b.json", "--spec", self.dir / "bs.json", "--status", "observed",
                        "--out", self.dir / "f2.json")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        self.assertFalse((self.dir / "f2.json").exists())
        # control: an unlabelled sample with --status observed writes observed
        b.pop("status")
        code, res = run("build-feta", self.put("b2.json", b), "--spec", self.dir / "bs.json", "--status", "observed",
                        "--out", self.dir / "f3.json")
        self.assertEqual(json.loads((self.dir / "f3.json").read_text())["status_label"], "observed")
        # the closure reads the synthetic table: the label passes on
        t = self.put("t.json", sample(20000, 0.25, 2, "narrow-2"))
        code, res = run("closure", t, "--feta", self.dir / "f.json", "--spec", self.put("cs.json", CLOSURE_SPEC))
        self.assertEqual((code, res["status_label"]), (1, "synthetic"))
        code, res = run("closure", t, "--feta", self.dir / "f.json", "--spec", self.dir / "cs.json", "--status", "observed")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        # a plain config whose f(eta) is the synthetic file named by path
        ch, cfg = self.templates()
        plain_cfg = plain(cfg)
        plain_ch = plain(ch)
        chp = self.put("ch_plain.json", plain_ch)
        for name, feta in (("cfg_feta.json", "f.json"), ("cfg_feta3.json", "f3.json")):
            self.put(name, dict(plain_cfg, feta=feta))
        code, res = run("reconstruct", chp, "--config", self.dir / "cfg_feta.json")
        self.assertEqual((code, res["status_label"]), (0, "synthetic"), res)
        code, res = run("reconstruct", chp, "--config", self.dir / "cfg_feta.json", "--status", "observed",
                        "--out", self.dir / "h.json")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        self.assertFalse((self.dir / "h.json").exists())
        code, res = run("reconstruct", chp, "--config", self.dir / "cfg_feta3.json", "--status", "observed")
        self.assertEqual((code, res["status_label"]), (0, "observed"))  # control: the observed table is not sticky

    def test_declared_labels_are_tokenised_and_all_are_written(self):
        # lead addendum: list or worded labels split into tokens (comma, space, any case); unknown token -> exit 2
        ch, cfg = self.templates()
        plain_cfg = plain(cfg)
        cfgp = self.put("cfg_plain.json", plain_cfg)
        plain_ch = plain(ch)
        for i, label in enumerate(("synthetic, preliminary", "Synthetic Preliminary", ["SYNTHETIC", "preliminary"])):
            out = self.dir / f"h{i}.json"
            code, res = run("reconstruct", self.put(f"c{i}.json", dict(plain_ch, status=label)), "--config", cfgp,
                            "--out", out)
            self.assertEqual((code, res["status_label"]), (0, "synthetic"), label)
            written = json.loads(out.read_text())
            self.assertEqual((written["status_labels"], written["not_observed"]),
                             (["synthetic", "preliminary", "unvalidated"], True), label)
        for i, label in enumerate(("Synthetic toy", "synthetic,, bogus", ["synthetic", 3])):
            out = self.dir / f"bad{i}.json"
            code, res = run("reconstruct", self.put(f"b{i}.json", dict(plain_ch, status_label=label)), "--config", cfgp,
                            "--out", out)
            self.assertEqual((code, res["status"]), (2, "rejected"), label)
            self.assertFalse(out.exists())
        # a run status on a product (status ok) is not a label and is not refused; control for the rejection above
        code, res = run("reconstruct", self.put("c_ok.json", dict(plain_ch, status="ok")), "--config", cfgp)
        self.assertEqual((code, res["status_label"], res["not_observed"]), (0, "unvalidated", False))
        code, res = run("reconstruct", self.put("c_okl.json", dict(plain_ch, status_label="ok")), "--config", cfgp)
        self.assertEqual((code, res["status"]), (2, "rejected"))  # status_label takes artifact labels only

    def test_a_run_status_in_status_is_ignored_failed_is_carried(self):
        # lead clarification: status may hold a run status (ignored) or a label; failed is both and is carried
        ch, cfg = self.templates()
        plain_cfg = plain(cfg)
        cfgp = self.put("cfg_plain.json", plain_cfg)
        plain_ch = plain(ch)
        for run_status in ("ok", "written", "Passed"):
            code, res = run("reconstruct", self.put("c.json", dict(plain_ch, status=run_status)), "--config", cfgp)
            self.assertEqual((code, res["status_labels"]), (0, ["unvalidated"]), run_status)
        code, res = run("reconstruct", self.put("cf.json", dict(plain_ch, status="failed")), "--config", cfgp,
                        "--out", self.dir / "hf.json")
        self.assertEqual((code, res["status_label"]), (0, "failed"))
        self.assertEqual(json.loads((self.dir / "hf.json").read_text())["status_labels"], ["failed", "unvalidated"])
        code, res = run("reconstruct", self.put("cb.json", dict(plain_ch, status="bogus")), "--config", cfgp,
                        "--out", self.dir / "hb.json")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        self.assertFalse((self.dir / "hb.json").exists())

    def test_asimov_is_carried_and_marked_not_observed(self):
        b = dict(sample(20000, 0.6, 3, "wide-1"), status_label="Asimov")
        code, res = run("build-feta", self.put("b.json", b), "--spec", self.put("bs.json", BUILD_SPEC),
                        "--out", self.dir / "f.json", "--status", "preliminary")
        self.assertEqual((code, res["status_label"], res["not_observed"]), (0, "asimov", True), res)
        table = json.loads((self.dir / "f.json").read_text())
        self.assertEqual((table["status_labels"], table["not_observed"]), (["asimov", "preliminary"], True))
        code, res = run("build-feta", self.dir / "b.json", "--spec", self.dir / "bs.json", "--status", "observed")
        self.assertEqual((code, res["status"], res["status_label"]), (2, "rejected", "asimov"))
        b["status_label"] = "preliminary"  # control: sticky but observed data, not marked
        code, res = run("build-feta", self.put("b2.json", b), "--spec", self.dir / "bs.json")
        self.assertEqual((code, res["status_labels"], res["not_observed"]), (0, ["preliminary", "unvalidated"], False))

    def test_missing_inputs_are_rejected(self):
        m = "/nonexistent/silicon-hits-test/in.json"
        for args in (["reconstruct", m, "--config", m], ["build-feta", m, "--spec", m],
                     ["closure", m, "--feta", m, "--spec", m], ["lorentz-check", m, "--spec", m],
                     ["pull-check", m, "--spec", m], ["export-acts", m, "--out", self.dir / "o", "--ambiguous", "keep"]):
            code, res = run(*args)
            self.assertEqual((code, res["status"]), (2, "rejected"), args)


class InputLabelRule(unittest.TestCase):
    """The Stage D input-label rule (bin/LABEL-RULE.md), one case per item of its rule 6, on unlabelled templates of
    the built-in example (labels removed) with labels set per case. Every written file is read back."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.dir = Path(self.scratch.name)
        code, _ = run("example", "--write-inputs", self.dir / "eg")
        self.assertEqual(code, 0)
        self.unlabelled_channels = plain(self.dir / "eg" / "channels.json")
        cfg = plain(self.dir / "eg" / "config.json")
        for c in cfg["uncertainty"]:  # one sigma for every hit, so the product can be exported as T07HITS1
            c["sigma_um"] = 10.0
        self.cfg = self.put("cfg.json", cfg)

    def tearDown(self):
        self.scratch.cleanup()

    def put(self, name, record):
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(record))
        return p

    def channels(self, **labels):
        return self.put("ch-" + "-".join(f"{k}{v}" for k, v in sorted(labels.items())).replace(" ", "_")
                        .replace("/", "_")[:80] + ".json", dict(self.unlabelled_channels, **labels))

    def reco(self, ch, *extra, out="h.json"):
        out = self.dir / out
        code, res = run("reconstruct", ch, "--config", self.cfg, "--out", out, *extra)
        return code, res, (json.loads(out.read_text()) if out.exists() else None)

    def assert_rejected(self, code, res, written):
        self.assertEqual((code, res["status"]), (2, "rejected"), res)
        for key in ("status_label", "status_labels", "carried_labels", "error"):
            self.assertIn(key, res)
        self.assertIsNone(written)

    def test_synthetic_input_gives_synthetic(self):
        code, res, w = self.reco(self.channels(status_label="synthetic"))
        self.assertEqual((code, res["status_label"], res["carried_labels"]), (0, "synthetic", ["synthetic"]))
        self.assertEqual((w["status_label"], w["status_labels"], w["not_observed"]),
                         ("synthetic", ["synthetic", "unvalidated"], True))

    def test_synthetic_input_with_status_unvalidated_keeps_synthetic(self):
        code, res, w = self.reco(self.channels(status_label="synthetic"), "--status", "unvalidated")
        self.assertEqual((code, res["status_label"], res["defaults_used"]), (0, "synthetic", []))
        self.assertEqual(w["status_labels"], ["synthetic", "unvalidated"])

    def test_synthetic_input_with_status_observed_is_rejected(self):
        code, res, err = run_raw("reconstruct", self.channels(status_label="synthetic"), "--config", self.cfg,
                                 "--out", self.dir / "h.json", "--status", "observed")
        self.assert_rejected(code, res, None)
        self.assertFalse((self.dir / "h.json").exists())
        self.assertNotIn("Traceback", err)
        self.assertEqual((res["status_label"], res["status_labels"], res["carried_labels"]),
                         ("synthetic", ["synthetic"], ["synthetic"]))

    def test_observed_labelled_input_is_not_adopted(self):
        code, res, w = self.reco(self.channels(status_label="observed"))
        self.assertEqual((code, res["status_label"], res["carried_labels"]), (0, "unvalidated", []))
        self.assertEqual(w["status_labels"], ["unvalidated"])

    def test_negative_control_unlabelled_input_with_status_observed_is_observed(self):
        code, res, w = self.reco(self.put("ch.json", self.unlabelled_channels), "--status", "observed")
        self.assertEqual((code, res["status"], res["status_label"]), (0, "ok", "observed"))
        self.assertEqual((w["status_label"], w["status_labels"], w["not_observed"]), ("observed", ["observed"], False))

    def test_status_ok_carries_nothing(self):
        code, res, w = self.reco(self.channels(status="ok"))
        self.assertEqual((code, res["carried_labels"], w["status_labels"]), (0, [], ["unvalidated"]))

    def test_status_fail_carries_failed(self):
        code, res, w = self.reco(self.channels(status="fail"))
        self.assertEqual((code, res["status_label"], w["status_labels"]), (0, "failed", ["failed", "unvalidated"]))

    def test_status_fail_with_status_observed_is_rejected(self):
        code, res, w = self.reco(self.channels(status="fail"), "--status", "observed")
        self.assert_rejected(code, res, w)
        self.assertEqual(res["carried_labels"], ["failed"])

    def test_status_incomplete_carries_unvalidated(self):
        code, res, w = self.reco(self.channels(status="incomplete"), "--status", "preliminary")
        self.assertEqual((code, res["carried_labels"], w["status_labels"]), (0, ["unvalidated"],
                                                                             ["preliminary", "unvalidated"]))

    def test_status_rejected_is_refused(self):
        for st in ("rejected", "refused", "not-run"):
            code, res, w = self.reco(self.channels(status=st))
            self.assert_rejected(code, res, w)
            self.assertIn("no artifact", res["error"])

    def test_status_bogus_is_refused(self):
        code, res, w = self.reco(self.channels(status="bogus"))
        self.assert_rejected(code, res, w)

    def test_status_label_ok_is_refused(self):
        code, res, w = self.reco(self.channels(status_label="ok"))
        self.assert_rejected(code, res, w)

    def test_non_string_and_null_values_are_refused(self):
        for value in (None, 3, ["synthetic", None]):
            code, res, w = self.reco(self.put("ch-bad.json", dict(self.unlabelled_channels, status_labels=value)))
            self.assert_rejected(code, res, w)

    def test_tokens_split_at_semicolons_and_keys_in_any_case(self):
        code, res, w = self.reco(self.channels(Status_Label="Synthetic;preliminary"))
        self.assertEqual((code, w["status_labels"]), (0, ["synthetic", "preliminary", "unvalidated"]))

    def test_a_two_label_input_writes_both_into_every_file(self):
        two = self.channels(status_labels=["synthetic", "user-supplied"])
        code, res, w = self.reco(two)
        self.assertEqual((code, w["status_labels"]), (0, ["synthetic", "user-supplied", "unvalidated"]))
        hits = self.put("hits.json", w)  # the written product read back feeds the export
        out = self.dir / "x.t07"
        code, res = run("export-acts", hits, "--out", out, "--ambiguous", "keep", "--drop-1d")
        self.assertEqual((code, res["status"]), (0, "written"), res)
        side = json.loads((self.dir / "x.t07.labels.json").read_text())
        self.assertEqual((side["describes"], side["status_labels"], side["not_observed"]),
                         ("x.t07", ["synthetic", "user-supplied", "unvalidated"], True))
        b = dict(sample(2000, 0.6, 3, "wide-1"), status="synthetic user-supplied")
        spec = dict(BUILD_SPEC, min_entries=100)
        code, res = run("build-feta", self.put("b.json", b), "--spec", self.put("bs.json", spec),
                        "--out", self.dir / "f.json")
        self.assertEqual(code, 0, res)
        self.assertEqual(json.loads((self.dir / "f.json").read_text())["status_labels"],
                         ["synthetic", "user-supplied", "unvalidated"])

    def test_status_projection_without_a_sticky_input(self):
        for label in ("projection", "outside-validated-range"):
            code, res, err = run_raw("reconstruct", self.put("ch.json", self.unlabelled_channels), "--config", self.cfg,
                                     "--status", label, "--out", self.dir / "h.json")
            self.assertEqual((code, res["status_label"], res["status_labels"]), (0, label, [label]), err)
            self.assertEqual(json.loads((self.dir / "h.json").read_text())["status_labels"], [label])
        resid = {"entries": pull_entries(200, 2.0, 2.0, "s", "A") + pull_entries(200, 2.0, 2.0, "s", "B")}
        code, res, err = run_raw("pull-check", self.put("r.json", resid), "--spec", self.put("ps.json", PSPEC),
                                 "--status", "projection")
        self.assertEqual((code, res["status_labels"]), (0, ["projection"]), err)

    def test_status_projection_with_a_sticky_input_keeps_both(self):
        code, res, w = self.reco(self.channels(status_label="synthetic"), "--status", "projection")
        self.assertEqual((code, res["status_label"], w["status_labels"]), (0, "synthetic", ["synthetic", "projection"]))
        hits = self.put("hits.json", w)
        code, res = run("export-acts", hits, "--out", self.dir / "x.t07", "--ambiguous", "keep", "--drop-1d",
                        "--status", "outside-validated-range")
        self.assertEqual((code, res["status_labels"]), (0, ["synthetic", "outside-validated-range"]), res)
        side = json.loads((self.dir / "x.t07.labels.json").read_text())
        self.assertEqual(side["status_labels"], ["synthetic", "outside-validated-range"])

    def test_closure_feta_tables_file_is_read_relative_and_carries_its_label(self):
        built = build(sample(20000, 0.6, 3, "wide-1"))
        self.put("tabs/inner.json", {"status_label": "synthetic", "tables": built["tables"]})
        feta = self.put("tabs/f.json", {"tables": "inner.json"})  # relative to tabs/, not to the working directory
        t = self.put("t.json", sample(20000, 0.25, 2, "narrow-2"))
        cs = self.put("cs.json", CLOSURE_SPEC)
        elsewhere = self.dir / "cwd"
        elsewhere.mkdir()
        code, res = run("closure", t, "--feta", feta, "--spec", cs, cwd=elsewhere)
        self.assertEqual((code, res["check_status"], res["status_label"], res["carried_labels"]),
                         (1, "failed", "synthetic", ["synthetic"]), res)
        code, res = run("closure", t, "--feta", feta, "--spec", cs, "--status", "observed", cwd=elsewhere)
        self.assertEqual((code, res["status"], res["carried_labels"]), (2, "rejected", ["synthetic"]))
        # control: the same tables file unlabelled carries nothing
        self.put("tabs/inner.json", {"tables": built["tables"]})
        code, res = run("closure", t, "--feta", feta, "--spec", cs, "--status", "observed", cwd=elsewhere)
        self.assertEqual((code, res["status_label"], res["carried_labels"]), (1, "observed", []))

    def test_config_feta_file_is_read_relative_to_the_config(self):
        built = build(sample(20000, 0.6, 3, "wide-1"))
        self.put("conf/tables.json", {"status": "asimov", "tables": built["tables"]})
        cfg = self.put("conf/cfg.json", dict(plain(self.cfg), feta="tables.json"))
        elsewhere = self.dir / "cwd"
        elsewhere.mkdir()
        code, res = run("reconstruct", self.put("ch.json", self.unlabelled_channels), "--config", cfg, cwd=elsewhere)
        self.assertEqual((code, res["status_label"], res["not_observed"]), (0, "asimov", True), res)

    def test_export_writes_a_labels_sidecar_and_nothing_on_rejection(self):
        hits = self.put("hits.json", dict(two_event_product(), status_label="synthetic"))
        out = self.dir / "x.t07"
        code, res = run("export-acts", hits, "--out", out, "--ambiguous", "keep")
        self.assertEqual((code, res["labels_sidecar"]), (0, str(self.dir / "x.t07.labels.json")))
        side = json.loads((self.dir / "x.t07.labels.json").read_text())
        self.assertEqual((side["format"], side["status_label"], side["status_labels"], side["not_observed"]),
                         ("T07HITS1", "synthetic", ["synthetic", "unvalidated"], True))
        out2 = self.dir / "y.t07"
        code, res = run("export-acts", hits, "--out", out2, "--ambiguous", "keep", "--status", "observed")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        self.assertFalse(out2.exists() or (self.dir / "y.t07.labels.json").exists())

    def test_a_rejection_shows_what_was_carried(self):
        ch = self.channels(status_label="preliminary")
        bad = self.put("bad.json", dict(plain(self.cfg), status="synthetic", thresholds={}))
        code, res, err = run_raw("reconstruct", ch, "--config", bad, "--out", self.dir / "h.json")
        self.assertEqual((code, res["status"]), (2, "rejected"))
        self.assertNotIn("Traceback", err)
        self.assertEqual((res["carried_labels"], res["status_label"], res["not_observed"]),
                         (["synthetic", "preliminary"], "synthetic", True))
        self.assertFalse((self.dir / "h.json").exists())

    def test_the_example_templates_carry_the_labels(self):
        for name in ("channels.json", "config.json"):
            t = json.loads((self.dir / "eg" / name).read_text())
            self.assertEqual((t["status_label"], t["status_labels"], t["not_observed"]),
                             ("synthetic", ["synthetic", "unvalidated"], True), name)

    def test_the_non_finite_fallback_keeps_the_labels(self):
        import contextlib
        import io
        resid = self.put("r.json", {"status_label": "asimov",
                                    "entries": pull_entries(200, 2.0, 2.0, "s", "A")})
        original = SH.pull_check
        SH.pull_check = lambda doc, spec, defaults: {"check": "pull-width", "check_status": "passed",
                                                     "classes": {}, "value": float("nan")}
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                code = SH.main(["pull-check", str(resid), "--spec", str(self.put("ps.json", PSPEC))])
        finally:
            SH.pull_check = original
        res = json.loads(buf.getvalue())
        self.assertEqual((code, res["status"], res["error"]), (2, "rejected", "a result is not finite"))
        self.assertEqual((res["status_label"], res["carried_labels"], res["not_observed"]), ("asimov", ["asimov"], True))


class AllOrNothing(unittest.TestCase):
    """LABEL-RULE item 5: a run whose filesystem refuses one write leaves no new file at all (no product, template,
    sidecar, .partial or temporary file) and is rejected with strict JSON (exit 2, labels carried so far, no
    traceback); a run whose writes succeed writes every file with its labels (read back)."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.dir = Path(self.scratch.name)

    def tearDown(self):
        for p in self.dir.rglob("*"):
            if p.is_dir():
                p.chmod(0o755)
        self.scratch.cleanup()

    def tree(self):
        return sorted(str(p.relative_to(self.dir)) for p in self.dir.rglob("*"))

    def assert_rejected_nothing_new(self, before, *args):
        code, res, err = run_raw(*args)
        self.assertEqual((code, res["status"]), (2, "rejected"), res)
        self.assertNotIn("Traceback", err)
        for key in ("status_label", "status_labels", "carried_labels", "not_observed", "error"):
            self.assertIn(key, res)
        self.assertEqual(self.tree(), before)
        return res

    def test_example_templates_are_not_left_when_out_is_unwritable(self):
        (self.dir / "blocker").write_text("a regular file, so blocker/eg.json cannot be created")
        before = self.tree()
        res = self.assert_rejected_nothing_new(before, "example", "--write-inputs", self.dir / "eg",
                                               "--out", self.dir / "blocker" / "eg.json")
        self.assertEqual((res["status_label"], res["carried_labels"]), ("synthetic", ["synthetic"]))
        self.assertIn("nothing was written", res["error"])

    def test_example_templates_are_not_left_when_out_is_in_a_read_only_folder(self):
        ro = self.dir / "ro"
        ro.mkdir()
        ro.chmod(0o555)
        if os.access(str(ro), os.W_OK):  # e.g. running as root: the folder is not read-only for this user
            self.skipTest("a read-only folder is writable for this user")
        before = self.tree()
        self.assert_rejected_nothing_new(before, "example", "--write-inputs", self.dir / "eg", "--out", ro / "eg.json")

    def test_channels_template_is_not_left_when_config_json_is_a_directory(self):
        (self.dir / "eg" / "config.json").mkdir(parents=True)
        before = self.tree()
        res = self.assert_rejected_nothing_new(before, "example", "--write-inputs", self.dir / "eg")
        self.assertIn("config.json", res["error"])

    def test_export_leaves_no_sidecar_or_partial_when_out_is_a_directory(self):
        hits = self.dir / "hits.json"
        hits.write_text(json.dumps(dict(two_event_product(), status_label="synthetic")))
        (self.dir / "x.t07").mkdir()
        before = self.tree()
        res = self.assert_rejected_nothing_new(before, "export-acts", hits, "--out", self.dir / "x.t07",
                                               "--ambiguous", "keep")
        self.assertEqual(res["carried_labels"], ["synthetic"])
        self.assertFalse((self.dir / "x.t07.labels.json").exists() or (self.dir / "x.t07.partial").exists())

    def test_export_leaves_no_binary_when_the_sidecar_is_a_directory(self):
        hits = self.dir / "hits.json"
        hits.write_text(json.dumps(two_event_product()))
        (self.dir / "x.t07.labels.json").mkdir()
        before = self.tree()
        self.assert_rejected_nothing_new(before, "export-acts", hits, "--out", self.dir / "x.t07", "--ambiguous", "keep")
        self.assertFalse((self.dir / "x.t07").exists())

    def test_a_failed_move_rolls_back_what_was_placed(self):
        out = self.dir / "x.t07"
        out.write_bytes(b"an older file, restored on failure")
        calls = []
        real = os.replace

        def failing(src, dst):  # the binary is placed, then the sidecar move fails
            calls.append(dst)
            if len(calls) == 2:
                raise PermissionError(13, "Permission denied")
            return real(src, dst)

        o = SH.Outputs()
        o.add(out, b"new", "--out")
        o.add_json(self.dir / "new" / "x.t07.labels.json", {"status_label": "synthetic"}, "--out")
        before = self.tree()
        SH.os.replace = failing
        try:
            with self.assertRaises(SH.InputError) as ctx:
                o.commit()
        finally:
            SH.os.replace = real
        self.assertEqual(len(calls), 2)
        self.assertIn("nothing was written", str(ctx.exception))
        self.assertEqual(self.tree(), before)
        self.assertEqual(out.read_bytes(), b"an older file, restored on failure")

    def record_moves(self, call):
        """The destinations os.replace is called with while call() runs (the real moves still happen)."""
        moves, real = [], os.replace

        def recording(src, dst):
            moves.append(Path(dst))
            return real(src, dst)

        SH.os.replace = recording
        try:
            call()
        finally:
            SH.os.replace = real
        return moves

    def test_export_places_the_binary_before_its_sidecar(self):
        """T07 write order (G-LBL-MINOR item 3): export_acts moves the T07HITS1 binary into place first and its
        <file>.labels.json sidecar second, so a run that fails between the two moves never leaves a sidecar that
        describes a binary that is not there. Negative control: a queue built sidecar-first is recorded in that
        order, so the recorder reads the real order and does not just echo the expected one."""
        out = self.dir / "x.t07"
        side = self.dir / "x.t07.labels.json"
        moves = self.record_moves(lambda: SH.export_acts(two_event_product(), out, "keep", False))
        self.assertEqual(moves, [out, side])
        self.assertEqual(out.read_bytes()[:8], b"T07HITS1")
        self.assertEqual(json.loads(side.read_text())["describes"], "x.t07")

        o = SH.Outputs()
        o.add_json(self.dir / "c.labels.json", {"status_label": "synthetic"}, "--out")
        o.add(self.dir / "c.t07", b"T07HITS1", "--out")
        self.assertEqual(self.record_moves(o.commit), [self.dir / "c.labels.json", self.dir / "c.t07"])

    def test_a_destination_symlink_is_replaced_not_written_through(self):
        """The documented behaviour of Outputs.commit: --out naming a symbolic link to a file replaces the link by a
        regular file; the link's target keeps its old content."""
        target = self.dir / "target.t07"
        target.write_bytes(b"the link's target, left unchanged")
        out = self.dir / "x.t07"
        try:
            out.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symbolic links cannot be created here")
        hits = self.dir / "hits.json"
        hits.write_text(json.dumps(two_event_product()))
        code, res, _ = run_raw("export-acts", hits, "--out", out, "--ambiguous", "keep")
        self.assertEqual((code, res["status"]), (0, "written"), res)
        self.assertFalse(out.is_symlink())
        self.assertEqual(out.read_bytes()[:8], b"T07HITS1")
        self.assertEqual(target.read_bytes(), b"the link's target, left unchanged")

    def test_a_successful_run_writes_every_file_with_its_labels(self):
        code, res, _ = run_raw("example", "--write-inputs", self.dir / "a" / "eg", "--out", self.dir / "b" / "eg.json")
        self.assertEqual((code, res["status"]), (0, "ok"), res)
        for p in (self.dir / "a" / "eg" / "channels.json", self.dir / "a" / "eg" / "config.json",
                  self.dir / "b" / "eg.json"):
            w = json.loads(p.read_text())
            self.assertEqual((w["status_label"], w["status_labels"], w["not_observed"]),
                             ("synthetic", ["synthetic", "unvalidated"], True), p)
        hits = self.dir / "hits.json"
        hits.write_text(json.dumps(dict(two_event_product(), status_label="preliminary")))
        code, res, _ = run_raw("export-acts", hits, "--out", self.dir / "t" / "x.t07", "--ambiguous", "keep")
        self.assertEqual((code, res["status"]), (0, "written"), res)
        self.assertEqual((self.dir / "t" / "x.t07").read_bytes()[:8], b"T07HITS1")
        side = json.loads((self.dir / "t" / "x.t07.labels.json").read_text())
        self.assertEqual((side["status_label"], side["status_labels"], side["not_observed"]),
                         ("preliminary", ["preliminary", "unvalidated"], False))
        self.assertEqual(sorted(p.name for p in (self.dir / "t").iterdir()), ["x.t07", "x.t07.labels.json"])


if __name__ == "__main__":
    unittest.main()
