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
  2 ns bunch period; a planted 5.2 ns offset rounds to the nearest bunch, 6.0 ns (not the floor, 4.0 ns);
- DIRC: N_h = Z^2 N_0 L sin^2 theta_h times the detection fraction (L the segment in the bar), to 1e-12; the true
  species has the larger ln L on at least 9 of 10 tracks per species;
- time of flight: a flight path of 300 mm shifts every computed path peak by 300 mm / (beta c), to 1e-9 ns;
- statuses: no-photons, start-time-missing (no start time; a fit with no identified track), out-of-acceptance, flag
  background-fallback; no background source is exit 2; with track-free modules N_B is their mean and the flag is
  absent (also when a fallback is given), an event overriding with a fallback only carries it;
- far-end mirror: a mirror_reflectivity of 0.6 scales the expected count of every mirror path by 0.6 and leaves
  the direct paths and all path times unchanged (1e-12 relative);
- check-time: closure passes on an unbiased sample (zero-bias expectation from an independent simulated sample;
  min_count 1200 meets the rule for the 0.09 ns peaks and 0.008 ns tolerance);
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
- check-time background residual: with the assignment windows cut by t2 the background in them is not centred on
  the peak, and the group mean equals the closed form (count and residual term of eq. 14) to 1e-9;
- check-time control validity: a k whose read-back shift lies between the widened tolerance and 3 s above it is
  inconclusive (read-back condition false); with two resolved peaks 0.3 ns apart, a shift of 0.2 ns (above half the
  spacing) is inconclusive and one of 0.12 ns is applied;
- hit amplitude: ln L recomputed here with sigma_electronics = sigma_ps * reference_amplitude / amplitude per photon
  equals the tool's to 1e-9 relative;
- track covariance: echoed; in angle imaging its direction_rad2 part gives the same ln L as photon_angle_sigma_rad
  widened in quadrature by sqrt((C_11 + C_22) / 2) (computed here); in time imaging it changes nothing; a
  non-PSD one is exit 2;
- input-label rule (bin/LABEL-RULE.md item 6): the cases of test_cherenkov_ring_reconstruction.LabelRuleCases on a
  small peak-table input, every --out file read back; the tool's own CLI: unvalidated by default, the shipped
  example synthetic, and check-time carrying a sticky label with projection, refusing observed (nothing written),
  and taking observed on an unlabelled input (negative control);
- pixel integration: path peaks (n_expected, t_ns, sigma_ns) of pi, K and p against a forward (s, phi) midpoint
  quadrature written here (4e6 points each), for every direct path of at least 0.02 photons: n within 3 %, t within
  2 ps, sigma within 3 % (10 % below 0.05 photons), over more than 20 peaks per species whose pixel image is cut by
  the reach or total-internal-reflection boundary, and no path of 0.02 photons or more missing (the earlier fixed 3 x 3 / 6 x 6 grid was 3-6 % off there and missed two);
- total yield on a 1200 x 45 x 17 mm bar with a steep track going to negative y (photons failing total internal
  reflection with a negative direction cosine), starting below the bar (segment from s_in > 0), without and with a
  3000 mm attenuation length: the tool's expected photons in the window equal the forward quadrature's within 2 %,
  no tool peak of 0.02 photons or more is absent from the quadrature, none of its peaks of 0.03 or more is
  missing, and path times of peaks of 0.05 photons or more agree to 2 ps;
- surface reflectivity r = 0.9: every path's n_expected scales by r^(|ky| + |kz|), times and widths unchanged
  (1e-12 relative), more than 20 paths with two or more reflections;
- module offsets: hits shifted by 0.7 ns with module_offsets_ns 0.7 give the unshifted ln L per hypothesis (1e-9
  relative) and the true species (K) on at least 5 of 6 tracks; negative control: the shift without the offset
  moves ln L(K) by more than 1;
- check-time read-back fraction 0.5: a shift of 1.5 (widened tolerance + 3 s) reads back below it (inconclusive), one
  of 2.5 times it is applied;
- min_count rule: at ceil((3 w / tol)^2) the rule is met and the check passes; two below it the check is
  inconclusive with every group passed; a planted bias still fails;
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

    def test_a_fitted_offset_above_half_a_bunch_period_rounds_to_the_nearest_bunch(self):
        doc = top_input()
        # 5.2 ns with a 2 ns period: the nearest bunch is 6.0 ns (2.6 periods rounds to 3), the floor would be 4.0 ns
        doc["start_time"] = {"fit": {"range_ns": [3.0, 7.0], "step_ns": 0.05, "bunch_period_ns": 2.0}}
        events = sample(doc, 6, seed=22, offset=5.2)
        doc["events"] = [{"id": 0, "tracks": [dict(e["tracks"][0], id=i) for i, e in enumerate(events)]}]
        code, out = run(self.scratch.name, "reconstruct", doc, "fit_round.json")
        self.assertEqual(code, 0, out.get("error"))
        start = out["events"][0]["start_time"]
        self.assertTrue(start["rounded"])
        self.assertAlmostEqual(start["fitted_offset_ns"], 5.2, delta=0.05)
        self.assertEqual(start["start_time_ns"], 6.0)


