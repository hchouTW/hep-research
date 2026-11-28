"""cherenkov_time_imaging.py: time-imaging (TOP) path peaks and extended likelihood, DIRC angle imaging, the
start-time fit, the per-track statuses, and check-time (Tool hooks of
skills/hep-detector/references/dirc-and-time-of-propagation-reconstruction.md).

Oracles (tolerances fixed before the first run; expected values never taken from the tool; this module does not
import the tool):
- path enumeration: photons of a seeded Monte Carlo written here (uniform emission along the track in the bar,
  uniform azimuth, total internal reflection at every face met, propagation by folding the straight unfolded ray;
  the folding itself is checked against an explicit face-by-face reflection walk on 300 photons to 1e-9 mm) arrive
  within 4 peak widths of a reported path peak of their pixel (at least 99 %), and the reported in-window expected
  count per pixel group agrees with the Monte Carlo mean to 5 % (statistical error of the Monte Carlo below 1 %);
- extended likelihood (arXiv:2504.19090 eqs. 12-14): ln L_h recomputed here from the reported peaks, the tube
  components, N_B, the window and the Poisson term equals the tool's to 1e-9 relative, with the Poisson term and
  without it;
- per-photon most likely path: the argmax of N_ck sum_j f_j G recomputed here;
- start-time fit: a planted common offset of 4.05 ns is recovered to 0.03 ns unrounded, and rounds to 4.0 ns with a
  2 ns bunch period;
- DIRC: N_h = Z^2 N_0 L sin^2 theta_h times the detection fraction (L the segment in the bar), to 1e-12; the true
  species has the larger ln L on at least 9 of 10 tracks per species;
- time of flight: a flight path of 300 mm shifts every computed path peak by 300 mm / (beta c), to 1e-9 ns;
- statuses: no-photons, start-time-missing (no start time; a fit with no identified track), out-of-acceptance, flag
  background-fallback; no background source is exit 2;
- check-time: closure passes on an unbiased sample (zero-bias expectation from an independent simulated sample);
  negative controls: a planted 0.15 ns group bias fails; a k below the read-back condition is inconclusive (never
  passed); a control engineered to pass (an overstated read-back fraction) makes the check failed; groups covering
  less than the pixel share are inconclusive; below-count groups are listed; the bias classes follow the start-time
  and module-offset sources; a fitted start time is exit 2;
- check-time on supplied peak tables (one Gaussian peak per pixel, a tube with one component offset by 100 ps,
  uniform background of a size comparable to the signal in the assignment windows): the group mean, s and expected
  background equal their recomputation here from the photons, the TTS-weighted mean t_ck + sum_j f_j t_TTS,j and
  eq. 14 (to 1e-9); with zero_bias_expectation_ns 0 (an independent value: the window is symmetric about the mean of a
  Gaussian peak) an unbiased sample passes; a planted 0.05 ns group bias is read back as 0.05 ns within 0.012 ns
  despite the background (0.025 ns without its subtraction) and fails; a 0.03 ns bias, above the 0.02 ns tolerance
  but within tolerance + z s, passes;
- the track covariance is passed through to the result;
- input-label rule (bin/LABEL-RULE.md item 6): the cases of test_cherenkov_ring_reconstruction.LabelRuleCases on a
  small peak-table input, every --out file read back.
All inputs are SYNTHETIC; outputs carry status_label synthetic.
"""
import copy
import json
import statistics
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.skills.hep_detector.test_cherenkov_ring_reconstruction import LabelRuleCases

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills/hep-detector/scripts/cherenkov_time_imaging.py"
EXAMPLE = ROOT / "skills/hep-detector/assets/time-imaging.example.json"
TIMEOUT = 300
C = 299.792458  # mm/ns
MASS = {"pi": 0.13957039, "K": 0.493677, "p": 0.93827208816}
TRACK = {"module": "m0", "position_mm": [200.0, 5.0, -10.0], "direction": [0.2, 0.1, 1.0], "momentum_gev": 2.0}


