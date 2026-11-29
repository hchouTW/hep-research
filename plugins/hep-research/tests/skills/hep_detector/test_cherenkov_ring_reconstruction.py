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
- track covariance: its direction_rad2 part widens the per-photon width to hypot(sigma, sqrt((C_11 + C_22) / 2))
  (that value computed here, and checked against a numerical azimuth average), the same likelihood as that width
  given as direction_sigma_rad; a non-symmetric, non-PSD or non-object covariance, or both given, is exit 2;
- yield: on a fine grid with unit efficiency the expected signal sums to N_0 L sin^2 theta_h (PDG RPP 2026
  eqs. 35.6-35.8, p. 19, with z = 1), to 2e-2; with an absorption length, times exp(-h / (Lambda cos alpha)), to 2e-2;
- pixel integration: for a track along z, the per-pixel expectations (8 x 8 sub-cells) equal a theta quadrature
  written here of the forward map r(theta) times the exact arc fraction of each circle inside the pixel, to 1 % of the
  largest pixel signal, and Delta ln L(K - pi), Delta ln L(p - pi) agree to 0.1 (a Jacobian taken only at the pixel
  centre misses by 0.3); negative control: the quadrature at an index off by 0.002 is outside that tolerance;
- default subdivision ("auto", per pixel m with a sub-cell of at most 0.25 sigma): Delta ln L(K - pi) and (p - pi)
  agree with that quadrature to 0.1 on a wide ring (sigma 18 mrad, 7 mm pixels), a narrow one (8 mrad, 9 mm) and
  an event with 17 hits, many in the kaon ring's tail (Delta ln L(K) ~ -32); negative controls: a fixed m = 3
  misses by more than 0.1 (and the output warns about it); the m used per pixel equals min(16, max(3,
  ceil(span / (sigma / 4)))) recomputed here from the forward map, with pixels at the cap of 16 and between;
  invalid subdivisions (0, 9, 2.5, "fine", true, -1, null) are exit 2 with a JSON error; the coarse-subdivision
  warning is given at m = 3 on the wide ring (sub-cells 0.6-0.8 sigma) and not at m = 8, is given by "auto" at its
  cap of 16 on a 3 mrad ring, and not on the shipped example; one pixel sized here to span 0.6 sigma at m = 1 warns
  (one row is enough) and one of 0.45 sigma does not; a mirror pixel whose quarter-pixel point is outside the sphere
  (span unknown) warns, with m = 16 under "auto", and the same pixel 1 mm further in does not;
- velocity fit: the maximum agrees with a dense scan (step 1e-6 rad) of the mixture written here, to 2e-6 rad;
- Z^2 equals (N_pe - B) / (N_0 L sin^2 theta_c eps_tot) of the reported terms, to 1e-12;
- statuses ok, below-threshold, no-ring, overlap and out-of-acceptance on constructed tracks;
- negative controls: a missing file, a wrong format and a non-finite number are exit 2 with a JSON status; an
  upgrading --status on a synthetic input is refused.