class Statuses(Work):
    def test_track_free_modules_give_n_b_without_the_fallback_flag(self):
        doc = top_input(n_free=0)
        doc["background"] = {"track_free_modules": [{"module": "m8", "hits_in_window": 1},
                                                    {"module": "m9", "hits_in_window": 4}],
                             "fallback_per_module": 0.5}  # a fallback given, but not needed
        good = sample(doc, 1, seed=32)[0]["tracks"][0]
        doc["events"] = [{"id": "free", "tracks": [good]},
                         {"id": "fallback", "background": {"fallback_per_module": 0.5}, "tracks": [good]}]
        code, out = run(self.scratch.name, "reconstruct", doc, "free.json")
        self.assertEqual(code, 0, out.get("error"))
        free, fallback = (ev["tracks"][0] for ev in out["events"])
        self.assertEqual((free["flags"], free["track_free_modules"], free["N_B"]), ([], 2, 2.5))
        self.assertEqual((fallback["flags"], fallback["track_free_modules"], fallback["N_B"]),
                         (["background-fallback"], 0, 0.5))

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
         "assignment_half_window_widths": 3.0, "tolerance_ns": 0.008, "z": 2.0, "min_count": 1200,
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

    def test_the_far_end_mirror_reflectivity_scales_only_the_mirror_paths(self):
        tables = []
        for reflectivity in (1.0, 0.6):
            doc = top_input()
            doc["hypotheses"], doc["reference_hypothesis"] = ["pi"], "pi"
            doc["bar"].update(far_end="mirror", mirror_reflectivity=reflectivity)
            doc["report_peaks"] = True
            doc["events"] = [{"id": 0, "tracks": [{"id": 0, **copy.deepcopy(TRACK), "hits": []}]}]
            code, out = run(self.scratch.name, "reconstruct", doc, f"mirror_{reflectivity:g}.json")
            self.assertEqual(code, 0, out.get("error"))
            tables.append(out["events"][0]["tracks"][0]["peaks"]["pi"])
        direct = mirror = 0
        for pid, items in tables[0].items():
            dimmed = {pk["path"]: pk for pk in tables[1][pid]}
            self.assertEqual(sorted(dimmed), sorted(pk["path"] for pk in items))
            for pk in items:
                ratio = 0.6 if pk["path"].startswith("mirror") else 1.0  # one reflection on the far-end mirror
                self.assertAlmostEqual(dimmed[pk["path"]]["n_expected"], ratio * pk["n_expected"],
                                       delta=1e-12 * pk["n_expected"])
                self.assertEqual(dimmed[pk["path"]]["t_ns"], pk["t_ns"])
                if ratio < 1:
                    mirror += 1
                else:
                    direct += 1
        self.assertGreater(mirror, 5)
        self.assertGreater(direct, 5)