def norm(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def basis(t):
    h = [1.0, 0.0, 0.0] if abs(t[0]) < 0.9 else [0.0, 1.0, 0.0]
    e1 = norm([t[1] * h[2] - t[2] * h[1], t[2] * h[0] - t[0] * h[2], t[0] * h[1] - t[1] * h[0]])
    return e1, [t[1] * e1[2] - t[2] * e1[1], t[2] * e1[0] - t[0] * e1[2], t[0] * e1[1] - t[1] * e1[0]]


def poisson(rng, lam):
    limit, k, prod = math.exp(-lam), 0, 1.0
    while True:
        prod *= rng.random()
        if prod < limit:
            return k
        k += 1


def fold(v, half):
    w = 2 * half
    u = (v + half) % (2 * w)
    return (u - half, 1.0) if u < w else (w - (u - w) - half, -1.0)


def walk(p, u, length, width, thick):
    """Explicit reflection walk from p with direction u to the face x = length: (y, z, path)."""
    p, u, path = list(p), list(u), 0.0
    for _ in range(100000):
        steps = [(length - p[0]) / u[0]]
        for i, half in ((1, width / 2), (2, thick / 2)):
            if u[i] > 0:
                steps.append((half - p[i]) / u[i])
            elif u[i] < 0:
                steps.append((-half - p[i]) / u[i])
            else:
                steps.append(float("inf"))
        k = min(range(3), key=lambda j: steps[j])
        s = steps[k]
        p = [p[j] + s * u[j] for j in range(3)]
        path += s
        if k == 0:
            return p[1], p[2], path
        u[k] = -u[k]
    raise AssertionError("walk did not end")


def top_input(n_free=1, start=0.0):
    return {"format": "cherenkov-time-imaging-input/1", "status_label": "synthetic", "mode": "time-imaging",
            "hypotheses": ["pi", "K", "p"], "reference_hypothesis": "pi",
            "bar": {"length_mm": 400.0, "width_mm": 60.0, "thickness_mm": 20.0, "index": 1.47, "group_index": 1.52,
                    "photons_per_mm": 25.0, "far_end": "absorber"},
            "window_ns": [0.0, 12.0],
            "pixels": {"grid": {"ny": 6, "nz": 2, "pitch_y_mm": 10.0, "pitch_z_mm": 10.0, "size_y_mm": 10.0,
                                "size_z_mm": 10.0, "y0_mm": -25.0, "z0_mm": -5.0}, "efficiency": 0.3, "tube": "T"},
            "tubes": {"T": {"components": [{"fraction": 0.8, "offset_ps": 0.0, "width_ps": 40.0},
                                           {"fraction": 0.2, "offset_ps": 150.0, "width_ps": 120.0}]}},
            "electronics": {"sigma_ps": 20.0},
            "background": {"track_free_modules": [{"module": "m9", "hits_in_window": 1}] * n_free},
            "start_time": {"value_ns": start, "source": "trigger counter", "uncertainty_ns": 0.02, "kind": "independent"},
            "events": []}


def photons(doc, track, species, rng, smear=True, efficiency=True):
    """Monte Carlo photons of one track: list of (pixel, time) with times from the start (no start offset)."""
    radiator_bar = doc["bar"]
    length, width, thick, n, ng = radiator_bar["length_mm"], radiator_bar["width_mm"], radiator_bar["thickness_mm"], radiator_bar["index"], radiator_bar["group_index"]
    g = doc["pixels"]["grid"]
    comps = doc["tubes"]["T"]["components"]
    p = track["momentum_gev"]
    beta = p / math.sqrt(p * p + MASS[species] ** 2)
    theta = math.acos(1 / (n * beta))
    t = norm(track["direction"])
    e1, e2 = basis(t)
    seg = (thick / 2 - track["position_mm"][2]) / t[2]
    trap = math.sqrt(1 - (1 / n) ** 2)
    out = []
    for _ in range(poisson(rng, radiator_bar["photons_per_mm"] * seg * math.sin(theta) ** 2)):
        s = rng.random() * seg
        pt = [track["position_mm"][i] + s * t[i] for i in range(3)]
        ph = rng.random() * 2 * math.pi
        u = [math.cos(theta) * t[i] + math.sin(theta) * (math.cos(ph) * e1[i] + math.sin(ph) * e2[i]) for i in range(3)]
        if u[0] <= 0 or abs(u[1]) >= trap or abs(u[2]) >= trap:
            continue
        lam = (length - pt[0]) / u[0]
        y, _ = fold(pt[1] + lam * u[1], width / 2)
        z, _ = fold(pt[2] + lam * u[2], thick / 2)
        iy = min(int((y + width / 2) // g["pitch_y_mm"]), g["ny"] - 1)
        iz = min(int((z + thick / 2) // g["pitch_z_mm"]), g["nz"] - 1)
        if efficiency and rng.random() > doc["pixels"]["efficiency"]:
            continue
        time = s / (beta * C) + lam * ng / C
        if smear:
            r, acc = rng.random(), 0.0
            for c in comps:
                acc += c["fraction"]
                if r <= acc:
                    break
            time += rng.gauss(c["offset_ps"] * 1e-3, c["width_ps"] * 1e-3) + rng.gauss(0, doc["electronics"]["sigma_ps"] * 1e-3)
        out.append((str(iz * g["ny"] + iy), time))
    return out


def sample(doc, n_tracks, seed, species="pi", bias=None, offset=0.0, identified=True):
    rng = random.Random(seed)
    events = []
    for k in range(n_tracks):
        hits = [{"pixel": pid, "time_ns": t + offset + (bias.get(pid, 0.0) if bias else 0.0)}
                for pid, t in photons(doc, TRACK, species, rng)]
        tr = {"id": 0, **copy.deepcopy(TRACK), "hits": hits}
        if identified:
            tr["identified_as"] = species
        events.append({"id": k, "tracks": [tr]})
    return events


def run(folder, command, doc, name):
    path = Path(folder) / name
    path.write_text(json.dumps(doc), encoding="utf-8")
    done = subprocess.run([sys.executable, "-B", str(SCRIPT), command, "--input", str(path)],
                          capture_output=True, text=True, timeout=TIMEOUT, check=False)
    return done.returncode, json.loads(done.stdout)


def gauss(x, s):
    return math.exp(-0.5 * (x / s) ** 2) / (s * math.sqrt(2 * math.pi))


def cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


class Work(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()


class Paths(Work):
    def test_folding_matches_a_reflection_walk(self):
        rng = random.Random(1)
        for _ in range(300):
            p = [rng.uniform(0, 400), rng.uniform(-30, 30), rng.uniform(-10, 10)]
            u = norm([rng.uniform(0.2, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)])
            y, z, path = walk(p, u, 400.0, 60.0, 20.0)
            lam = (400.0 - p[0]) / u[0]
            self.assertAlmostEqual(fold(p[1] + lam * u[1], 30.0)[0], y, delta=1e-9)
            self.assertAlmostEqual(fold(p[2] + lam * u[2], 10.0)[0], z, delta=1e-9)
            self.assertAlmostEqual(lam, path, delta=1e-9)

    def test_monte_carlo_photons_sit_on_the_reported_peaks_and_counts_agree(self):
        doc = top_input()
        doc["report_peaks"] = True
        doc["events"] = [{"id": 0, "tracks": [{"id": 0, **copy.deepcopy(TRACK), "hits": []}]}]
        code, out = run(self.scratch.name, "reconstruct", doc, "peaks.json")
        self.assertEqual(code, 0, out.get("error"))
        peaks = out["events"][0]["tracks"][0]["peaks"]["pi"]
        rng = random.Random(2)
        mc, counts, near, total = 400, {}, 0, 0
        for _ in range(mc):
            for pid, t in photons(doc, TRACK, "pi", rng, smear=False):
                if not 0.0 <= t <= 12.0:
                    continue
                counts[pid] = counts.get(pid, 0) + 1
                total += 1
                if any(abs(t - pk["t_ns"]) <= 4 * pk["sigma_ns"] for pk in peaks.get(pid, [])):
                    near += 1
        self.assertGreater(near / total, 0.99)
        comps = doc["tubes"]["T"]["components"]
        expected = 0.0
        for pid, items in peaks.items():
            for pk in items:
                for c in comps:
                    m = pk["t_ns"] + c["offset_ps"] * 1e-3
                    s = math.sqrt(pk["sigma_ns"] ** 2 + (c["width_ps"] * 1e-3) ** 2 + 0.02 ** 2)
                    expected += pk["n_expected"] * c["fraction"] * (cdf((12 - m) / s) - cdf((0 - m) / s))
        self.assertAlmostEqual(expected / (total / mc), 1.0, delta=0.05)
        self.assertAlmostEqual(out["events"][0]["tracks"][0]["N_h"]["pi"], expected, delta=1e-9 * expected)


class Likelihood(Work):
    def log_likelihood(self, doc, track, peaks, n_b, poisson_term):
        comps = doc["tubes"]["T"]["components"]
        t1, t2 = doc["window_ns"]
        n_h = 0.0
        for items in peaks.values():
            for pk in items:
                for c in comps:
                    m, s = pk["t_ns"] + c["offset_ps"] * 1e-3, math.sqrt(pk["sigma_ns"] ** 2 + (c["width_ps"] * 1e-3) ** 2 + 0.02 ** 2)
                    n_h += pk["n_expected"] * c["fraction"] * (cdf((t2 - m) / s) - cdf((t1 - m) / s))
        hits = [h for h in track["hits"] if t1 <= h["time_ns"] <= t2]
        acc = 0.0
        for h in hits:
            sig = sum(pk["n_expected"] * c["fraction"] * gauss(h["time_ns"] - pk["t_ns"] - c["offset_ps"] * 1e-3,
                                                              math.sqrt(pk["sigma_ns"] ** 2 + (c["width_ps"] * 1e-3) ** 2 + 0.02 ** 2))
                      for pk in peaks.get(h["pixel"], []) for c in comps)
            bkg = n_b * 0.3 / (12 * 0.3) / (t2 - t1)
            acc += math.log((sig + bkg) / (n_h + n_b))
        if poisson_term:
            mu = n_h + n_b
            acc += len(hits) * math.log(mu) - mu - math.lgamma(len(hits) + 1)
        return acc

    def test_extended_likelihood_matches_a_direct_evaluation(self):
        for poisson_term in (True, False):
            with self.subTest(poisson=poisson_term):
                doc = top_input(n_free=2)
                doc["report_peaks"] = True
                doc["include_poisson_term"] = poisson_term
                doc["events"] = sample(doc, 2, seed=11)
                code, out = run(self.scratch.name, "reconstruct", doc, "log_likelihood.json")
                self.assertEqual(code, 0, out.get("error"))
                for ev, res in zip(doc["events"], out["events"]):
                    track = res["tracks"][0]
                    self.assertEqual(track["N_B"], 1.0)
                    for h in ("pi", "K", "p"):
                        want = self.log_likelihood(doc, ev["tracks"][0], track["peaks"][h], 1.0, poisson_term)
                        self.assertAlmostEqual(track["ln_likelihood"][h], want, delta=1e-9 * abs(want))
                    best = track["best_hypothesis"]
                    comps = doc["tubes"]["T"]["components"]
                    for ph in track["photons"]:
                        cands = track["peaks"][best].get(ph["pixel"], [])
                        scores = [sum(pk["n_expected"] * c["fraction"] * gauss(ph["t_rel_ns"] - pk["t_ns"] - c["offset_ps"] * 1e-3,
                                  math.sqrt(pk["sigma_ns"] ** 2 + (c["width_ps"] * 1e-3) ** 2 + 0.02 ** 2)) for c in comps)
                                  for pk in cands]
                        want = cands[max(range(len(cands)), key=lambda i: scores[i])]["path"] if cands and max(scores) > 0 else None
                        self.assertEqual(ph["most_likely_path"], want)

    def test_the_true_species_is_preferred(self):
        doc = top_input()
        doc["events"] = sample(doc, 5, seed=12, species="pi") + sample(doc, 5, seed=13, species="K")
        code, out = run(self.scratch.name, "reconstruct", doc, "pid.json")
        self.assertEqual(code, 0)
        wins = [res["tracks"][0]["best_hypothesis"] == ev["tracks"][0]["identified_as"] for ev, res in zip(doc["events"], out["events"])]
        self.assertGreaterEqual(sum(wins), 9)


class StartTime(Work):
    def test_a_planted_offset_is_recovered(self):
        for period, want, tol in ((None, 4.05, 0.03), (2.0, 4.0, 1e-12)):
            with self.subTest(period=period):
                doc = top_input()
                fit = {"range_ns": [2.0, 6.0], "step_ns": 0.05}
                if period:
                    fit["bunch_period_ns"] = period
                doc["start_time"] = {"fit": fit}
                doc["window_ns"] = [0.0, 12.0]
                events = sample(doc, 6, seed=21, offset=4.05)
                doc["events"] = [{"id": 0, "tracks": [dict(e["tracks"][0], id=i) for i, e in enumerate(events)]}]
                code, out = run(self.scratch.name, "reconstruct", doc, "fit.json")
                self.assertEqual(code, 0, out.get("error"))
                start = out["events"][0]["start_time"]
                self.assertEqual(start["rounded"], bool(period))
                self.assertAlmostEqual(start["start_time_ns"], want, delta=tol)


class Statuses(Work):
    def test_track_statuses_and_flags(self):
        doc = top_input(n_free=0)
        doc["background"]["fallback_per_module"] = 0.5
        good = sample(doc, 1, seed=31)[0]["tracks"][0]
        doc["events"] = [
            {"id": "ok", "tracks": [good]},
            {"id": "empty", "tracks": [dict(good, hits=[])]},
            {"id": "outside", "tracks": [dict(good, position_mm=[500.0, 0.0, -10.0])]},
            {"id": "nostart", "start_time": None, "tracks": [good]},
            {"id": "nofit", "start_time": {"fit": {"range_ns": [0, 1], "step_ns": 0.1}},
             "tracks": [{k: v for k, v in good.items() if k != "identified_as"}]}]
        code, out = run(self.scratch.name, "reconstruct", doc, "status.json")
        self.assertEqual(code, 0, out.get("error"))
        got = {ev["id"]: ev["tracks"][0]["status"] for ev in out["events"]}
        self.assertEqual(got, {"ok": "ok", "empty": "no-photons", "outside": "out-of-acceptance",
                               "nostart": "start-time-missing", "nofit": "start-time-missing"})
        self.assertTrue(all("background-fallback" in ev["tracks"][0]["flags"] for ev in out["events"]))
        doc["background"] = {"track_free_modules": []}
        code, out = run(self.scratch.name, "reconstruct", doc, "nobkg.json")
        self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_the_shipped_example_runs(self):
        done = subprocess.run([sys.executable, "-B", str(SCRIPT), "reconstruct", "--input", str(EXAMPLE)],
                              capture_output=True, text=True, timeout=TIMEOUT, check=False)
        out = json.loads(done.stdout)
        self.assertEqual((done.returncode, out["status"], out["status_label"]), (0, "ok", "synthetic"))
        self.assertEqual(out["track_status_counts"].get("out-of-acceptance"), 1)


class AngleImaging(Work):
    def doc(self):
        pixels = [{"id": str(iz * 41 + iy), "position_mm": [2000.0, (iy - 20) * 25.0, (iz - 20) * 25.0]}
                  for iz in range(41) for iy in range(41)]
        return {"format": "cherenkov-time-imaging-input/1", "status_label": "synthetic", "mode": "angle-imaging",
                "hypotheses": ["pi", "K"], "reference_hypothesis": "pi",
                "bar": {"length_mm": 1000.0, "width_mm": 20.0, "thickness_mm": 17.0, "index": 1.473, "group_index": 1.52,
                        "photons_per_mm": 25.0},
                "window_ns": [0.0, 30.0], "expansion": {"index": 1.33, "group_index": 1.37},
                "photon_angle_sigma_rad": 0.012, "photon_time_sigma_ns": 0.3, "detection_fraction": 0.2,
                "pixels": {"list": pixels},
                "background": {"track_free_modules": [{"module": "m9", "hits_in_window": 2}]},
                "start_time": {"value_ns": 0.0, "source": "trigger counter", "uncertainty_ns": 0.05}, "events": []}

    def hits(self, doc, track, species, rng):
        radiator_bar, ex = doc["bar"], doc["expansion"]
        n = radiator_bar["index"]
        p = track["momentum_gev"]
        beta = p / math.sqrt(p * p + MASS[species] ** 2)
        theta = math.acos(1 / (n * beta))
        t = norm(track["direction"])
        e1, e2 = basis(t)
        seg = 17.0 / t[2]
        trap = math.sqrt(1 - (1 / n) ** 2)
        out = []
        for _ in range(poisson(rng, 25.0 * seg * math.sin(theta) ** 2 * doc["detection_fraction"])):
            s = rng.random() * seg
            pt = [track["position_mm"][i] + s * t[i] for i in range(3)]
            ph = rng.random() * 2 * math.pi
            u = [math.cos(theta) * t[i] + math.sin(theta) * (math.cos(ph) * e1[i] + math.sin(ph) * e2[i]) for i in range(3)]
            if u[0] <= 0 or abs(u[1]) >= trap or abs(u[2]) >= trap:
                continue
            lam = (1000.0 - pt[0]) / u[0]
            y, sy = fold(pt[1] + lam * u[1], 10.0)
            z, sz = fold(pt[2] + lam * u[2], 8.5)
            uy, uz = u[1] * sy * n / ex["index"], u[2] * sz * n / ex["index"]
            if uy * uy + uz * uz >= 1:
                continue
            ux = math.sqrt(1 - uy * uy - uz * uz)
            lam2 = 1000.0 / ux
            iy, iz = round((y + lam2 * uy) / 25.0 + 20), round((z + lam2 * uz) / 25.0 + 20)
            if 0 <= iy < 41 and 0 <= iz < 41:
                out.append({"pixel": str(iz * 41 + iy),
                            "time_ns": s / (beta * C) + lam * radiator_bar["group_index"] / C + lam2 * ex["group_index"] / C + rng.gauss(0, 0.1)})
        return out

    def test_angle_imaging_yield_and_discrimination(self):
        doc = self.doc()
        rng = random.Random(41)
        track = {"module": "m0", "position_mm": [500.0, 0.0, -8.5], "direction": [0.6, 0.1, 1.0], "momentum_gev": 2.5}
        truth = []
        for k in range(20):
            sp = "pi" if k < 10 else "K"
            truth.append(sp)
            doc["events"].append({"id": k, "tracks": [dict(track, id=0, hits=self.hits(doc, track, sp, rng))]})
        code, out = run(self.scratch.name, "reconstruct", doc, "dirc.json")
        self.assertEqual(code, 0, out.get("error"))
        t = norm(track["direction"])
        seg = 17.0 / t[2]
        for sp in ("pi", "K"):
            beta = 2.5 / math.sqrt(2.5 ** 2 + MASS[sp] ** 2)
            th = math.acos(1 / (1.473 * beta))
            want = 25.0 * seg * math.sin(th) ** 2 * 0.2
            self.assertAlmostEqual(out["events"][0]["tracks"][0]["N_h"][sp], want, delta=1e-12 * want)
        for sp in ("pi", "K"):
            wins = sum(1 for ev, s in zip(out["events"], truth) if s == sp and ev["tracks"][0]["best_hypothesis"] == sp)
            self.assertGreaterEqual(wins, 9, sp)
        paths = [ph["most_likely_path"] for ev in out["events"] for ph in ev["tracks"][0]["photons"]]
        self.assertTrue(paths and all(p is None or p.startswith("direct") for p in paths))


CHECK = {"pixel_groups": {"left": ["0", "1", "2", "6", "7", "8"], "right": ["3", "4", "5", "9", "10", "11"]},
         "assignment_half_window_widths": 3.0, "tolerance_ns": 0.008, "z": 2.0, "min_count": 200,
         "control_group": {"module": "m0", "group": "left"}, "control_k": 4.5, "read_back_fraction": 0.5,
         "zero_bias_expectation_ns": 0.0, "pixel_share_min": 0.5}
BIAS = {pid: 0.15 for pid in ("3", "4", "5", "9", "10", "11")}


class CheckTime(Work):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        doc = top_input()
        doc["events"] = sample(doc, 120, seed=51)
        doc["check_time"] = dict(CHECK)
        code, out = run(cls.scratch.name, "check-time", doc, "zero.json")
        cls.zero = {g["group"]: g["mean"] for g in out["groups"]}
        cls.doc = top_input()
        cls.doc["events"] = sample(cls.doc, 120, seed=52)
        cls.doc["check_time"] = dict(CHECK, zero_bias_expectation_ns=cls.zero)

    def check(self, name, edit=None, events=None):
        doc = copy.deepcopy(self.doc)
        if events is not None:
            doc["events"] = events
        if edit:
            edit(doc)
        return run(self.scratch.name, "check-time", doc, name)

    def test_closure_passes_on_an_unbiased_sample(self):
        code, out = self.check("ct_ok.json")
        self.assertEqual((code, out["check_status"]), (0, "passed"), out.get("reason"))
        self.assertEqual(out["bias_classes"], ["common", "module", "group"])
        self.assertTrue(out["control"]["control_failed_as_required"])
        self.assertTrue(all(g["group_status"] == "passed" for g in out["groups"]))
        self.assertTrue(all(g["s"] > 0 for g in out["groups"]))

    def test_negative_control_a_planted_group_bias_fails(self):
        code, out = self.check("ct_bias.json", events=sample(self.doc, 120, seed=52, bias=BIAS))
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        status = {g["group"]: g["group_status"] for g in out["groups"]}
        self.assertEqual(status, {"left": "passed", "right": "failed"})

    def test_a_too_small_k_is_inconclusive_never_passed(self):
        code, out = self.check("ct_k.json", lambda d: d["check_time"].update(control_k=1.0))
        self.assertEqual((code, out["check_status"]), (3, "inconclusive"))
        self.assertFalse(out["control"]["read_back_condition"])

    def test_a_control_engineered_to_pass_makes_the_check_failed(self):
        def edit(d):
            d["check_time"].update(assignment_half_window_widths=0.5, read_back_fraction=1.0, control_k=2.0, tolerance_ns=0.01)
        code, out = self.check("ct_pass.json", edit)
        self.assertEqual((code, out["check_status"]), (1, "failed"), out.get("control"))
        self.assertFalse(out["control"]["control_failed_as_required"])

    def test_low_coverage_is_inconclusive_and_small_groups_are_listed(self):
        def edit(d):
            d["check_time"]["pixel_groups"] = {"left": ["0", "1", "2", "6", "7", "8"], "right": ["3", "4", "5", "9", "10"], "one": ["11"]}
            d["check_time"]["pixel_share_min"] = 0.99
            d["check_time"]["min_count"] = 400
            d["check_time"]["zero_bias_expectation_ns"] = dict(self.zero, one=0.0)
        code, out = self.check("ct_share.json", edit)
        self.assertEqual((code, out["check_status"]), (3, "inconclusive"), out.get("reason"))
        status = {g["group"]: g["group_status"] for g in out["groups"]}
        self.assertEqual(status["one"], "below-count")

    def test_bias_classes_follow_the_sources(self):
        def edit(d):
            d["start_time"]["kind"] = "fitted-disjoint-half"
            d["module_offsets_kind"] = "fitted-disjoint-half"
        code, out = self.check("ct_classes.json", edit)
        self.assertEqual(out["bias_classes"], ["group"])

    def test_a_fitted_start_time_is_rejected(self):
        code, out = self.check("ct_fit.json", lambda d: d.update(start_time={"fit": {"range_ns": [0, 1], "step_ns": 0.1}}))
        self.assertEqual((code, out["status"]), (2, "rejected"))


class TimeOfFlight(Work):
    def test_the_flight_path_shifts_every_peak(self):
        tables = []
        for flight in (0.0, 300.0):
            doc = top_input()
            doc["hypotheses"], doc["reference_hypothesis"] = ["pi"], "pi"
            doc["report_peaks"] = True
            doc["events"] = [{"id": 0, "tracks": [{"id": 0, **copy.deepcopy(TRACK), "flight_path_mm": flight, "hits": []}]}]
            code, out = run(self.scratch.name, "reconstruct", doc, f"tof_{flight:g}.json")
            self.assertEqual(code, 0, out.get("error"))
            tables.append(out["events"][0]["tracks"][0]["peaks"]["pi"])
        p = TRACK["momentum_gev"]
        shift = 300.0 / (p / math.sqrt(p * p + MASS["pi"] ** 2) * C)
        paired = 0
        for pid, items in tables[0].items():
            later = {pk["path"]: pk for pk in tables[1][pid]}
            for pk in items:
                if pk["path"] in later:
                    self.assertAlmostEqual(later[pk["path"]]["t_ns"] - pk["t_ns"], shift, delta=1e-9)
                    paired += 1
        self.assertGreater(paired, 10)


# --------------------------------------------------------------- check-time on supplied peak tables (closed form)
TABLE_TUBE = {"fraction": 1.0, "offset_ps": 100.0, "width_ps": 40.0}
TABLE_PATH_SIGMA, TABLE_ELECTRONICS, TABLE_N, TABLE_NB = 0.03, 0.02, 2.0, 90.0
TABLE_CHECK = {"pixel_groups": {"left": ["0", "1", "2", "6", "7", "8"], "right": ["3", "4", "5", "9", "10", "11"]},
               "assignment_half_window_widths": 5.0, "tolerance_ns": 0.02, "z": 5.0, "min_count": 200,
               "control_group": {"module": "m0", "group": "left"}, "control_k": 4.0, "read_back_fraction": 0.9,
               "zero_bias_expectation_ns": 0.0, "pixel_share_min": 0.5}


def table_peak_time(pid):
    return 0.8 + 0.05 * int(pid)


def table_doc(n_tracks, seed, bias=0.0, bias_pixels=()):
    """Events of identified pions with a supplied peak table (one peak per pixel) and uniform background."""
    doc = top_input()
    doc["hypotheses"], doc["reference_hypothesis"] = ["pi"], "pi"
    doc["window_ns"] = [0.0, 2.0]
    doc["tubes"] = {"T": {"components": [dict(TABLE_TUBE)]}}
    doc["electronics"] = {"sigma_ps": TABLE_ELECTRONICS * 1e3}
    doc["background"] = {"track_free_modules": [{"module": "m9", "hits_in_window": TABLE_NB}]}
    rng = random.Random(seed)
    pids = [str(i) for i in range(12)]
    table = {"pi": {pid: [{"path": "direct", "t_ns": table_peak_time(pid), "sigma_ns": TABLE_PATH_SIGMA,
                           "n_expected": TABLE_N}] for pid in pids}}
    events = []
    for k in range(n_tracks):
        hits = []
        for pid in pids:
            for _ in range(poisson(rng, TABLE_N)):
                t = (table_peak_time(pid) + rng.gauss(TABLE_TUBE["offset_ps"] * 1e-3, TABLE_TUBE["width_ps"] * 1e-3)
                     + rng.gauss(0.0, TABLE_PATH_SIGMA) + rng.gauss(0.0, TABLE_ELECTRONICS))
                hits.append({"pixel": pid, "time_ns": t + (bias if pid in bias_pixels else 0.0)})
        for _ in range(poisson(rng, TABLE_NB)):
            hits.append({"pixel": rng.choice(pids), "time_ns": rng.uniform(0.0, 2.0)})
        events.append({"id": k, "tracks": [{"id": 0, **copy.deepcopy(TRACK), "identified_as": "pi", "peaks": table,
                                            "hits": hits}]})
    doc["events"] = events
    doc["check_time"] = copy.deepcopy(TABLE_CHECK)
    return doc


def table_group_expectation(doc, group):
    """Group mean, s and expected background recomputed from the photons: residual t - (t_ck + sum_j f_j t_TTS,j)
    within the half-window of the convolved peak width, eq. 14 background in the same windows."""
    cfg = doc["check_time"]
    pixels = set(cfg["pixel_groups"][group])
    t1, t2 = doc["window_ns"]
    width = math.sqrt(TABLE_PATH_SIGMA ** 2 + (TABLE_TUBE["width_ps"] * 1e-3) ** 2 + TABLE_ELECTRONICS ** 2)
    half = cfg["assignment_half_window_widths"] * width
    eff = doc["pixels"]["efficiency"]
    unit_b = TABLE_NB * eff / (12 * eff) / (t2 - t1)
    residuals, b, rb = [], 0.0, 0.0
    for ev in doc["events"]:
        for h in ev["tracks"][0]["hits"]:
            mean = table_peak_time(h["pixel"]) + TABLE_TUBE["offset_ps"] * 1e-3
            if h["pixel"] in pixels and t1 <= h["time_ns"] <= t2 and abs(h["time_ns"] - mean) <= half:
                residuals.append(h["time_ns"] - mean)
        for pid in pixels:
            mean = table_peak_time(pid) + TABLE_TUBE["offset_ps"] * 1e-3
            lo, hi = max(t1, mean - half), min(t2, mean + half)
            b += unit_b * (hi - lo)
            rb += unit_b * (hi - lo) * (0.5 * (lo + hi) - mean)
    n = len(residuals)
    return {"photons": n, "expected_background": b, "mean": (sum(residuals) - rb) / (n - b),
            "s": statistics.stdev(residuals) * math.sqrt(n) / (n - b), "signal_only_mean": sum(residuals) / n}


class TableCheckTime(Work):
    def groups(self, doc, name):
        code, out = run(self.scratch.name, "check-time", doc, name)
        self.assertIn(code, (0, 1, 3), out.get("error"))
        return out, {g["group"]: g for g in out["groups"]}

    def test_the_group_statistics_are_the_closed_form_and_an_unbiased_sample_passes(self):
        doc = table_doc(150, seed=61)
        out, groups = self.groups(doc, "tct_zero.json")
        self.assertEqual(out["check_status"], "passed", out.get("reason"))
        for name, g in groups.items():
            want = table_group_expectation(doc, name)
            self.assertEqual(g["photons"], want["photons"])
            for key in ("expected_background", "mean", "s"):
                self.assertAlmostEqual(g[key], want[key], delta=1e-9 * max(1.0, abs(want[key])), msg=key)
            self.assertGreater(g["expected_background"], 0.5 * g["photons"] - g["expected_background"])
            self.assertEqual(g["group_status"], "passed")
            self.assertLess(abs(g["mean"]), doc["check_time"]["tolerance_ns"])

    def test_a_planted_bias_is_read_back_through_the_background_and_fails(self):
        right = TABLE_CHECK["pixel_groups"]["right"]
        doc = table_doc(150, seed=62, bias=0.05, bias_pixels=right)
        out, groups = self.groups(doc, "tct_bias.json")
        self.assertEqual(out["check_status"], "failed")
        g = groups["right"]
        self.assertAlmostEqual(g["mean"], 0.05, delta=0.012)
        self.assertAlmostEqual(g["mean"], table_group_expectation(doc, "right")["mean"], delta=1e-9)
        self.assertLess(table_group_expectation(doc, "right")["signal_only_mean"], 0.035)  # what no subtraction gives
        self.assertEqual((g["group_status"], groups["left"]["group_status"]), ("failed", "passed"))

    def test_a_bias_within_the_widened_tolerance_passes(self):
        right = TABLE_CHECK["pixel_groups"]["right"]
        doc = table_doc(150, seed=63, bias=0.03, bias_pixels=right)
        out, groups = self.groups(doc, "tct_widened.json")
        g = groups["right"]
        tol, z = TABLE_CHECK["tolerance_ns"], TABLE_CHECK["z"]
        self.assertAlmostEqual(g["widened_tolerance_ns"], tol + z * g["s"], delta=1e-12)
        self.assertGreater(abs(g["bias_ns"]), tol)  # outside the bare tolerance ...
        self.assertGreater(z * g["s"], 0.5 * tol)  # ... z s comparable to it ...
        self.assertEqual(g["group_status"], "passed")  # ... inside the widened one


class Covariance(Work):
    def test_the_track_covariance_is_passed_through(self):
        doc = TimeLabels.small_doc()
        cov = [[1e-2, 0.0, 0.0], [0.0, 1e-2, 0.0], [0.0, 0.0, 4e-6]]
        doc["events"][0]["tracks"][0]["covariance"] = cov
        code, out = run(self.scratch.name, "reconstruct", doc, "cov.json")
        self.assertEqual(code, 0, out.get("error"))
        self.assertEqual(out["events"][0]["tracks"][0]["covariance"], cov)


class TimeLabels(LabelRuleCases, Work):
    SCRIPT = SCRIPT

    @staticmethod
    def small_doc():
        doc = table_doc(1, seed=71)
        del doc["check_time"]
        doc.pop("status_label", None)
        return doc

    def base_doc(self):
        return self.small_doc()


if __name__ == "__main__":
    unittest.main()