All inputs are SYNTHETIC and outputs carry status_label synthetic (input label) or unvalidated: no qualifying RICH
dataset exists in the benchmarks.
"""
import copy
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
MASS = {"e": 0.00051099895, "mu": 0.1056583755, "pi": 0.13957039, "K": 0.493677, "p": 0.93827208816,
        "Z2": 3.7273794118}
CHARGE = {"Z2": 2}  # a helium-4-like nucleus, given to the tool as a {name, mass_gev, charge} hypothesis
Z2_HYPOTHESIS = {"name": "Z2", "mass_gev": MASS["Z2"], "charge": 2}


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
            yield_z1 = rad["photons_per_mm"] * thick / t[2] * math.sin(th0) ** 2
            for _ in range(poisson(rng, CHARGE.get(sp, 1) ** 2 * yield_z1)):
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


def arc_fraction(r, x1, x2, y1, y2):
    """Fraction of the circle of radius r about the origin inside the rectangle [x1, x2] x [y1, y2] (exact)."""
    cuts = [0.0, 2 * math.pi]
    for v in (x1, x2):
        if abs(v) < r:
            a = math.acos(v / r)
            cuts += [a, 2 * math.pi - a]
    for v in (y1, y2):
        if abs(v) < r:
            a = math.asin(v / r)
            cuts += [a % (2 * math.pi), math.pi - a]
    cuts.sort()
    inside = 0.0
    for a, b in zip(cuts, cuts[1:]):
        m = 0.5 * (a + b)
        if x1 <= r * math.cos(m) <= x2 and y1 <= r * math.sin(m) <= y2:
            inside += b - a
    return inside / (2 * math.pi)


def ring_quadrature(n, h1, h2, n0_l, sigma, eff, bkg, p, mass, doc, nodes=3000):
    """Per-pixel expectation b + eff N_gamma int G(theta - theta_h) f_i(r(theta)) dtheta for a track along z through
    the origin: r(theta) = h1 tan(theta) + h2 tan(theta') with n sin(theta) = sin(theta') (forward map), f_i the exact
    arc fraction of that circle inside pixel i; midpoint rule in theta over +- 7 sigma."""
    g = doc["pixels"]["grid"]
    out = {}
    beta = p / math.hypot(p, mass)
    th_h = math.acos(1 / (n * beta))
    n_gamma = n0_l * math.sin(th_h) ** 2
    a, b = max(0.0, th_h - 7 * sigma), min(math.asin(1 / n) - 1e-9, th_h + 7 * sigma)
    step = (b - a) / nodes
    boxes = {}
    for iy in range(g["ny"]):
        for ix in range(g["nx"]):
            cx, cy = g["x0_mm"] + ix * g["pitch_mm"], g["y0_mm"] + iy * g["pitch_mm"]
            boxes[str(iy * g["nx"] + ix)] = (cx - g["size_mm"] / 2, cx + g["size_mm"] / 2, cy - g["size_mm"] / 2,
                                             cy + g["size_mm"] / 2)
            out[str(iy * g["nx"] + ix)] = bkg
    for k in range(nodes):
        th = a + (k + 0.5) * step
        s2 = n * math.sin(th)
        r = h1 * math.tan(th) + h2 * s2 / math.sqrt(1 - s2 * s2)
        w = eff * n_gamma * math.exp(-0.5 * ((th - th_h) / sigma) ** 2) / (sigma * math.sqrt(2 * math.pi)) * step
        for pid, (x1, x2, y1, y2) in boxes.items():
            near = math.hypot(max(x1, 0.0, -x2), max(y1, 0.0, -y2))
            far = math.hypot(max(abs(x1), abs(x2)), max(abs(y1), abs(y2)))
            if near <= r <= far:
                out[pid] += w * arc_fraction(r, x1, x2, y1, y2)
    return out


def binary_ln_l_here(expect, hits):
    return -sum(expect.values()) + sum(expect[h] + math.log(-math.expm1(-expect[h])) for h in hits)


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

    def test_pixel_expectations_and_delta_ln_likelihood_match_an_independent_quadrature(self):
        n, thick, z_det, n0, sigma, eff, bkg, p = 1.05, 20.0, 160.0, 12.0, 0.018, 0.8, 0.002, 3.0
        hits = ["114", "130", "143", "146", "27", "60", "61", "77", "82", "173", "196"]
        doc = proximity_input(index=n, thickness=thick, z_det=z_det, grid=(16, 16, 8.0, 7.0), background=bkg,
                              hyps=("pi", "K", "p"), sigma=sigma, n0=n0, efficiency=eff)
        doc["pixels"]["subdivisions"] = 8
        doc["report_pixel_expectations"] = True
        doc["events"] = [{"id": 0, "hits": [{"pixel": h} for h in hits],
                          "tracks": [{"id": 0, "position_mm": [0, 0, 0], "direction": [0, 0, 1], "momentum_gev": p}]}]
        code, out = run(["reconstruct"], self.dir, doc)
        self.assertEqual(code, 0, out.get("error"))
        trk = out["events"][0]["tracks"][0]
        mine = {h: ring_quadrature(n, thick / 2, z_det - thick, n0 * thick, sigma, eff, bkg, p, MASS[h], doc)
                for h in ("pi", "K", "p")}
        for h, want in mine.items():
            top = max(want.values()) - bkg
            worst = max(abs(trk["pixel_expectations"][h][k] - want[k]) for k in want)
            self.assertLess(worst, 0.01 * top, h)  # 1 % of the largest pixel signal, fixed before the first run
        lnl = {h: binary_ln_l_here(want, hits) for h, want in mine.items()}
        for h in ("K", "p"):
            self.assertAlmostEqual(trk["delta_ln_likelihood"][h], lnl[h] - lnl["pi"], delta=0.1)
        # negative control: the same quadrature at an index off by 0.002 is outside that tolerance
        off = {h: ring_quadrature(n + 0.002, thick / 2, z_det - thick, n0 * thick, sigma, eff, bkg, p, MASS[h], doc)
               for h in ("pi", "K")}
        moved = binary_ln_l_here(off["K"], hits) - binary_ln_l_here(off["pi"], hits)
        self.assertGreater(abs(trk["delta_ln_likelihood"]["K"] - moved), 0.1)

    GEOMETRIES = {  # (index, thickness, z_det, N_0, sigma, efficiency, background, p, (nx, ny, pitch, size), hits)
        "wide": (1.05, 20.0, 160.0, 12.0, 0.018, 0.8, 0.002, 3.0, (16, 16, 8.0, 7.0),
                 ["114", "130", "143", "146", "27", "60", "61", "77", "82", "173", "196"]),
        "narrow": (1.03, 30.0, 200.0, 10.0, 0.008, 0.7, 0.001, 4.0, (14, 14, 10.0, 9.0),
                   ["95", "100", "160", "35", "136", "59", "51"])}

    def geometry_run(self, name, subdivisions=None):
        n, thick, z_det, n0, sigma, eff, bkg, p, grid, hits = self.GEOMETRIES[name]
        doc = proximity_input(index=n, thickness=thick, z_det=z_det, grid=grid, background=bkg,
                              hyps=("pi", "K", "p"), sigma=sigma, n0=n0, efficiency=eff)
        if subdivisions is None:
            del doc["pixels"]["subdivisions"]
        else:
            doc["pixels"]["subdivisions"] = subdivisions
        doc["events"] = [{"id": 0, "hits": [{"pixel": h} for h in hits],
                          "tracks": [{"id": 0, "position_mm": [0, 0, 0], "direction": [0, 0, 1], "momentum_gev": p}]}]
        code, out = run(["reconstruct"], self.dir, doc, name=f"geom_{name}_{subdivisions}.json")
        self.assertEqual(code, 0, out.get("error"))
        lnl = {h: binary_ln_l_here(ring_quadrature(n, thick / 2, z_det - thick, n0 * thick, sigma, eff, bkg, p,
                                                   MASS[h], doc), hits) for h in ("pi", "K", "p")}
        return out, {h: lnl[h] - lnl["pi"] for h in ("K", "p")}

    def test_the_default_subdivision_meets_the_quadrature_on_a_wide_and_a_narrow_ring(self):
        for name in self.GEOMETRIES:
            with self.subTest(geometry=name):
                out, want = self.geometry_run(name)
                trk = out["events"][0]["tracks"][0]
                for h in ("K", "p"):
                    self.assertAlmostEqual(trk["delta_ln_likelihood"][h], want[h], delta=0.1)
                self.assertFalse(any("subdivisions" in w for w in out["warnings"]))

    def test_the_default_meets_the_quadrature_on_an_event_with_many_tail_hits(self):
        # 17 hits drawn from the pion ring of the wide geometry, many in the kaon ring's tail (Delta ln L(K) ~ -32)
        tail = ["60", "66", "93", "97", "98", "110", "141", "162", "196", "204", "215", "218", "219", "229", "232",
                "233", "234"]
        self.GEOMETRIES = dict(self.GEOMETRIES, tail=self.GEOMETRIES["wide"][:9] + (tail,))
        out, want = self.geometry_run("tail")
        trk = out["events"][0]["tracks"][0]
        self.assertLess(want["K"], -25)
        for h in ("K", "p"):
            self.assertAlmostEqual(trk["delta_ln_likelihood"][h], want[h], delta=0.1)
        out3, _ = self.geometry_run("tail", subdivisions=3)  # negative control: m = 3 misses by more than 0.1
        self.assertGreater(max(abs(out3["events"][0]["tracks"][0]["delta_ln_likelihood"][h] - want[h])
                               for h in ("K", "p")), 0.1)

    def test_auto_takes_the_ceiling_of_the_span_over_a_quarter_sigma_capped_at_16(self):
        # the rule recomputed here from the forward map r(theta): m = min(16, max(3, ceil(|dtheta/dr| size / (sigma/4))))
        for n, thick, z_det, sigma, grid in ((1.05, 20.0, 160.0, 0.018, (16, 16, 8.0, 7.0)),
                                             (1.03, 20.0, 180.0, 0.003, (16, 16, 8.0, 7.5))):
            with self.subTest(sigma=sigma):
                doc = proximity_input(index=n, thickness=thick, z_det=z_det, grid=grid, background=0.001,
                                      hyps=("pi", "K"), sigma=sigma)
                del doc["pixels"]["subdivisions"]
                doc["report_pixel_expectations"] = True
                doc["events"] = [{"id": 0, "hits": [], "tracks": [{"id": 0, "position_mm": [0, 0, 0],
                                                                  "direction": [0, 0, 1], "momentum_gev": 5.0}]}]
                code, out = run(["reconstruct"], self.dir, doc, name=f"auto_m_{sigma:g}.json")
                self.assertEqual(code, 0, out.get("error"))
                used = out["events"][0]["tracks"][0]["radiators"][0]["pixel_subdivisions"]
                h1, h2, g = thick / 2, z_det - thick, doc["pixels"]["grid"]

                def radius(th):
                    s2 = n * math.sin(th)
                    return h1 * math.tan(th) + h2 * s2 / math.sqrt(1 - s2 * s2)

                checked, capped, inner = 0, 0, 0
                for pid, m in used.items():
                    iy, ix = divmod(int(pid), g["nx"])
                    r = math.hypot(g["x0_mm"] + ix * g["pitch_mm"], g["y0_mm"] + iy * g["pitch_mm"])
                    lo, hi = 0.0, math.asin(1 / n) - 1e-9
                    for _ in range(80):
                        mid = 0.5 * (lo + hi)
                        lo, hi = (mid, hi) if radius(mid) < r else (lo, mid)
                    th = 0.5 * (lo + hi)
                    ratio = g["size_mm"] / ((radius(th + 1e-7) - radius(th - 1e-7)) / 2e-7) / (0.25 * sigma)
                    if abs(ratio - round(ratio)) < 0.05:
                        continue  # too close to an integer for a recomputation by another difference scheme
                    self.assertEqual(m, min(16, max(3, math.ceil(ratio))), (pid, ratio))
                    checked += 1
                    capped += m == 16
                    inner += 3 < m < 16
                self.assertGreater(checked, 100)
                self.assertGreater(capped if sigma < 0.01 else inner, 50)

    def test_the_coarse_subdivision_warning_threshold_is_half_a_sigma(self):
        # wide ring (sigma 18 mrad, 7 mm pixels): a sub-cell spans about 0.6-0.8 sigma at m = 3, below 0.4 at m = 8;
        # spans recomputed here from the forward map, as in the test of the auto rule
        n, thick, z_det, sigma, size = 1.05, 20.0, 160.0, 0.018, 7.0
        h1, h2 = thick / 2, z_det - thick

        def radius(th):
            s2 = n * math.sin(th)
            return h1 * math.tan(th) + h2 * s2 / math.sqrt(1 - s2 * s2)

        th_pi = math.acos(1 / (n * 3.0 / math.hypot(3.0, MASS["pi"])))
        span = size / ((radius(th_pi + 1e-7) - radius(th_pi - 1e-7)) / 2e-7) / sigma  # at the pion ring
        self.assertTrue(0.5 < span / 3 < 1.0 and span / 8 < 0.5, span)  # the band that a threshold of 1 would miss
        for m, warned in ((3, True), (8, False)):
            with self.subTest(m=m):
                out, _ = self.geometry_run("wide", subdivisions=m)
                self.assertEqual(any(f"pixels.subdivisions {m}:" in w for w in out["warnings"]), warned)

    def test_auto_at_its_cap_warns_when_a_sub_cell_still_spans_half_a_sigma(self):
        # sigma 3 mrad on 7.5 mm pixels: m = 16 leaves sub-cells of about 0.9 sigma
        doc = proximity_input(index=1.03, thickness=20.0, z_det=180.0, grid=(16, 16, 8.0, 7.5), background=0.001,
                              hyps=("pi", "K"), sigma=0.003)
        del doc["pixels"]["subdivisions"]
        doc["events"] = [{"id": 0, "hits": [], "tracks": [{"id": 0, "position_mm": [0, 0, 0], "direction": [0, 0, 1],
                                                          "momentum_gev": 5.0}]}]
        code, out = run(["reconstruct"], self.dir, doc, name="auto_cap.json")
        self.assertEqual(code, 0, out.get("error"))
        self.assertTrue(any("pixels.subdivisions auto:" in w and "cap m = 16" in w for w in out["warnings"]),
                        out["warnings"])

    def test_invalid_subdivisions_are_rejected(self):
        for bad in (0, 9, 2.5, "fine", True, -1, None):
            with self.subTest(subdivisions=bad):
                doc = proximity_input()
                doc["pixels"]["subdivisions"] = bad
                doc["events"] = [{"id": 0, "hits": [], "tracks": [{"id": 0, "position_mm": [0, 0, 0],
                                                                  "direction": [0, 0, 1], "momentum_gev": 5.0}]}]
                code, out = run(["reconstruct"], self.dir, doc, name="bad_subdivisions.json")
                self.assertEqual((code, out["status"]), (2, "rejected"))
                self.assertIn("pixels.subdivisions", out["error"])

    def test_negative_control_a_coarse_fixed_subdivision_misses_and_is_warned_about(self):
        out, want = self.geometry_run("narrow", subdivisions=3)
        trk = out["events"][0]["tracks"][0]
        self.assertGreater(abs(trk["delta_ln_likelihood"]["K"] - want["K"]), 0.1)  # the midpoint error at m = 3
        self.assertTrue(any("pixels.subdivisions 3" in w for w in out["warnings"]))

    def test_one_pixel_whose_sub_cell_spans_between_half_and_seven_tenths_sigma_warns(self):
        # G-RING-ECAL-MINOR (mutants Y03, Y06): one pixel on the pion ring of the wide geometry, m = 1, its size set
        # here from the forward map r(theta) so that the pixel spans 0.6 sigma (warned: the threshold is half a sigma,
        # not 0.7) or 0.45 sigma (not warned: the negative control); one coarse row is enough for the warning
        n, thick, z_det, sigma, p = 1.05, 20.0, 160.0, 0.018, 3.0
        h1, h2 = thick / 2, z_det - thick

        def radius(th):
            s2 = n * math.sin(th)
            return h1 * math.tan(th) + h2 * s2 / math.sqrt(1 - s2 * s2)

        th_pi = math.acos(1 / (n * p / math.hypot(p, MASS["pi"])))
        r = radius(th_pi)
        dr_dtheta = (radius(th_pi + 1e-7) - radius(th_pi - 1e-7)) / 2e-7
        for span, warned in ((0.6, True), (0.45, False)):
            with self.subTest(span_sigma=span):
                doc = proximity_input(index=n, thickness=thick, z_det=z_det, hyps=("pi", "K"), sigma=sigma)
                doc["pixels"] = {"list": [{"id": "a", "x_mm": r, "y_mm": 0.0, "size_mm": span * sigma * dr_dtheta}],
                                 "subdivisions": 1}
                doc["report_pixel_expectations"] = True
                doc["events"] = [{"id": 0, "hits": [], "tracks": [{"id": 0, "position_mm": [0, 0, 0],
                                                                  "direction": [0, 0, 1], "momentum_gev": p}]}]
                code, out = run(["reconstruct"], self.dir, doc, name=f"span_{span:g}.json")
                self.assertEqual(code, 0, out.get("error"))
                self.assertEqual(out["events"][0]["tracks"][0]["radiators"][0]["pixel_subdivisions"], {"a": 1})
                coarse = [w for w in out["warnings"] if w.startswith("pixels.subdivisions 1: a sub-cell spans")]
                self.assertEqual(len(coarse), 1 if warned else 0, out["warnings"])
                if warned:
                    self.assertIn("on 1 pixel table row(s)", coarse[0])

    def test_a_pixel_whose_span_cannot_be_computed_is_warned_about(self):
        # G-RING-ECAL-MINOR (mutant Y07): a mirror pixel 0.2 mm inside the circle where the detection plane leaves the
        # sphere (2 mm pixel: the point a quarter pixel outwards is outside the sphere, so not reached): its span is
        # unknown; "auto" uses m = 16 there and a fixed m is kept, and both warn. Negative control: the same pixel
        # 1 mm inside (every quarter-pixel point reached) gives no such warning
        centre, radius = [20.0, -10.0, 100.0], 2000.0
        edge = math.sqrt(radius ** 2 - (1100.0 - centre[2]) ** 2)  # radius of the plane's circle inside the sphere
        for inset, subdivisions in ((0.2, 1), (0.2, "auto"), (1.0, 1), (1.0, "auto")):
            with self.subTest(inset_mm=inset, subdivisions=subdivisions):
                doc = proximity_input(index=1.0014, thickness=1600.0, grid=(1, 1, 1.0, 1.0))
                doc["radiators"][0]["z_entry_mm"] = 200.0
                doc["radiators"][0]["tiles"][0]["x_range_mm"] = [-500, 500]
                doc["radiators"][0]["tiles"][0]["y_range_mm"] = [-500, 500]
                doc["pixels"] = {"list": [{"id": "edge", "x_mm": centre[0] + edge - inset, "y_mm": centre[1],
                                           "size_mm": 2.0},
                                          {"id": "ring", "x_mm": 50.0, "y_mm": 0.0, "size_mm": 2.0}]}
                if subdivisions != "auto":
                    doc["pixels"]["subdivisions"] = subdivisions
                doc["optics"] = {"kind": "spherical-mirror", "centre_mm": centre, "radius_mm": radius,
                                 "detection_plane_z_mm": 1100.0}
                doc["report_pixel_expectations"] = True
                doc["events"] = [{"id": 0, "hits": [], "tracks": [{"id": 0, "position_mm": [5.0, 3.0, 0.0],
                                                                  "direction": [0.01, -0.02, 1.0], "momentum_gev": 20.0}]}]
                code, out = run(["reconstruct"], self.dir, doc, name=f"edge_{inset:g}_{subdivisions}.json")
                self.assertEqual(code, 0, out.get("error"))
                used = out["events"][0]["tracks"][0]["radiators"][0]["pixel_subdivisions"]
                unknown = [w for w in out["warnings"] if "could not be computed" in w]
                if inset < 0.5:
                    self.assertEqual(used["edge"], 16 if subdivisions == "auto" else 1)
                    self.assertEqual(len(unknown), 1, out["warnings"])
                    self.assertTrue(unknown[0].startswith(f"pixels.subdivisions {subdivisions}:"), unknown[0])
                    self.assertIn("on 1 pixel table row(s)", unknown[0])
                else:
                    self.assertNotIn("edge", used)  # finite span, far outside the ring's reach
                    self.assertEqual(unknown, [], out["warnings"])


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
        self.assertEqual(out["warnings"], [])  # "auto" on the example: no coarse-subdivision warning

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



class YieldsAndConditions(Work):
    """Z^2 in the yield, pixel efficiency in the expectation and in eps_tot, per-tile transmission, the index slope."""

    def straight(self, p=10.0):
        return {"id": 0, "position_mm": [0, 0, 0], "direction": [0, 0, 1], "momentum_gev": p}

    def fine(self, hyps, efficiency=1.0, n=1.03, n0=8.0):
        return proximity_input(index=n, thickness=10.0, z_det=100.0, grid=(100, 100, 1.5, 1.5), background=0.0,
                               hyps=hyps, n0=n0, efficiency=efficiency)

    def test_the_yield_scales_with_z_squared_and_the_pixel_efficiency(self):
        n, thick, n0 = 1.03, 10.0, 8.0
        for hyp, z, p, eff in ((Z2_HYPOTHESIS, 2, 40.0, 1.0), (Z2_HYPOTHESIS, 2, 40.0, 0.6), ("pi", 1, 10.0, 0.6)):
            name = hyp if isinstance(hyp, str) else hyp["name"]
            with self.subTest(hypothesis=name, efficiency=eff):
                doc = self.fine([hyp], efficiency=eff)
                doc["reference_hypothesis"] = name
                doc["events"] = [{"id": 0, "hits": [], "tracks": [self.straight(p)]}]
                code, out = run(["reconstruct"], self.dir, doc)
                self.assertEqual(code, 0, out.get("error"))
                theta = math.acos(1 / (n * p / math.sqrt(p * p + MASS[name] ** 2)))
                want = z * z * eff * n0 * thick * math.sin(theta) ** 2
                got = out["events"][0]["tracks"][0]["expected"][name]["signal"]
                self.assertAlmostEqual(got / want, 1.0, delta=2e-2)

    def test_eps_tot_carries_the_pixel_efficiency(self):
        # eps_tot = detected fraction in +-3 sigma of theta_c: efficiency x (Phi(3) - Phi(-3)) on a fine grid
        for eff, efficiency_map in ((0.6, None), (1.0, 0.45)):
            with self.subTest(efficiency=eff, efficiency_map=efficiency_map):
                doc = self.fine(("pi",), efficiency=eff, n0=60.0)
                if efficiency_map is not None:
                    doc["pixels"]["efficiency_map"] = {str(i): efficiency_map for i in range(100 * 100)}
                doc["events"] = generate(doc, [("pi", 10.0, 0.0, 0.0, 0.0, 0.0)], seed=17, sigma_gen=0.012)
                code, out = run(["reconstruct"], self.dir, doc)
                self.assertEqual(code, 0, out.get("error"))
                block = out["events"][0]["tracks"][0]["radiators"][0]
                want = (efficiency_map if efficiency_map is not None else eff) * (2 * 0.5 * (1 + math.erf(3 / math.sqrt(2))) - 1)
                self.assertAlmostEqual(block["eps_tot"] / want, 1.0, delta=3e-2)

    def test_transmission_lengths_are_per_tile_with_the_radiator_as_fallback(self):
        n, p, thick, n0 = 1.03, 10.0, 10.0, 8.0
        theta = math.acos(1 / (n * p / math.sqrt(p * p + MASS["pi"] ** 2)))
        h = (thick / 2) / math.cos(theta)  # path from the mean emission point to the exit face
        cases = (("tile absorption replaces the radiator's", {"absorption_length_mm": 1000.0},
                  {"absorption_length_mm": 30.0}, 1 / 30.0),
                 ("radiator value as fallback", {"absorption_length_mm": 30.0}, {}, 1 / 30.0),
                 ("tile scattering added to the radiator absorption", {"absorption_length_mm": 30.0},
                  {"scattering_length_mm": 50.0}, 1 / 30.0 + 1 / 50.0))
        for label, radiator_keys, tile_keys, inverse in cases:
            with self.subTest(label):
                doc = self.fine(("pi",))
                doc["radiators"][0].update(radiator_keys)
                doc["radiators"][0]["tiles"][0].update(tile_keys)
                doc["events"] = [{"id": 0, "hits": [], "tracks": [self.straight(p)]}]
                code, out = run(["reconstruct"], self.dir, doc)
                self.assertEqual(code, 0, out.get("error"))
                want = n0 * thick * math.sin(theta) ** 2 * math.exp(-h * inverse)
                got = out["events"][0]["tracks"][0]["expected"]["pi"]["signal"]
                self.assertAlmostEqual(got / want, 1.0, delta=2e-2)

    def test_the_index_follows_its_condition_slope(self):
        doc = proximity_input(hyps=("pi",))
        doc["radiators"][0]["tiles"][0]["index"] = {"value": 1.05, "slope": {"temperature_c": -2e-4},
                                                      "reference": {"temperature_c": 20.0}}
        doc["conditions"] = {"temperature_c": 30.0}
        doc["events"] = [{"id": "top", "hits": [], "tracks": [self.straight(5.0)]},
                         {"id": "own", "conditions": {"temperature_c": 5.0}, "hits": [], "tracks": [self.straight(5.0)]}]
        code, out = run(["reconstruct"], self.dir, doc)
        self.assertEqual(code, 0, out.get("error"))
        beta = 5.0 / math.sqrt(25.0 + MASS["pi"] ** 2)
        for ev, temperature in zip(out["events"], (30.0, 5.0)):
            block = ev["tracks"][0]["radiators"][0]
            n = 1.05 - 2e-4 * (temperature - 20.0)
            self.assertAlmostEqual(block["index"], n, delta=1e-12)
            self.assertAlmostEqual(block["hypothesis_angles_rad"]["pi"], math.acos(1 / (n * beta)), delta=1e-12)
        doc["conditions"] = {}
        code, out = run(["reconstruct"], self.dir, doc, name="nocond.json")
        self.assertEqual((code, out["status"]), (2, "rejected"))


class MirrorAlignment(Work):
    def rotate(self, v, ax, ay):
        rx = [[1, 0, 0], [0, math.cos(ax), -math.sin(ax)], [0, math.sin(ax), math.cos(ax)]]
        ry = [[math.cos(ay), 0, math.sin(ay)], [0, 1, 0], [-math.sin(ay), 0, math.cos(ay)]]
        m = [[sum(ry[i][k] * rx[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
        return [sum(m[i][j] * v[j] for j in range(3)) for i in range(3)]

    def test_a_tilted_and_shifted_mirror_moves_its_centre_and_the_angles_follow(self):
        centre, radius = [20.0, -10.0, 100.0], 2000.0
        tilt, offset = (0.004, -0.003), [1.5, -2.0, 0.5]
        vertex = [centre[0], centre[1], centre[2] + radius]
        arm = self.rotate([centre[i] - vertex[i] for i in range(3)], *tilt)
        aligned = [vertex[i] + arm[i] + offset[i] for i in range(3)]
        doc = proximity_input(index=1.0014, thickness=1600.0, grid=(1, 1, 1.0, 1.0))
        doc["radiators"][0]["z_entry_mm"] = 200.0
        doc["radiators"][0]["tiles"][0]["x_range_mm"] = [-500, 500]
        doc["radiators"][0]["tiles"][0]["y_range_mm"] = [-500, 500]
        points = [(50.0, 0.0), (0.0, -40.0), (-35.0, 35.0), (60.0, 25.0)]
        doc["pixels"] = {"list": [{"id": str(i), "x_mm": x, "y_mm": y, "size_mm": 2.0} for i, (x, y) in enumerate(points)],
                         "subdivisions": 1}
        doc["optics"] = {"kind": "spherical-mirror", "centre_mm": centre, "radius_mm": radius, "detection_plane_z_mm": 1100.0,
                         "alignment": {"tilt_rad": list(tilt), "offset_mm": offset}}
        track = {"id": 0, "position_mm": [5.0, 3.0, 0.0], "direction": [0.01, -0.02, 1.0], "momentum_gev": 20.0}
        doc["events"] = [{"id": 0, "hits": [{"pixel": str(i)} for i in range(len(points))], "tracks": [track]}]
        code, out = run(["reconstruct"], self.dir, doc)
        self.assertEqual(code, 0, out.get("error"))
        for got, want in zip(out["aligned_mirror_centre_mm"], aligned):
            self.assertAlmostEqual(got, want, delta=1e-9)
        t = norm(track["direction"])
        lam = 1000.0 / t[2]
        e = [5.0 + lam * t[0], 3.0 + lam * t[1], 1000.0]
        moved = 0
        for row in out["events"][0]["tracks"][0]["radiators"][0]["hits"]:
            x, y = points[int(row["pixel"])]
            angles = []
            for c in (aligned, centre):
                s = reflect_point(e, [x, y, 1100.0], c, radius)
                u = norm([s[i] - e[i] for i in range(3)])
                angles.append(math.acos(sum(u[i] * t[i] for i in range(3))))
            self.assertAlmostEqual(row["theta_rad"], angles[0], delta=1e-7)
            moved += abs(angles[0] - angles[1]) > 1e-4
        self.assertGreaterEqual(moved, 3)  # the alignment matters at this size


class Covariance(Work):
    """The direction part of the track covariance widens the per-photon width by sqrt((C_11 + C_22) / 2)."""

    def example_with(self, **track_keys):
        doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        doc["events"] = doc["events"][:1]
        doc["events"][0]["tracks"] = doc["events"][0]["tracks"][:1]
        doc["events"][0]["tracks"][0].update(copy.deepcopy(track_keys))
        return doc

    def test_the_direction_covariance_widens_the_per_photon_width(self):
        c11, c12, c22 = 1.2e-4, 3.0e-5, 0.6e-4
        cov = {"direction_rad2": [[c11, c12], [c12, c22]], "momentum_gev2": 4e-4}
        want_track = math.sqrt((c11 + c22) / 2)  # the azimuth average of (cos phi, sin phi) C (cos phi, sin phi)^T
        phis = [2 * math.pi * k / 3600 for k in range(3600)]
        average = sum(c11 * math.cos(f) ** 2 + 2 * c12 * math.sin(f) * math.cos(f) + c22 * math.sin(f) ** 2
                      for f in phis) / len(phis)
        self.assertAlmostEqual(average, want_track ** 2, delta=1e-15)
        outs = {}
        for name, keys in (("plain", {}), ("cov", {"covariance": cov}), ("sigma", {"direction_sigma_rad": want_track})):
            code, out = run(["reconstruct"], self.dir, self.example_with(**keys), name=f"{name}.json")
            self.assertEqual(code, 0, out.get("error"))
            outs[name] = out["events"][0]["tracks"][0]
        doc = self.example_with()
        photon = doc["radiators"][0]["single_photon_sigma_rad"]
        track = outs["cov"]
        self.assertEqual(track["covariance"], cov)  # echoed
        self.assertAlmostEqual(track["track_direction_sigma_rad"], want_track, delta=1e-15)
        self.assertEqual(outs["plain"]["track_direction_sigma_rad"], 0.0)
        for block in track["radiators"]:
            self.assertAlmostEqual(block["single_photon_sigma_rad"], math.hypot(photon, want_track), delta=1e-15)
        self.assertEqual(track["ln_likelihood"], outs["sigma"]["ln_likelihood"])  # the same width either way
        self.assertTrue(any(abs(track["ln_likelihood"][h] - outs["plain"]["ln_likelihood"][h]) > 1e-6
                            for h in track["ln_likelihood"]))  # and it enters the likelihood

    def test_negative_control_a_bad_or_doubled_direction_error_is_rejected(self):
        for name, keys in (("npsd", {"covariance": {"direction_rad2": [[1e-4, 2e-4], [2e-4, 1e-4]]}}),
                           ("asym", {"covariance": {"direction_rad2": [[1e-4, 1e-5], [0.0, 1e-4]]}}),
                           ("list", {"covariance": [[1e-4, 0.0], [0.0, 1e-4]]}),
                           ("both", {"covariance": {"direction_rad2": [[1e-4, 0.0], [0.0, 1e-4]]},
                                     "direction_sigma_rad": 0.01})):
            with self.subTest(name):
                code, out = run(["reconstruct"], self.dir, self.example_with(**keys), name=f"bad_{name}.json")
                self.assertEqual((code, out["status"]), (2, "rejected"))
                self.assertIn("events[0].tracks[0]", out["error"])


# ------------------------------------------------------------------------------------ input-label rule (item 6)
def strict_json(text):
    def bad(token):
        raise ValueError(f"non-standard JSON constant {token}")
    return json.loads(text, parse_constant=bad)


class LabelRuleCases:
    """bin/LABEL-RULE.md item 6, each a separate case; every written --out file is read back. A subclass sets SCRIPT
    and base_doc() (an input without label keys, which the tool reconstructs with exit 0)."""

    SCRIPT = None

    def base_doc(self):
        raise NotImplementedError

    def label_run(self, labels=None, status=None):
        folder = Path(self.scratch.name)
        doc = self.base_doc()
        doc.update(labels or {})
        name = f"labels_{self._testMethodName}"
        path, out = folder / f"{name}.json", folder / f"{name}.out.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        argv = [sys.executable, "-B", str(self.SCRIPT), "reconstruct", "--input", str(path), "--out", str(out)]
        if status is not None:
            argv += ["--status", status]
        done = subprocess.run(argv, capture_output=True, text=True, timeout=TIMEOUT, check=False)
        stdout = strict_json(done.stdout)
        written = strict_json(out.read_text(encoding="utf-8")) if out.exists() else None
        if written is not None:
            for key in ("status", "status_label", "status_labels", "carried_labels", "not_observed"):
                self.assertEqual(written[key], stdout[key], key)
        return done.returncode, stdout, written

    def assert_refused(self, labels=None, status=None):
        code, out, written = self.label_run(labels, status)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("error", out)
        self.assertIn("status_labels", out)
        self.assertIsNone(written)
        return out

    def test_label_synthetic_input_is_carried(self):
        code, out, written = self.label_run({"status_label": "synthetic"})
        self.assertEqual(code, 0)
        self.assertEqual((written["status_label"], written["not_observed"]), ("synthetic", True))
        self.assertIn("synthetic", written["status_labels"])

    def test_label_status_unvalidated_keeps_synthetic(self):
        code, out, written = self.label_run({"status_label": "synthetic"}, "unvalidated")
        self.assertEqual(code, 0)
        self.assertEqual(written["status_label"], "synthetic")
        self.assertEqual(set(written["status_labels"]), {"synthetic", "unvalidated"})

    def test_label_status_observed_on_a_synthetic_input_is_refused(self):
        out = self.assert_refused({"status_label": "synthetic"}, "observed")
        self.assertIn("synthetic", out["status_labels"])

    def test_label_an_observed_input_label_is_not_adopted(self):
        code, out, written = self.label_run({"status_label": "observed"})
        self.assertEqual(code, 0)
        self.assertNotIn("observed", written["status_labels"])
        self.assertEqual((written["status_label"], written["carried_labels"]), ("unvalidated", []))

    def test_label_negative_control_observed_status_on_an_unlabelled_input(self):
        code, out, written = self.label_run(None, "observed")
        self.assertEqual(code, 0)
        self.assertEqual((written["status_label"], written["status_labels"], written["not_observed"]),
                         ("observed", ["observed"], False))

    def test_label_status_ok_carries_nothing(self):
        code, out, written = self.label_run({"status": "ok"})
        self.assertEqual(code, 0)
        self.assertEqual((written["carried_labels"], written["status_label"]), ([], "unvalidated"))

    def test_label_status_fail_carries_failed(self):
        code, out, written = self.label_run({"status": "fail"})
        self.assertEqual(code, 0)
        self.assertEqual(written["status_label"], "failed")
        self.assertIn("failed", written["carried_labels"])

    def test_label_status_fail_with_status_observed_is_refused(self):
        out = self.assert_refused({"status": "fail"}, "observed")
        self.assertIn("failed", out["status_labels"])

    def test_label_status_rejected_is_refused(self):
        self.assert_refused({"status": "rejected"})

    def test_label_unknown_status_is_refused(self):
        self.assert_refused({"status": "bogus"})

    def test_label_status_label_ok_is_refused(self):
        self.assert_refused({"status_label": "ok"})

    def test_label_a_non_string_label_is_refused(self):
        self.assert_refused({"status_label": 5})

    def test_label_two_labels_are_carried_into_the_file(self):
        code, out, written = self.label_run({"status_labels": ["synthetic", "failed"]})
        self.assertEqual(code, 0)
        self.assertTrue({"synthetic", "failed"} <= set(written["status_labels"]))
        self.assertEqual(set(written["carried_labels"]), {"synthetic", "failed"})
        self.assertTrue(written["not_observed"])

    def test_label_projection_with_a_sticky_input(self):
        code, out, written = self.label_run({"status_label": "synthetic"}, "projection")
        self.assertEqual(code, 0)
        self.assertTrue({"synthetic", "projection"} <= set(written["status_labels"]))
        self.assertEqual(written["status_label"], "synthetic")

    def test_label_projection_without_a_sticky_input(self):
        code, out, written = self.label_run(None, "projection")
        self.assertEqual(code, 0)
        self.assertIn("projection", written["status_labels"])
        self.assertEqual(written["carried_labels"], [])


class RingLabels(LabelRuleCases, unittest.TestCase):
    SCRIPT = SCRIPT

    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def base_doc(self):
        doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        for key in ("status", "status_label", "status_labels"):
            doc.pop(key, None)
        return doc


if __name__ == "__main__":
    unittest.main()