def forward_peaks(doc, track, species, n_s=200, n_phi=20000):
    """{(pixel, ky, kz): (n, mean, rms)} of direct paths by a forward midpoint quadrature written here: emission
    uniform along the segment in the bar and in azimuth on the cone, the straight unfolded ray to x = L (absorber:
    u_x <= 0 lost), dropped when a face it meets does not totally internally reflect, folded into the pixel; weight
    eff N_0 sin^2 theta ds dphi / (2 pi), times exp(-l / attenuation_length_mm) when the bar has one; time
    s / (beta c) + l n_g / c from the bar entry."""
    radiator_bar = doc["bar"]
    length, width, thick = radiator_bar["length_mm"], radiator_bar["width_mm"], radiator_bar["thickness_mm"]
    n, ng, n0 = radiator_bar["index"], radiator_bar["group_index"], radiator_bar["photons_per_mm"]
    g = doc["pixels"]["grid"]
    beta = track["momentum_gev"] / math.hypot(track["momentum_gev"], MASS[species])
    theta = math.acos(1 / (n * beta))
    st, ct = math.sin(theta), math.cos(theta)
    t = norm(track["direction"])
    e1, e2 = basis(t)
    pos = track["position_mm"]
    s_in, s_out = (-thick / 2 - pos[2]) / t[2], (thick / 2 - pos[2]) / t[2]  # through both faces of the thickness
    trap = math.sqrt(1 - 1 / n ** 2)
    w0 = doc["pixels"]["efficiency"] * n0 * st * st * (s_out - s_in) / (n_s * n_phi)
    att = radiator_bar.get("attenuation_length_mm")
    ring = []
    for j in range(n_phi):
        ph = (j + 0.5) / n_phi * 2 * math.pi
        u = [ct * t[i] + st * (math.cos(ph) * e1[i] + math.sin(ph) * e2[i]) for i in range(3)]
        if u[0] > 0:
            ring.append(u)
    acc = {}
    for i in range(n_s):
        s = s_in + (i + 0.5) / n_s * (s_out - s_in)
        pt = [pos[k] + s * t[k] for k in range(3)]
        t_emit = (s - s_in) / (beta * C)
        for u in ring:
            lam = (length - pt[0]) / u[0]
            y, z = pt[1] + lam * u[1], pt[2] + lam * u[2]
            ky, kz = math.floor((y + width / 2) / width), math.floor((z + thick / 2) / thick)
            if (ky != 0 and abs(u[1]) >= trap) or (kz != 0 and abs(u[2]) >= trap):
                continue
            yl, zl = fold(y, width / 2)[0], fold(z, thick / 2)[0]
            iy, iz = math.floor((yl - g["y0_mm"]) / g["pitch_y_mm"] + 0.5), math.floor((zl - g["z0_mm"]) / g["pitch_z_mm"] + 0.5)
            if not (0 <= iy < g["ny"] and 0 <= iz < g["nz"]):
                continue
            tt = t_emit + lam * ng / C
            w = w0 * math.exp(-lam / att) if att else w0
            a = acc.setdefault((str(iz * g["ny"] + iy), ky, kz), [0.0, 0.0, 0.0])
            a[0] += w
            a[1] += w * tt
            a[2] += w * tt * tt
    return {k: (w, s1 / w, math.sqrt(max(0.0, s2 / w - (s1 / w) ** 2))) for k, (w, s1, s2) in acc.items()}


