"""cherenkov_ring_reconstruction.py reconstruct: per-hit angles, the binary-pixel likelihood, the velocity fit, Z^2
and the per-track statuses (Tool hooks of skills/hep-detector/references/cherenkov-ring-reconstruction.md).

Oracles (tolerances fixed before the first run; expected values never taken from the tool; this module does not
import the tool):
- proximity focusing: the per-hit angle at a pixel centre equals the angle found by inverting, in this module, an
  independent forward ray trace (photon at (theta, phi) about the track from the mean emission point, Snell
  refraction at the exit face, the gap, the plane) by 2-D Newton iteration, over tilted tracks, three indices and
  three emission depths, to 1e-7 rad;
- one spherical mirror: the per-hit angle equals the angle to S found here by the vector law of reflection
  (r = d - 2 (d.n) n) and bisection on the mirror point, never the sine equation of the tool, to 1e-7 rad;
- binary pixels: ln L_h equals the exhaustive product over every live pixel of P(hit) = 1 - exp(-n) and
  P(no hit) = exp(-n) of the reported expectations, to 1e-9 relative; a dead pixel is excluded, not counted unhit
  (its removal changes ln L by exactly its unhit term); a hit on a dead pixel changes nothing;
- Delta ln L = ln L_h - ln L_ref for every h and reference;
- yield: on a fine grid with unit efficiency the expected signal sums to N_0 L sin^2 theta_h (PDG RPP 2025
  eqs. 35.6-35.8 with z = 1), to 2e-2; with an absorption length, times exp(-h / (Lambda cos alpha)), to 2e-2;
- velocity fit: the maximum agrees with a dense scan (step 1e-6 rad) of the mixture written here, to 2e-6 rad;
- Z^2 equals (N_pe - B) / (N_0 L sin^2 theta_c eps_tot) of the reported terms, to 1e-12;
- statuses ok, below-threshold, no-ring, overlap and out-of-acceptance on constructed tracks;
- negative controls: a missing file, a wrong format and a non-finite number are exit 2 with a JSON status; an
  upgrading --status on a synthetic input is refused.
All inputs are SYNTHETIC and outputs carry status_label synthetic (input label) or unvalidated: no qualifying RICH
dataset exists in the benchmarks.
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
SCRIPT = ROOT / "skills/hep-detector/scripts/cherenkov_ring_reconstruction.py"
EXAMPLE = ROOT / "skills/hep-detector/assets/ring-reconstruction.example.json"
TIMEOUT = 120
MASS = {"e": 0.00051099895, "mu": 0.1056583755, "pi": 0.13957039, "K": 0.493677, "p": 0.93827208816}


def run(args, folder=None, doc=None, name="input.json"):
    """Run the tool; with doc, write it to folder/name and pass --input."""
    argv = [sys.executable, "-B", str(SCRIPT)] + [str(a) for a in args]
    if doc is not None:
        path = Path(folder) / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        argv += ["--input", str(path)]
    done = subprocess.run(argv, capture_output=True, text=True, timeout=TIMEOUT, check=False)
    return done.returncode, json.loads(done.stdout)


# ------------------------------------------------------------------------------------- independent geometry
def norm(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def basis(t):
    h = [1.0, 0.0, 0.0] if abs(t[0]) < 0.9 else [0.0, 1.0, 0.0]
    e1 = norm([t[1] * h[2] - t[2] * h[1], t[2] * h[0] - t[0] * h[2], t[0] * h[1] - t[1] * h[0]])
    e2 = [t[1] * e1[2] - t[2] * e1[1], t[2] * e1[0] - t[0] * e1[2], t[0] * e1[1] - t[1] * e1[0]]
    return e1, e2


def photon(t, e1, e2, theta, phi):
    return [math.cos(theta) * t[i] + math.sin(theta) * (math.cos(phi) * e1[i] + math.sin(phi) * e2[i]) for i in range(3)]


def forward_proximity(e, u, z_exit, z_det, n, n_gap):
    """Landing point on the plane of a photon from e with direction u in the radiator, or None (TIR)."""
    lam = (z_exit - e[2]) / u[2]
    x = [e[i] + lam * u[i] for i in range(3)]
    tx, ty = u[0] * n / n_gap, u[1] * n / n_gap
    if tx * tx + ty * ty >= 1:
        return None
    uz = math.sqrt(1 - tx * tx - ty * ty)
    lam2 = (z_det - z_exit) / uz
    return x[0] + lam2 * tx, x[1] + lam2 * ty


def invert_proximity(e, t, target, z_exit, z_det, n, n_gap):
    """(theta, phi) about t landing on target, by a coarse scan then 2-D Newton with a numerical Jacobian."""
    e1, e2 = basis(t)

    def land(th, ph):
        return forward_proximity(e, photon(t, e1, e2, th, ph), z_exit, z_det, n, n_gap)

    best = None
    for i in range(1, 60):
        for j in range(72):
            th, ph = 0.6 * i / 60, 2 * math.pi * j / 72
            p = land(th, ph)
            if p is None:
                continue
            d = math.hypot(p[0] - target[0], p[1] - target[1])
            if best is None or d < best[0]:
                best = (d, th, ph)
    th, ph = best[1], best[2]
    for _ in range(50):
        p = land(th, ph)
        rx, ry = p[0] - target[0], p[1] - target[1]
        if math.hypot(rx, ry) < 1e-11:
            break
        h = 1e-7
        a, b = land(th + h, ph), land(th, ph + h)
        j11, j21 = (a[0] - p[0]) / h, (a[1] - p[1]) / h
        j12, j22 = (b[0] - p[0]) / h, (b[1] - p[1]) / h
        det = j11 * j22 - j12 * j21
        th -= (j22 * rx - j12 * ry) / det
        ph -= (-j21 * rx + j11 * ry) / det
    return th


def reflect_point(e, d, c, radius):
    """Mirror point S on the sphere by the vector law of reflection, bisection along the arc in the plane (c, e, d)."""
    ce = norm([e[i] - c[i] for i in range(3)])
    cd = [d[i] - c[i] for i in range(3)]
    along = sum(cd[i] * ce[i] for i in range(3))
    w = norm([cd[i] - along * ce[i] for i in range(3)])
    alpha = math.atan2(sum(cd[i] * w[i] for i in range(3)), along)

    def mis(beta):
        s = [c[i] + radius * (math.cos(beta) * ce[i] + math.sin(beta) * w[i]) for i in range(3)]
        nrm = norm([c[i] - s[i] for i in range(3)])  # inward normal
        din = norm([s[i] - e[i] for i in range(3)])
        dn = sum(din[i] * nrm[i] for i in range(3))
        r = [din[i] - 2 * dn * nrm[i] for i in range(3)]
        want = norm([d[i] - s[i] for i in range(3)])
        cr = [r[1] * want[2] - r[2] * want[1], r[2] * want[0] - r[0] * want[2], r[0] * want[1] - r[1] * want[0]]
        axis = [ce[1] * w[2] - ce[2] * w[1], ce[2] * w[0] - ce[0] * w[2], ce[0] * w[1] - ce[1] * w[0]]
        return sum(cr[i] * axis[i] for i in range(3)), s

    lo, hi = 0.0, alpha
    flo = mis(lo)[0]
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        fm = mis(mid)[0]
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return mis(0.5 * (lo + hi))[1]


# --------------------------------------------------------------------------------------- inputs and a generator
def proximity_input(index=1.05, thickness=10.0, z_det=160.0, frac=0.5, grid=(16, 16, 8.0, 7.0), background=0.001,
                    hyps=("e", "mu", "pi", "K", "p"), sigma=0.012, n0=10.0, gap_index=1.0, efficiency=0.8):
    nx, ny, pitch, size = grid
    return {"format": "cherenkov-ring-input/1", "status_label": "synthetic", "hypotheses": list(hyps),
            "reference_hypothesis": "pi" if "pi" in hyps else hyps[0],
            "radiators": [{"name": "r", "z_entry_mm": 0.0, "thickness_mm": thickness, "photons_per_mm": n0,
                           "single_photon_sigma_rad": sigma, "emission_fraction": frac,
                           "tiles": [{"id": "t", "x_range_mm": [-100, 100], "y_range_mm": [-100, 100], "index": index}]}],
            "optics": {"kind": "proximity", "detection_plane_z_mm": z_det, "gap_index": gap_index},
            "pixels": {"grid": {"nx": nx, "ny": ny, "pitch_mm": pitch, "size_mm": size,
                                "x0_mm": -(nx - 1) * pitch / 2, "y0_mm": -(ny - 1) * pitch / 2},
                       "efficiency": efficiency, "background_per_pixel": background, "subdivisions": 2},
            "events": []}


def poisson(rng, lam):
    limit, k, prod = math.exp(-lam), 0, 1.0
    while True:
        prod *= rng.random()
        if prod < limit:
            return k
        k += 1


def generate(doc, tracks, seed, sigma_gen=0.006, background=None):
    """Seeded events, one track each: (species, p, x, y, tx, ty); uniform emission depth, Gaussian angle spread,
    forward ray trace, pixel efficiency, random background hits. Returns the event list."""
    rng = random.Random(seed)
    rad = doc["radiators"][0]
    g = doc["pixels"]["grid"]
    tile = rad["tiles"][0]["index"]
    n = tile if not isinstance(tile, dict) else tile["value"]
    n_gap = doc["optics"].get("gap_index", 1.0)
    z0, thick = rad["z_entry_mm"], rad["thickness_mm"]
    z_exit, z_det = z0 + thick, doc["optics"]["detection_plane_z_mm"]
    eff = doc["pixels"].get("efficiency", 1.0)
    bkg = doc["pixels"].get("background_per_pixel", 0.0) if background is None else background
    events = []
    for k, (sp, p, x, y, tx, ty) in enumerate(tracks):
        t = norm([tx, ty, 1.0])
        e1, e2 = basis(t)
        beta = p / math.sqrt(p * p + MASS[sp] ** 2)
        hits = {}
        if n * beta > 1:
            th0 = math.acos(1 / (n * beta))
            for _ in range(poisson(rng, rad["photons_per_mm"] * thick / t[2] * math.sin(th0) ** 2)):
                depth = rng.random() * thick
                e = [x + t[0] / t[2] * depth, y + t[1] / t[2] * depth, z0 + depth]
                u = photon(t, e1, e2, rng.gauss(th0, sigma_gen), rng.random() * 2 * math.pi)
                land = forward_proximity(e, u, z_exit, z_det, n, n_gap)
                if land is None:
                    continue
                ix, iy = round((land[0] - g["x0_mm"]) / g["pitch_mm"]), round((land[1] - g["y0_mm"]) / g["pitch_mm"])
                if not (0 <= ix < g["nx"] and 0 <= iy < g["ny"]):
                    continue
                if abs(land[0] - g["x0_mm"] - ix * g["pitch_mm"]) > g["size_mm"] / 2 or \
                        abs(land[1] - g["y0_mm"] - iy * g["pitch_mm"]) > g["size_mm"] / 2:
                    continue
                if rng.random() < eff:
                    pid = str(iy * g["nx"] + ix)
                    hits[pid] = hits.get(pid, 0) + 1
        for pid in range(g["nx"] * g["ny"]):
            if rng.random() < bkg:
                hits[str(pid)] = hits.get(str(pid), 0) + 1
        events.append({"id": k, "hits": [{"pixel": pid, "photoelectrons": v} for pid, v in sorted(hits.items())],
                       "tracks": [{"id": 0, "position_mm": [x, y, z0], "direction": [tx, ty, 1.0], "momentum_gev": p,
                                   "true_species": sp}]})
    return events


def ring_pixels(doc, track, theta, count=24):
    """Pixel ids crossed by the ring of a photon at theta from the mean emission point (forward trace here)."""
    rad = doc["radiators"][0]
    g = doc["pixels"]["grid"]
    t = norm(track["direction"])
    e1, e2 = basis(t)
    z_e = rad["z_entry_mm"] + rad.get("emission_fraction", 0.5) * rad["thickness_mm"]
    lam = (z_e - track["position_mm"][2]) / t[2]
    e = [track["position_mm"][i] + lam * t[i] for i in range(3)]
    tile = rad["tiles"][0]["index"]
    out = []
    for j in range(count):
        land = forward_proximity(e, photon(t, e1, e2, theta, 2 * math.pi * j / count), rad["z_entry_mm"] + rad["thickness_mm"],
                                 doc["optics"]["detection_plane_z_mm"], tile, doc["optics"].get("gap_index", 1.0))
        ix, iy = round((land[0] - g["x0_mm"]) / g["pitch_mm"]), round((land[1] - g["y0_mm"]) / g["pitch_mm"])
        if 0 <= ix < g["nx"] and 0 <= iy < g["ny"]:
            pid = str(iy * g["nx"] + ix)
            if pid not in out:
                out.append(pid)
    return out


class Work(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.dir = self.scratch.name


class PerHitAngles(Work):
    def test_proximity_angles_match_an_inverted_forward_trace(self):
        for n, frac, tx, ty in ((1.03, 0.5, 0.0, 0.0), (1.05, 0.2, 0.08, -0.05), (1.33, 0.9, -0.1, 0.12)):
            with self.subTest(n=n, frac=frac):
                doc = proximity_input(index=n, frac=frac, z_det=120.0, grid=(24, 24, 6.0, 5.0))
                track = {"id": 0, "position_mm": [3.0, -2.0, 0.0], "direction": [tx, ty, 1.0], "momentum_gev": 5.0}
                hits = ["5", "77", "130", "250", "301", "411", "555"]
                doc["events"] = [{"id": 0, "hits": [{"pixel": h} for h in hits], "tracks": [track]}]
                code, out = run(["reconstruct"], self.dir, doc)
                self.assertEqual(code, 0, out.get("error"))
                block = out["events"][0]["tracks"][0]["radiators"][0]
                t = norm(track["direction"])
                z_e = frac * 10.0
                lam = (z_e - 0.0) / t[2]
                e = [3.0 + lam * t[0], -2.0 + lam * t[1], z_e]
                g = doc["pixels"]["grid"]
                checked = 0
                for row in block["hits"]:
                    pid = int(row["pixel"])
                    target = (g["x0_mm"] + (pid % 24) * 6.0, g["y0_mm"] + (pid // 24) * 6.0)
                    if row["theta_rad"] is None:
                        continue
                    want = invert_proximity(e, t, target, 10.0, 120.0, n, 1.0)
                    self.assertAlmostEqual(row["theta_rad"], want, delta=1e-7)
                    checked += 1
                self.assertGreaterEqual(checked, 5)

    def test_spherical_mirror_angles_match_the_vector_law_of_reflection(self):
        centre, radius = [20.0, -10.0, 100.0], 2000.0
        doc = proximity_input(index=1.0014, thickness=1600.0, grid=(1, 1, 1.0, 1.0))
        doc["radiators"][0]["z_entry_mm"] = 200.0
        doc["radiators"][0]["tiles"][0]["x_range_mm"] = [-500, 500]
        doc["radiators"][0]["tiles"][0]["y_range_mm"] = [-500, 500]
        points = [(50.0, 0.0), (0.0, -40.0), (-35.0, 35.0), (60.0, 25.0), (-20.0, -70.0)]
        doc["pixels"] = {"list": [{"id": str(i), "x_mm": x, "y_mm": y, "size_mm": 2.0} for i, (x, y) in enumerate(points)],
                         "subdivisions": 1}
        doc["optics"] = {"kind": "spherical-mirror", "centre_mm": centre, "radius_mm": radius, "detection_plane_z_mm": 1100.0}
        track = {"id": 0, "position_mm": [5.0, 3.0, 0.0], "direction": [0.01, -0.02, 1.0], "momentum_gev": 20.0}
        doc["events"] = [{"id": 0, "hits": [{"pixel": str(i)} for i in range(len(points))], "tracks": [track]}]
        code, out = run(["reconstruct"], self.dir, doc)
        self.assertEqual(code, 0, out.get("error"))
        t = norm(track["direction"])
        lam = (1000.0 - 0.0) / t[2]
        e = [5.0 + lam * t[0], 3.0 + lam * t[1], 1000.0]
        rows = out["events"][0]["tracks"][0]["radiators"][0]["hits"]
        self.assertEqual(len(rows), len(points))
        for row in rows:
            x, y = points[int(row["pixel"])]
            s = reflect_point(e, [x, y, 1100.0], centre, radius)
            u = norm([s[i] - e[i] for i in range(3)])
            want = math.acos(sum(u[i] * t[i] for i in range(3)))
            self.assertAlmostEqual(row["theta_rad"], want, delta=1e-7)


class Likelihood(Work):
    def event_doc(self, extra_hits=(), dead=()):
        doc = proximity_input(grid=(12, 12, 10.0, 9.0), background=0.01)
        doc["report_pixel_expectations"] = True
        doc["pixels"]["dead"] = list(dead)
        doc["events"] = generate(doc, [("pi", 3.0, 0.0, 0.0, 0.0, 0.0)], seed=3)
        doc["events"][0]["hits"] += [{"pixel": h} for h in extra_hits]
        return doc

    def exhaustive(self, expect, hits):
        acc = 0.0
        for pid, n in expect.items():
            acc += math.log(1 - math.exp(-n)) if pid in hits else -n
        return acc

    def test_binary_pixel_likelihood_is_the_exhaustive_product(self):
        code, out = run(["reconstruct"], self.dir, self.event_doc())
        self.assertEqual(code, 0, out.get("error"))
        track = out["events"][0]["tracks"][0]
        hits = {h["pixel"] for h in self.event_doc()["events"][0]["hits"]}
        self.assertEqual(len(track["pixel_expectations"]["pi"]), 144)
        for h, expect in track["pixel_expectations"].items():
            want = self.exhaustive(expect, hits)
            self.assertAlmostEqual(track["ln_likelihood"][h], want, delta=1e-9 * abs(want))

    def test_a_dead_pixel_is_excluded_not_counted_unhit(self):
        code, live = run(["reconstruct"], self.dir, self.event_doc())
        self.assertEqual(code, 0)
        track = live["events"][0]["tracks"][0]
        hits = {h["pixel"] for h in self.event_doc()["events"][0]["hits"]}
        unhit = sorted((p for p in track["pixel_expectations"]["pi"] if p not in hits),
                       key=lambda p: -track["pixel_expectations"]["pi"][p])[0]
        code, dead = run(["reconstruct"], self.dir, self.event_doc(dead=[unhit]))
        self.assertEqual(code, 0)
        dtrack = dead["events"][0]["tracks"][0]
        self.assertNotIn(unhit, dtrack["pixel_expectations"]["pi"])
        for h in track["ln_likelihood"]:
            want = track["ln_likelihood"][h] + track["pixel_expectations"][h][unhit]
            self.assertAlmostEqual(dtrack["ln_likelihood"][h], want, delta=1e-9 * abs(want))
        code, extra = run(["reconstruct"], self.dir, self.event_doc(extra_hits=[unhit], dead=[unhit]))
        self.assertEqual(code, 0)
        self.assertEqual(extra["events"][0]["tracks"][0]["ln_likelihood"], dtrack["ln_likelihood"])
        self.assertEqual(extra["hit_counters"]["on_dead_pixels"], 1)

    def test_delta_ln_likelihood_convention(self):
        for ref in ("pi", "K"):
            doc = self.event_doc()
            doc["reference_hypothesis"] = ref
            code, out = run(["reconstruct"], self.dir, doc)
            self.assertEqual(code, 0)
            track = out["events"][0]["tracks"][0]
            self.assertEqual(track["reference_hypothesis"], ref)
            for h, v in track["ln_likelihood"].items():
                self.assertAlmostEqual(track["delta_ln_likelihood"][h], v - track["ln_likelihood"][ref], delta=1e-9)
            self.assertEqual(track["delta_ln_likelihood"][ref], 0.0)

    def test_expected_signal_sums_to_the_yield(self):
        n, p, thick, n0 = 1.03, 10.0, 10.0, 8.0
        theta = math.acos(1 / (n * p / math.sqrt(p * p + MASS["pi"] ** 2)))
        for absorption in (None, 30.0):
            with self.subTest(absorption=absorption):
                doc = proximity_input(index=n, thickness=thick, z_det=100.0, grid=(100, 100, 1.5, 1.5), background=0.0,
                                      hyps=("pi",), n0=n0, efficiency=1.0)
                if absorption:
                    doc["radiators"][0]["absorption_length_mm"] = absorption
                doc["events"] = [{"id": 0, "hits": [], "tracks": [{"id": 0, "position_mm": [0, 0, 0], "direction": [0, 0, 1],
                                                                   "momentum_gev": p}]}]
                code, out = run(["reconstruct"], self.dir, doc)
                self.assertEqual(code, 0, out.get("error"))
                want = n0 * thick * math.sin(theta) ** 2
                if absorption:
                    want *= math.exp(-(thick / 2) / (absorption * math.cos(theta)))
                got = out["events"][0]["tracks"][0]["expected"]["pi"]["signal"]
                self.assertAlmostEqual(got / want, 1.0, delta=2e-2)


class VelocityAndCharge(Work):
    def test_velocity_maximum_matches_a_dense_scan(self):
        doc = proximity_input(grid=(16, 16, 8.0, 7.0), background=0.004)
        doc["velocity"] = {"background_fraction": 0.2}
        doc["events"] = generate(doc, [("p", 8.0, 1.0, -1.0, 0.02, 0.0)], seed=9)
        code, out = run(["reconstruct"], self.dir, doc)
        self.assertEqual(code, 0, out.get("error"))
        block = out["events"][0]["tracks"][0]["radiators"][0]
        weights = {h["pixel"]: h["photoelectrons"] for h in doc["events"][0]["hits"]}
        sigma, b = 0.012, 0.2
        theta_max = math.acos(1 / 1.05)
        width = theta_max + 5 * sigma
        used = [(r["theta_rad"], weights[r["pixel"]]) for r in block["hits"]
                if r["theta_rad"] is not None and 0 <= r["theta_rad"] <= width]
        self.assertGreater(len(used), 3)

        def lnl(th):
            return sum(w * math.log((1 - b) * math.exp(-0.5 * ((x - th) / sigma) ** 2) / (sigma * math.sqrt(2 * math.pi))
                                    + b / width) for x, w in used)

        grid = [k * 1e-6 for k in range(1, int(theta_max / 1e-6) + 1)]
        coarse = max(grid[::1000], key=lnl)
        fine = max((x for x in grid if abs(x - coarse) < 2e-3), key=lnl)
        self.assertAlmostEqual(block["theta_c_rad"], fine, delta=2e-6)
        self.assertAlmostEqual(block["beta"], 1 / (1.05 * math.cos(block["theta_c_rad"])), delta=1e-12)

    def test_z_squared_is_the_yield_ratio(self):
        doc = proximity_input()
        doc["events"] = generate(doc, [("pi", 4.0, 0.0, 0.0, 0.0, 0.0)], seed=5)
        code, out = run(["reconstruct"], self.dir, doc)
        self.assertEqual(code, 0)
        b = out["events"][0]["tracks"][0]["radiators"][0]
        denom = 10.0 * b["path_length_mm"] * math.sin(b["theta_c_rad"]) ** 2 * b["eps_tot"]
        self.assertAlmostEqual(b["z_squared"], (b["observed_photoelectrons"] - b["background_estimate"]) / denom, delta=1e-12)


class Statuses(Work):
    def test_track_statuses(self):
        doc = proximity_input(hyps=("K", "p"))
        theta_k = math.acos(1 / (1.05 * 5.0 / math.sqrt(25 + MASS["K"] ** 2)))
        straight = {"position_mm": [0, 0, 0], "direction": [0, 0, 1]}
        ring = ring_pixels(doc, {**straight}, theta_k)
        doc["events"] = [
            {"id": "ok", "hits": [{"pixel": p} for p in ring], "tracks": [{"id": 0, **straight, "momentum_gev": 5.0}]},
            {"id": "below", "hits": [{"pixel": p} for p in ring], "tracks": [{"id": 0, **straight, "momentum_gev": 0.3}]},
            {"id": "noring", "hits": [], "tracks": [{"id": 0, **straight, "momentum_gev": 5.0}]},
            {"id": "overlap", "hits": [{"pixel": p} for p in ring],
             "tracks": [{"id": 0, **straight, "momentum_gev": 5.0}, {"id": 1, **straight, "momentum_gev": 5.0}]},
            {"id": "outside", "hits": [], "tracks": [{"id": 0, "position_mm": [150.0, 0, 0], "direction": [0, 0, 1],
                                                       "momentum_gev": 5.0}]}]
        code, out = run(["reconstruct"], self.dir, doc)
        self.assertEqual(code, 0, out.get("error"))
        got = {ev["id"]: [t["status"] for t in ev["tracks"]] for ev in out["events"]}
        self.assertEqual(got, {"ok": ["ok"], "below": ["below-threshold"], "noring": ["no-ring"],
                               "overlap": ["overlap", "overlap"], "outside": ["out-of-acceptance"]})
        self.assertEqual(out["status_label"], "synthetic")


class Cli(Work):
    def test_the_shipped_example_runs(self):
        code, out = run(["reconstruct", "--input", EXAMPLE])
        self.assertEqual(code, 0, out.get("error"))
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["status_label"], "synthetic")
        self.assertTrue(out["not_observed"])
        self.assertEqual(out["track_status_counts"].get("out-of-acceptance"), 1)

    def test_invalid_inputs_are_rejected(self):
        code, out = run(["reconstruct", "--input", Path(self.dir) / "missing.json"])
        self.assertEqual((code, out["status"]), (2, "rejected"))
        code, out = run(["reconstruct"], self.dir, {"format": "other"})
        self.assertEqual((code, out["status"]), (2, "rejected"))
        doc = proximity_input()
        doc["radiators"][0]["thickness_mm"] = float("nan")
        doc["events"] = [{"id": 0, "hits": [], "tracks": [{"id": 0, "position_mm": [0, 0, 0], "direction": [0, 0, 1],
                                                           "momentum_gev": 1.0}]}]
        path = Path(self.dir) / "nan.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        code, out = run(["reconstruct", "--input", path])
        self.assertEqual((code, out["status"]), (2, "rejected"))
        code, out = run(["reconstruct", "--input", EXAMPLE, "--status", "observed"])
        self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_the_default_label_is_unvalidated(self):
        doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        del doc["status_label"]
        code, out = run(["reconstruct"], self.dir, doc)
        self.assertEqual((code, out["status_label"]), (0, "unvalidated"))


if __name__ == "__main__":
    unittest.main()