class PixelIntegration(Work):
    def peaks(self, name, hyps=("pi",), **bar_fields):
        doc = top_input()
        doc["hypotheses"], doc["reference_hypothesis"] = list(hyps), hyps[0]
        doc["bar"].update(bar_fields)
        doc["report_peaks"] = True
        doc["events"] = [{"id": 0, "tracks": [{"id": 0, **copy.deepcopy(TRACK), "hits": []}]}]
        code, out = run(self.scratch.name, "reconstruct", doc, name)
        self.assertEqual(code, 0, out.get("error"))
        peaks = out["events"][0]["tracks"][0]["peaks"]
        return doc, peaks[hyps[0]] if len(hyps) == 1 else peaks

    def test_path_peaks_match_a_forward_quadrature_where_the_image_is_cut(self):
        doc, tables = self.peaks("quad.json", hyps=("pi", "K", "p"))
        for species in ("pi", "K", "p"):
            peaks = tables[species]
            mine = forward_peaks(doc, TRACK, species)
            compared = cut = small = 0
            for (pid, ky, kz), (n, mean, rms) in mine.items():
                if mean > doc["window_ns"][1] or n < 0.02:
                    continue
                tool = next((pk for pk in peaks.get(pid, []) if pk["path"] == f"direct ky={ky} kz={kz}"), None)
                with self.subTest(species=species, pixel=pid, ky=ky, kz=kz, n=round(n, 4)):
                    self.assertIsNotNone(tool)  # no peak of 0.02 photons or more is missed
                    self.assertAlmostEqual(tool["n_expected"] / n, 1.0, delta=0.03)
                    self.assertAlmostEqual(tool["t_ns"], mean, delta=0.002)
                    # sigma: 3 % from 0.05 photons, 10 % for the small (mostly clipped) peaks below
                    self.assertAlmostEqual(tool["sigma_ns"] / rms, 1.0, delta=0.03 if n >= 0.05 else 0.10)
                compared += 1
                small += n < 0.05
                cut += tool is not None and tool["pixel_fraction_reached"] < 0.999
            self.assertGreater(compared, 100, species)
            self.assertGreater(small, 10, species)
            self.assertGreater(cut, 20, species)  # many cut by the reach or the total-internal-reflection boundary

    def test_total_yield_and_no_spurious_peaks_where_photons_fail_reflection_going_down(self):
        # a long thin bar and a steep track with a negative y direction: some photons meet a face with a negative
        # direction cosine beyond the critical angle; they must be lost (|u_k|, not u_k, against cos_trap). The track
        # starts 11.5 mm below the bar, so its segment starts at s_in > 0 (emission times count from the bar entry);
        # the attenuation length run checks exp(-l / L_att) (a 22-32 % effect here)
        for attenuation in (None, 3000.0):
            with self.subTest(attenuation=attenuation):
                self.long_bar_case(attenuation)

    def long_bar_case(self, attenuation):
        doc = top_input()
        doc["hypotheses"], doc["reference_hypothesis"] = ["pi"], "pi"
        doc["bar"].update(length_mm=1200.0, width_mm=45.0, thickness_mm=17.0)
        if attenuation:
            doc["bar"]["attenuation_length_mm"] = attenuation
        doc["window_ns"] = [0.0, 30.0]
        doc["pixels"]["grid"] = {"ny": 8, "nz": 2, "pitch_y_mm": 5.625, "pitch_z_mm": 8.5, "size_y_mm": 5.625,
                                 "size_z_mm": 8.5, "y0_mm": -19.6875, "z0_mm": -4.25}
        track = {"module": "m0", "position_mm": [700.0, 8.0, -20.0], "direction": [0.15, -0.3, 1.0], "momentum_gev": 1.5}
        doc["report_peaks"] = True
        doc["events"] = [{"id": 0, "tracks": [{"id": 0, **copy.deepcopy(track), "hits": []}]}]
        code, out = run(self.scratch.name, "reconstruct", doc, f"long_bar_{attenuation}.json")
        self.assertEqual(code, 0, out.get("error"))
        peaks = out["events"][0]["tracks"][0]["peaks"]["pi"]
        t2 = doc["window_ns"][1]
        mine = {k: v for k, v in forward_peaks(doc, track, "pi").items() if v[1] <= t2}
        tool = {(pid, pk["path"]): pk for pid, items in peaks.items() for pk in items if pk["t_ns"] <= t2}
        total_mine = sum(v[0] for v in mine.values())
        total_tool = sum(pk["n_expected"] for pk in tool.values())
        self.assertAlmostEqual(total_tool / total_mine, 1.0, delta=0.02)
        known = {(pid, f"direct ky={ky} kz={kz}") for pid, ky, kz in mine}
        spurious = [(k, pk["n_expected"]) for k, pk in tool.items() if k not in known and pk["n_expected"] >= 0.02]
        self.assertEqual(spurious, [])
        missing = [(k, v[0]) for k, v in mine.items() if v[0] >= 0.03
                   and (k[0], f"direct ky={k[1]} kz={k[2]}") not in tool]
        self.assertEqual(missing, [])
        timed = 0
        for (pid, ky, kz), (n, mean, _) in mine.items():
            pk = tool.get((pid, f"direct ky={ky} kz={kz}"))
            if n >= 0.05 and pk is not None:
                self.assertAlmostEqual(pk["t_ns"], mean, delta=0.002, msg=(pid, ky, kz))
                timed += 1
        self.assertGreater(timed, 20)

    def test_the_surface_reflectivity_scales_each_path_by_r_to_its_reflections(self):
        _, plain = self.peaks("refl_1.json")
        _, dimmed = self.peaks("refl_09.json", surface_reflectivity=0.9)
        reflected = 0
        for pid, items in plain.items():
            other = {pk["path"]: pk for pk in dimmed[pid]}
            self.assertEqual(sorted(other), sorted(pk["path"] for pk in items))
            for pk in items:
                ky, kz = (int(part.split("=")[1]) for part in pk["path"].split()[1:])
                ratio = 0.9 ** (abs(ky) + abs(kz))
                self.assertAlmostEqual(other[pk["path"]]["n_expected"], ratio * pk["n_expected"],
                                       delta=1e-12 * pk["n_expected"])
                self.assertEqual((other[pk["path"]]["t_ns"], other[pk["path"]]["sigma_ns"]), (pk["t_ns"], pk["sigma_ns"]))
                reflected += ratio < 0.85
        self.assertGreater(reflected, 20)  # negative control: paths with two or more reflections are dimmed


class ModuleOffsets(Work):
    def test_a_given_module_offset_absorbs_the_same_shift_of_the_hits(self):
        base = top_input()
        events = sample(base, 6, seed=81, species="K")
        out = {}
        for name, shift, offsets in (("plain", 0.0, None), ("given", 0.7, {"m0": 0.7}), ("missing", 0.7, None)):
            doc = top_input()
            doc["events"] = copy.deepcopy(events)
            for ev in doc["events"]:
                for h in ev["tracks"][0]["hits"]:
                    h["time_ns"] += shift
            if offsets is not None:
                doc["module_offsets_ns"] = offsets
            code, res = run(self.scratch.name, "reconstruct", doc, f"offset_{name}.json")
            self.assertEqual(code, 0, res.get("error"))
            out[name] = [ev["tracks"][0] for ev in res["events"]]
        for plain, given, missing in zip(out["plain"], out["given"], out["missing"]):
            for h in ("pi", "K", "p"):
                self.assertAlmostEqual(given["ln_likelihood"][h], plain["ln_likelihood"][h],
                                       delta=1e-9 * abs(plain["ln_likelihood"][h]))
            self.assertNotAlmostEqual(missing["ln_likelihood"]["K"], plain["ln_likelihood"]["K"], delta=1.0)
        self.assertGreaterEqual(sum(tr["best_hypothesis"] == "K" for tr in out["given"]), 5)


# --------------------------------------------------------------- check-time on supplied peak tables (closed form)
TABLE_TUBE = {"fraction": 1.0, "offset_ps": 100.0, "width_ps": 40.0}
TABLE_PATH_SIGMA, TABLE_ELECTRONICS, TABLE_N, TABLE_NB = 0.03, 0.02, 2.0, 90.0
TABLE_CHECK = {"pixel_groups": {"left": ["0", "1", "2", "6", "7", "8"], "right": ["3", "4", "5", "9", "10", "11"]},
               "assignment_half_window_widths": 5.0, "tolerance_ns": 0.02, "z": 5.0, "min_count": 200,
               "control_group": {"module": "m0", "group": "left"}, "control_k": 4.0, "read_back_fraction": 0.9,
               "zero_bias_expectation_ns": 0.0, "pixel_share_min": 0.5}


def table_peak_time(pid):
    return 0.8 + 0.05 * int(pid)


def table_doc(n_tracks, seed, bias=0.0, bias_pixels=(), peak_time=table_peak_time, second_peak_ns=None,
              amplitudes=None):
    """Events of identified pions with a supplied peak table (one peak per pixel, or a second one second_peak_ns
    later) and uniform background; amplitudes (lo, hi) draws a uniform hit amplitude."""
    doc = top_input()
    doc["hypotheses"], doc["reference_hypothesis"] = ["pi"], "pi"
    doc["window_ns"] = [0.0, 2.0]
    doc["tubes"] = {"T": {"components": [dict(TABLE_TUBE)]}}
    doc["electronics"] = {"sigma_ps": TABLE_ELECTRONICS * 1e3}
    doc["background"] = {"track_free_modules": [{"module": "m9", "hits_in_window": TABLE_NB}]}
    rng = random.Random(seed)
    pids = [str(i) for i in range(12)]
    table = {"pi": {pid: [{"path": "direct", "t_ns": peak_time(pid), "sigma_ns": TABLE_PATH_SIGMA,
                           "n_expected": TABLE_N}] for pid in pids}}
    if second_peak_ns is not None:
        for pid in pids:
            table["pi"][pid].append({"path": "mirror", "t_ns": peak_time(pid) + second_peak_ns,
                                     "sigma_ns": TABLE_PATH_SIGMA, "n_expected": TABLE_N})
    events = []
    for k in range(n_tracks):
        hits = []
        for pid in pids:
            for pk in table["pi"][pid]:
                for _ in range(poisson(rng, TABLE_N)):
                    t = (pk["t_ns"] + rng.gauss(TABLE_TUBE["offset_ps"] * 1e-3, TABLE_TUBE["width_ps"] * 1e-3)
                         + rng.gauss(0.0, TABLE_PATH_SIGMA) + rng.gauss(0.0, TABLE_ELECTRONICS))
                    hits.append({"pixel": pid, "time_ns": t + (bias if pid in bias_pixels else 0.0)})
        for _ in range(poisson(rng, TABLE_NB)):
            hits.append({"pixel": rng.choice(pids), "time_ns": rng.uniform(0.0, 2.0)})
        if amplitudes is not None:
            for h in hits:
                h["amplitude"] = rng.uniform(*amplitudes)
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
    table = doc["events"][0]["tracks"][0]["peaks"]["pi"]
    for ev in doc["events"]:
        for h in ev["tracks"][0]["hits"]:
            mean = table[h["pixel"]][0]["t_ns"] + TABLE_TUBE["offset_ps"] * 1e-3
            if h["pixel"] in pixels and t1 <= h["time_ns"] <= t2 and abs(h["time_ns"] - mean) <= half:
                residuals.append(h["time_ns"] - mean)
        for pid in pixels:
            mean = table[pid][0]["t_ns"] + TABLE_TUBE["offset_ps"] * 1e-3
            lo, hi = max(t1, mean - half), min(t2, mean + half)
            b += unit_b * (hi - lo)
            rb += unit_b * (hi - lo) * (0.5 * (lo + hi) - mean)
    n = len(residuals)
    return {"photons": n, "expected_background": b, "mean": (sum(residuals) - rb) / (n - b),
            "s": statistics.stdev(residuals) * math.sqrt(n) / (n - b), "signal_only_mean": sum(residuals) / n,
            "background_residual_sum": rb}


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

    def test_the_background_residual_term_where_the_window_cuts_the_assignment_window(self):
        # peaks near t2 = 2 ns: [m - h, m + h] is cut by the window, so the background in it is not centred on m
        doc = table_doc(150, seed=64, peak_time=lambda pid: 1.55 + 0.03 * int(pid))
        out, groups = self.groups(doc, "tct_cut.json")
        for name, g in groups.items():
            want = table_group_expectation(doc, name)
            self.assertEqual(g["photons"], want["photons"])
            # the residual term moves the mean by well above the comparison tolerance
            self.assertGreater(abs(want["background_residual_sum"]) / (want["photons"] - want["expected_background"]), 0.005)
            for key in ("expected_background", "mean", "s"):
                self.assertAlmostEqual(g[key], want[key], delta=1e-9 * max(1.0, abs(want[key])), msg=key)

    def test_a_k_between_the_widened_tolerance_and_3_s_above_it_is_inconclusive(self):
        doc = table_doc(150, seed=61)
        out, _ = self.groups(doc, "tct_k_ref.json")
        self.assertEqual(out["check_status"], "passed", out.get("reason"))
        cfg, ctrl = doc["check_time"], out["control"]
        base = next(g for g in out["groups"] if g["group"] == cfg["control_group"]["group"])
        widened = cfg["tolerance_ns"] + cfg["z"] * base["s"]
        self.assertAlmostEqual(ctrl["widened_tolerance_ns"], widened, delta=1e-12)
        read_back = widened + 1.5 * base["s"]  # above the widened tolerance, below it plus 3 s
        cfg["control_k"] = read_back / (cfg["read_back_fraction"] * cfg["tolerance_ns"])
        out, _ = self.groups(doc, "tct_k_3s.json")
        self.assertEqual(out["check_status"], "inconclusive", out.get("reason"))
        self.assertEqual((out["control"]["read_back_condition"], out["control"]["spacing_condition"]), (False, True))
        self.assertNotIn("control_failed_as_required", out["control"])

    def test_a_shift_beyond_half_the_peak_spacing_is_inconclusive(self):
        doc = table_doc(150, seed=61, second_peak_ns=0.3)  # two resolved peaks per pixel, 0.3 ns apart
        for k, state, spacing_ok in ((10.0, "inconclusive", False), (6.0, "passed", True)):  # shifts 0.2 and 0.12 ns
            with self.subTest(k=k):
                doc["check_time"]["control_k"] = k
                out, groups = self.groups(doc, f"tct_spacing_{k:g}.json")
                self.assertAlmostEqual(groups["left"]["smallest_peak_spacing_ns"], 0.3, delta=1e-9)
                self.assertEqual(out["check_status"], state, out.get("reason"))
                self.assertEqual((out["control"]["read_back_condition"], out["control"]["spacing_condition"]),
                                 (True, spacing_ok))
                self.assertTrue(all(g["group_status"] == "passed" for g in groups.values()))

    def test_the_read_back_fraction_decides_whether_the_control_is_valid(self):
        doc = table_doc(150, seed=61)
        out, _ = self.groups(doc, "tct_rbf_ref.json")
        cfg = doc["check_time"]
        base = next(g for g in out["groups"] if g["group"] == cfg["control_group"]["group"])
        need = cfg["tolerance_ns"] + cfg["z"] * base["s"] + 3 * base["s"]  # widened tolerance + 3 s
        cfg["read_back_fraction"] = 0.5
        for factor, valid in ((1.5, False), (2.5, True)):  # shift = factor * need: read back 0.75 and 1.25 need
            with self.subTest(factor=factor):
                cfg["control_k"] = factor * need / cfg["tolerance_ns"]
                out, _ = self.groups(doc, f"tct_rbf_{factor:g}.json")
                self.assertEqual(out["control"]["read_back_condition"], valid)
                self.assertEqual(out["check_status"], "passed" if valid else "inconclusive", out.get("reason"))
                self.assertEqual("control_failed_as_required" in out["control"], valid)

    def test_a_min_count_below_the_rule_is_inconclusive_never_passed(self):
        doc = table_doc(150, seed=61)
        width = math.sqrt(TABLE_PATH_SIGMA ** 2 + (TABLE_TUBE["width_ps"] * 1e-3) ** 2 + TABLE_ELECTRONICS ** 2)
        tol = TABLE_CHECK["tolerance_ns"]
        rule = math.ceil((3 * width / tol) ** 2)  # the smallest count whose expected s is at most tol / 3
        for count, state, met in ((rule, "passed", True), (rule - 2, "inconclusive", False)):
            with self.subTest(min_count=count):
                doc["check_time"]["min_count"] = count
                out, groups = self.groups(doc, f"tct_rule_{count}.json")
                self.assertAlmostEqual(out["expected_s_at_min_count_ns"], width / math.sqrt(count), delta=1e-12)
                self.assertEqual((out["min_count_rule_met"], out["check_status"]), (met, state), out.get("reason"))
                self.assertTrue(all(g["group_status"] == "passed" for g in groups.values()))
        right = TABLE_CHECK["pixel_groups"]["right"]
        doc = table_doc(150, seed=62, bias=0.05, bias_pixels=right)
        doc["check_time"]["min_count"] = rule - 2
        out, _ = self.groups(doc, "tct_rule_bias.json")
        self.assertEqual(out["check_status"], "failed")  # a failed group still fails the check


class Amplitude(Work):
    def test_the_electronics_width_scales_as_reference_over_amplitude(self):
        doc = table_doc(3, seed=72, amplitudes=(0.3, 3.0))
        del doc["check_time"]
        sigma_e, ref = 0.06, 1.5
        doc["electronics"] = {"sigma_ps": sigma_e * 1e3, "reference_amplitude": ref}
        code, out = run(self.scratch.name, "reconstruct", doc, "amp.json")
        self.assertEqual(code, 0, out.get("error"))
        t1, t2 = doc["window_ns"]
        o, w = TABLE_TUBE["offset_ps"] * 1e-3, TABLE_TUBE["width_ps"] * 1e-3
        for ev, res in zip(doc["events"], out["events"]):
            track = ev["tracks"][0]
            table = track["peaks"]["pi"]
            n_b = res["tracks"][0]["N_B"]
            s_nom = math.sqrt(TABLE_PATH_SIGMA ** 2 + w ** 2 + sigma_e ** 2)
            n_h = sum(pk["n_expected"] * (cdf((t2 - pk["t_ns"] - o) / s_nom) - cdf((t1 - pk["t_ns"] - o) / s_nom))
                      for items in table.values() for pk in items)
            hits = [h for h in track["hits"] if t1 <= h["time_ns"] <= t2]
            acc = 0.0
            for h in hits:
                s = math.sqrt(TABLE_PATH_SIGMA ** 2 + w ** 2 + (sigma_e * ref / h["amplitude"]) ** 2)
                sig = sum(pk["n_expected"] * gauss(h["time_ns"] - pk["t_ns"] - o, s) for pk in table[h["pixel"]])
                acc += math.log((sig + n_b / 12 / (t2 - t1)) / (n_h + n_b))
            mu = n_h + n_b
            acc += len(hits) * math.log(mu) - mu - math.lgamma(len(hits) + 1)
            self.assertAlmostEqual(res["tracks"][0]["ln_likelihood"]["pi"], acc, delta=1e-9 * abs(acc))


class Covariance(Work):
    COV = {"direction_rad2": [[1.5e-4, 2e-5], [2e-5, 0.5e-4]], "momentum_gev2": 4e-4}

    def test_in_angle_imaging_the_direction_covariance_widens_the_photon_angle_width(self):
        angle = AngleImaging()
        rng = random.Random(43)
        track = {"id": 0, "module": "m0", "position_mm": [500.0, 0.0, -8.5], "direction": [0.6, 0.1, 1.0],
                 "momentum_gev": 2.5}
        hits = angle.hits(angle.doc(), track, "K", rng)
        lnl = {}
        widened = math.hypot(0.012, math.sqrt((1.5e-4 + 0.5e-4) / 2))  # the azimuth average of the direction error
        for name, sigma, cov in (("plain", 0.012, None), ("cov", 0.012, self.COV), ("wide", widened, None)):
            doc = angle.doc()
            doc["photon_angle_sigma_rad"] = sigma
            tr = dict(copy.deepcopy(track), hits=hits)
            if cov is not None:
                tr["covariance"] = copy.deepcopy(cov)
            doc["events"] = [{"id": 0, "tracks": [tr]}]
            code, out = run(self.scratch.name, "reconstruct", doc, f"cov_angle_{name}.json")
            self.assertEqual(code, 0, out.get("error"))
            lnl[name] = out["events"][0]["tracks"][0]
        self.assertEqual(lnl["cov"]["covariance"], self.COV)
        self.assertAlmostEqual(lnl["cov"]["track_direction_sigma_rad"], math.sqrt(1e-4), delta=1e-15)
        for h in ("pi", "K"):
            self.assertAlmostEqual(lnl["cov"]["ln_likelihood"][h], lnl["wide"]["ln_likelihood"][h],
                                   delta=1e-12 * abs(lnl["wide"]["ln_likelihood"][h]))
        self.assertTrue(any(abs(lnl["cov"]["ln_likelihood"][h] - lnl["plain"]["ln_likelihood"][h]) > 1e-6
                            for h in ("pi", "K")))

    def test_in_time_imaging_the_covariance_is_carried_only(self):
        outs = {}
        for name, cov in (("plain", None), ("cov", self.COV)):
            doc = TimeLabels.small_doc()
            if cov is not None:
                doc["events"][0]["tracks"][0]["covariance"] = copy.deepcopy(cov)
            code, out = run(self.scratch.name, "reconstruct", doc, f"cov_time_{name}.json")
            self.assertEqual(code, 0, out.get("error"))
            outs[name] = out["events"][0]["tracks"][0]
        self.assertEqual(outs["cov"]["covariance"], self.COV)
        self.assertEqual(outs["cov"]["ln_likelihood"], outs["plain"]["ln_likelihood"])

    def test_negative_control_a_covariance_that_is_not_positive_semi_definite_is_rejected(self):
        doc = TimeLabels.small_doc()
        doc["events"][0]["tracks"][0]["covariance"] = {"direction_rad2": [[1e-4, 3e-4], [3e-4, 1e-4]]}
        code, out = run(self.scratch.name, "reconstruct", doc, "cov_bad.json")
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("direction_rad2", out["error"])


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


class TimeCliLabels(Work):
    """The time tool's own CLI: the default label, the shipped example, and check-time (stdout and --out read back)."""

    def cli(self, command, doc, name, status=None):
        folder = Path(self.scratch.name)
        path, out = folder / f"{name}.json", folder / f"{name}.out.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        argv = [sys.executable, "-B", str(SCRIPT), command, "--input", str(path), "--out", str(out)]
        if status is not None:
            argv += ["--status", status]
        done = subprocess.run(argv, capture_output=True, text=True, timeout=TIMEOUT, check=False)
        stdout = json.loads(done.stdout)
        written = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        if written is not None:
            for key in ("status_label", "status_labels", "not_observed"):
                self.assertEqual(written[key], stdout[key], key)
        return done.returncode, stdout, written

    def test_the_default_label_is_unvalidated(self):
        doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        for key in ("status", "status_label", "status_labels"):
            doc.pop(key, None)
        code, out, written = self.cli("reconstruct", doc, "cli_default")
        self.assertEqual((code, written["status_label"], written["not_observed"]), (0, "unvalidated", False))

    def test_the_shipped_example_is_synthetic_in_the_written_file(self):
        doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        code, out, written = self.cli("reconstruct", doc, "cli_example")
        self.assertEqual((code, written["status_label"], written["not_observed"]), (0, "synthetic", True))

    def check_doc(self):
        doc = table_doc(40, seed=91)
        doc["check_time"]["min_count"] = 20
        doc["check_time"]["tolerance_ns"] = 0.05  # the rule: 0.054 / sqrt(20) <= 0.05 / 3
        return doc

    def test_check_time_carries_a_sticky_label_and_refuses_observed(self):
        code, out, written = self.cli("check-time", self.check_doc(), "cli_check", status="projection")
        self.assertIn(code, (0, 1, 3))
        self.assertEqual(written["status_label"], "synthetic")
        self.assertTrue({"synthetic", "projection"} <= set(written["status_labels"]))
        code, out, written = self.cli("check-time", self.check_doc(), "cli_check_obs", status="observed")
        self.assertEqual((code, out["status"], written), (2, "rejected", None))
        self.assertIn("synthetic", out["status_labels"])

    def test_negative_control_check_time_on_an_unlabelled_input_takes_observed(self):
        doc = self.check_doc()
        doc.pop("status_label")
        code, out, written = self.cli("check-time", doc, "cli_check_unl", status="observed")
        self.assertIn(code, (0, 1, 3))
        self.assertEqual((written["status_label"], written["status_labels"], written["not_observed"]),
                         ("observed", ["observed"], False))


if __name__ == "__main__":
    unittest.main()
